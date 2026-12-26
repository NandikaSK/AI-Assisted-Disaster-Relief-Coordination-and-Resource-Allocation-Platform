(() => {
  const status = document.getElementById("map-status");
  if (!window.L) {
    status.textContent = "Map unavailable. Open the location list below.";
    return;
  }
  const entries = JSON.parse(document.getElementById("map-data").textContent);
  const map = L.map("coordination-map");
  const bounds = [];
  const symbols = {request: "●", volunteer: "V", centre: "■", critical: "!"};
  for (const entry of entries) {
    if (!entry.point) continue;
    const kind = entry.critical ? "critical" : entry.kind;
    const icon = L.divIcon({className: "map-symbol " + kind, html: symbols[kind], iconSize: [24, 24]});
    const marker = L.marker(entry.point, {icon, title: entry.title, alt: entry.title,
                                          zIndexOffset: entry.critical ? 1000 : 0}).addTo(map);
    const content = document.createElement("div");
    const heading = document.createElement("strong");
    heading.textContent = entry.title;
    const details = document.createElement("p");
    details.textContent = entry.district + " · " + entry.summary;
    content.append(heading, details);
    if (entry.url) {
      const link = document.createElement("a");
      link.href = entry.url;
      link.textContent = "View request";
      content.append(link);
    }
    marker.bindPopup(content);
    bounds.push(entry.point);
  }
  if (bounds.length) {
    map.fitBounds(bounds, {padding: [32, 32], maxZoom: 13});
  } else {
    map.setView([10.5, 76.3], 7);
    status.textContent = "No locations with coordinates in this view.";
  }
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
  }).on("tileerror", () => {
    status.textContent = "Some background tiles could not load. The location list remains available.";
  }).addTo(map);
})();
