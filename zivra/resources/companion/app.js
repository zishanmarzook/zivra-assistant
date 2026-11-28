"use strict";
const byId = id => document.getElementById(id);
let token = "", view = "home", sequence = 0, expiration, pending;
function clearSession(message) {
  token = "";
  sequence++;
  clearTimeout(expiration);
  pending?.abort();
  byId("results").replaceChildren();
  byId("session").hidden = true;
  byId("pair").hidden = false;
  byId("status").textContent = message;
}
async function api(path, payload, signal) {
  const headers = token ? {Authorization: "Bearer " + token} : {};
  const opts = {headers, cache:"no-store", credentials:"omit", signal};
  if (payload) Object.assign(opts, {method:"POST", body:JSON.stringify(payload)}, {headers:{...headers,"Content-Type":"application/json"}});
  const response = await fetch("/api/v1/" + path, opts);
  if (!response.ok) throw Error(response.status === 401 ? "Pair again. The code or session has expired or was revoked." : "Request failed (" + response.status + ").");
  return response.json();
}
document.querySelector("form").onsubmit = async event => {
  event.preventDefault();
  const form = event.target, submit = form.querySelector("button");
  submit.disabled = true;
  try {
    const data = await api("pair", Object.fromEntries(new FormData(form)));
    form.elements.code.value = "";
    token = data.token;
    byId("pair").hidden = true; byId("session").hidden = false;
    byId("status").textContent = "Connected · " + data.device + " · expires " + new Date(Date.now()+data.expires_in*1000).toLocaleTimeString();
    expiration = setTimeout(() => clearSession("Session expired"), data.expires_in*1000);
    await show("home");
  } catch (error) { clearSession(error.message); }
  finally { submit.disabled = false; }
};
async function show(target) {
  const id = ++sequence;
  pending?.abort(); pending = new AbortController();
  view = target;
  byId("results").replaceChildren();
  byId("title").textContent = {home:"Desktop overview",tasks:"Saved tasks",history:"Workflow history"}[view];
  document.querySelectorAll("[data-view]").forEach(b => b.setAttribute("aria-current", String(b.dataset.view === view)));
  try {
    const data = await api(view, null, pending.signal);
    if (id !== sequence || !token) return;
    let entries;
    if (view === "home") entries = [["Selected chat model", data.model ?? "No model selected"],["Open tasks",data.open_tasks],["CPU utilization",data.cpu_percent+"%"],["Memory utilization",data.ram_percent+"%"]];
    else if (view === "tasks") entries = data.tasks.map(t => [t.title,[t.done?"Completed":"Open",t.priority,t.due].filter(Boolean).join(" · ")]);
    else entries = data.runs.map(([name,trigger,time,status]) => [name,[status,trigger,time].join(" · ")]);
    for (const [title,value] of entries) {
      const row = document.createElement("div"), key = document.createElement("strong"), detail = document.createElement("span");
      row.className = "item"; key.textContent = title; detail.textContent = value;
      row.append(key, detail); byId("results").append(row);
    }
    if (!entries.length) byId("results").textContent = "No records.";
  } catch (error) { if (id === sequence) clearSession(error.message); }
}
document.querySelectorAll("[data-view]").forEach(b => b.onclick = () => show(b.dataset.view));
byId("refresh").onclick = () => show(view);
byId("disconnect").onclick = async () => {
  try { await api("disconnect", {}); clearSession("Disconnected"); }
  catch { clearSession("Tab disconnected. Revoke access on the desktop to end the server session."); }
};
window.addEventListener("pagehide", () => clearSession("Disconnected"));
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
