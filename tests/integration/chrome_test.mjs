import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { setTimeout as delay } from 'node:timers/promises';

const [chrome, root] = process.argv.slice(2);
const profile = fs.mkdtempSync(path.join(root, '.work', 'chrome-'));
const html = path.join(profile, 'input.html');
fs.writeFileSync(html, '<meta charset=utf-8><title>VoiceFlow input test</title><input type=search id=s><div contenteditable id=e style="min-height:40px"></div>');
const child = spawn(chrome, ['--user-data-dir='+profile, '--remote-debugging-port=0', '--no-first-run',
  '--disable-background-networking','--disable-sync','--disable-search-engine-choice-screen',
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost',html],{stdio:'ignore'});
const py = path.join(root,'.venv','Scripts','python.exe');
let ws;
try {
  const active = path.join(profile,'DevToolsActivePort');
  for (let n=0;n<150&&!fs.existsSync(active);n++) await delay(100);
  const port = fs.readFileSync(active,'utf8').split('\n')[0].trim();
  const tabs = await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  const tab = tabs.find(t=>t.url.endsWith('input.html'));
  if (!tab) throw Error('test tab missing');
  ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((ok,fail)=>{ws.onopen=ok;ws.onerror=fail;});
  let seq=0;
  const send = (method,params={})=>new Promise((ok,fail)=>{
    const id=++seq;
    const receive = e=>{
      const r=JSON.parse(e.data);
      if(r.id===id){ws.removeEventListener('message',receive);r.error?fail(Error(r.error.message)):ok(r.result);}
    };
    ws.addEventListener('message',receive);
    ws.send(JSON.stringify({id,method,params}));
  });
  await send('Page.bringToFront');
  for(const id of ['s','e']){
    const box=await send('Runtime.evaluate',{expression:"JSON.stringify(document.getElementById('"+id+"').getBoundingClientRect())"});
    const {x,y}=JSON.parse(box.result.value);
    for (const type of ['mousePressed','mouseReleased'])
      await send('Input.dispatchMouseEvent',{type,x:x+4,y:y+4,button:'left',clickCount:1});
    execFileSync(py,[path.join(root,'tests','integration','chrome_input.py'),String(child.pid),id],{stdio:'inherit',timeout:10000});
    await delay(250);
    const r=await send('Runtime.evaluate',{expression:"document.getElementById('"+id+"')."+(id==='s'?'value':'textContent')});
    if(r.result.value!=='你好今天天气不错') throw Error('text mismatch '+id+' length '+String(r.result.value).length);
    console.log('PASS Chrome '+(id==='s'?'search input':'contenteditable'));
  }
  execFileSync(py,[path.join(root,'tests','integration','chrome_input.py'),String(child.pid),'address'],{stdio:'inherit',timeout:10000});
  const check = "Add-Type -AssemblyName UIAutomationClient; $e=[System.Windows.Automation.AutomationElement]::FocusedElement; if ($e.Current.ProcessId -ne "+child.pid+") {exit 2}; $v=$e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value; if($v -ne [string]::Concat([char[]](20320,22909,20170,22825,22825,27668,19981,38169))){exit 3}";
  execFileSync('powershell.exe',['-NoProfile','-Command',check],{stdio:'inherit',timeout:10000});
  console.log('PASS Chrome address bar');
} finally {
  if(ws?.readyState===1){ws.send(JSON.stringify({id:999,method:'Browser.close'}));ws.close();}
  else child.kill();
}
