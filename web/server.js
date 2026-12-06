import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { build, createServer } from 'vite';
import {randomBytes} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {startRoom} from './room.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const python = process.env.QKD_PYTHON || (process.platform === 'win32' ? 'venv/Scripts/python.exe' : 'venv/bin/python');
const lan=process.argv.includes('--lan'),internalToken=randomBytes(32).toString('hex');
if(lan)await build({root:path.join(root,'web')});
const worker = spawn(python, ['-u','run_dashboard.py','--api'], {cwd:root,stdio:['ignore','pipe','inherit'],env:{...process.env,QKD_INTERNAL_TOKEN:internalToken}});
worker.on('error', err => {console.error(err.message);process.exit(1)});
process.on('exit', () => worker.kill());
for (const signal of ['SIGINT','SIGTERM']) process.on(signal, () => process.exit());
let server;
worker.on('exit', code => {if (server) server.close(); process.exit(code || 0)});
for await (const line of createInterface({input:worker.stdout})) {
  const match = /^API (\d+)$/.exec(line);
  if (!match || server) continue;
  const workerUrl='http://127.0.0.1:'+match[1];
  const middleware=lan?await startRoom({root,workerUrl,internalToken,
    cert:await readFile(path.join(process.env.QKD_TLS_DIR,'cert.pem')),
    key:await readFile(path.join(process.env.QKD_TLS_DIR,'key.pem'))}):null;
  server = await createServer({root:fileURLToPath(new URL('.',import.meta.url)),
    plugins:middleware?[{name:'local-room',configureServer(s){s.middlewares.use(middleware)}}]:[],server:{
    host:'127.0.0.1',port:5173,strictPort:false,
    proxy:{'/api':{target:'http://127.0.0.1:'+match[1],rewrite:path=>path.slice(4)}}
  }});
  await server.listen();
  server.printUrls();
}
