// Shared by the intake page and the service worker. A row is durable only after oncomplete.
const ReliefQueue = (() => {
  let opening;
  function database() {
    if (!opening) opening = new Promise((resolve, reject) => {
      const request = indexedDB.open("reliefcoord-intake", 1);
      request.onupgradeneeded = () => {
        const reports = request.result.createObjectStore("reports", {keyPath: "id"});
        reports.createIndex("owner", "owner");
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => { opening = null; reject(request.error); };
    });
    return opening;
  }
  async function transact(mode, work) {
    const db = await database();
    return new Promise((resolve, reject) => {
      const tx = db.transaction("reports", mode);
      let result;
      tx.oncomplete = () => resolve(result);
      tx.onabort = () => reject(tx.error || new Error("Local storage operation failed."));
      work(tx.objectStore("reports"), value => { result = value; });
    });
  }
  function list(owner) {
    return transact("readonly", (store, done) => {
      const query = store.index("owner").getAll(owner);
      query.onsuccess = () => done(query.result.sort((a, b) => a.created - b.created));
    });
  }
  function add(row) {
    return transact("readwrite", store => store.add(row));
  }
  // Conditional writes protect a newer edit or acknowledgement from a slower tab.
  function change(row, patch) {
    return transact("readwrite", (store, done) => {
      const query = store.get(row.id);
      query.onsuccess = () => {
        const current = query.result;
        if (!current || current.owner !== row.owner || current.version !== row.version) return;
        Object.assign(current, patch, {version: current.version + 1});
        store.put(current);
        done(current);
      };
    });
  }
  async function session() {
    const response = await fetch("/offline/session", {cache: "no-store", redirect: "error",
      signal: AbortSignal.timeout(15000)});
    if (!response.ok) throw new Error("Server unavailable.");
    const result = await response.json();
    if (typeof result.csrf !== "string" || typeof result.owner !== "string") throw new Error("No session confirmation.");
    return result;
  }
  async function sendFailure(row, identity) {
    if (!row.failure || !row.owner.startsWith("user:")) return;
    const response = await fetch("/notifications/sync-failures", {method: "POST", redirect: "error",
      headers: {"X-CSRFToken": identity.csrf}, signal: AbortSignal.timeout(10000),
      body: new URLSearchParams({reason: row.failure, owner: row.owner})});
    if (response.status === 204) return change(row, {failure: null});
  }
  async function send(row, identity) {
    const body = new FormData();
    for (const [key, value] of row.fields) body.append(key, value);
    for (const [key, value] of Object.entries({client_id: row.id, mode: row.mode, owner: row.owner})) body.set(key, value);
    try {
      const response = await fetch("/offline/submissions", {method: "POST", body, redirect: "error",
        headers: {"X-CSRFToken": identity.csrf}, signal: AbortSignal.timeout(45000)});
      const result = await response.json().catch(() => ({}));
      if (response.ok && result.client_id === row.id && /^[a-f0-9]{32}$/.test(result.request_code)
          && typeof result.location === "string" && result.location.startsWith("/requests/")) {
        return change(row, {state: "received", code: result.request_code, link: result.location, fields: [],
          failure: identity.role === "volunteer" ? row.failure : null, message: ""});
      }
      if ([422, 413].includes(response.status)) {
        const errors = Object.entries(result.errors || {}).map(([key, issues]) => key + ": " + issues.join(" ")).join(" ");
        return change(row, {state: "invalid", message: errors || "Attachments exceed the server size limit.", failure: "validation"});
      }
      if ([409, 410].includes(response.status)) {
        return change(row, {state: "held", message: result.error, failure: null});
      }
      const auth = [400, 401, 403].includes(response.status);
      return change(row, {state: "pending", message: auth ? "Check the reporting account and retry." :
        "The server did not confirm delivery.", failure: auth ? "authentication" : "server"});
    } catch {
      return change(row, {state: "pending", message: "No server confirmation. Safe to retry.", failure: "connection"});
    }
  }
  async function synchronize(expectedOwner, refresh = () => {}) {
    const run = async () => {
      const identity = await session();
      if (identity.owner === "restricted" || (expectedOwner && identity.owner !== expectedOwner)) return false;
      for (let row of await list(identity.owner)) {
        if (row.failure && identity.role === "volunteer") {
          row = await sendFailure(row, identity).catch(() => null) || row;
        }
        if (row.state === "pending") {
          const updated = await send(row, identity);
          if (updated?.failure && identity.role === "volunteer") await sendFailure(updated, identity).catch(() => {});
          await refresh();
        }
      }
      return true;
    };
    return navigator.locks ? navigator.locks.request("reliefcoord-sync", run) : run();
  }
  return {list, add, change, session, synchronize};
})();
