(() => {
  if (!window.Chart) return;
  const series = JSON.parse(document.getElementById("dashboard-series").textContent);
  const palette = {Critical: "#a32e40", High: "#b25b16", Medium: "#a07b18", Low: "#23776e", Unassigned: "#718392"};
  const priority = document.getElementById("chart-priority");
  if (priority) {
    const labels = Object.keys(palette).filter(label => label in series.priority);
    new Chart(priority, {
      type: "doughnut",
      data: {labels, datasets: [{data: labels.map(label => series.priority[label]), backgroundColor: labels.map(label => palette[label])}]},
      options: {maintainAspectRatio: false, animation: false, plugins: {legend: {display: true, position: "right"}}}
    });
  }
  const district = document.getElementById("chart-district");
  if (district) {
    new Chart(district, {
      type: "bar",
      data: {labels: Object.keys(series.district), datasets: [{
        label: "Requests", data: Object.values(series.district), backgroundColor: "#247587", borderRadius: 3
      }]},
      options: {indexAxis: "y", maintainAspectRatio: false, animation: false,
        scales: {x: {beginAtZero: true, ticks: {precision: 0}}}, plugins: {legend: {display: false}}}
    });
  }
})();
