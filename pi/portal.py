"""Wi-Fi for the box (NetworkManager), and the box's own hotspot with a setup page.

The hotspot is the way in for phones whose browser has no Web Bluetooth (every iPhone browser). fastbox.py opens it when the
box has no network for a while. A box with an owner uses the label's secret as the hotspot password. A blank box does not know
its label yet: its hotspot password is BLANK_PASSWORD (shown on the website) and the page also asks for the label's codes.
The home Wi-Fi password goes straight to NetworkManager, which saves it for the next boot.

    python portal.py --fake [--blank]        test the page on any machine: made-up networks, no nmcli, port 8081
"""
import argparse
import html
import json
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOTSPOT = "fastbox-hotspot"
NEW = "fastbox-joining"          # name of a Wi-Fi profile until it has worked
BLANK_PASSWORD = "fastbox-setup"


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = "idle"          # idle | joining | failed | online
        self.error = ""
        self.networks = []           # [{"ssid", "signal", "secure"}]

    def set(self, state, error=""):
        with self.lock:
            self.state, self.error = state, error

    def snapshot(self):
        with self.lock:
            return {"state": self.state, "error": self.error}


S = State()
FAKE = False


# ---------------------------------------------------------------- NetworkManager

def sh(*args, timeout=30):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def split_terse(line):
    """nmcli -t separates fields with ':' and escapes a literal colon as '\\:'."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur, esc = cur + ch, False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def wifi_iface():
    for line in sh("nmcli", "-t", "-f", "DEVICE,TYPE", "device").stdout.splitlines():
        dev, _, typ = line.partition(":")
        if typ == "wifi":
            return dev
    return "wlan0"


def is_online():
    """Connected on any interface other than our own hotspot (a cable counts)."""
    if FAKE:
        return False
    for line in sh("nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device").stdout.splitlines():
        typ, state, *conn = split_terse(line)
        if state == "connected" and typ in ("wifi", "ethernet") and (conn[:1] or [""])[0] != HOTSPOT:
            return True
    return False


def scan():
    if FAKE:
        return [{"ssid": "Home-WiFi", "signal": 82, "secure": True}, {"ssid": "Neighbour 5G", "signal": 55, "secure": True},
                {"ssid": "Cafe Guest", "signal": 40, "secure": False}]
    seen = {}
    for line in sh("nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes", timeout=40).stdout.splitlines():
        ssid, signal, sec = (split_terse(line) + ["", "", ""])[:3]
        if ssid and (ssid not in seen or int(signal or 0) > seen[ssid]["signal"]):
            seen[ssid] = {"ssid": ssid, "signal": int(signal or 0), "secure": bool(sec.strip())}
    return sorted(seen.values(), key=lambda n: -n["signal"])


def start_hotspot(ssid, password):
    sh("nmcli", "connection", "delete", HOTSPOT)
    r = sh("nmcli", "device", "wifi", "hotspot", "ifname", wifi_iface(), "con-name", HOTSPOT, "ssid", ssid, "password", password)
    sh("nmcli", "connection", "modify", HOTSPOT, "connection.autoconnect", "no")     # only we open it, never at boot
    return r.returncode == 0


def stop_hotspot():
    sh("nmcli", "connection", "down", HOTSPOT)


def friendly(msg):
    """-> (code for the website, sentence for people)"""
    m = msg.lower()
    if "secrets were required" in m or "password" in m or "802-1x" in m or "4-way" in m or ".psk" in m:
        return "wifi_password", "That Wi-Fi password was not accepted. Check it and try again."
    if "no network with ssid" in m or "not found" in m:
        return "wifi_not_found", "That network was not found. Move the box closer to your router and try again."
    return "wifi_failed", "The box could not join that network. Check the name and password and try again."


def saved_wifi(ssid):
    """Uuids of the saved profiles for this network."""
    out = []
    for line in sh("nmcli", "-t", "-f", "UUID,TYPE", "connection").stdout.splitlines():
        uuid, typ = (split_terse(line) + [""])[:2]
        if typ == "802-11-wireless":
            got = sh("nmcli", "-g", "802-11-wireless.ssid", "connection", "show", uuid).stdout.rstrip("\n")
            if (split_terse(got) or [""])[0] == ssid:
                out.append(uuid)
    return out


def forget(ssid):
    if not FAKE:
        for uuid in saved_wifi(ssid):
            sh("nmcli", "connection", "delete", uuid)


def join(ssid, password, hidden=False):
    """-> (ok, error code, message). The new profile only replaces a saved one after it worked, so a mistyped password
    leaves the box on the network it had."""
    if FAKE:
        time.sleep(2)
        ok = password != "wrong-password"
        return (True, "", "") if ok else (False, "wifi_password", friendly("password")[1])
    stop_hotspot()
    old = saved_wifi(ssid)
    sh("nmcli", "connection", "delete", NEW)
    if not hidden:                                  # right after a hotspot the list of networks is empty
        scan()
    args = ["nmcli", "--wait", "45", "device", "wifi", "connect", ssid, "ifname", wifi_iface(), "name", NEW]
    args += (["password", password] if password else []) + (["hidden", "yes"] if hidden else [])
    try:
        r = sh(*args, timeout=60)
        ok, text = r.returncode == 0, r.stderr + r.stdout
    except subprocess.TimeoutExpired:
        ok, text = False, "timeout"
    if not ok:
        sh("nmcli", "connection", "delete", NEW)
        return (False, *friendly(text))
    for uuid in old:
        sh("nmcli", "connection", "delete", uuid)
    sh("nmcli", "connection", "modify", NEW, "connection.id", ssid, "connection.autoconnect-retries", "0")   # never give up
    return True, "", ""


# ---------------------------------------------------------------- the page

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Set up your FastBox</title><style>
:root{color-scheme:dark}body{margin:0;background:#1b1b1b;color:#f4f4f4;font:16px/1.5 system-ui,sans-serif}
main{max-width:440px;margin:0 auto;padding:24px}h1{font-size:24px;margin:8px 0}.logo{color:#f30c2c;font-weight:800;font-style:italic}
p{margin:0 0 14px}.muted{color:#b5b5b5}label{display:block;font-weight:600;margin:16px 0 8px}
input,select{width:100%;box-sizing:border-box;min-height:50px;padding:0 14px;border-radius:10px;border:1px solid #3a3a3a;background:#252525;color:#f4f4f4;font:inherit}
button{width:100%;min-height:50px;margin-top:22px;border:0;border-radius:10px;background:#f30c2c;color:#fff;font:600 16px system-ui;cursor:pointer}
button.alt{background:transparent;border:1px solid #b5b5b5}.err{background:#4a1f26;border:1px solid #8a3340;border-radius:10px;padding:12px 14px;color:#ffb3bd}
.ok{background:#07522b;border-radius:10px;padding:12px 14px;color:#3df59a}.spin{width:34px;height:34px;margin:18px auto;border-radius:50%;border:3px solid #3a3a3a;border-top-color:#ffd966;animation:s .9s linear infinite}
@keyframes s{to{transform:rotate(360deg)}}.hide{display:none}
</style></head><body><main>
<div class="logo">FastBet</div><h1>Set up your FastBox</h1>
<div id="form-view">
<p class="muted">Choose your home Wi-Fi so the box can reach the internet. Box: <b>__BOX__</b></p>
__ERROR__
<form method="post" action="/connect" id="f">
__LABEL__
<label for="ssid">Wi-Fi network</label>
<select id="ssid" name="ssid">__OPTIONS__<option value="__other__">Other / hidden network…</option></select>
<div id="other" class="hide"><label for="ssid2">Network name</label><input id="ssid2" name="ssid_other" maxlength="32" autocapitalize="none" autocorrect="off"></div>
<label for="pw">Wi-Fi password</label>
<input id="pw" name="password" type="password" autocomplete="off" maxlength="63" placeholder="Leave empty for an open network">
<label style="font-weight:400"><input type="checkbox" onclick="pw.type=this.checked?'text':'password'" style="width:auto;min-height:0"> Show password</label>
<button>Connect</button></form></div>
<div id="wait-view" class="hide" style="text-align:center"><div class="spin"></div><h2>Joining your Wi-Fi…</h2>
<p class="muted">This takes up to a minute. Your phone will leave the box's network.</p></div>
<div id="done-view" class="hide"><div class="ok"><b>The box joined your Wi-Fi.</b></div>
<p>Switch your phone back to your normal Wi-Fi, then return to the FastBet page.</p>
<p class="muted">If the box's own network <b>FastBox-…</b> appears again, the Wi-Fi password was not accepted: join it again and this page will say what went wrong.</p></div>
<script>
var sel=document.getElementById('ssid'),other=document.getElementById('other');
sel.onchange=function(){other.className=sel.value==='__other__'?'':'hide'};sel.onchange();
document.getElementById('f').onsubmit=function(e){e.preventDefault();var d=new URLSearchParams(new FormData(e.target));
 fetch('/connect',{method:'POST',body:d}).then(function(){show('wait-view');poll()}).catch(function(){show('wait-view');poll()})};
function show(id){['form-view','wait-view','done-view'].forEach(function(v){document.getElementById(v).className=v===id?'':'hide'})}
var misses=0;function poll(){fetch('/status').then(function(r){return r.json()}).then(function(s){misses=0;
 if(s.state==='online')show('done-view');else if(s.state==='failed')location.href='/?failed=1';else setTimeout(poll,1500)})
 .catch(function(){if(++misses>3)show('done-view');else setTimeout(poll,1500)})}
</script></main></body></html>"""


LABEL_FIELDS = """<label for="bid">Box ID (on the label)</label>
<input id="bid" name="device_id" required maxlength="40" autocapitalize="characters" autocorrect="off" spellcheck="false">
<label for="bsec">Secret (on the label)</label>
<input id="bsec" name="device_secret" required maxlength="40" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="off">"""


def page(name, blank, failed_msg=""):
    opts = "".join(f'<option value="{html.escape(n["ssid"], quote=True)}">{html.escape(n["ssid"])}{" 🔒" if n["secure"] else ""}</option>'
                   for n in S.networks)
    err = f'<div class="err" role="alert">{html.escape(failed_msg)}</div>' if failed_msg else ""
    out = PAGE.replace("__LABEL__", LABEL_FIELDS if blank else "").replace("__BOX__", html.escape(name))
    return out.replace("__ERROR__", err).replace("__OPTIONS__", opts)


def make_handler(box):
    class H(BaseHTTPRequestHandler):
        timeout = 20

        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="text/html; charset=utf-8"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.startswith("/status"):
                return self.send(200, json.dumps(S.snapshot()), "application/json")
            snap = S.snapshot()
            # any other path serves the page, so phones' "is there internet?" probes open it as a sign-in page
            self.send(200, page(box.name(), not box.secret(), snap["error"] if snap["state"] == "failed" else ""))

        def do_POST(self):
            if not self.path.startswith("/connect"):
                return self.send(404, "not found", "text/plain")
            n = min(int(self.headers.get("Content-Length") or 0), 4096)
            f = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode(), keep_blank_values=True).items()}
            hidden = f.get("ssid") == "__other__"
            req = {"ssid": (f.get("ssid_other", "") if hidden else f.get("ssid", "")).strip(), "password": f.get("password", ""),
                   "hidden": hidden, "id": f.get("device_id", "").strip(), "secret": f.get("device_secret", "").strip()}
            if S.snapshot()["state"] == "joining":
                return self.send(409, "already joining", "text/plain")
            S.set("joining")
            self.send(200, json.dumps({"ok": True}), "application/json")

            def work():
                time.sleep(2)                       # let the phone get the answer before its network goes away
                box.setup_from_page(req)
            threading.Thread(target=work, daemon=True).start()
    return H


def serve(box, port=80):
    srv = ThreadingHTTPServer(("0.0.0.0", port), make_handler(box))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true", required=True)
    ap.add_argument("--blank", action="store_true")
    ap.add_argument("--port", type=int, default=8081)
    a = ap.parse_args()
    FAKE = True

    class FakeBox:
        def name(self): return "FastBox-TEST"
        def secret(self): return "" if a.blank else "x"

        def setup_from_page(self, req):
            ok, _, msg = join(req["ssid"], req["password"])
            S.set("online" if ok else "failed", msg)
    S.networks = scan()
    serve(FakeBox(), a.port)
    print(f"setup page: http://localhost:{a.port}   (Ctrl+C to stop)", flush=True)
    while True:
        time.sleep(60)
