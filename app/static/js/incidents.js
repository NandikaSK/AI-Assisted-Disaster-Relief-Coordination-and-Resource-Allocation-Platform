(() => {
  "use strict";
  const script = document.currentScript;
  const filters = document.getElementById("incident-filters");
  let records = JSON.parse(document.getElementById("incident-records").textContent);
  const status = document.getElementById("incident-map-status");
  const districtLayers = new Map();
  let map, markers, visible = records, fetching = false;
  const symbols = {critical:"!", high:"H", medium:"M", low:"L", resolved:"✓"};
  function element(tag,text) {
    const el = document.createElement(tag);
    el.textContent = text;
    return el;
  }
  function link(row) {
    const el = element("a",row.name);
    el.href = row.href;
    return el;
  }
  function plot() {
    if (!markers) return;
    map.closePopup();
    markers.clearLayers();
    const cells = new Map();
    for (const row of visible) {
      if (!row.point) continue;
      const p = map.project(row.point,map.getZoom());
      const key = Math.floor(p.x/44) + "," + Math.floor(p.y/44);
      if (!cells.has(key)) cells.set(key,[]);
      cells.get(key).push(row);
    }
    for (const group of cells.values()) {
      const row = group[0], many = group.length > 1;
      const severity = row.status === "resolved" ? "resolved" : row.severity;
      const icon = L.divIcon({className:many?"ib-cluster":"ib-pin "+severity,
        html:many?String(group.length):symbols[severity],iconSize:many?[32,32]:[26,26]});
      const title = many?group.length+" incidents":row.name+" · "+severity;
      const popup = element("div","");
      for (const entry of group) {
        const line = element("p","");
        line.append(link(entry),document.createTextNode(" · "+entry.severity+" · "+entry.status));
        popup.append(line);
      }
      if (many && map.getZoom()<16) {
        const zoom=element("button","Zoom in");
        zoom.onclick=()=>map.setView(row.point,map.getZoom()+2);
        popup.append(zoom);
      }
      L.marker(row.point,{icon,title,alt:title}).addTo(markers).bindPopup(popup);
    }
  }
  function render() {
    const fields = new FormData(filters);
    const query = String(fields.get("search")||"").trim().toLocaleLowerCase();
    visible = records.filter(r => ["district","severity","status","type"].every(k=>!fields.get(k)||fields.get(k)===r[k])
      && ["shortage","staffing"].every(k=>!fields.has(k)||r[k])
      && [r.name,r.district,r.location].some(v=>v.toLocaleLowerCase().includes(query)));
    const results=document.getElementById("ib-results");
    results.replaceChildren();
    for (const row of visible) {
      const card=element("article","");
      card.append(link(row),element("p",[row.district,row.severity,row.status,row.verified?"Verified":"Under review"].join(" · ")),
        element("small",row.source+" · Updated "+row.updated+" UTC"+(row.point?"":" · Coordinates unknown")));
      results.append(card);
    }
    if (!visible.length) results.append(element("p","No incidents match this view."));
    for (const [key,n] of Object.entries({count:visible.length,open:visible.filter(r=>r.status!=="resolved").length,
      shortage:visible.filter(r=>r.shortage).length,staffing:visible.filter(r=>r.staffing).length})) {
      document.getElementById("ib-"+key).textContent=n;
    }
    for (const [name,layer] of districtLayers) layer.setStyle({fillOpacity:name===fields.get("district") ? 0.32 : 0.09});
    plot();
  }
  filters.addEventListener("input",render);
  filters.addEventListener("change",event=>{
    const chosen=districtLayers.get(filters.elements.district.value);
    if (map && chosen && event.target.name==="district") map.fitBounds(chosen.getBounds());
    render();
  });
  filters.addEventListener("reset",()=>setTimeout(render,0));
  async function setupMap(){
    if (!window.L) {status.textContent="Map unavailable. Use the incident list.";return;}
    map=L.map("incident-map",{scrollWheelZoom:false,fadeAnimation:false}).fitBounds([[8.15,74.85],[12.85,77.45]]);
    markers=L.layerGroup().addTo(map);
    map.on("zoomend",plot);
    status.textContent="Loading district boundaries…";
    let tilesFailed=false;
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:19,referrerPolicy:"origin",attribution:"© <a href='https://www.openstreetmap.org/copyright'>OpenStreetMap contributors</a>"})
      .on("tileerror",()=>{tilesFailed=true;status.textContent="Background tiles unavailable. Districts, incident markers and the list remain accessible.";}).addTo(map);
    plot();
    try {
      const response=await fetch(script.dataset.boundaries,{signal:AbortSignal.timeout(20000)});
      if (!response.ok) throw Error();
      const geo=await response.json();
      L.geoJSON(geo,{style:{color:"#397a76",weight:1.2,fillColor:"#43877b",fillOpacity:.09},onEachFeature:(f,l)=>{
        const district=f.properties.name;
        districtLayers.set(district,l);
        l.bindTooltip(element("span",district));
        l.on("click",()=>{filters.elements.district.value=district;map.fitBounds(l.getBounds());render();});
      }}).addTo(map);
      if (!tilesFailed) status.textContent="Select a district boundary or incident marker.";
    } catch {status.textContent="District boundaries could not load. Use the filters or incident list.";}
  }
  async function refresh(){
    if (document.hidden || fetching) return;
    fetching=true;
    try{
      const response=await fetch(script.dataset.feed,{cache:"no-store",signal:AbortSignal.timeout(12000)});
      if (!response.ok) throw Error();
      const data=await response.json();
      records=data.records;
      render();
      document.getElementById("ib-refresh").textContent="Checked "+new Date(data.checked_at).toLocaleTimeString()+". Checks every 60 seconds.";
    }catch{document.getElementById("ib-refresh").textContent="Refresh failed. Showing the last received information.";}
    finally{fetching=false;}
  }
  render();
  setupMap();
  setInterval(refresh,60000);
  window.addEventListener("online",refresh);
})();
