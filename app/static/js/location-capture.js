document.querySelectorAll("[data-location-capture]").forEach(panel => {
  const form = panel.closest("form");
  const button = panel.querySelector("[data-locate]");
  const message = panel.querySelector('[role="status"]');
  const latitude = form.elements.latitude;
  const longitude = form.elements.longitude;
  if (!window.isSecureContext || !navigator.geolocation) {
    message.textContent = "Device location is unavailable here. Enter coordinates manually or leave them blank.";
    return;
  }
  button.hidden = false;
  button.addEventListener("click", () => {
    const original = [latitude.value, longitude.value];
    button.disabled = true;
    message.textContent = "Waiting for device location…";
    navigator.geolocation.getCurrentPosition(position => {
      button.disabled = false;
      const lat = position.coords.latitude;
      const lon = position.coords.longitude;
      if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) {
        message.textContent = "Device coordinates are unavailable. Enter them manually or leave them blank.";
        return;
      }
      if (latitude.value !== original[0] || longitude.value !== original[1]) {
        message.textContent = "Kept your manually entered coordinates.";
        return;
      }
      latitude.value = lat.toFixed(6);
      longitude.value = lon.toFixed(6);
      message.textContent = "Device coordinates added. You can edit or clear them before submitting.";
    }, error => {
      button.disabled = false;
      const reason = {1: "Location permission denied.", 2: "Device location unavailable.", 3: "Location timed out."};
      message.textContent = (reason[error.code] || "Location unavailable.") + " Enter coordinates manually or leave them blank.";
    }, {enableHighAccuracy: true, timeout: 10000, maximumAge: 0});
  });
});
