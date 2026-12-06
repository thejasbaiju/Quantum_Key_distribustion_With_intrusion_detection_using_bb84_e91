import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
import Room from './Room.jsx';

const names={aer:'Ideal Aer',fake_fez:'Fake Fez',ibm_fez:'IBM Fez'};
const conditions={clean:'Clean channel',intercept_resend:'Full interception',bit_flip:'Bit-flip noise',phase_flip:'Phase-flip noise',readout:'Readout noise',breidbart:'Breidbart interception'};
const fmt=(p,n)=>p==='BB84'?(100*n).toFixed(2)+'%':n.toFixed(3);
async function api(path,body){
 const response=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 if(!response.ok)throw Error('Request failed ('+response.status+'). Please retry.');
 return response.json();
}
function Mark(){return <img src="/quantify.svg" width="38" height="38" alt=""/>}
function Chart({rows,protocol,setProtocol}){
 const bb=protocol==='BB84',max=bb?0.35:3.5,limit=bb?.11:2;
 return <section className="panel"><div className="line"><h2>Channel disturbance</h2><div className="toggle">{['BB84','E91'].map(p=><button aria-pressed={protocol===p} key={p} onClick={()=>setProtocol(p)}>{p}</button>)}</div></div>
 <p className="sub">{bb?'Sampled error rate · 512 transmitted qubits':'Bell correlation (CHSH) · 1,000 shots per setting'}</p>
 <div className="legend"><i/>Clean channel <i/>Full interception</div>
 <div className="chart">{Object.entries(names).map(([id,label])=><div className="group" key={id}><strong>{label}</strong><div className="bars">{[0,1].map(e=>{
 const r=rows.find(r=>r.protocol===protocol&&r.backend===id&&r.eve_probability===e&&r.qubits_or_shots===(bb?512:1000));
 return <div className="barline" key={e}>{r&&<><span className={'bar color'+e} style={{width:100*r.measured_value/max+'%'}}/><b>{fmt(protocol,r.measured_value)}</b></>}</div>})}<em style={{left:100*limit/max+'%'}}/></div></div>)}</div>
 <footer>Dashed marker · {bb?'11% QBER threshold':'CHSH classical limit of 2'}</footer></section>
}
function App(){
 const [page,P]=useState(new URLSearchParams(location.search).get('view')==='wifi'?'Wi-Fi chat':'Overview'),[rows,R]=useState([]),[protocol,T]=useState('BB84'),[history,H]=useState([]),[busy,B]=useState(false),[error,E]=useState(''),[choice,C]=useState('BB84'),[filter,F]=useState('All');
 const dialog=useRef(null),latest=history[0];
 const [roomEvents,setRoomEvents]=useState([]),[roomError,setRoomError]=useState('');
 useEffect(()=>{
   if(page!=='Wi-Fi chat')return;
   let active=true,timer;
   async function refresh(){try{
     const r=await fetch('/room/activity',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
     if(!r.ok)throw Error();
     const data=await r.json();
     if(active){setRoomEvents(data.activity);setRoomError('')}
   }catch{if(active)setRoomError('Room activity unavailable. Start the dashboard with --lan.')}
   finally{if(active)timer=setTimeout(refresh,1500)}}
   refresh();return()=>{active=false;clearTimeout(timer)}
 },[page]);
 useEffect(()=>{api('archive').then(R).catch(e=>E(e.message))},[]);
 async function run(ev){ev.preventDefault();const form=new FormData(ev.target);dialog.current.close();P('Experiment lab');B(true);E('');
 try{const result=await api('run',{protocol:choice,scenario:form.get('scenario'),message:form.get('message')||'Hello Bob'});H(h=>[result,...h])}catch(e){E(e.message)}finally{B(false)}}
 async function reveal(){try{const {scenario}=await api('reveal',{id:latest.session_id});H(h=>h.map(r=>r.session_id===latest.session_id?{...r,scenario}:r))}catch(e){E(e.message)}}
 function setup(){C('BB84');dialog.current.querySelector('form').reset();dialog.current.showModal()}
 const nav=['Overview','Experiment lab','Measurement archive','Wi-Fi chat'];
 return <div className="layout"><aside><div className="brand"><Mark/>Quantify</div><div className="brand-subtitle">Quantum Communications Research Console</div><p className="sidecap">RESEARCH WORKSPACE</p><nav>{nav.map((n,i)=><button key={n} aria-current={n===page?'page':undefined} onClick={()=>P(n)}><span>{['▦','⌁','▤'][i]}</span>{n}</button>)}</nav><div className="sidebottom">QKD Research Group<br/><small>BB84 / E91</small></div></aside>
 <main><div className="top">Workspace <span>/</span> {page}<small>LOCAL WORKSPACE</small></div>
 <div className="head"><div><div className="eyebrow">QUANTUM SECURITY LAB</div><h1>{page==='Overview'?'Research overview':page}</h1><p>{page==='Overview'?'Protocol performance across simulation and quantum hardware.':page==='Experiment lab'?'Run a private channel condition and inspect the detector evidence.':'Recorded backend measurements from the October 2026 validation.'}</p></div><button className="primary" disabled={busy} onClick={setup}>＋ New experiment</button></div>
 {error&&<p role="alert">{error}</p>}
 {page==='Wi-Fi chat'&&<Room/>}
 {page==='Overview'&&<><div className="stats">{[['Recorded measurements',rows.length,'Archived observations'],['Execution backends',new Set(rows.map(r=>r.backend)).size,'Aer · Fake Fez · IBM Fez'],['Live sessions',history.length,'In this browser session']].map(([title,value,caption])=><div className="panel stat" key={title}><label>{title}</label><strong>{value}</strong><small>{caption}</small></div>)}</div>
 <div className="split"><Chart rows={rows} protocol={protocol} setProtocol={T}/><section className="feature"><div className="eyebrow">LIVE EXPERIMENT</div><svg viewBox="0 0 240 95" aria-hidden="true"><g fill="none" stroke="#67E8CC">{[0,1,2,3,4].map(i=><path key={i} opacity={1-i*.13} d={'M0 48 Q 45 '+(i*10-25)+' 90 48 T180 48 T270 48'} />)}</g></svg><h2>Blind channel test</h2><p>Choose a hidden condition. Compare the detector verdict with the model’s diagnosis before revealing it.</p><button disabled={busy} onClick={setup}>Set up experiment ↗</button></section></div></>}
 {page==='Experiment lab'&&<section className="panel"><div className="line"><h2>Latest session</h2><small>Qiskit Aer</small></div>{busy?<p role="status">Running the protocol and checking the outcome…</p>:latest?<><p className="mono">{latest.protocol} / {latest.session_id}</p><div className="stats detail"><div><label>{latest.metric}</label><strong>{fmt(latest.protocol,latest.value)}</strong></div><div><label>Confidence bounds</label><b>{fmt(latest.protocol,latest.lower)} – {fmt(latest.protocol,latest.upper)}</b></div><div><label>Threshold</label><b>{fmt(latest.protocol,latest.threshold)}</b></div></div>{[['Detector',latest.verdict+' → '+latest.action,latest.reason],['ML diagnosis',latest.diagnosis,latest.explanation],['Chat outcome',latest.chat,latest.processing_reason]].map(([name,val,why])=><div className="evidence" key={name}><label>{name}</label><strong>{val}</strong><p>{why}</p></div>)}{latest.scenario?<b>Revealed · {conditions[latest.scenario]}</b>:<button onClick={reveal}>Reveal condition</button>}</>:<p>Start a new experiment to measure a fresh session.</p>}</section>}
 {page==='Measurement archive'?<section className="panel"><div className="line"><h2>Backend measurements</h2><select aria-label="Filter by protocol" value={filter} onChange={e=>F(e.target.value)}>{['All','BB84','E91'].map(v=><option key={v}>{v}</option>)}</select></div><div className="scroll"><table><thead><tr>{['Backend','Protocol','Eve','Sample size','Measurement','Decision'].map(v=><th key={v}>{v}</th>)}</tr></thead><tbody>{rows.filter(r=>filter==='All'||r.protocol===filter).map((r,i)=><tr key={i}><td>{names[r.backend]}</td><td>{r.protocol}</td><td>{r.eve_probability*100}%</td><td>{r.qubits_or_shots}</td><td>{fmt(r.protocol,r.measured_value)}</td><td>{r.operational_decision}</td></tr>)}</tbody></table></div><footer>Source · results/hardware_comparison.csv</footer></section>:page==='Wi-Fi chat'?<section className="panel log"><div className="line"><h2>Session activity</h2><small>Recent room events</small></div>{roomError&&<p role="status">{roomError}</p>}{roomEvents.map(e=><div className="activity" key={e.id}><time>{new Date(e.time).toLocaleTimeString()}</time><span>{e.event}</span></div>)}{!roomError&&!roomEvents.length&&<p>Waiting for the first room event.</p>}</section>:<section className="panel log"><div className="line"><h2>Session activity</h2><small>{history.length} runs</small></div>{history.length?history.map(r=><div className="activity" key={r.session_id}><b>{r.protocol}</b><code>{r.session_id.slice(0,12)}</code><span>{fmt(r.protocol,r.value)}</span><strong>{r.verdict}</strong></div>):<p>Completed experiments will appear here with their measured values and verdicts.</p>}</section>}
 <dialog ref={dialog}><form onSubmit={run}><h2>Private experiment setup</h2><label>Protocol<select value={choice} onChange={e=>C(e.target.value)}><option>BB84</option><option>E91</option></select></label><label>Hidden condition<select name="scenario">{(choice==='BB84'?Object.keys(conditions):['clean','intercept_resend']).map(v=><option key={v} value={v}>{conditions[v]}</option>)}</select></label>{choice==='BB84'&&<label>Message to Bob<input name="message" maxLength="500" defaultValue="Hello Bob"/></label>}<div className="actions"><button type="button" onClick={()=>dialog.current.close()}>Cancel</button><button className="primary">Run experiment</button></div></form></dialog>
 </main></div>
}
const guest=location.protocol==='https:'||location.hash.startsWith('#invite=');
const messenger=new URLSearchParams(location.search).get('chat')==='1';
createRoot(document.getElementById('root')).render(messenger?<Room guest={guest} workspace/>:guest?<main style={{paddingTop:'2rem'}}><Room guest/></main>:<App/>);
