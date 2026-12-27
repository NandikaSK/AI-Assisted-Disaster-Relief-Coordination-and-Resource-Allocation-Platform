// Run from the project root. Uses an isolated Chrome profile and temporary SQLite database.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {createInterface} from "node:readline";
import {once} from "node:events";
import {setTimeout as delay} from "node:timers/promises";

const root = await mkdtemp(path.join(tmpdir(), "relief-offline-test-"));
const python = process.env.TEST_PYTHON || path.resolve(process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const chrome = process.env.CHROME_BIN || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const server = spawn(python, ["-u", "-m", "tests.browser.offline_server", root], {stdio: ["pipe","pipe","inherit"]});
const lines = createInterface({input: server.stdout});
let browser, socket;
async function control(command) {
  const next = once(lines, "line", {signal: AbortSignal.timeout(20000)});
  server.stdin.write(command + "\n");
  return (await next)[0];
}
async function until(check, label) {
  let last;
  for (let i = 0; i < 120; i++) {
    try { const result = await check(); if (result) { console.log("Verified " + label); return result; } } catch (error) { last = error; }
    await delay(150);
  }
  throw new Error("Timed out waiting for " + label, {cause: last});
}
try {
  const origin = "http://127.0.0.1:" + await control("online");
  const profile = path.join(root, "profile");
  browser = spawn(chrome, ["--headless=new","--disable-gpu","--no-first-run","--disable-background-networking",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1","--remote-debugging-port=0",
    "--user-data-dir=" + profile, "about:blank"], {stdio: "ignore"});
  const port = await until(async () => (await readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0], "Chrome");
  const targets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  const originalPage = targets.find(target => target.type === "page");
  socket = new WebSocket(originalPage.webSocketDebuggerUrl);
  await once(socket, "open");
  let sequence = 0;
  const pending = new Map();
  socket.onmessage = ({data}) => {
    const msg = JSON.parse(data);
    if (!pending.has(msg.id)) return;
    const {resolve, reject, timer} = pending.get(msg.id);
    clearTimeout(timer);
    pending.delete(msg.id);
    if (msg.error) reject(Error(msg.error.message)); else resolve(msg.result);
  };
  function cdp(method, params = {}) {
    const id = ++sequence;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { pending.delete(id); reject(Error("Chrome timed out: " + method)); }, 20000);
      pending.set(id, {resolve, reject, timer});
      socket.send(JSON.stringify({id, method, params}));
    });
  }
  async function evaluate(expression) {
    const response = await cdp("Runtime.evaluate", {expression, awaitPromise: true, returnByValue: true});
    if (response.exceptionDetails) throw Error(response.exceptionDetails.exception?.description || response.exceptionDetails.text);
    return response.result.value;
  }
  await cdp("Network.enable");
  await cdp("Network.emulateNetworkConditions",{offline:false,latency:150,downloadThroughput:200000,uploadThroughput:100000});
  await cdp("Page.navigate", {url: origin + "/"});
  await until(() => evaluate("document.querySelectorAll('#incident-map .leaflet-overlay-pane svg path').length===14"), "district map on the opening page");
  await cdp("Network.emulateNetworkConditions",{offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1});
  assert.ok(await evaluate(`(() => {
    function luminance(css) {
      const linear = css.match(/[0-9.]+/g).slice(0,3).map(x=>Number(x)/255)
        .map(x=>x<=0.04045?x/12.92:((x+0.055)/1.055)**2.4);
      return linear[0]*0.2126 + linear[1]*0.7152 + linear[2]*0.0722;
    }
    return [...document.querySelectorAll('.ib-legend .ib-pin')].every(el=>{
      const style=getComputedStyle(el);
      const [a,b]=[luminance(style.color),luminance(style.backgroundColor)].sort((x,y)=>x-y);
      return (b+0.05)/(a+0.05)>=4.5;
    });
  })()`));
  for (const width of [1280, 768, 390]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height:900,deviceScaleFactor:1,mobile:width<600});
    assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"));
    assert.ok(await evaluate("[...document.querySelectorAll('#incident-filters input,#incident-filters select')].every(e=>e.labels.length)"));
  }
  await evaluate("document.querySelector('[name=search]').focus()");
  await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Tab",windowsVirtualKeyCode:9});
  await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Tab",windowsVirtualKeyCode:9});
  assert.equal(await evaluate("document.activeElement.name"),"district");
  console.log("Verified guest dashboard widths and keyboard filter navigation");
  await cdp("Page.navigate", {url: origin + "/offline/"});
  await until(() => evaluate("!!navigator.serviceWorker?.controller"), "installed service worker");
  await control("offline");
  const network = offline => cdp("Network.emulateNetworkConditions", {offline, latency:0, downloadThroughput:-1, uploadThroughput:-1});
  await network(true);
  await cdp("Page.navigate", {url: origin + "/requests/new?mode=voice"});
  await until(() => evaluate("document.body?.hasAttribute('data-offline-shell') && !!document.querySelector('[data-voice-only]')"), "cached voice form");
  await evaluate(`(() => {
    const transfer = new DataTransfer();
    transfer.items.add(encodeVoice(new Float32Array(1600), 16000));
    document.querySelector("#voice").files = transfer.files;
    window.qaOriginalAdd = IDBObjectStore.prototype.add;
    IDBObjectStore.prototype.add = () => { throw new DOMException("Test quota", "QuotaExceededError"); };
    document.querySelector("[data-report-form]").requestSubmit();
  })()`);
  await until(() => evaluate("document.body.innerText.includes('Could not store this report')"), "storage failure reported");
  assert.equal(await evaluate("(async()=> (await ReliefQueue.list('guest')).length)()"),0);
  assert.equal(await evaluate("document.querySelector('#voice').files.length"),1);
  await evaluate("IDBObjectStore.prototype.add=window.qaOriginalAdd; document.querySelector('[data-report-form]').requestSubmit()");
  await until(() => evaluate("document.querySelector('#queue-list')?.textContent.includes('Saved locally')"), "local save");
  const saved = await evaluate("(async () => {const [r] = await ReliefQueue.list('guest'); return [r.id, r.fields.find(([k]) => k === 'voice')[1].size]})()");
  assert.ok(saved[1] > 44);
  const freshTab = await cdp("Target.createTarget",{url:"about:blank"});
  const freshTargets = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  const handler = socket.onmessage;
  socket.close();
  socket = new WebSocket(freshTargets.find(tab => tab.id === freshTab.targetId).webSocketDebuggerUrl);
  await once(socket, "open");
  socket.onmessage = handler;
  await cdp("Target.closeTarget",{targetId:originalPage.id});
  await cdp("Network.enable");
  await network(true);
  await cdp("Page.navigate",{url:origin+"/offline/"});
  await until(() => evaluate("document.querySelector('#queue-list')?.textContent.includes(" + JSON.stringify(saved[0]) + ")"), "IndexedDB persistence after closing and reopening the offline app");
  await control("online");
  assert.equal(await control("count"), "0:0");
  await network(false);
  await until(() => evaluate("document.querySelector('#queue-list')?.textContent.includes('Received by server')"), "automatic delivery on reconnection");
  const receipt = await evaluate("(async () => {const [r] = await ReliefQueue.list('guest'); return [r.id, r.state, r.fields.length, (await fetch(r.link)).status]})()");
  assert.deepEqual(receipt, [saved[0], "received", 0, 200]);
  assert.equal(await control("count"), "1:1");
  // Run the manual fallback without Background Sync, and lose the first HTTP acknowledgement.
  await cdp("Browser.setPermission", {permission: {name:"background-sync"}, setting:"denied", origin});
  await control("offline");
  await network(true);
  await cdp("Page.navigate", {url: origin + "/offline/"});
  await until(() => evaluate("!!document.querySelector('#affected_person_name') && typeof ReliefQueue !== 'undefined'"), "cached written form");
  await evaluate(`(() => {
    const form = document.querySelector("[data-report-form]");
    const values = {affected_person_name:"Browser test",contact_number:"9123456789", district:"Wayanad",
      location_description:"Test shelter",disaster_type:"Flood",reported_severity:"High",description:"Flood report",
      required_assistance:"Water requested",water:2,latitude:11.6,longitude:76.1};
    for (const [name, value] of Object.entries(values)) form.elements.namedItem(name).value = value;
    if (!form.reportValidity()) throw Error("Fixture is invalid");
    const original = window.fetch.bind(window);
    let drop = true;
    window.fetch = async (...args) => {
      const result = await original(...args);
      if (args[0] === "/offline/submissions" && result.ok && drop) { drop = false; throw Error("Lost acknowledgement"); }
      return result;
    };
    form.requestSubmit();
  })()`);
  await until(() => evaluate("document.querySelector('#queue-list').textContent.includes('Saved locally')"), "written report saved offline");
  await control("online");
  await network(false);
  await until(() => evaluate("document.querySelector('#queue-list').textContent.includes('Safe to retry') && !document.querySelector('#queue-retry').disabled"), "lost response retained locally");
  assert.equal(await control("count"), "2:2");
  await evaluate("document.getElementById('queue-retry').click()");
  await until(() => evaluate("(async () => (await ReliefQueue.list('guest')).filter(r => r.state === 'received').length === 2)()"), "manual retry acknowledgement");
  assert.equal(await control("count"), "2:2");
  console.log("Chrome passed offline written and voice intake, offline reload, automatic reconnect, lost acknowledgement, manual retry and duplicate prevention.");
  const password = await control("create-reviewer");
  await cdp("Page.navigate", {url: origin + "/auth/login"});
  await until(() => evaluate("!!document.querySelector('#password')"), "reviewer login form");
  await evaluate(`(() => {
    document.querySelector("#email").value = "browser@example.org";
    const input = document.querySelector("#password");
    input.value = ${JSON.stringify(password)};
    input.form.requestSubmit();
  })()`);
  await until(() => evaluate("!!window.Chart?.getChart('chart-district')"), "live district chart");
  assert.equal(await evaluate("Chart.getChart('chart-priority').data.datasets[0].data.reduce((sum,x) => sum+x,0)"), 2);
  await until(() => evaluate("!!document.querySelector('#coordination-map .leaflet-marker-icon')"), "synchronized request marker");
  await evaluate("document.querySelector('#coordination-map .leaflet-marker-icon').click()");
  assert.ok(await evaluate("document.querySelector('#coordination-map .leaflet-popup-content a').pathname.startsWith('/requests/')"));
  console.log("Chrome rendered the authority priority and district charts and opened the synchronized request's map popup.");
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await cdp("Page.navigate",{url:origin+"/incidents/"});
  await until(()=>evaluate("document.querySelectorAll('#incident-map .leaflet-overlay-pane svg path').length===14"),"14 Kerala district boundaries");
  await until(()=>evaluate("!!document.querySelector('#incident-map .ib-cluster')"),"incident cluster");
  assert.equal(await evaluate("document.getElementById('ib-count').textContent"),"3");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"));
  await evaluate("document.querySelector('#incident-map .ib-cluster').click()");
  assert.equal(await evaluate("document.querySelectorAll('#incident-map .leaflet-popup-content a').length"),2);
  await evaluate("const field=document.querySelector('[name=search]');field.value='North';field.dispatchEvent(new Event('input',{bubbles:true}))");
  assert.equal(await evaluate("document.getElementById('ib-count').textContent"),"1");
  await evaluate("document.querySelector('#incident-map .leaflet-marker-icon').click()");
  await until(()=>evaluate("document.querySelector('#incident-map .leaflet-popup-content a')?.textContent==='Browser flood North'"),"selected incident popup");
  await evaluate("document.querySelector('#incident-map .leaflet-popup-content a').click()");
  await until(()=>evaluate("document.querySelector('h1')?.textContent==='Browser flood North'"),"incident details");
  await cdp("Network.setBlockedURLs",{urls:["*kerala-districts.geojson","*incidents.js"]});
  await cdp("Page.navigate",{url:origin+"/incidents/"});
  await until(()=>evaluate("document.querySelectorAll('#ib-results article').length===3"),"server rendered incident list");
  await cdp("Network.setBlockedURLs",{urls:["*kerala-districts.geojson"]});
  await cdp("Page.reload",{ignoreCache:true});
  await until(()=>evaluate("document.getElementById('incident-map-status')?.textContent.includes('could not load') || document.getElementById('incident-map-status')?.textContent.includes('tiles unavailable')"),"unavailable map assets");
  assert.equal(await evaluate("document.querySelectorAll('#ib-results article').length"),3);
  console.log("Chrome passed district geometry, clustering, marker selection, search, mobile layout and list fallback with blocked map assets.");
} catch (error) {
  console.error(error);
  throw error;
} finally {
  socket?.close();
  if (browser && browser.exitCode === null) {
    const stopped = once(browser, "exit"); browser.kill(); await stopped;
  }
  if (server.exitCode === null) {
    const stopped = once(server, "exit"); server.stdin.end(); await stopped;
  }
  if (path.dirname(root) === path.resolve(tmpdir()) && path.basename(root).startsWith("relief-offline-test-")) {
    await rm(root, {recursive:true, force:true, maxRetries:6, retryDelay:300});
  }
}
