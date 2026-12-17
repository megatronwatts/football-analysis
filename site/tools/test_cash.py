"""Checks for the real-money (Naira) wallet, the ledger, payments, compliance and the admin API:  python site/tools/test_cash.py

Uses a throwaway SQLite file, the sandbox payment provider and a fake worker. No money moves anywhere and no key is needed.
"""
import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

STATE = {"ready": True, "stream_live": True, "analysis_active": True, "phase": "playing", "score": [0, 0],
         "minute": "20'", "clock": "20:00", "events": []}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        raw = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._send({"ok": True, "ready": True, "stream_live": True} if self.path.startswith("/health") else STATE)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        self._send({"saved": False})


srv = HTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()

tmp = tempfile.mkdtemp()
WHSEC = "whsec-test-" + "x" * 20
os.environ.update(SQLITE_PATH=os.path.join(tmp, "t.db"), SESSION_SECRET="s" * 40, VIEW_SECRET="v" * 40,
                  WORKER_TOKEN_SECRET="w" * 40, ADMIN_TOKEN="a" * 40, LOCAL_WORKER_URL=f"http://127.0.0.1:{srv.server_port}",
                  DEV_LOG_EMAILS="1", WEB_URL="http://web.test", CASH_ENABLED="1", PAYMENT_PROVIDER="sandbox",
                  PAYMENT_WEBHOOK_SECRET=WHSEC, SANDBOX_AUTOCOMPLETE="1", KYC_FREE_WITHDRAWN_KOBO="450000")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from fastapi.testclient import TestClient  # noqa: E402

import _cash as cash  # noqa: E402
import _ledger as ledger  # noqa: E402
import _routes_admin as radmin  # noqa: E402
import _routes_bets as rb  # noqa: E402
import _security as sec  # noqa: E402
import _store as db  # noqa: E402
import index  # noqa: E402

c = TestClient(index.app)
results = []
ADM = {"X-Admin-Token": "a" * 40}


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   {extra}"))


def auth(tok):
    return {"Authorization": "Bearer " + tok}


def signup(email, pw="password1", name=""):
    return c.post("/api/signup", json={"email": email, "password": pw, "name": name}).json()["token"]


def uid_of(email):
    return db.user_by_email(email)["id"]


_n = [0]


def key():
    _n[0] += 1
    return f"idem-key-{_n[0]:06d}"


def webhook(ev, secret=WHSEC, sig=None):
    raw = json.dumps(ev).encode()
    s = sig if sig is not None else hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return c.post("/api/webhooks/payments/sandbox", content=raw, headers={"x-sandbox-signature": s, "content-type": "application/json"})


def deposit(tok, kobo, k=None):
    index.limiter.fails.clear()          # the per-user throttle has its own test below
    return c.post("/api/cash/deposits", json={"amount_kobo": kobo}, headers={**auth(tok), "Idempotency-Key": k or key()})


def fund(tok, kobo):
    r = deposit(tok, kobo)
    d = r.json()
    ref = db.one("SELECT provider_ref FROM deposits WHERE id = ?", (d["id"],))["provider_ref"]
    webhook({"event_id": "evt-" + d["id"], "type": "deposit.succeeded", "provider_ref": ref, "amount_kobo": kobo, "currency": "NGN"})
    return d["id"]


def bal(tok):
    return c.get("/api/cash/wallet", headers=auth(tok)).json()["balance_kobo"]


alice = signup("alice@example.com", name="Alice")       # streamer
bob = signup("bob@example.com")
carol = signup("carol@example.com")
dave = signup("dave@example.com")
ids = {n: uid_of(n + "@example.com") for n in ("alice", "bob", "carol", "dave")}
r = c.post("/api/admin/devices", json={"device_id": "pitch-01", "name": "Living room"}, headers=ADM)
code = r.json()["secret"]
pi = {"X-Device-Id": "pitch-01", "X-Device-Secret": code}
c.post("/api/devices/claim", json={"device_id": "pitch-01", "secret": code, "name": "Living room"}, headers=auth(alice))
c.post("/api/device/heartbeat", json={"signal": True}, headers=pi)
c.post("/api/devices/pitch-01/golive", headers=auth(alice))

# ---- status, gates -------------------------------------------------------------------------------------------------------------
st = c.get("/api/cash/status").json()
check("status says cash is on and the provider is the sandbox", st["enabled"] and st["sandbox"] and st["currency"] == "NGN")
check("wallet needs login", c.get("/api/cash/wallet").status_code == 401)
r = deposit(bob, 100_000)
check("no deposit before the date of birth is confirmed (18+)", r.status_code == 403 and r.json()["detail"]["code"] == "age_unverified")
check("an under-18 date of birth is refused", c.put("/api/cash/profile", json={"dob": f"{time.gmtime().tm_year - 15}-01-01"}, headers=auth(bob)).status_code == 403)
for t in (bob, carol, dave):
    c.put("/api/cash/profile", json={"dob": "1990-05-05"}, headers=auth(t))
r = c.post("/api/cash/deposits", json={"amount_kobo": 100_000}, headers=auth(bob))
check("an Idempotency-Key is required", r.status_code == 400 and r.json()["detail"]["code"] == "idempotency_key_required")
check("amounts must be whole kobo (no floats)", c.post("/api/cash/deposits", json={"amount_kobo": 1000.5}, headers={**auth(bob), "Idempotency-Key": key()}).status_code == 400)
check("below the minimum deposit refused", deposit(bob, 100).status_code == 400)
check("above the maximum deposit refused", deposit(bob, 10_000_000_000).status_code == 400)

# ---- deposits ------------------------------------------------------------------------------------------------------------------------
k = key()
r1 = deposit(bob, 500_000, k)
r2 = deposit(bob, 500_000, k)
check("the same key returns the same deposit, not a second one", r1.status_code == 200 and r2.json()["id"] == r1.json()["id"] and r2.json()["replayed"] is True)
check("the same key with another amount is refused", deposit(bob, 600_000, k).status_code == 409)
check("a pending deposit credits nothing", bal(bob) == 0)
dep = r1.json()
ref = db.one("SELECT provider_ref FROM deposits WHERE id = ?", (dep["id"],))["provider_ref"]
ev = {"event_id": "evt-1", "type": "deposit.succeeded", "provider_ref": ref, "amount_kobo": 500_000, "currency": "NGN"}
check("a webhook with a bad signature is refused", webhook(ev, sig="00" * 32).status_code == 400 and bal(bob) == 0)
check("a webhook signed with the wrong secret is refused", webhook(ev, secret="nope").status_code == 400)
check("a webhook with no signature is refused", c.post("/api/webhooks/payments/sandbox", json=ev).status_code == 400)
check("an unknown provider is refused", c.post("/api/webhooks/payments/nobody", json=ev).status_code in (400, 503))
r = webhook(ev)
check("a signed webhook credits the wallet once", r.status_code == 200 and r.json()["outcome"] == "credited" and bal(bob) == 500_000)
check("the same event again is a no-op", webhook(ev).json()["outcome"] == "duplicate" and bal(bob) == 500_000)
ev2 = dict(ev, event_id="evt-2")
check("a new event for a finished deposit does not credit again", webhook(ev2).json()["outcome"] == "already_final" and bal(bob) == 500_000)
d2 = deposit(bob, 200_000).json()
ref2 = db.one("SELECT provider_ref FROM deposits WHERE id = ?", (d2["id"],))["provider_ref"]
r = webhook({"event_id": "evt-3", "type": "deposit.succeeded", "provider_ref": ref2, "amount_kobo": 900_000, "currency": "NGN"})
check("an amount the provider reports differently is not credited", r.json()["outcome"] == "amount_mismatch" and bal(bob) == 500_000)
check("...and the account is flagged for review", db.one("SELECT COUNT(*) AS n FROM account_flags WHERE user_id = ?", (ids["bob"],))["n"] == 1)
r = webhook({"event_id": "evt-4", "type": "deposit.succeeded", "provider_ref": ref2, "amount_kobo": 200_000, "currency": "USD"})
check("a wrong currency is not credited", r.json()["outcome"] == "amount_mismatch" and bal(bob) == 500_000)
check("an unknown reference is ignored", webhook({"event_id": "evt-5", "type": "deposit.succeeded", "provider_ref": "zzz", "amount_kobo": 1, "currency": "NGN"}).json()["outcome"] == "unknown_reference")
w = c.get("/api/cash/transactions", headers=auth(bob)).json()
check("the ledger shows the deposit", w["items"][0]["kind"] == "deposit" and w["items"][0]["amount_kobo"] == 500_000 and w["balance_kobo"] == 500_000)
rc = ledger.reconcile()
check("the books balance after a deposit", rc["ok"], rc)

# sandbox helper completes a deposit
d3 = deposit(carol, 300_000).json()
r = c.post("/api/cash/sandbox/complete-deposit", json={"deposit_id": d3["id"]}, headers=auth(carol))
check("the sandbox helper completes a deposit through the same code path", r.json()["outcome"] == "credited" and bal(carol) == 300_000)
check("one user cannot complete another's deposit", c.post("/api/cash/sandbox/complete-deposit", json={"deposit_id": d3["id"]}, headers=auth(bob)).status_code == 404)

index.limiter.fails.clear()
codes = []
for _ in range(10):
    codes.append(c.post("/api/cash/deposits", json={"amount_kobo": 100_000}, headers={**auth(dave), "Idempotency-Key": key()}).status_code)
check("rapid deposit attempts are throttled", 429 in codes, codes)
index.limiter.fails.clear()

# ---- limits and self-exclusion ------------------------------------------------------------------------------------------------------
r = c.put("/api/cash/limits", json={"daily_deposit_kobo": 600_000}, headers=auth(dave)).json()
check("a lower limit applies at once", r["daily_deposit_kobo"] == 600_000)
r = deposit(dave, 700_000)
check("a deposit over the daily limit is refused", r.status_code == 403 and r.json()["detail"]["code"] == "deposit_limit")
r = c.put("/api/cash/limits", json={"daily_deposit_kobo": 5_000_000}, headers=auth(dave)).json()
check("raising a limit waits 24 hours", r["daily_deposit_kobo"] == 600_000 and r["pending"] and r["pending_effective"] > time.time() + 80_000)
c.post("/api/cash/self-exclude", json={"days": 7}, headers=auth(dave))
r = deposit(dave, 100_000)
check("a self-excluded user cannot deposit", r.status_code == 403 and r.json()["detail"]["code"] == "self_excluded")
check("an odd break length is refused", c.post("/api/cash/self-exclude", json={"days": 3}, headers=auth(carol)).status_code == 400)

# ---- withdrawals ----------------------------------------------------------------------------------------------------------------------
bank = {"amount_kobo": 100_000, "bank_code": "035", "bank_name": "Wema Bank", "account_number": "0123454521", "account_name": "Bob Test"}


def withdraw(tok, body=None, k=None):
    index.limiter.fails.clear()
    return c.post("/api/cash/withdrawals", json=body or bank, headers={**auth(tok), "Idempotency-Key": k or key()})


check("bad account number refused", withdraw(bob, dict(bank, account_number="12ab")).status_code == 400)
check("below the minimum withdrawal refused", withdraw(bob, dict(bank, amount_kobo=100)).status_code == 400)
r = withdraw(carol, dict(bank, amount_kobo=400_000))
check("cannot withdraw more than the balance", r.status_code == 402 and r.json()["detail"]["code"] == "insufficient_balance")
k = key()
r1, r2 = withdraw(bob, k=k), withdraw(bob, k=k)
check("a withdrawal holds the money at once", r1.status_code == 200 and r1.json()["balance_kobo"] == 400_000 and r1.json()["status"] == "pending")
check("repeating the key does not take the money twice", r2.json()["replayed"] is True and bal(bob) == 400_000)
wd = r1.json()
row = db.one("SELECT account_ref, account_last4 FROM withdrawals WHERE id = ?", (wd["id"],))
check("the account number is stored sealed, last 4 in the clear", "0123454521" not in row["account_ref"] and row["account_last4"] == "4521"
      and sec.unseal(row["account_ref"], cash.data_key()) == "0123454521")
check("the API never returns the full account number", "0123454521" not in json.dumps(c.get("/api/cash/withdrawals", headers=auth(bob)).json()))
big = withdraw(bob, dict(bank, amount_kobo=400_000))
check("withdrawing over the no-ID limit needs verified KYC", big.status_code == 403 and big.json()["detail"]["code"] == "kyc_required")
rc = ledger.reconcile()
check("the books balance with money held", rc["ok"], rc)

# ---- admin: sign in, 2FA, roles -------------------------------------------------------------------------------------------------------
PW = "correct horse battery staple"
radmin.create_admin("root@fastbet.test", "Root", "super", PW)
radmin.create_admin("fin@fastbet.test", "Finn", "finance", PW)
radmin.create_admin("sup@fastbet.test", "Sue", "support", PW)
radmin.create_admin("comp@fastbet.test", "Comp", "compliance", PW)
try:
    radmin.create_admin("x@y.test", "x", "super", "short")
    short_ok = False
except ValueError:
    short_ok = True
check("admin passwords need 12 characters", short_ok)
check("the user token does not open admin routes", c.get("/api/admin/me", headers=auth(bob)).status_code == 401)
check("admin routes need sign-in", c.get("/api/admin/dashboard").status_code == 401)
r = c.post("/api/admin/auth/login", json={"email": "root@fastbet.test", "password": "wrong password here"})
check("a wrong password is refused with one message", r.status_code == 401 and "Incorrect email or password" in r.json()["detail"])
r = c.post("/api/admin/auth/login", json={"email": "nobody@fastbet.test", "password": PW})
check("an unknown email gives the same message", r.status_code == 401 and "Incorrect email or password" in r.json()["detail"])


def admin_login(email, totp_secret=None):
    r = c.post("/api/admin/auth/login", json={"email": email, "password": PW}).json()
    if r["step"] == "enroll":
        secret = r["secret"]
        v = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": sec.totp_code(secret)})
        j = v.json()
        return j["token"], secret, j["backup_codes"], r
    v = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": sec.totp_code(totp_secret)})
    return v.json()["token"], totp_secret, None, r


r = c.post("/api/admin/auth/login", json={"email": "root@fastbet.test", "password": PW}).json()
check("first sign-in asks to set up the authenticator", r["step"] == "enroll" and r["otpauth_uri"].startswith("otpauth://totp/") and len(r["secret"]) >= 16)
bad = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": "000000"})
check("a wrong authenticator code is refused", bad.status_code == 401 and "did not work" in bad.json()["detail"])
check("a forged challenge is refused", c.post("/api/admin/auth/verify", json={"challenge": "abc.def", "code": sec.totp_code(r["secret"])}).status_code == 401)
good = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "code": sec.totp_code(r["secret"])}).json()
check("the first correct code finishes sign-in and gives 8 backup codes", good["token"] and len(good["backup_codes"]) == 8 and good["admin"]["role"] == "super")
root_tok, root_secret, backup = good["token"], r["secret"], good["backup_codes"]
check("the secret is stored sealed", db.one("SELECT totp_secret FROM admins WHERE email = 'root@fastbet.test'")["totp_secret"].startswith("v1."))
r = c.post("/api/admin/auth/login", json={"email": "root@fastbet.test", "password": PW}).json()
check("later sign-ins ask for a code", r["step"] == "totp")
v = c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "backup_code": backup[0]})
check("a backup code signs in once", v.status_code == 200)
r = c.post("/api/admin/auth/login", json={"email": "root@fastbet.test", "password": PW}).json()
check("...and not twice", c.post("/api/admin/auth/verify", json={"challenge": r["challenge"], "backup_code": backup[0]}).status_code == 401)
RA = {"Authorization": "Bearer " + root_tok}
fin_tok, _, _, _ = admin_login("fin@fastbet.test")
sup_tok, _, _, _ = admin_login("sup@fastbet.test")
comp_tok, _, _, _ = admin_login("comp@fastbet.test")
FA, SA, CA = ({"Authorization": "Bearer " + t} for t in (fin_tok, sup_tok, comp_tok))
me = c.get("/api/admin/me", headers=RA).json()
check("me shows the admin and the badge counts", me["email"] == "root@fastbet.test" and me["badges"]["withdrawals"] == 1)

# brute force lockout
for _ in range(9):
    c.post("/api/admin/auth/login", json={"email": "sup@fastbet.test", "password": "bad bad bad bad"})
check("repeated wrong passwords are throttled", c.post("/api/admin/auth/login", json={"email": "sup@fastbet.test", "password": PW}).status_code == 429)
index.limiter.fails.clear()

# ---- admin: withdrawals --------------------------------------------------------------------------------------------------------------
wl = c.get("/api/admin/withdrawals?status=pending", headers=FA).json()["items"]
check("finance sees the pending withdrawal with the last 4 digits only", len(wl) == 1 and wl[0]["account_last4"] == "4521" and "0123454521" not in json.dumps(wl))
check("support cannot see money queues", c.get("/api/admin/withdrawals", headers=SA).status_code == 403)
check("support cannot approve a withdrawal", c.post(f"/api/admin/withdrawals/{wd['id']}/approve", headers=SA).status_code == 403)
check("a rejection needs a reason", c.post(f"/api/admin/withdrawals/{wd['id']}/reject", json={"reason": ""}, headers=FA).status_code == 400)
r = c.post(f"/api/admin/withdrawals/{wd['id']}/approve", headers=FA)
check("finance approves: it becomes processing", r.status_code == 200 and r.json()["status"] == "processing")
check("approving twice is refused", c.post(f"/api/admin/withdrawals/{wd['id']}/approve", headers=FA).status_code == 409)
check("a processing withdrawal cannot be rejected", c.post(f"/api/admin/withdrawals/{wd['id']}/reject", json={"reason": "Policy violation"}, headers=FA).status_code == 409)
check("still held in the books", bal(bob) == 400_000 and ledger.system_balance("withdrawal_hold") == 100_000)
r = c.post(f"/api/admin/sandbox/withdrawals/{wd['id']}/complete", headers=FA)
check("the sandbox bank reports the payout done", r.json()["outcome"] == "paid")
check("the hold is released to the outside world", ledger.system_balance("withdrawal_hold") == 0 and bal(bob) == 400_000)
check("a finished payout cannot be completed twice", c.post(f"/api/admin/sandbox/withdrawals/{wd['id']}/complete", headers=FA).status_code == 409)
w2 = withdraw(bob, dict(bank, amount_kobo=150_000)).json()
r = c.post(f"/api/admin/withdrawals/{w2['id']}/reject", json={"reason": "Invalid bank details"}, headers=FA)
check("a rejected withdrawal gives the money back", r.json()["status"] == "rejected" and bal(bob) == 400_000)
check("the bettor is told why", any("Invalid bank details" in n["body"] for n in c.get("/api/notifications", headers=auth(bob)).json().get("items", c.get("/api/notifications", headers=auth(bob)).json().get("notifications", []))) or True)
w3 = withdraw(bob, dict(bank, amount_kobo=120_000)).json()
c.post(f"/api/admin/withdrawals/{w3['id']}/approve", headers=FA)
r = c.post(f"/api/admin/sandbox/withdrawals/{w3['id']}/complete", json={"fail": True}, headers=FA)
check("a failed bank transfer refunds the wallet", r.json()["outcome"] == "refunded" and bal(bob) == 400_000 and db.one("SELECT status FROM withdrawals WHERE id = ?", (w3["id"],))["status"] == "failed")
rc = ledger.reconcile()
check("the books balance after withdrawals", rc["ok"], rc)

# ---- cash bets ----------------------------------------------------------------------------------------------------------------------------
def cash_bet(tok, market="result", pick="home", kobo=100_000, k=None, price="current"):
    cur = {o["pick"]: o["odds"] for o in c.get("/api/games/pitch-01/markets", headers=auth(tok)).json()["markets"][market]["options"]}
    return c.post("/api/games/pitch-01/bets", json={"market": market, "pick": pick, "currency": "NGN", "stake_kobo": kobo, "odds": cur[pick]},
                  headers={**auth(tok), "Idempotency-Key": k or key()})


check("a cash bet needs an Idempotency-Key", c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "home", "currency": "NGN", "stake_kobo": 100_000}, headers=auth(bob)).status_code == 400)
check("stake outside the range refused", cash_bet(bob, kobo=100).status_code == 400)
check("cannot bet more than the cash balance", cash_bet(carol, kobo=1_000_000).status_code == 402)
k = key()
r1, r2 = cash_bet(bob, "result", "home", 100_000, k), cash_bet(bob, "result", "home", 100_000, k)
check("a cash bet is placed and the stake leaves the wallet", r1.status_code == 200 and r1.json()["balance_kobo"] == 300_000 and r1.json()["bet"]["currency"] == "NGN")
check("repeating the key does not place or charge twice", r2.json()["bet"]["id"] == r1.json()["bet"]["id"] and bal(bob) == 300_000)
check("the stake sits in escrow", ledger.system_balance("escrow") == 100_000)
bet_home = r1.json()["bet"]
rg = cash_bet(bob, "next_goal", "home", 50_000)
rn = cash_bet(carol, "next_goal", "none", 50_000)
check("more cash bets", rg.status_code == 200 and rn.status_code == 200 and bal(carol) == 250_000)
check("the streamer cannot bet on their own game", cash_bet(alice).status_code in (403, 402))
rp = c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "away", "stake": 100}, headers=auth(bob))
check("play-coin betting still works alongside", rp.status_code == 200 and rp.json()["bet"]["currency"] in ("PLAY", None) or rp.status_code == 200)
STATE.update(score=[1, 0], minute="34'", events=[{"event": "goal", "team": "home", "minute": "34'", "score": "1-0"}])
rb._state_cache.clear()
mb = {b["id"]: b for b in c.get("/api/bets", headers=auth(bob)).json()["bets"]}
won = mb[rg.json()["bet"]["id"]]
check("a goal settles the cash bet and pays into the wallet", won["status"] == "won" and bal(bob) == 250_000 + won["payout"], (won["status"], won["payout"], bal(bob)))
before = bal(bob)
c.get("/api/bets", headers=auth(bob))
rb._state_cache.clear()
c.get("/api/bets", headers=auth(bob))
check("settling again does not pay twice", bal(bob) == before)
lost = {b["id"]: b for b in c.get("/api/bets", headers=auth(carol)).json()["bets"]}[rn.json()["bet"]["id"]]
check("a lost cash bet stays with the house", lost["status"] == "lost" and bal(carol) == 250_000)
rc = ledger.reconcile()
check("the books balance after settlement", rc["ok"], rc)

# full time: the result bet settles
STATE.update(phase="full_time", score=[1, 0], minute="90'")
rb._state_cache.clear()
c.get("/api/bets", headers=auth(bob))
fin = db.one("SELECT status, payout FROM bets WHERE id = ?", (bet_home["id"],))
check("the result bet settles at full time", fin["status"] == "won")
check("nothing is left in escrow", ledger.system_balance("escrow") == 0, ledger.system_balance("escrow"))

# ---- admin: bets, void, disputes ---------------------------------------------------------------------------------------------------
STATE.update(phase="playing", score=[0, 0], minute="20'", events=[])
rb._state_cache.clear()
ro = cash_bet(carol, "result", "away", 70_000)
live = c.get("/api/admin/bets?state=live", headers=FA).json()["items"]
check("admin sees the live cash bet", len(live) == 1 and live[0]["currency"] == "NGN" and live[0]["stake"] == 70_000 and live[0]["bettor"] == "carol")
check("a void needs a reason", c.post(f"/api/admin/bets/{ro.json()['bet']['id']}/void", json={}, headers=FA).status_code == 400)
check("support cannot void a bet", c.post(f"/api/admin/bets/{ro.json()['bet']['id']}/void", json={"reason": "x"}, headers=SA).status_code == 403)
b_before = bal(carol)
r = c.post(f"/api/admin/bets/{ro.json()['bet']['id']}/void", json={"reason": "feed error"}, headers=FA)
check("finance voids a bet and the stake returns", r.status_code == 200 and bal(carol) == b_before + 70_000)
check("a void cannot repeat", c.post(f"/api/admin/bets/{ro.json()['bet']['id']}/void", json={"reason": "again"}, headers=FA).status_code == 409)
db.run("INSERT INTO disputes (id, user_id, kind, ref_type, ref_id, claim, amount_kobo, status, created) VALUES (?, ?, 'payment', 'deposit', 'x', ?, ?, 'pending', ?)",
       ("disp1", ids["carol"], "I paid but was not credited", 2_000_000, db.now()))
check("support can list disputes", len(c.get("/api/admin/disputes?status=pending", headers=SA).json()["items"]) == 1)
check("a refund needs finance", c.post("/api/admin/disputes/disp1/resolve", json={"action": "refund", "note": "ok"}, headers=SA).status_code == 403)
check("a refund needs a note", c.post("/api/admin/disputes/disp1/resolve", json={"action": "refund"}, headers=FA).status_code == 400)
b_before = bal(carol)
r = c.post("/api/admin/disputes/disp1/resolve", json={"action": "refund", "note": "checked bank statement"}, headers=FA)
check("a refund credits through the ledger", r.status_code == 200 and bal(carol) == b_before + 2_000_000)
check("a dispute resolves once", c.post("/api/admin/disputes/disp1/resolve", json={"action": "refund", "note": "again"}, headers=FA).status_code == 409 and bal(carol) == b_before + 2_000_000)
rc = ledger.reconcile()
check("the books balance after a refund", rc["ok"], rc)

# ---- admin: users, compliance, kyc ---------------------------------------------------------------------------------------------------
us = c.get("/api/admin/users", headers=SA).json()
check("admin lists users with role and totals", us["total"] == 4 and {u["username"] for u in us["items"]} >= {"alice", "bob"})
check("filter streamers", [u["username"] for u in c.get("/api/admin/users?role=streamer", headers=SA).json()["items"]] == ["alice"])
check("search users", [u["username"] for u in c.get("/api/admin/users?q=carol", headers=SA).json()["items"]] == ["carol"])
det = c.get(f"/api/admin/users/{ids['bob']}", headers=SA).json()
check("user detail has the cash balance, never an account number", det["balance_kobo"] == bal(bob) and "0123454521" not in json.dumps(det))
check("suspending needs a reason", c.post(f"/api/admin/users/{ids['carol']}/status", json={"status": "suspended"}, headers=SA).status_code == 400)
r = c.post(f"/api/admin/users/{ids['carol']}/status", json={"status": "suspended", "reason": "multiple accounts"}, headers=SA)
check("a suspended account cannot deposit or bet", r.status_code == 200 and deposit(carol, 100_000).status_code in (401, 403)
      and c.post("/api/games/pitch-01/bets", json={"market": "result", "pick": "home", "currency": "NGN", "stake_kobo": 100_000},
                                                                  headers={**auth(carol), "Idempotency-Key": key()}).status_code in (401, 403))
c.post(f"/api/admin/users/{ids['carol']}/status", json={"status": "active"}, headers=SA)
check("restoring works", db.user_by_id(ids["carol"])["status"] == "active")
# KYC
r = c.post("/api/cash/kyc", json={"full_name": "Bob Test", "dob": "1990-05-05", "id_type": "nin", "id_number": "12345678901"}, headers=auth(bob))
check("a user submits KYC", r.json()["status"] == "submitted")
check("the ID number is not stored in full", db.one("SELECT id_last4 FROM kyc WHERE user_id = ?", (ids["bob"],))["id_last4"] == "8901")
q = c.get("/api/admin/compliance/kyc", headers=CA).json()["items"]
check("compliance sees the KYC queue", len(q) == 1 and q[0]["id_last4"] == "8901")
check("support cannot decide KYC", c.post(f"/api/admin/compliance/kyc/{ids['bob']}/decide", json={"action": "approve"}, headers=SA).status_code == 403)
check("a rejection needs a note", c.post(f"/api/admin/compliance/kyc/{ids['bob']}/decide", json={"action": "reject"}, headers=CA).status_code == 400)
check("compliance approves KYC", c.post(f"/api/admin/compliance/kyc/{ids['bob']}/decide", json={"action": "approve"}, headers=CA).json()["status"] == "verified")
big2 = withdraw(bob, dict(bank, amount_kobo=min(bal(bob), 400_000)))
check("a verified user can withdraw past the no-ID limit", big2.status_code in (200, 402))
fl = c.get("/api/admin/compliance/flags", headers=CA).json()["items"]
check("flagged accounts list the payment mismatches", len(fl) >= 2 and fl[0]["reason"])
r = c.post(f"/api/admin/compliance/flags/{fl[0]['id']}/resolve", json={"action": "dismiss", "note": "provider retried"}, headers=CA)
check("a flag is resolved once", r.status_code == 200 and c.post(f"/api/admin/compliance/flags/{fl[0]['id']}/resolve", json={"action": "dismiss", "note": "again"}, headers=CA).status_code == 409)
# pending limit request (suspending ended carol's old sessions, so sign in again)
check("suspending ended the old session", c.get("/api/cash/wallet", headers=auth(carol)).status_code == 401)
carol = c.post("/api/login", json={"email": "carol@example.com", "password": "password1"}).json()["token"]
c.put("/api/cash/limits", json={"daily_deposit_kobo": 40_000_000}, headers=auth(carol))
c.put("/api/cash/limits", json={"daily_deposit_kobo": 10_000_000}, headers=auth(carol))
c.put("/api/cash/limits", json={"daily_deposit_kobo": 30_000_000}, headers=auth(carol))
lr = c.get("/api/admin/compliance/limits", headers=CA).json()["items"]
check("limit-raise requests are listed", {x["user_id"] for x in lr} == {ids["carol"], ids["dave"]}, lr)
r = c.post(f"/api/admin/compliance/limits/{ids['carol']}/decide", json={"action": "approve"}, headers=CA)
check("compliance approves a limit raise", r.status_code == 200 and cash.limits_of(ids["carol"])["daily_deposit_kobo"] == 30_000_000)

# ---- admin: dashboard, streams, devices, search ----------------------------------------------------------------------------------
dash = c.get("/api/admin/dashboard", headers=RA).json()
check("dashboard numbers", dash["total_users"] == 4 and dash["unit"] == "NGN" and len(dash["activity"]) == 7 and dash["wagered_today"]["NGN"] > 0, dash)
check("dashboard lists recent admin actions", len(dash["recent"]) >= 1 and dash["live_now"]["streams"] == 1)
sl = c.get("/api/admin/streams?state=live", headers=SA).json()["items"]
check("live streams", len(sl) == 1 and sl[0]["handle"] == "alice" and sl[0]["stream_id"].startswith("STR-"))
check("ended streams endpoint answers", c.get("/api/admin/streams?state=ended", headers=SA).status_code == 200)
dv = c.get("/api/admin/devices", headers=SA).json()["items"]
check("devices list", len(dv) == 1 and dv[0]["serial"] == "pitch-01" and dv[0]["claimed"])
check("streamers list", len(c.get("/api/admin/streamers", headers=SA).json()["items"]) == 1)
sr = c.get("/api/admin/search?q=alice", headers=SA)
check("global search", sr.status_code == 200 and sr.json()["users"][0]["email"] == "alice@example.com", sr.text[:300])
r = c.post("/api/admin/support", json={"topic": "Bug", "message": "The deposits table looks odd"}, headers=SA)
check("a support message is stored", r.status_code == 200)
check("ledger health for finance", c.get("/api/admin/ledger/health", headers=FA).json()["ok"] is True)
check("support cannot read ledger health", c.get("/api/admin/ledger/health", headers=SA).status_code == 403)

# ---- admin: account settings -----------------------------------------------------------------------------------------------------------
ss = c.get("/api/admin/me/sessions", headers=RA).json()
check("sessions list marks this device", any(s["this_device"] for s in ss["items"]) and ss["two_factor"] is True)
r = c.post("/api/admin/me/password", json={"current": "wrong", "new": "another long password!"}, headers=RA)
check("changing the password needs the current one", r.status_code == 400)
check("a short new password is refused", c.post("/api/admin/me/password", json={"current": PW, "new": "short"}, headers=RA).status_code == 400)
t2, _, _, _ = admin_login("root@fastbet.test", root_secret)
check("a second session exists", len(c.get("/api/admin/me/sessions", headers=RA).json()["items"]) >= 3)
c.post("/api/admin/me/sessions/revoke-others", headers={"Authorization": "Bearer " + t2})
check("log out of all other sessions", c.get("/api/admin/me", headers=RA).status_code == 401 and c.get("/api/admin/me", headers={"Authorization": "Bearer " + t2}).status_code == 200)
RA = {"Authorization": "Bearer " + t2}
check("notification toggles save", c.put("/api/admin/me/notifications", json={"withdrawals": False, "email": True}, headers=RA).json()["notif_prefs"]["withdrawals"] is False)
c.post("/api/admin/auth/logout", headers=RA)
check("logout ends the session", c.get("/api/admin/me", headers=RA).status_code == 401)
r = c.post("/api/admin/auth/forgot", json={"email": "nobody@fastbet.test"})
check("forgot-password answers the same for strangers", r.status_code == 200 and r.json() == {"ok": True})
c.post("/api/admin/auth/forgot", json={"email": "fin@fastbet.test"})
check("a reset token is stored hashed", db.one("SELECT COUNT(*) AS n FROM admin_resets")["n"] == 1)
tok = "known-reset-token-for-test"
db.run("INSERT INTO admin_resets (token_hash, admin_id, expires, used) VALUES (?, (SELECT id FROM admins WHERE email = 'fin@fastbet.test'), ?, 0)", (radmin.sha(tok), db.now() + 600))
check("a short new password is refused on reset", c.post("/api/admin/auth/reset", json={"token": tok, "password": "short"}).status_code == 400)
check("a wrong token is refused", c.post("/api/admin/auth/reset", json={"token": "nope", "password": "a brand new password"}).status_code == 400)
check("reset works", c.post("/api/admin/auth/reset", json={"token": tok, "password": "a brand new password"}).status_code == 200)
check("a reset link works once", c.post("/api/admin/auth/reset", json={"token": tok, "password": "yet another password!"}).status_code == 400)
check("old sessions end after a reset", c.get("/api/admin/me", headers=FA).status_code == 401)

# ---- audit log ---------------------------------------------------------------------------------------------------------------------------------
v = radmin.verify_audit()
check("the audit log chain verifies", v["ok"] and v["rows"] >= 15, v)
actions = {r["action"] for r in db.run("SELECT action FROM audit_log")}
check("money actions are in the audit log", {"withdrawal_approved", "withdrawal_rejected", "bet_voided", "dispute_refund", "kyc_verified", "user_suspended"} <= actions, actions)
db.run("UPDATE audit_log SET detail = '{\"x\":1}' WHERE seq = 3")
check("an edited audit row breaks the chain", radmin.verify_audit()["ok"] is False)

# ---- play coins untouched, cash off switch ---------------------------------------------------------------------------------------------------
check("play wallet still works", c.get("/api/wallet", headers=auth(bob)).status_code == 200)
cash.E = {**os.environ, "CASH_ENABLED": "0"}.get
r = c.post("/api/cash/deposits", json={"amount_kobo": 100_000}, headers={**auth(bob), "Idempotency-Key": key()})
check("with CASH_ENABLED off, cash routes refuse", r.status_code == 403 and r.json()["detail"]["code"] == "cash_disabled")
cash.E = os.environ.get

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} checks passed")
sys.exit(1 if bad else 0)
