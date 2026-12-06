import React,{useEffect,useRef,useState} from 'react';
import './messenger.css';
import {sealFile,openFile,FILE_LIMIT} from './files.js';

const hex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('');
const bytes=s=>Uint8Array.from(s.match(/../g)||[],x=>parseInt(x,16));
const aad=(epoch,name)=>new TextEncoder().encode(JSON.stringify([epoch,name]));
async function post(action,data={},token=''){
  const r=await fetch('/room/'+action,{method:'POST',headers:{'Content-Type':'application/json',Authorization:token},body:JSON.stringify(data)});
  if(!r.headers.get('content-type')?.includes('application/json'))throw Error('Start the dashboard with --lan to open a room.');
  const body=await r.json();if(!r.ok)throw Error(body.error);return body;
}

function Invite({url}){
  const [notice,N]=useState('');
  return <div className="roominvite"><label>Room invite link<input readOnly value={url} onFocus={e=>e.target.select()}/></label>
    <button type="button" onClick={async()=>{try{await navigator.clipboard.writeText(url);N('Copied to clipboard.')}catch{N('Select the link above and copy it manually.')}}}>Copy link</button> <small role="status">{notice}</small></div>
}
function JoinByLink(){
  const [error,E]=useState('');
  return <form className="joinlink" onSubmit={e=>{e.preventDefault();try{
    const u=new URL(e.target.link.value.trim());
    if(u.protocol!=='https:'||u.username||u.password||u.pathname!=='/'||!/^#invite=[a-f0-9]{48}$/.test(u.hash))throw Error();
    location.assign(u.href);
  }catch{E('Paste the full HTTPS invite from the room host.')}}}>
    <label>Join another room<input name="link" required placeholder="Paste room invite link"/></label>
    <button>Join by link</button>{error&&<small role="alert">{error}</small>}</form>
}
function Attachment({message,token,roomKey}){
  const [file,F]=useState(null),[busy,B]=useState(false),[error,E]=useState('');
  const resource=useRef({alive:true,url:''});
  useEffect(()=>{resource.current.alive=true;return()=>{resource.current.alive=false;URL.revokeObjectURL(resource.current.url)}},[]);
  async function decrypt(){B(true);E('');try{
    const {box}=await post('file',{id:message.id},token);
    const result=await openFile(box,roomKey,message.epoch,message.sender);
    if(resource.current.alive){resource.current.url=URL.createObjectURL(result.blob);F({...result,url:resource.current.url})}
  }catch{E('Could not retrieve or verify this file.')}finally{if(resource.current.alive)B(false)}}
  return <div className="chatfile">{file?<>{file.image&&<img src={file.url} alt={file.name}/>}<a href={file.url} download={file.name}>Download {file.name}</a> <small>{Math.ceil(file.blob.size/1024)} KiB</small></>:
    <button type="button" disabled={busy||!roomKey} onClick={decrypt}>{busy?'Decrypting…':'Decrypt attachment'}</button>}{error&&<small role="alert">{error}</small>}</div>
}
export default function Room({guest=false,workspace=false}){
  const [invite,I]=useState(new URLSearchParams(location.hash.slice(1)).get('invite')||'');
  const [url,U]=useState(''),[me,M]=useState(()=>JSON.parse(sessionStorage.getItem('quantify-member')||'null'));
  const [state,S]=useState(null),[lines,L]=useState([]),[err,E]=useState(''),[busy,B]=useState(false);
  const keys=useRef(new Map()), bottom=useRef(null), picker=useRef(null);
  const [file,selectFile]=useState(null);
  const [pane,setPane]=useState('chat'),[connectionError,setConnectionError]=useState('');
  const share=url||(invite?location.origin+'/#invite='+invite:'');
  const [filter,F]=useState(''),[author,A]=useState('');
  useEffect(()=>{bottom.current?.scrollIntoView({block:'nearest'})},[lines.length,author]);
  useEffect(()=>{if(!guest)post('setup').then(r=>{I(r.invite);U(r.url)}).catch(e=>E(e.message))},[guest]);
  useEffect(()=>{
    if(!me||!workspace)return;
    let active=true,timer;
    async function poll(){try{
      const s=await post('state',{},me.token);
      if(!active)return;
      if(!Array.isArray(s.receipts)||typeof s.ready!=='boolean')
        throw Error('Room server needs updating. Restart the laptop dashboard with --lan and open its new invite.');
      const material={...s.historyKeys};
      if(s.epoch?.key)material[s.epoch.id]=s.epoch.key;
      for(const [id,value] of Object.entries(material))if(!keys.current.has(id))
        keys.current.set(id,await crypto.subtle.importKey('raw',bytes(value),'AES-GCM',false,['encrypt','decrypt']));
      if(s.epoch?.key&&!s.receipts.includes(me.name))await post('ack',{epoch:s.epoch.id},me.token);
      const decoded=await Promise.all(s.messages.map(async m=>{
        if(m.attachment)return m;
        const k=keys.current.get(m.epoch);if(!k)return {...m,text:'Earlier session'};
        try{const packet=bytes(m.box);
          const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:packet.slice(0,12),additionalData:aad(m.epoch,m.sender)},k,packet.slice(12));
          return {...m,text:new TextDecoder().decode(plain)}
        }catch{return {...m,text:'Message verification failed'}}
      }));
      if(active){S(s);L(decoded);setConnectionError('')}
    }catch(e){if(active){S(null);setConnectionError(e.message);if(e.message==='Join the room first'){sessionStorage.removeItem('quantify-member');M(null);E(e.message)}}}
    finally{if(active)timer=setTimeout(poll,900)}}
    poll();return()=>{active=false;clearTimeout(timer)}
  },[me,workspace]);
  async function act(fn){B(true);E('');try{await fn()}catch(e){E(e.message)}finally{B(false)}}
  const enabled=me&&state?.ready&&!busy;
  const launch=async(e)=>{
    e.preventDefault();
    const name=e.target.nickname?.value.trim();
    // Guest invites already open in their own browser context. Keep that
    // context (and its sessionStorage) when moving into the conversation.
    const tab=workspace||guest?null:window.open('about:blank','_blank');
    await act(async()=>{try{
      if(!crypto.subtle)throw Error('Open the HTTPS invite to enable browser encryption.');
      let member=me;
      if(member){try{await post('state',{},member.token)}catch{M(null);sessionStorage.removeItem('quantify-member');throw Error('Your session ended. Enter your name to join again.')}}
      else{const {token}=await post('join',{name,invite});member={name,token}}
      const saved=JSON.stringify(member);sessionStorage.setItem('quantify-member',saved);M(member);
      const dest='/?chat=1'+location.hash;
      if(tab){tab.sessionStorage.setItem('quantify-member',saved);tab.opener=null;tab.location.replace(dest)}
      else if(!workspace)location.assign(dest);
    }catch(exc){tab?.close();throw exc}})
  };
  if(!workspace||!me)return <section className="panel lobby"><h2>Quantify Messenger</h2><p>Join the shared Wi-Fi conversation. Invited members can read the last 100 messages while the room is active.</p>
    {share&&<Invite url={share}/>}
    <form onSubmit={launch}>{!me&&<input name="nickname" required maxLength={32} aria-label="Display name" placeholder="Your display name"/>} <button className="primary" disabled={busy||!invite&&!me}>{me?'Open messenger':'Join room ↗'}</button></form><JoinByLink/>{err&&<p role="alert">{err}</p>}</section>;
  const participants=state?.members||[], authors=[...new Set([...participants,...lines.map(m=>m.sender)])];
  const key=state?.epoch?.key,received=state?.receipts||[];
  const nextAction=!state?'Connecting to the room…':state.pending?'Generating a new room key…':
    participants.length<2?'Waiting for another device to join with a different name.':
    !key?(guest?'Ask the host to click Create QKD key on the laptop.':'Click Create QKD key now that the members have joined.'):
    !state.ready?'Waiting for '+participants.filter(n=>!received.includes(n)).join(', ')+'. Keep their conversation tabs open.':
    'Chat unlocked';
  return <div className="messenger" data-pane={pane}><div className="phone-switch" role="group" aria-label="Messenger views">{[['chat','Chat'],['members','Members'],['security','Key status']].map(([id,title])=><button key={id} aria-pressed={pane===id} onClick={()=>setPane(id)}>{title}</button>)}</div><section className="roster"><div className="mess-brand"><img width="34" src="/quantify.svg" alt=""/> Quantify</div><h2>Chats</h2><input aria-label="Find a member" placeholder="Find a member…" value={filter} onChange={e=>F(e.target.value)}/>
    <button className={!author?'selected':''} onClick={()=>A('')}>Room conversation</button>
    <small>MEMBER HISTORY</small>{authors.filter(n=>n.toLowerCase().includes(filter.toLowerCase())).map(n=><button key={n} className={author===n?'selected':''} onClick={()=>{A(n);setPane('chat')}}><i>{n.slice(0,1)}</i>{n}{n===me.name?' · you':''}</button>)}</section>
    <section className="thread"><header><h2>{author?'Messages from '+author:'Room conversation'}</h2><small>{participants.length} members · Shared group chat</small></header>
    <div className="bubbles" role="log">{!lines.length&&<p className="empty">Your room conversation starts here.</p>}{lines.filter(m=>!author||m.sender===author).map(m=><article key={m.id} className={m.sender===me.name?'mine':''}><b>{m.sender}</b>{m.attachment?<Attachment message={m} token={me.token} roomKey={keys.current.get(m.epoch)}/>:<div>{m.text}</div>}<time>{new Date(m.time).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})}</time></article>)}<div ref={bottom}/></div>
    {!enabled&&<div className="filedraft" role="status">{connectionError||err||nextAction}</div>}
    {file&&<div className="filedraft">{file.name} · {Math.ceil(file.size/1024)} KiB <button onClick={()=>selectFile(null)}>Remove</button></div>}
    <form onSubmit={e=>{e.preventDefault();const field=e.target.message;const text=field.value.trim();if(!enabled||(!text&&!file))return;
      act(async()=>{const id=state.epoch.id, iv=crypto.getRandomValues(new Uint8Array(12));
        if(file){const box=await sealFile(file,keys.current.get(id),id,me.name);
          await post('upload',{epoch:id,box},me.token);selectFile(null);A('');return}
        const ciphertext=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad(id,me.name)},keys.current.get(id),new TextEncoder().encode(text));
        await post('send',{epoch:id,box:hex(iv)+hex(ciphertext)},me.token);field.value='';A('')
      })}}><input type="file" hidden ref={picker} onChange={e=>{const f=e.target.files[0];e.target.value='';if(f?.size>FILE_LIMIT){E('Choose a file up to 5 MiB.');return}selectFile(f);E('')}}/>
      <button type="button" disabled={!enabled} title="Attach an image or document (5 MiB maximum)" onClick={()=>picker.current.click()}>Attach</button>
      <input name="message" aria-label="Message" maxLength={500} disabled={!enabled||!!file} placeholder={file?'Attachment ready':'Message the room'}/> <button disabled={!enabled}>{file?'Send file':'Send'}</button></form>
    </section><section className="keypanel"><small>SESSION SECURITY</small><h2>QKD key exchange</h2><p>Host-simulated BB84 · AES-GCM</p>
    {!guest&&<><button className="primary" disabled={busy||state?.pending} onClick={()=>act(()=>post('exchange',{attack:false}))}>Create QKD key</button><button disabled={busy} onClick={()=>act(()=>post('exchange',{attack:true}))}>Test interception</button></>}
    <ul><li>{key?'✓':'○'} Key generated</li><li>{key?'✓':state?.epoch?'✕':'○'} {key?'No intrusion detected':state?.epoch?'Exchange aborted':'Detector check'}</li><li>{state?.ready?'✓':'○'} Key received · {received.length}/{participants.length}</li></ul>
    {participants.map(n=><div key={n}>{received.includes(n)?'✓':'○'} {n}</div>)}
    <p role="status">{connectionError||nextAction}</p>
    {state?.epoch&&<p>Sample QBER · {(100*state.epoch.qber).toFixed(2)}%</p>}
    {share&&<Invite url={share}/>}
    {err&&<p role="alert">{err}</p>}<button disabled={busy} onClick={()=>act(async()=>{await post('leave',{},me.token);sessionStorage.removeItem('quantify-member');keys.current.clear();M(null);S(null);L([]);location.replace(guest?'/'+location.hash:'/?view=wifi')})}>Leave room</button></section></div>
}
