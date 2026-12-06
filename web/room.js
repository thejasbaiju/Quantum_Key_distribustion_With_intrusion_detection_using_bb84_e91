import {randomBytes} from 'node:crypto';
import {networkInterfaces} from 'node:os';
import https from 'node:https';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {PACKET_LIMIT} from './files.js';

export async function startRoom({root,workerUrl,internalToken,cert,key}){
  const invite=randomBytes(24).toString('hex'), members=new Map(), messages=[];
  let epoch=null, pending=false, address, generation=0;
  const historyKeys=new Map(), receipts=new Set();
  const activity=[];
  function note(event){
    activity.unshift({id:randomBytes(8).toString('hex'),time:Date.now(),event});
    if(activity.length>100)activity.pop();
  }
  const files=new Map();
  let storedChars=0;
  const ready=()=>Boolean(epoch?.key && members.size>=2 && receipts.size===members.size);
  const status=()=>({epoch,pending,messages,ready:ready(),historyKeys:Object.fromEntries(historyKeys),
    receipts:[...receipts].map(token=>members.get(token)?.name),members:[...members.values()].map(m=>m.name)});
  function handler(host){
    return async(req,res,next)=>{
      const route=req.url.split('?')[0];
      if(!route.startsWith('/room/')){next();return}
      const reply=(code,value)=>{res.writeHead(code,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(value))};
      try{
        if(req.method!=='POST'||req.headers['content-type']!=='application/json')return reply(400,{error:'Expected JSON POST'});
        if(req.headers.origin && new URL(req.headers.origin).host!==req.headers.host)return reply(403,{error:'Origin mismatch'});
        const upload=route==='/room/upload';
        if(upload&&!members.has(req.headers.authorization))return reply(403,{error:'Join the room first'});
        let raw='';
        const limit=upload?4*Math.ceil(PACKET_LIMIT/3)+512:12000;
        for await(const part of req){raw+=part;if(raw.length>limit)return reply(413,{error:'Message too long'})}
        const data=JSON.parse(raw);
        if(host&&route==='/room/activity')return reply(200,{activity});
        if(host&&route==='/room/setup')return reply(200,{url:address+'/#invite='+invite,invite});
        if(host&&route==='/room/exchange'){
          if(pending)return reply(409,{error:'Exchange in progress'});
          pending=true;epoch=null;receipts.clear();
          const started=generation;
          try{
            const r=await fetch(workerUrl+'/room-key',{method:'POST',headers:{'Content-Type':'application/json',Authorization:internalToken},body:JSON.stringify({attack:data.attack===true})});
            if(!r.ok)throw Error();
            const result=await r.json();
            if(started!==generation)return reply(409,{error:'Membership changed. Start a fresh exchange.'});
            epoch=result;
            note(`BB84 · ${result.key?'Key generated':'Exchange aborted'} · QBER ${(result.qber*100).toFixed(2)}%`);
          }finally{pending=false}
          return reply(200,{ok:true});
        }
        if(route==='/room/join'){
          const name=String(data.name||'').trim();
          if(data.invite!==invite)return reply(403,{error:'Invalid invite'});
          if(!name||name.length>32||[...members.values()].some(m=>m.name===name))return reply(400,{error:'Choose a unique name (1–32 characters)'});
          if(members.size>=4)return reply(409,{error:'Room full'});
          const token=randomBytes(32).toString('hex');
          members.set(token,{name});
          note(name+' joined');
          generation++;epoch=null;receipts.clear();
          return reply(200,{token});
        }
        const member=members.get(req.headers.authorization);
        if(!member)return reply(403,{error:'Join the room first'});
        if(route==='/room/state')return reply(200,status());
        if(route==='/room/ack'){
          if(!epoch?.key||data.epoch!==epoch.id)return reply(409,{error:'Key exchange changed'});
          if(!receipts.has(req.headers.authorization))note(member.name+' acknowledged the key');
          receipts.add(req.headers.authorization);
          return reply(200,{ok:true});
        }
        if(route==='/room/file'){
          if(!files.has(data.id))return reply(404,{error:'Attachment has expired'});
          return reply(200,{box:files.get(data.id)});
        }
        if(route==='/room/send'||upload){
          if(!ready()||data.epoch!==epoch.id)return reply(409,{error:'Sending blocked until every member acknowledges the current key'});
          if(typeof data.box!=='string')return reply(400,{error:'Missing ciphertext'});
          if(upload){
            if(data.box.length<40||data.box.length>4*Math.ceil(PACKET_LIMIT/3)||!/^[A-Za-z0-9+/]+=*$/.test(data.box))return reply(400,{error:'Invalid file packet'});
          }else if(!/^[0-9a-f]{56,8192}$/.test(data.box)||data.box.length%2)return reply(400,{error:'Invalid ciphertext'});
          historyKeys.set(epoch.id,epoch.key);
          const id=randomBytes(12).toString('hex');
          if(upload){files.set(id,data.box);storedChars+=data.box.length}
          messages.push({id,time:Date.now(),sender:member.name,epoch:epoch.id,...(upload?{attachment:true}:{box:data.box})});
          while(messages.length>100||storedChars>48*1024*1024){
            const old=messages.shift();if(files.has(old.id)){storedChars-=files.get(old.id).length;files.delete(old.id)}
          }
          for(const id of historyKeys.keys())if(!messages.some(m=>m.epoch===id))historyKeys.delete(id);
          return reply(200,{ok:true});
        }
        if(route==='/room/leave'){
          members.delete(req.headers.authorization);generation++;epoch=null;receipts.clear();
          note(member.name+' left');
          if(!members.size){messages.length=0;historyKeys.clear();files.clear();storedChars=0}
          return reply(200,{ok:true})
        }
        reply(404,{error:'Unknown room operation'});
      }catch{if(!res.headersSent)reply(400,{error:'Room operation failed'})}
    };
  }
  const guest=handler(false),dist=path.join(root,'web','dist');
  await readFile(path.join(dist,'index.html'));
  const server=https.createServer({cert,key},(req,res)=>guest(req,res,async()=>{
    const url=req.url.split('?')[0];
    if(req.method!=='GET'||!(url==='/'||url==='/quantify.svg'||/^\/assets\/[\w.-]+$/.test(url))){res.writeHead(404);res.end();return}
    try{
      const body=await readFile(path.join(dist,url==='/'?'index.html':url));
      const type=url.endsWith('.js')?'text/javascript':url.endsWith('.css')?'text/css':url.endsWith('.svg')?'image/svg+xml':'text/html';
      res.writeHead(200,{'Content-Type':type,'Referrer-Policy':'no-referrer'});res.end(body);
    }catch{res.writeHead(404);res.end()}
  }));
  await new Promise((resolve,reject)=>server.once('error',reject).listen(0,'0.0.0.0',resolve));
  const ips=Object.values(networkInterfaces()).flat().filter(a=>a?.family==='IPv4'&&!a.internal).map(a=>a.address);
  address='https://'+(ips[0]||'localhost')+':'+server.address().port;
  console.log('Guest HTTPS listener:',address,'(use your Wi-Fi IPv4 if multiple adapters exist)');
  return handler(true);
}
