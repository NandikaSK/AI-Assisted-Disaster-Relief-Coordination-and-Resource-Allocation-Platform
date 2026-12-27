// Headless Firefox uses WebDriver BiDi. Both endpoints and the profile are disposable.
import {spawn} from "node:child_process";
import {once} from "node:events";
import {mkdtemp, rm, writeFile} from "node:fs/promises";
import {createServer} from "node:net";
import {tmpdir} from "node:os";
import path from "node:path";
import {createInterface} from "node:readline";
import assert from "node:assert/strict";
import {setTimeout as delay} from "node:timers/promises";

const root = await mkdtemp(path.join(tmpdir(),"relief-firefox-"));
const python = process.env.TEST_PYTHON || path.resolve(".venv/Scripts/python.exe");
const server = spawn(python,["-u","-m","tests.browser.offline_server",root],{stdio:["pipe","pipe","ignore"]});
const lines = createInterface({input:server.stdout});
let browser, ws;

try {
  const portEvent = once(lines,"line",{signal:AbortSignal.timeout(20000)});
  server.stdin.write("online\n");
  const origin = "http://127.0.0.1:"+(await portEvent)[0];
  const probe = createServer();
  probe.listen(0,"127.0.0.1"); await once(probe,"listening");
  const port = probe.address().port;
  await new Promise(resolve=>probe.close(resolve));
  await writeFile(path.join(root,"user.js"),[
    'user_pref("network.proxy.type", 1);','user_pref("network.proxy.http", "127.0.0.1");',
    'user_pref("network.proxy.http_port", 1);','user_pref("network.proxy.ssl", "127.0.0.1");',
    'user_pref("network.proxy.ssl_port", 1);','user_pref("network.proxy.no_proxies_on", "127.0.0.1,localhost");'
  ].join("\n"));
  browser = spawn(process.env.FIREFOX_BIN || "C:/Program Files/Mozilla Firefox/firefox.exe",
    ["-headless","-no-remote","-profile",root,"--remote-debugging-port",String(port),"about:blank"],{stdio:"ignore"});
  const deadline = Date.now()+20000;
  while (Date.now()<deadline) {
    ws = new WebSocket("ws://127.0.0.1:"+port+"/session");
    try {await once(ws,"open",{signal:AbortSignal.timeout(1000)}); break;} catch {await delay(200);}
  }
  let sequence=0;
  async function call(method,params) {
    const id=++sequence;
    const result = new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error("Timeout "+method)),20000);
      ws.onmessage=({data})=>{
        const msg=JSON.parse(data);
        if(msg.id!==id)return;
        clearTimeout(timer);
        if(msg.type==="error")reject(Error(msg.message));else resolve(msg.result);
      };
    });
    ws.send(JSON.stringify({id, method, params}));
    return result;
  }
  await call("session.new",{capabilities:{}});
  const {context}=await call("browsingContext.create",{type:"tab"});
  await call("browsingContext.navigate",{context,url:origin+"/",wait:"complete"});
  const result=await call("script.evaluate",{target:{context}, awaitPromise:true,
    expression:`(async()=>{for(let i=0;i<100;i++){if(document.querySelectorAll('#incident-map .leaflet-overlay-pane svg path').length===14)return !!document.querySelector('a[href*="mode=voice"]'); await new Promise(r=>setTimeout(r,100));} return false})()`});
  assert.equal(result.result.value,true);
  console.log("Verified Firefox opens the public Kerala map with 14 districts and voice intake");
  await call("session.end",{});
} finally {
  ws?.close();
  if(browser && browser.exitCode===null){const stop=once(browser,"exit");browser.kill();await stop;}
  if(server.exitCode===null){const stop=once(server,"exit");server.stdin.end();await stop;}
  if(path.dirname(root)===path.resolve(tmpdir()) && path.basename(root).startsWith("relief-firefox-")){
    await rm(root,{recursive:true,force:true,maxRetries:8,retryDelay:300});
  }
}
