#!/usr/bin/env python3
"""Integration Marketplace — dark dashboard + small JSON API.

Run:  python scripts/marketplace.py          (default port 3210)
Env:  MARKETPLACE_PORT, MARKETPLACE_TOKEN (optional: require ?t= on writes)

Endpoints:
  GET  /                       the marketplace page
  GET  /api/state?q=&cat=      catalog + connection status
  POST /api/connect            {slug, method, creds, account, permissions}
  POST /api/disconnect         {slug, account}
  POST /api/health             {slug, account}
  POST /api/permissions        {slug, account, read, write, execute}
  POST /api/composio/start     {slug}
  GET  /api/connection?slug=   one connection's detail (no secrets)
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.env import load_env  # noqa: E402

load_env()

from agent import integrations as I  # noqa: E402

PORT = int(os.environ.get("MARKETPLACE_PORT", "3210"))
HOST = os.environ.get("MARKETPLACE_HOST", "127.0.0.1")
TOKEN = os.environ.get("MARKETPLACE_TOKEN", "").strip()


def _needs_token():
    """A server that listens beyond this machine must have a token, or it stays shut."""
    beyond = HOST not in ("127.0.0.1", "localhost", "::1")
    return beyond and not TOKEN


def _token_ok(handler, query):
    """Writes and connection details need the token once one is set."""
    if not TOKEN:
        return True
    given = (handler.headers.get("X-Marketplace-Token") or "").strip()
    if not given:
        given = (query.get("t") or [""])[0].strip()
    return given == TOKEN

PAGE = r"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Firebull · Integration Marketplace</title>
<style>
:root{--bg:#0b0d12;--panel:#12151d;--panel2:#171b25;--line:#232838;--txt:#e8ecf4;--dim:#8a93a8;
--accent:#7c5cff;--ok:#2ecc8f;--warn:#f0b429;--err:#ff5c6c;}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);
font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{padding:22px 28px;border-bottom:1px solid var(--line);display:flex;gap:16px;align-items:center;flex-wrap:wrap}
h1{font-size:20px;margin:0;letter-spacing:.2px}
.sub{color:var(--dim);font-size:13px}
.stats{margin-left:auto;display:flex;gap:18px;font-size:13px;color:var(--dim)}
.stats b{color:var(--txt);font-size:18px;display:block}
.wrap{padding:22px 28px 60px;max-width:1400px;margin:0 auto}
.controls{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:18px}
input[type=search]{flex:1;min-width:240px;background:var(--panel);border:1px solid var(--line);
color:var(--txt);padding:11px 14px;border-radius:10px;outline:none}
input[type=search]:focus{border-color:var(--accent)}
.cats{display:flex;gap:8px;flex-wrap:wrap}
.cat{padding:7px 13px;border-radius:999px;border:1px solid var(--line);background:var(--panel);
color:var(--dim);cursor:pointer;font-size:12.5px;white-space:nowrap}
.cat.on{background:var(--accent);border-color:var(--accent);color:#fff}
h2{font-size:13px;text-transform:uppercase;letter-spacing:1.4px;color:var(--dim);margin:26px 0 12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(255px,1fr));gap:14px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;
display:flex;flex-direction:column;gap:10px;cursor:pointer;transition:.15s;position:relative}
.card:hover{border-color:#3a4260;transform:translateY(-2px)}
.card .top{display:flex;gap:11px;align-items:center}
.logo{width:38px;height:38px;border-radius:10px;background:#fff;padding:6px;object-fit:contain;flex:none}
.logo.fallback{display:flex;align-items:center;justify-content:center;background:#232838;color:#cfd6e6;
font-weight:700;font-size:14px}
.nm{font-weight:600;font-size:14.5px}.desc{color:var(--dim);font-size:12.5px;min-height:34px}
.badge.need{background:#3a2c12;color:#f0b45a}
.badge{position:absolute;top:12px;right:12px;font-size:11px;padding:3px 8px;border-radius:999px;
border:1px solid var(--line);color:var(--dim);background:var(--panel2)}
.badge.on{color:var(--ok);border-color:#1f5c44;background:#0f231c}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:auto}
.chip{font-size:11px;color:var(--dim);border:1px solid var(--line);border-radius:6px;padding:2px 7px}
.chip.a{color:#b9a8ff;border-color:#3a2f66}
.modal{position:fixed;inset:0;background:#000a;display:none;align-items:center;justify-content:center;padding:20px;z-index:9}
.modal.on{display:flex}
.sheet{background:var(--panel);border:1px solid var(--line);border-radius:16px;width:min(620px,100%);
max-height:88vh;overflow:auto;padding:22px}
.sheet h3{margin:0 0 4px;font-size:18px}
.row{display:flex;gap:10px;align-items:center;margin-top:10px}
.grow{flex:1}
label{display:block;font-size:12px;color:var(--dim);margin:12px 0 5px}
input[type=text],input[type=password],select{width:100%;background:var(--panel2);border:1px solid var(--line);
color:var(--txt);padding:10px 12px;border-radius:9px;outline:none}
button{background:var(--accent);border:0;color:#fff;padding:10px 16px;border-radius:9px;cursor:pointer;font-weight:600}
button.ghost{background:var(--panel2);border:1px solid var(--line);color:var(--txt)}
button:disabled{opacity:.5;cursor:default}
pre{background:#0a0c11;border:1px solid var(--line);border-radius:9px;padding:11px;overflow:auto;
font-size:12px;color:#a9b4c9;max-height:180px}
.perm{display:flex;gap:18px;margin-top:8px}
.perm label{display:flex;gap:6px;align-items:center;color:var(--txt);font-size:13px;margin:0}
.hint{font-size:12px;color:var(--dim);margin-top:6px}
.err{color:var(--err)}.ok{color:var(--ok)}
.toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:var(--panel2);
border:1px solid var(--line);border-radius:10px;padding:11px 18px;display:none;z-index:20}
</style></head><body>
<header>
  <div><h1>Firebull · Integration Marketplace</h1>
  <div class="sub">Connect your apps once. Firebull uses them with your permission.</div></div>
  <div class="stats"><div><b id="sTotal">–</b>integrations</div><div><b id="sConn">–</b>connected</div></div>
</header>
<div class="wrap">
  <div class="controls">
    <input id="q" type="search" placeholder="Search 75+ integrations…">
  </div>
  <div class="cats" id="cats"></div>
  <div id="list"></div>
</div>

<div class="modal" id="modal"><div class="sheet" id="sheet"></div></div>
<div class="toast" id="toast"></div>
<script>
let STATE=null, QUERY="", CAT="";
const $=s=>document.querySelector(s);
function toast(t,cls){const el=$("#toast");el.textContent=t;el.className="toast on "+(cls||"");el.style.display="block";
  setTimeout(()=>el.style.display="none",2600);}
const _TOK=new URLSearchParams(location.search).get("t")||"";
function api(path,body){const h={"Content-Type":"application/json"};if(_TOK)h["X-Marketplace-Token"]=_TOK;
  return fetch(path,body?{method:"POST",headers:h,body:JSON.stringify(body)}:undefined).then(r=>r.json());}
async function load(){STATE=await api("/api/state?q="+encodeURIComponent(QUERY)+"&cat="+encodeURIComponent(CAT));
  $("#sTotal").textContent=STATE.total;$("#sConn").textContent=STATE.connected;render();}
function render(){
  const cats=$("#cats");cats.innerHTML="";
  const all=document.createElement("div");all.className="cat"+(CAT===""?" on":"");all.textContent="All";
  all.onclick=()=>{CAT="";load()};cats.appendChild(all);
  for(const c of STATE.categories){const d=document.createElement("div");
    d.className="cat"+(CAT===c?" on":"");d.textContent=c;d.onclick=()=>{CAT=CAT===c?"":c;load()};cats.appendChild(d);}
  const list=$("#list");list.innerHTML="";
  const groups={};for(const it of STATE.items){(groups[it.category]=groups[it.category]||[]).push(it);}
  for(const [cat,items] of Object.entries(groups)){
    const h=document.createElement("h2");h.textContent=cat+" · "+items.length;list.appendChild(h);
    const g=document.createElement("div");g.className="grid";
    for(const it of items){
      const card=document.createElement("div");card.className="card";
      const badge=document.createElement("div");badge.className="badge"+(it.connected?" on":"");
      badge.textContent=it.connected?(it.accounts>1?it.accounts+" accounts":"Connected"):(it.ready?"Connect":"Needs setup");
      if(!it.connected&&!it.ready)badge.className="badge need";
      const top=document.createElement("div");top.className="top";
      const img=document.createElement("img");img.className="logo";img.src=it.logo;img.alt=it.name;
      img.onerror=()=>{img.style.display="none"};
      const nm=document.createElement("div");nm.className="nm";nm.textContent=it.name;
      top.appendChild(img);top.appendChild(nm);
      const desc=document.createElement("div");desc.className="desc";desc.textContent=it.description;
      const chips=document.createElement("div");chips.className="chips";
      for(const a of it.auth){const c=document.createElement("span");c.className="chip a";
        c.textContent=a==="api_key"?"API key":a==="oauth"?"OAuth":a==="composio"?"Composio":a==="firebull"?"Firebull Connect":a==="platform"?"Your Platform":a;chips.appendChild(c);}
      card.append(top,desc,chips,badge);
      card.onclick=()=>openDetail(it.slug);
      g.appendChild(card);
    }
    list.appendChild(g);
  }
}
async function openDetail(slug){
  const st=await api("/api/state");const it=st.items.find(x=>x.slug===slug);
  const authOpts=it.auth.map(a=>`<option value="${a}">${a==="api_key"?"API key / token":a==="oauth"?"Provider OAuth (paste token)":a==="composio"?"Composio managed OAuth":a==="firebull"?"Firebull Connect (our own OAuth)":a==="platform"?"Your connector platform":a==="browser"?"Browser session (sign in once)":a}</option>`).join("");
  const conns=(it.connections||[]).map(c=>`<div class="row"><div class="grow"><b>${c.account}</b> <span class="chip">${c.method}</span>
    <div class="hint">status: ${c.status} · health: ${c.health&&c.health.ok?"ok ("+c.health.status+")":"not verified"}</div></div>
    <button class="ghost" onclick="recheck('${slug}','${c.account}')">Test</button>
    <button class="ghost" onclick="disc('${slug}','${c.account}')">Disconnect</button></div>`).join("");
  $("#sheet").innerHTML=`
    <div class="row"><img class="logo" src="${it.logo}" onerror="this.style.display='none'">
      <div><h3>${it.name}</h3><div class="sub">${it.category}</div></div></div>
    <p class="desc">${it.description}</p>
    ${it.note?`<div class="hint">${it.note}</div>`:""}
    ${(it.setup&&!it.connected)?`<div class="hint" style="color:#f0b45a">${it.setup}</div>`:""}
    <h2 style="margin:18px 0 4px">Available actions</h2>
    ${(it.implemented||[]).length?`<div class="hint"><b>Live actions (real API calls):</b> ${it.implemented.map(a=>`<span class="chip">${a}</span>`).join(" ")}</div>`:""}
    ${Object.entries(it.actions||{}).map(([k,v])=>`<div class="hint"><b>${k}:</b> ${v.join(", ")}</div>`).join("")||"<div class=hint>—</div>"}
    ${conns?`<h2 style="margin:18px 0 4px">Connected accounts</h2>${conns}`:""}
    <label>How do you want to connect?</label>
    <select id="m">${authOpts}</select>
    <div id="f"></div>
    <div class="row"><button id="go">Connect</button><button class="ghost" onclick="closeM()">Close</button></div>
    <pre id="out" style="display:none"></pre>`;
  $("#m").onchange=fields;$("#m").dispatchEvent(new Event("change"));
  $("#go").onclick=()=>doConnect(slug);
  $("#modal").classList.add("on");
}
function fields(){
  const m=$("#m").value;const f=$("#f");let h="";
  if(m==="api_key")h=`<label>API key / token</label><input id="k" type="password" placeholder="paste key here">`;
  if(m==="oauth")h=`<label>Access token from the provider consent</label><input id="k" type="password" placeholder="access token">`;
  if(m==="browser")h=`<div class="hint">The agent opens the site's sign-in page in its browser. Sign in there once; the session is kept.</div>`;
  if(m==="composio")h=`<div class="hint">Composio managed OAuth — needs COMPOSIO_API_KEY on the backend.</div>`;
  if(m==="firebull")h=`<div class="hint">Firebull's own OAuth: opens the provider's consent page, comes back to 127.0.0.1 and stores the token encrypted. Needs the provider's OAuth client id in .env.</div>`;
  if(m==="platform")h=`<div class="hint">Your own connector platform (CONNECTOR_PLATFORM_URL / MCP).</div>`;
  if(m==="oauth"||m==="api_key")h+=`<label>Account label</label><input id="acc" type="text" placeholder="default">`;
  h+=`<label>Permissions</label><div class="perm"><label><input id="pR" type="checkbox" checked>read</label>
     <label><input id="pW" type="checkbox">write</label><label><input id="pX" type="checkbox">execute</label></div>`;
  f.innerHTML=h;
}
async function doConnect(slug){
  const m=$("#m").value;const k=($("#k")||{}).value||"";const acc=($("#acc")||{}).value||"default";
  const perms={read:$("#pR").checked,write:$("#pW").checked,execute:$("#pX").checked};
  let body={slug,method:m,account:acc||"default",permissions:perms,creds:{}};
  if(m==="api_key")body.creds={api_key:k};
  if(m==="oauth")body.creds={access_token:k};
  if(m==="firebull"){const r=await api("/api/firebull/start",{slug});
    const out=$("#out");out.style.display="block";
    if(r.ok&&r.url){out.innerHTML=`<b>Step 1.</b> Open this link and approve:<br>
      <a href="${r.url}" target="_blank" rel="noopener" style="color:#7cc4ff">${r.url}</a><br><br>
      <b>Step 2.</b> After approving, press Check.<br>
      <button id="chk" style="margin-top:8px">Check connection</button>`;
      document.getElementById("chk").onclick=async()=>{const s2=await api("/api/firebull/finish",{state:r.state,wait_s:20});toast(s2.ok&&s2.saved&&s2.saved.ok?"Connected ✓":"Not finished yet");if(s2.ok&&s2.saved)load();};}
    else out.textContent=(r.error||"")+(r.needs_setup?"\nNeeds: "+r.needs_setup:"");
    return;}
  if(m==="platform"){const r=await api("/api/platform/start",{slug,account:acc});
    const out=$("#out");out.style.display="block";
    if(r.ok&&r.redirect_url){out.innerHTML=`<b>Step 1.</b> Open this link and approve:<br>
      <a href="${r.redirect_url}" target="_blank" rel="noopener" style="color:#7cc4ff">${r.redirect_url}</a><br><br>
      <button id="chk" style="margin-top:8px">Check connection</button>`;
      document.getElementById("chk").onclick=async()=>{const s2=await api("/api/platform/sync",{slug});toast(s2.connected?"Connected ✓":"Not active yet");if(s2.connected)load();};}
    else out.textContent=JSON.stringify(r,null,1);
    return;}
  if(m==="composio"){const r=await api("/api/composio/start",{slug,account:acc});
    const out=$("#out");out.style.display="block";
    if(r.ok&&r.redirect_url){out.innerHTML=`<b>Step 1.</b> Open this link and approve:<br>
      <a href="${r.redirect_url}" target="_blank" rel="noopener" style="color:#7cc4ff">${r.redirect_url}</a><br><br>
      <b>Step 2.</b> After approving, press Check.<br>
      <button id="chk" style="margin-top:8px">Check connection</button>`;
      document.getElementById("chk").onclick=async()=>{const s2=await api("/api/composio/sync",{slug});toast(s2.connected?"Connected ✓":"Not active yet — finish the Composio page");if(s2.connected)load();};}
    else out.textContent=JSON.stringify(r,null,1);
    return;}
  const r=await api("/api/connect",body);
  const out=$("#out");out.style.display="block";out.textContent=JSON.stringify(r,null,1);
  if(r.ok){toast(r.health&&r.health.ok?"Connected ✓":"Saved (unverified)");load();}
}
async function disc(slug,acc){await api("/api/disconnect",{slug,account:acc});toast("Disconnected");closeM();load();}
async function recheck(slug,acc){const r=await api("/api/health",{slug,account:acc});
  toast(r.health&&r.health.ok?"Health ok ✓":"Check failed");openDetail(slug);}
function closeM(){$("#modal").classList.remove("on")}
$("#modal").onclick=e=>{if(e.target.id==="modal")closeM()};
let t;$("#q").oninput=e=>{clearTimeout(t);t=setTimeout(()=>{QUERY=e.target.value;load()},220)};
load();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send_bytes(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _send(self, code, body, kind="application/json"):
        raw = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8", "replace"))
        except ValueError:
            return {}

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if url.path == "/api/state":
            q = (query.get("q") or [""])[0]
            cat = (query.get("cat") or [""])[0]
            return self._send(200, json.dumps(I.marketplace_state(q, cat)))
        if url.path == "/api/connection":
            if _needs_token():
                return self._send(403, json.dumps({"error": "Set MARKETPLACE_TOKEN before listening on a network address."}))
            if not _token_ok(self, query):
                return self._send(401, json.dumps({"error": "Bad or missing marketplace token."}))
            slug = (query.get("slug") or [""])[0]
            return self._send(200, json.dumps({"slug": slug, "connections": I.connections(slug)}))
        if url.path.startswith("/api/logo/"):
            slug = url.path.rsplit("/", 1)[-1]
            out = I.logo_svg(slug)
            if out is None:
                return self._send(404, json.dumps({"error": "unknown app"}))
            if isinstance(out, tuple):
                return self._send_bytes(200, out[1], "image/x-icon")
            return self._send(200, out, "image/svg+xml")
        if url.path == "/api/composio":
            return self._send(200, json.dumps(I.composio_status()))
        if url.path == "/api/firebull/state":
            return self._send(200, json.dumps({"providers": I.firebull_providers(),
                                               "configured": [s_ for s_ in I.firebull_providers() if I.firebull_ready(s_)]}))
        if url.path == "/api/platform":
            return self._send(200, json.dumps(I.platform_status()))
        return self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        url = urlparse(self.path)
        if _needs_token():
            return self._send(403, json.dumps({"error": "Set MARKETPLACE_TOKEN before listening on a network address."}))
        if not _token_ok(self, parse_qs(url.query)):
            return self._send(401, json.dumps({"error": "Bad or missing marketplace token."}))
        body = self._body()
        if url.path == "/api/connect":
            out = I.connect(body.get("slug", ""), body.get("creds") or {}, body.get("account") or "default",
                            body.get("method"), body.get("permissions"))
            return self._send(200, json.dumps(out))
        if url.path == "/api/disconnect":
            return self._send(200, json.dumps(I.disconnect(body.get("slug", ""), body.get("account") or "default")))
        if url.path == "/api/health":
            return self._send(200, json.dumps(I.health(body.get("slug", ""), body.get("account") or "default")))
        if url.path == "/api/permissions":
            return self._send(200, json.dumps(I.set_permissions(
                body.get("slug", ""), body.get("account") or "default",
                body.get("read", True), body.get("write", False), body.get("execute", False))))
        if url.path == "/api/assign":
            out = I.assign(body.get("slug", ""), body.get("account") or "default", body.get("agents") or [])
            return self._send(200, json.dumps(out))
        if url.path == "/api/composio/start":
            return self._send(200, json.dumps(I.composio_initiate(body.get("slug", ""), account=body.get("account") or "")))
        if url.path == "/api/composio/sync":
            return self._send(200, json.dumps(I.composio_sync(body.get("slug", ""))))
        if url.path == "/api/composio/accounts":
            return self._send(200, json.dumps(I.composio_connections(body.get("slug") or None)))
        if url.path == "/api/composio/disconnect":
            return self._send(200, json.dumps(I.composio_disconnect(body.get("slug", ""), body.get("account_id") or "")))
        if url.path == "/api/composio/execute":
            out = I.composio_execute(body.get("slug", ""), body.get("tool_slug", ""), body.get("arguments") or {}, body.get("account") or "")
            return self._send(200, json.dumps(out))
        if url.path == "/api/firebull/start":
            return self._send(200, json.dumps(I.firebull_start(body.get("slug", ""))))
        if url.path == "/api/firebull/finish":
            return self._send(200, json.dumps(I.firebull_finish(body.get("state") or None, int(body.get("wait_s") or 20))))
        if url.path == "/api/firebull/refresh":
            return self._send(200, json.dumps(I.firebull_refresh(body.get("slug", ""), body.get("account") or "default")))
        if url.path == "/api/platform/start":
            return self._send(200, json.dumps(I.platform_start(body.get("slug", ""), body.get("account") or "")))
        if url.path == "/api/platform/sync":
            return self._send(200, json.dumps(I.platform_sync(body.get("slug", ""))))
        return self._send(404, json.dumps({"error": "not found"}))


def main():
    if _needs_token():
        print("Refusing to listen on a network address without MARKETPLACE_TOKEN.", flush=True)
        print("Set MARKETPLACE_TOKEN, or keep MARKETPLACE_HOST=127.0.0.1 (default).", flush=True)
        raise SystemExit(2)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Marketplace on http://{HOST}:{PORT}  ({len(I.CATALOG)} integrations)  token={'on' if TOKEN else 'off'}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
