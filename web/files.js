// Binary envelope: metadata length, UTF-8 metadata, original file bytes.
export const FILE_LIMIT=5*1024*1024;
export const PACKET_LIMIT=FILE_LIMIT+4096;
const encoder=new TextEncoder();
function context(epoch,sender){return encoder.encode(JSON.stringify(['attachment-v1',epoch,sender]))}
export async function sealFile(file,key,epoch,sender){
  if(file.size>FILE_LIMIT)throw Error('Choose a file up to 5 MiB.');
  const metadata=encoder.encode(JSON.stringify({name:file.name,type:file.type}));
  if(metadata.length>4000)throw Error('File name or type is too long.');
  const data=new Uint8Array(4+metadata.length+file.size);
  new DataView(data.buffer).setUint32(0,metadata.length);
  data.set(metadata,4);data.set(new Uint8Array(await file.arrayBuffer()),4+metadata.length);
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const encrypted=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:context(epoch,sender)},key,data);
  const packet=new Uint8Array(12+encrypted.byteLength);packet.set(iv);packet.set(new Uint8Array(encrypted),12);
  let binary='';
  for(let i=0;i<packet.length;i+=16384)binary+=String.fromCharCode(...packet.subarray(i,i+16384));
  return btoa(binary);
}
export async function openFile(box,key,epoch,sender){
  const packet=Uint8Array.from(atob(box),c=>c.charCodeAt(0));
  const plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:packet.slice(0,12),additionalData:context(epoch,sender)},key,packet.slice(12));
  const size=new DataView(plain).getUint32(0);
  if(size>4000||size+4>plain.byteLength)throw Error('Invalid file envelope');
  const {name,type}=JSON.parse(new TextDecoder().decode(new Uint8Array(plain,4,size)));
  const image=['image/png','image/jpeg','image/webp','image/gif'].includes(type);
  return {name,image,blob:new Blob([plain.slice(4+size)],{type:image?type:'application/octet-stream'})};
}
