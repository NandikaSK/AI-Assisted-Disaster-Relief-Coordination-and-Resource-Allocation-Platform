(() => {
  const form = document.querySelector("[data-report-form]");
  const status = document.getElementById("queue-status");
  const list = document.getElementById("queue-list");
  const retry = document.getElementById("queue-retry");
  const shell = document.body.hasAttribute("data-offline-shell");
  const ownerKey = "reliefcoord-report-owner";
  const say = text => { if (status) status.textContent = text; };
  const registration = navigator.serviceWorker && window.isSecureContext
    ? navigator.serviceWorker.register("/service-worker.js").catch(() => null) : Promise.resolve(null);
  let owner, busy = false, saving = false, accountChanged = false, edit, redirectId;
  let storageReady = false;
  let directSubmission = false;
  const direct = document.getElementById("direct-submit");
  direct?.addEventListener("click", () => {
    if (!navigator.onLine || accountChanged) return;
    directSubmission = true;
    try { form.requestSubmit(); } finally { directSubmission = false; }
  });
  const readiness = document.getElementById("offline-readiness");
  if (readiness) {
    readiness.textContent = "Preparing this device for offline reporting…";
    registration.then(async reg => {
      if (reg || navigator.serviceWorker?.controller) {
        await navigator.serviceWorker.ready;
        readiness.textContent = "Offline forms are ready on this device.";
      } else readiness.textContent = "Offline reload is unavailable. Open this page on localhost or HTTPS while connected.";
    });
  }
  try {
    owner = document.body.dataset.reportOwner || localStorage.getItem(ownerKey) || "guest";
    if (!shell && document.body.dataset.reportOwner) localStorage.setItem(ownerKey, owner);
    storageReady = !!(window.indexedDB && window.crypto?.randomUUID && window.AbortSignal?.timeout);
  } catch { /* Normal online forms can still submit directly. */ }

  if (!storageReady) {
    say("Offline storage is unavailable. Open the online form while connected.");
    if (shell) form.addEventListener("submit", e => e.preventDefault());
    return;
  }
  const mode = form?.hasAttribute("data-voice-only") ? "voice" : "written";
  function validate(data) {
    const amount = name => Number(data.get(name));
    const file = name => data.get(name)?.size > 0;
    if (mode === "voice" && !file("voice")) return "Attach or record a voice message.";
    if ((data.get("latitude") === "") !== (data.get("longitude") === "")) return "Enter both coordinates or leave both blank.";
    if (Math.abs(amount("latitude")) > 90 || Math.abs(amount("longitude")) > 180) return "Check the coordinate range.";
    if (mode === "voice") return;
    if (!/^\+?\d{7,15}$/.test(data.get("contact_number").trim())) return "Enter a valid contact number.";
    if (!file("voice") && (!data.get("description").trim() || !data.get("required_assistance").trim()))
      return "Describe the emergency and assistance needed, or attach a voice message.";
    if (amount("trapped_count") > amount("people_affected") ||
        amount("children_count") + amount("elderly_count") + amount("other_vulnerable_count") > amount("people_affected"))
      return "Check counts against the total number of people affected.";
    if (!["food","water","medical","shelter","rescue"].some(name => amount(name) > 0)) return "Enter at least one assistance quantity.";
  }
  function restore(row) {
    for (const [name, value] of row.fields) {
      const field = form.elements.namedItem(name);
      if (!field) continue;
      if (field.type === "file") {
        const transfer = new DataTransfer();
        transfer.items.add(value);
        field.files = transfer.files;
        field.dispatchEvent(new Event("change"));
      } else if (field.type === "checkbox") field.checked = true;
      else field.value = value;
    }
    edit = row;
    say("Correct the report details and submit again. The local identifier stays the same.");
  }
  async function draw() {
    if (!list || accountChanged) return;
    const rows = await ReliefQueue.list(owner);
    if (accountChanged) return;
    list.replaceChildren();
    for (const row of rows) {
      const li = document.createElement("li");
      const labels = {pending: "Saved locally · awaiting server confirmation", received: "Received by server",
        invalid: "Saved locally · correction required", held: "Retained on device · delivery needs review"};
      li.textContent = labels[row.state] + " · " + new Date(row.created).toLocaleString() +
        " · " + (row.code || row.id) + (row.message ? " · " + row.message : "") + " ";
      if (row.state === "received" || row.state === "invalid") {
        const link = document.createElement("a");
        link.href = row.link || ("/offline/?mode=" + row.mode + "&draft=" + row.id);
        link.textContent = row.link ? "Open server record" : "Correct report";
        li.append(link);
      }
      list.append(li);
      if (row.state === "received" && redirectId === row.id) location.assign(row.link);
    }
    retry.hidden = !rows.some(row => row.state === "pending");
  }
  async function synchronize() {
    if (busy || accountChanged || owner === "restricted") return;
    if (!navigator.onLine) { say("Offline. Locally saved reports are waiting for a connection."); return; }
    busy = true;
    if (retry) retry.disabled = true;
    try {
      const rows = await ReliefQueue.list(owner);
      if (rows.some(row => row.state === "pending" || row.failure)) {
        say("Checking delivery with the server…");
        const sameAccount = await ReliefQueue.synchronize(owner, draw);
        say(sameAccount ? "Delivery status updated. See each report below." :
          "The reporting account has changed. Sign in with the original account to retry.");
      }
      await draw();
    } catch { say("Could not synchronize. Check your connection and retry. Saved reports remain on this device."); }
    finally { busy = false; if (retry) retry.disabled = false; }
  }
  async function initialize() {
    if (shell && navigator.onLine) {
      try {
        const identity = await ReliefQueue.session();
        owner = identity.owner;
        localStorage.setItem(ownerKey, owner);
      } catch { /* A prepared device can continue intake during an outage. */ }
    }
    if (owner === "restricted") {
      if (form) form.hidden = true;
      say("Offline intake is available to guest reporters, volunteers and authorities.");
      return;
    }
    const draft = new URLSearchParams(location.search).get("draft");
    if (draft && form) {
      const row = (await ReliefQueue.list(owner)).find(r => r.id === draft && r.mode === mode && r.state === "invalid");
      if (row) restore(row);
      else { form.hidden = true; say("This draft is unavailable in the current reporting session."); }
    } else {
      say(navigator.onLine ? "Checking delivery. A server receipt confirms submission." :
        "Offline. Submitting saves a local copy for later delivery.");
    }
    await draw();
  }
  const initialized = initialize();
  initialized.then(synchronize).catch(() => {
    if (direct && navigator.onLine) direct.hidden = false;
    say("Device storage could not be opened. Keep the form open or use online intake.");
  });
  form?.addEventListener("submit", async event => {
    if (event.defaultPrevented || directSubmission) return;
    event.preventDefault();
    if (saving) return;
    saving = true;
    try {
      await initialized;
      if (accountChanged || owner === "restricted" || form.hidden || (localStorage.getItem(ownerKey) || "guest") !== owner) {
        say("The reporting session changed. Reopen the form under the correct account."); return;
      }
      const data = new FormData(form);
      const problem = validate(data);
      if (problem) { say(problem); status.scrollIntoView(); return; }
      const fields = [...data].filter(([key, value]) => key !== "csrf_token" && (!(value instanceof File) || value.name));
      let row;
      if (edit) {
        row = await ReliefQueue.change(edit, {fields, state: "pending", message: "", failure: null});
        if (!row) { say("This draft changed in another tab. Reload before saving."); return; }
      } else {
        row = {id: crypto.randomUUID(), owner, fields, mode, created: Date.now(), version: 1, state: "pending"};
        try {
          await ReliefQueue.add(row);
        } catch {
          if (direct && navigator.onLine) direct.hidden = false;
          say("Could not store this report. Your form is still filled in. Free device storage or send directly while online.");
          return;
        }
      }
      edit = null;
      if (direct) direct.hidden = true;
      if (!shell && navigator.onLine) redirectId = row.id;
      form.reset();
      form.elements.voice?.dispatchEvent(new Event("change"));
      if (location.search.includes("draft=")) history.replaceState(null, "", "/offline/?mode=" + mode);
      say("Saved on this device. Waiting for server confirmation.");
      await draw();
      status.scrollIntoView();
      const reg = await registration;
      if (reg?.sync) reg.sync.register("reliefcoord-reports").catch(() => {});
      await synchronize();
    } catch { say("Could not finish saving or checking delivery. Check the device list before retrying. Free storage if needed."); }
    finally { saving = false; }
  });
  retry?.addEventListener("click", synchronize);
  addEventListener("online", synchronize);
  addEventListener("offline", () => say("Offline. Submitting saves on this device until the server is reachable."));
  addEventListener("pageshow", () => initialized.then(synchronize).catch(() => {}));
  addEventListener("storage", event => { if (event.key === ownerKey && event.newValue !== owner) {
    accountChanged = true;
    if (list) list.replaceChildren();
    if (form) form.hidden = true;
    say("The reporting account changed in another tab. Reopen this page before continuing.");
  } });
  navigator.serviceWorker?.addEventListener("message", event => {
    if (event.data?.type === "reliefcoord-queue-updated") draw().catch(() => {});
  });
  setInterval(() => { if (!document.hidden) initialized.then(synchronize).catch(() => {}); }, 60000);
})();
