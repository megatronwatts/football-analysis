"""Real-money (Naira) business rules: deposits, withdrawals, cash bets, limits, KYC and self-exclusion.

Off by default. Cash only works when the server has CASH_ENABLED=1 (and, for real money, a real payment provider
plugged into _payments.py: with PAYMENT_PROVIDER=sandbox no money moves anywhere). Play coins (the demo mode) are untouched.

State machines (every transition is a guarded UPDATE ... WHERE status = <old>, so it can only happen once):
  deposit     pending -> succeeded | failed                  ledger: external -> user on success
  withdrawal  pending -> processing -> paid                  ledger: user -> withdrawal_hold at request,
              pending -> rejected                                    hold -> external when paid,
              processing -> failed                                   hold -> user when rejected or failed
  cash bet    open -> won | lost | void                      ledger: user -> escrow at placing, then settled from escrow
"""
import json
import os
import re
import time

import _ledger as ledger
import _payments as pay
import _security as sec
import _store as db

E = os.environ.get
NGN = "NGN"

MIN_DEPOSIT = 10_000                       # kobo = ₦100
MAX_DEPOSIT = 100_000_000                  # ₦1,000,000 in one payment
MIN_WITHDRAWAL = 50_000                    # ₦500
MAX_WITHDRAWAL = 500_000_000               # ₦5,000,000 in one request
MIN_STAKE = int(E("CASH_MIN_STAKE_KOBO", "10000"))          # ₦100
MAX_STAKE = int(E("CASH_MAX_STAKE_KOBO", "50000000"))       # ₦500,000
DEFAULT_DAILY_DEPOSIT = int(E("DEFAULT_DAILY_DEPOSIT_KOBO", "50000000"))      # ₦500,000
DEFAULT_WEEKLY_DEPOSIT = int(E("DEFAULT_WEEKLY_DEPOSIT_KOBO", "200000000"))   # ₦2,000,000
KYC_FREE_WITHDRAWN = int(E("KYC_FREE_WITHDRAWN_KOBO", "5000000"))             # ₦50,000 total before ID is required
LIMIT_RAISE_DELAY = 24 * 3600              # a higher limit only applies 24 h after it was asked for (lowering is instant)
MIN_AGE = 18
BANK_CODE_RE = re.compile(r"^[0-9]{3,6}$")
ACCOUNT_RE = re.compile(r"^[0-9]{10}$")    # NUBAN: 10-digit Nigerian bank account number
IDEM_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,80}$")


class CashError(Exception):
    """A refusal the user can be told about: .code (stable, for the app), .message, .status (HTTP)."""

    def __init__(self, code, message, status=400, **extra):
        super().__init__(message)
        self.code, self.message, self.status, self.extra = code, message, status, extra


def data_key():
    """Key that seals bank account numbers at rest (DATA_KEY, else the session secret)."""
    return E("DATA_KEY") or E("SESSION_SECRET", "")


def enabled():
    return E("CASH_ENABLED") == "1"


def require_enabled():
    if not enabled():
        raise CashError("cash_disabled", "Real-money play is not switched on yet. Play coins are available.", 403)


def idem_key(value):
    if not value or not IDEM_RE.match(value):
        raise CashError("idempotency_key_required", "Send an Idempotency-Key header (8-80 letters, digits, - _ . :).", 400)
    return value


# ---- who may play ------------------------------------------------------------------------------------------------
def active_exclusion(uid):
    return db.one("SELECT * FROM self_exclusions WHERE user_id = ? AND until > ? ORDER BY until DESC", (uid, db.now()))


def age_of(dob):
    try:
        y, m, d = (int(x) for x in dob.split("-"))
        t = time.gmtime()
        return t.tm_year - y - ((t.tm_mon, t.tm_mday) < (m, d))
    except (ValueError, AttributeError):
        return None


def check_can_play(uid, for_deposit=False):
    """Raises CashError unless this account may deposit / bet with real money right now."""
    require_enabled()
    u = db.user_by_id(uid)
    if not u or u.get("deactivated"):
        raise CashError("account_closed", "This account is closed.", 403)
    if u.get("status") == "suspended":
        raise CashError("account_suspended", "This account is suspended. Contact support.", 403)
    ex = active_exclusion(uid)
    if ex:
        raise CashError("self_excluded", "You are on a break from betting until " + time.strftime("%d %b %Y", time.gmtime(ex["until"])) + ".", 403,
                        until=ex["until"])
    age = age_of(u.get("dob"))
    if age is None or age < MIN_AGE:
        raise CashError("age_unverified", "Confirm your date of birth (18+ only) before using real money.", 403)
    return u


# ---- limits ------------------------------------------------------------------------------------------------------
def limits_of(uid, t=None):
    r = (t.one if t else db.one)("SELECT * FROM rg_limits WHERE user_id = ?", (uid,)) or {}
    now = db.now()
    pend = json.loads(r.get("pending_json") or "{}") if r.get("pending_effective", 0) and r["pending_effective"] <= now else {}
    cur = {"daily_deposit_kobo": r.get("daily_deposit_kobo"), "weekly_deposit_kobo": r.get("weekly_deposit_kobo"),
           "daily_stake_kobo": r.get("daily_stake_kobo")}
    cur.update(pend)                                              # a raise whose waiting period is over
    out = {"daily_deposit_kobo": cur["daily_deposit_kobo"] or DEFAULT_DAILY_DEPOSIT,
           "weekly_deposit_kobo": cur["weekly_deposit_kobo"] or DEFAULT_WEEKLY_DEPOSIT,
           "daily_stake_kobo": cur["daily_stake_kobo"]}
    waiting = json.loads(r.get("pending_json") or "{}") if r.get("pending_effective", 0) > now else {}
    return {**out, "pending": waiting or None, "pending_effective": r.get("pending_effective") if waiting else None}


def set_limits(uid, daily_deposit=None, weekly_deposit=None, daily_stake=None):
    """Lowering a limit applies at once; raising (or removing the stake cap) waits LIMIT_RAISE_DELAY. -> limits_of(uid)."""
    cur = limits_of(uid)
    now = db.now()
    ask = {"daily_deposit_kobo": daily_deposit, "weekly_deposit_kobo": weekly_deposit, "daily_stake_kobo": daily_stake}
    apply_now, later = {}, {}
    for k, v in ask.items():
        if v is None:
            continue
        v = int(v)
        if v <= 0:
            raise CashError("bad_limit", "A limit must be more than zero.")
        old = cur[k]
        (apply_now if old is not None and v <= old else later if old is not None else apply_now)[k] = v
    row = db.one("SELECT * FROM rg_limits WHERE user_id = ?", (uid,))
    base = {k: (row or {}).get(k) for k in ask}
    base.update(apply_now)
    pend = json.loads((row or {}).get("pending_json") or "{}")
    pend.update(later)
    eff = now + LIMIT_RAISE_DELAY if pend else 0
    if row:
        db.run("UPDATE rg_limits SET daily_deposit_kobo = ?, weekly_deposit_kobo = ?, daily_stake_kobo = ?, pending_json = ?, "
               "pending_effective = ?, updated = ? WHERE user_id = ?",
               (base["daily_deposit_kobo"], base["weekly_deposit_kobo"], base["daily_stake_kobo"], json.dumps(pend) if pend else "", eff, now, uid))
    else:
        db.run("INSERT INTO rg_limits (user_id, daily_deposit_kobo, weekly_deposit_kobo, daily_stake_kobo, pending_json, pending_effective, updated) "
               "VALUES (?, ?, ?, ?, ?, ?, ?)", (uid, base["daily_deposit_kobo"], base["weekly_deposit_kobo"], base["daily_stake_kobo"],
                                                 json.dumps(pend) if pend else "", eff, now))
    return limits_of(uid)


def deposited_since(uid, since, t=None):
    q = "SELECT COALESCE(SUM(amount_kobo), 0) AS n FROM deposits WHERE user_id = ? AND created >= ? AND status IN ('pending', 'succeeded')"
    r = (t.one if t else db.one)(q, (uid, since))
    return int(r["n"])


def staked_since(uid, since, t=None):
    q = "SELECT COALESCE(SUM(stake), 0) AS n FROM bets WHERE user_id = ? AND currency = 'NGN' AND placed_at >= ? AND status <> 'void'"
    r = (t.one if t else db.one)(q, (uid, since))
    return int(r["n"])


def self_exclude(uid, days, reason="", by_admin=None):
    if days not in (1, 7, 30, 90, 180, 365, 1825):
        raise CashError("bad_period", "Choose a break of 1, 7, 30, 90, 180 days or 1 or 5 years.")
    until = db.now() + days * 86400
    db.run("INSERT INTO self_exclusions (id, user_id, until, reason, by_admin, created) VALUES (?, ?, ?, ?, ?, ?)",
           (db.new_id(), uid, until, reason[:200], by_admin, db.now()))
    return until


# ---- KYC ---------------------------------------------------------------------------------------------------------
def kyc_of(uid):
    return db.one("SELECT * FROM kyc WHERE user_id = ?", (uid,)) or {"user_id": uid, "status": "none"}


def kyc_submit(uid, full_name, dob, id_type, id_last4, doc_ref=""):
    if not full_name.strip() or id_type not in ("nin", "bvn", "passport", "drivers_licence", "voters_card"):
        raise CashError("bad_kyc", "Give your full name and the type of ID you are submitting.")
    age = age_of(dob)
    if age is None or age < MIN_AGE:
        raise CashError("under_age", "FastBet is for people aged 18 or over.", 403)
    now = db.now()
    db.run("UPDATE users SET dob = ? WHERE id = ?", (dob, uid))
    if db.one("SELECT user_id FROM kyc WHERE user_id = ?", (uid,)):
        db.run("UPDATE kyc SET status = 'submitted', full_name = ?, id_type = ?, id_last4 = ?, doc_ref = ?, submitted = ?, updated = ?, "
               "note = '', reviewed_by = NULL, reviewed_at = NULL WHERE user_id = ?",
               (full_name.strip()[:80], id_type, re.sub(r"\D", "", id_last4)[-4:], doc_ref[:200], now, now, uid))
    else:
        db.run("INSERT INTO kyc (user_id, status, full_name, id_type, id_last4, doc_ref, submitted, updated) VALUES (?, 'submitted', ?, ?, ?, ?, ?, ?)",
               (uid, full_name.strip()[:80], id_type, re.sub(r"\D", "", id_last4)[-4:], doc_ref[:200], now, now))
    return kyc_of(uid)


def withdrawn_total(uid, t=None):
    q = "SELECT COALESCE(SUM(amount_kobo), 0) AS n FROM withdrawals WHERE user_id = ? AND status IN ('pending', 'processing', 'paid')"
    return int((t.one if t else db.one)(q, (uid,))["n"])


# ---- deposits ----------------------------------------------------------------------------------------------------
def create_deposit(uid, kobo, key):
    """Start a deposit. Repeating the same Idempotency-Key returns the same deposit instead of making another."""
    idem_key(key)
    old = db.one("SELECT * FROM deposits WHERE user_id = ? AND idempotency_key = ?", (uid, key))
    if old:
        if int(old["amount_kobo"]) != kobo:
            raise CashError("idempotency_conflict", "That Idempotency-Key was already used for a different amount.", 409)
        return old, True
    check_can_play(uid, for_deposit=True)
    if not MIN_DEPOSIT <= kobo <= MAX_DEPOSIT:
        raise CashError("bad_amount", f"Deposits run from {ledger.naira(MIN_DEPOSIT)} to {ledger.naira(MAX_DEPOSIT)}.")
    lim, now = limits_of(uid), db.now()
    day, week = deposited_since(uid, now - 86400), deposited_since(uid, now - 7 * 86400)
    if day + kobo > lim["daily_deposit_kobo"]:
        raise CashError("deposit_limit", f"This is over your daily deposit limit of {ledger.naira(lim['daily_deposit_kobo'])}.", 403)
    if week + kobo > lim["weekly_deposit_kobo"]:
        raise CashError("deposit_limit", f"This is over your weekly deposit limit of {ledger.naira(lim['weekly_deposit_kobo'])}.", 403)
    provider = pay.get_provider()
    did = db.ordered_id()
    row = {"id": did, "amount_kobo": kobo}
    started = provider.create_deposit(row)
    try:
        db.run("INSERT INTO deposits (id, user_id, amount_kobo, currency, provider, provider_ref, status, idempotency_key, checkout_url, created, updated) "
               "VALUES (?, ?, ?, 'NGN', ?, ?, 'pending', ?, ?, ?, ?)",
               (did, uid, kobo, provider.name, started["provider_ref"], key, started["checkout_url"], now, now))
    except Exception:
        again = db.one("SELECT * FROM deposits WHERE user_id = ? AND idempotency_key = ?", (uid, key))
        if again:                                   # two identical requests raced: the other one won
            return again, True
        raise
    return db.one("SELECT * FROM deposits WHERE id = ?", (did,)), False


def apply_event(provider_name, ev):
    """Apply one verified webhook event. Each event_id is handled once. -> a short outcome string."""
    seen = db.one("SELECT outcome FROM payment_events WHERE id = ?", (f"{provider_name}:{ev['event_id']}",))
    if seen:
        return "duplicate"
    kind, ref = ev["type"], ev["provider_ref"]
    outcome = "ignored"
    if kind.startswith("deposit."):
        outcome = _deposit_event(provider_name, kind, ref, ev)
    elif kind.startswith("payout."):
        outcome = _payout_event(provider_name, kind, ref, ev)
    try:
        db.run("INSERT INTO payment_events (id, provider, kind, provider_ref, outcome, created) VALUES (?, ?, ?, ?, ?, ?)",
               (f"{provider_name}:{ev['event_id']}", provider_name, kind, ref, outcome, db.now()))
    except Exception:
        pass                                        # a parallel delivery recorded it first
    return outcome


def _flag(uid, reason):
    db.run("INSERT INTO account_flags (id, user_id, reason, source, status, created) VALUES (?, ?, ?, 'payments', 'pending', ?)",
           (db.new_id(), uid, reason[:200], db.now()))


def _deposit_event(provider_name, kind, ref, ev):
    dep = db.one("SELECT * FROM deposits WHERE provider = ? AND provider_ref = ?", (provider_name, ref))
    if not dep:
        return "unknown_reference"
    if kind == "deposit.succeeded":
        if int(ev["amount_kobo"]) != int(dep["amount_kobo"]) or ev["currency"] != dep["currency"]:
            _flag(dep["user_id"], f"Deposit {dep['id']}: provider reported {ev['amount_kobo']} {ev['currency']}, expected {dep['amount_kobo']} {dep['currency']}")
            return "amount_mismatch"
        with db.transaction() as t:
            _, n = t.execute("UPDATE deposits SET status = 'succeeded', updated = ? WHERE id = ? AND status = 'pending'", (db.now(), dep["id"]))
            if n != 1:
                return "already_final"
            ledger.credit_deposit(t, dep["user_id"], int(dep["amount_kobo"]), dep["id"], provider_name)
        _tell(dep["user_id"], "Wallet Topped up Successfully", f"{ledger.naira(int(dep['amount_kobo']))} added to your FastBet wallet via bank transfer")
        return "credited"
    if kind == "deposit.failed":
        db.run("UPDATE deposits SET status = 'failed', failure = ?, updated = ? WHERE id = ? AND status = 'pending'", ("provider reported failure", db.now(), dep["id"]))
        return "failed"
    return "ignored"


def _tell(uid, title, body):
    """In-app notice (and, if switched on, an email receipt) about money that moved. Never undoes the move if it fails."""
    import _mail as mail
    import _routes_bets as rb
    try:
        rb.notify(uid, "wallet", title, body, None, None, "wallet")
        u = db.user_by_id(uid)
        if u and rb.prefs_of(u)["email"].get("wallet"):
            mail.send(u["email"], title, body + "\n\nYou can switch these emails off in Settings.")
    except Exception as e:
        print("wallet notice not sent:", type(e).__name__, flush=True)


def _payout_event(provider_name, kind, ref, ev):
    w = db.one("SELECT * FROM withdrawals WHERE provider = ? AND provider_ref = ?", (provider_name, ref))
    if not w:
        return "unknown_reference"
    if int(ev["amount_kobo"]) != int(w["amount_kobo"]):
        _flag(w["user_id"], f"Withdrawal {w['id']}: provider reported {ev['amount_kobo']}, expected {w['amount_kobo']}")
        return "amount_mismatch"
    out = _finish_payout(kind, w, int(w["amount_kobo"]))
    amount = ledger.naira(int(w["amount_kobo"]))
    if out == "paid":
        _tell(w["user_id"], "Fund Withdrawn", f"{amount} has been sent from your FastBet wallet to {w['bank_name']} ****{w['account_last4']}")
    elif out == "refunded":
        _tell(w["user_id"], "Withdrawal Failed", f"Your bank declined the transfer. {amount} is back in your wallet")
    return out


def _finish_payout(kind, w, kobo):
    with db.transaction() as t:
        if kind == "payout.succeeded":
            _, n = t.execute("UPDATE withdrawals SET status = 'paid', updated = ? WHERE id = ? AND status = 'processing'", (db.now(), w["id"]))
            if n != 1:
                return "already_final"
            ledger.pay_withdrawal(t, kobo, w["id"])
            return "paid"
        if kind == "payout.failed":
            _, n = t.execute("UPDATE withdrawals SET status = 'failed', reason = ?, updated = ? WHERE id = ? AND status = 'processing'",
                             ("the bank transfer failed", db.now(), w["id"]))
            if n != 1:
                return "already_final"
            ledger.release_withdrawal(t, w["user_id"], kobo, w["id"], "bank transfer failed")
            return "refunded"
    return "ignored"


# ---- withdrawals -------------------------------------------------------------------------------------------------
def request_withdrawal(uid, kobo, bank_code, bank_name, account_number, account_name, key):
    idem_key(key)
    old = db.one("SELECT * FROM withdrawals WHERE user_id = ? AND idempotency_key = ?", (uid, key))
    if old:
        if int(old["amount_kobo"]) != kobo:
            raise CashError("idempotency_conflict", "That Idempotency-Key was already used for a different amount.", 409)
        return old, True
    check_can_play(uid)
    if not MIN_WITHDRAWAL <= kobo <= MAX_WITHDRAWAL:
        raise CashError("bad_amount", f"Withdrawals run from {ledger.naira(MIN_WITHDRAWAL)} to {ledger.naira(MAX_WITHDRAWAL)}.")
    if not BANK_CODE_RE.match(bank_code or "") or not ACCOUNT_RE.match(account_number or "") or not (account_name or "").strip():
        raise CashError("bad_bank_details", "Enter the bank, a 10-digit account number and the account name.")
    wid = db.ordered_id()
    now = db.now()
    try:
        with db.transaction() as t:
            if withdrawn_total(uid, t) + kobo > KYC_FREE_WITHDRAWN:
                k = t.one("SELECT status FROM kyc WHERE user_id = ?", (uid,))
                if not k or k["status"] != "verified":
                    raise CashError("kyc_required", f"Verify your identity to withdraw more than {ledger.naira(KYC_FREE_WITHDRAWN)} in total.", 403)
            t.run("INSERT INTO withdrawals (id, user_id, amount_kobo, currency, bank_name, bank_code, account_last4, account_name, account_ref, "
                  "status, idempotency_key, created, updated) VALUES (?, ?, ?, 'NGN', ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
                  (wid, uid, kobo, bank_name[:60], bank_code, account_number[-4:], account_name.strip()[:80], sec.seal(account_number, data_key()), key, now, now))
            try:
                ledger.hold_withdrawal(t, uid, kobo, wid)
            except ledger.InsufficientFunds:
                raise CashError("insufficient_balance", "You don't have enough balance for this withdrawal.", 402, balance=ledger.balance(uid, t=t))
    except CashError:
        raise
    except Exception:
        again = db.one("SELECT * FROM withdrawals WHERE user_id = ? AND idempotency_key = ?", (uid, key))
        if again:
            return again, True
        raise
    return db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,)), False


def approve_withdrawal(wid, admin_id):
    """Finance approves: ask the provider to pay. Moves pending -> processing; the final 'paid' comes from the provider's webhook.
    The withdrawal id is the provider's own reference too, so a repeated call can never pay twice."""
    w = db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,))
    if not w:
        raise CashError("not_found", "No such withdrawal.", 404)
    if w["status"] != "pending":
        raise CashError("not_pending", f"This withdrawal is already {w['status']}.", 409)
    if w["user_id"] == admin_id:
        raise CashError("own_withdrawal", "Admins cannot approve their own withdrawal.", 403)
    u = db.user_by_id(w["user_id"])
    if u and u.get("status") == "suspended":
        raise CashError("account_suspended", "This account is suspended: reject or release it instead.", 409)
    provider = pay.get_provider()
    out = provider.payout(dict(w))
    now = db.now()
    n = db.run("UPDATE withdrawals SET status = 'processing', provider = ?, provider_ref = ?, reviewed_by = ?, reviewed_at = ?, updated = ? "
               "WHERE id = ? AND status = 'pending' RETURNING id", (provider.name, out["provider_ref"], admin_id, now, now, wid))
    if not n:
        raise CashError("not_pending", "This withdrawal changed while you were approving it.", 409)
    return db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,))


def reject_withdrawal(wid, admin_id, reason):
    reason = (reason or "").strip()
    if not reason:
        raise CashError("reason_required", "Choose or write a reason: the bettor is told why.")
    w = db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,))
    if not w:
        raise CashError("not_found", "No such withdrawal.", 404)
    with db.transaction() as t:
        _, n = t.execute("UPDATE withdrawals SET status = 'rejected', reason = ?, reviewed_by = ?, reviewed_at = ?, updated = ? "
                         "WHERE id = ? AND status = 'pending'", (reason[:200], admin_id, db.now(), db.now(), wid))
        if n != 1:
            raise CashError("not_pending", f"This withdrawal is already {w['status']}.", 409)
        ledger.release_withdrawal(t, w["user_id"], int(w["amount_kobo"]), wid, "rejected: " + reason[:80], admin_id)
    _tell(w["user_id"], "Withdrawal Not Approved", f"{reason[:120]}. {ledger.naira(int(w['amount_kobo']))} is back in your wallet")
    return db.one("SELECT * FROM withdrawals WHERE id = ?", (wid,))


# ---- cash bets ---------------------------------------------------------------------------------------------------
def place_bet(user, dev, market, pick, odds_now, kobo, game, goals, score, minute, key, mark=None):
    """The stake leaves the wallet and the bet row appears in one transaction: both happen or neither."""
    idem_key(key)
    old = db.one("SELECT * FROM bets WHERE user_id = ? AND idempotency_key = ?", (user["id"], key))
    if old:
        return old["id"], True
    check_can_play(user["id"])
    if not MIN_STAKE <= kobo <= MAX_STAKE:
        raise CashError("bad_stake", f"Stakes run from {ledger.naira(MIN_STAKE)} to {ledger.naira(MAX_STAKE)}.")
    bid, now = db.ordered_id(), db.now()
    try:
        with db.transaction() as t:
            cap = limits_of(user["id"], t)["daily_stake_kobo"]
            if cap and staked_since(user["id"], now - 86400, t) + kobo > cap:
                raise CashError("stake_limit", f"This is over your daily stake limit of {ledger.naira(cap)}.", 403)
            t.run("INSERT INTO bets (id, user_id, device_id, game, market, pick, odds, stake, status, payout, goals_at_bet, score_at_bet, "
                  "minute_at_bet, placed_at, currency, idempotency_key, mark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', 0, ?, ?, ?, ?, 'NGN', ?, ?)",
                  (bid, user["id"], dev["id"], game, market, pick, odds_now, kobo, goals, score, minute, now, key, mark))
            try:
                ledger.stake_bet(t, user["id"], kobo, bid)
            except ledger.InsufficientFunds:
                raise CashError("insufficient_balance", "Insufficient balance.", 402, balance=ledger.balance(user["id"], t=t), stake=kobo)
    except CashError:
        raise
    except Exception:
        again = db.one("SELECT * FROM bets WHERE user_id = ? AND idempotency_key = ?", (user["id"], key))
        if again:
            return again["id"], True
        raise
    return bid, False


def settle_bet(b, status, payout, note, detail=None):
    """Close an open cash bet and move the money in one transaction. -> True if this call closed it."""
    with db.transaction() as t:
        _, n = t.execute("UPDATE bets SET status = ?, payout = ?, note = ?, detail = ?, settled_at = ? WHERE id = ? AND status = 'open'",
                         (status, payout, note, json.dumps(detail) if detail else None, db.now(), b["id"]))
        if n != 1:
            return False
        if status == "won":
            ledger.bet_won(t, b["user_id"], int(b["stake"]), int(payout), b["id"])
        elif status == "lost":
            ledger.bet_lost(t, int(b["stake"]), b["id"])
        else:
            ledger.bet_void(t, b["user_id"], int(b["stake"]), b["id"], note)
    return True


# ---- saved bank accounts (the number is sealed; only its last four digits are ever shown again) ---------------------------
def bank_view(a):
    return {"id": a["id"], "bank_name": a["bank_name"], "account_last4": a["account_last4"], "account_name": a["account_name"], "is_default": bool(a["is_default"])}


def banks_of(uid):
    return db.run("SELECT * FROM bank_accounts WHERE user_id = ? ORDER BY is_default DESC, created", (uid,))


def add_bank(uid, code, name, number, holder, default=False):
    require_enabled()
    if not BANK_CODE_RE.match(code or "") or not ACCOUNT_RE.match(number or "") or not (holder or "").strip() or not (name or "").strip():
        raise CashError("bad_bank_details", "Choose the bank, then enter a 10-digit account number and the account name.")
    mine = banks_of(uid)
    if len(mine) >= 5:
        raise CashError("too_many_banks", "You can save five bank accounts. Remove one first.", 409)
    if any(a["bank_code"] == code and sec.unseal(a["account_ref"], data_key()) == number for a in mine):
        raise CashError("bank_exists", "That account is already saved.", 409)
    first = default or not mine
    bid = db.ordered_id()
    with db.transaction() as t:
        if first:
            t.run("UPDATE bank_accounts SET is_default = 0 WHERE user_id = ?", (uid,))
        t.run("INSERT INTO bank_accounts (id, user_id, bank_code, bank_name, account_last4, account_name, account_ref, is_default, created) "
              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (bid, uid, code, name.strip()[:60], number[-4:], holder.strip()[:80], sec.seal(number, data_key()),
                                                     1 if first else 0, db.now()))


def own_bank(uid, bid):
    a = db.one("SELECT * FROM bank_accounts WHERE id = ? AND user_id = ?", (bid, uid))
    if not a:
        raise CashError("not_found", "No such bank account.", 404)
    return a


def default_bank(uid, bid):
    own_bank(uid, bid)
    with db.transaction() as t:
        t.run("UPDATE bank_accounts SET is_default = 0 WHERE user_id = ?", (uid,))
        t.run("UPDATE bank_accounts SET is_default = 1 WHERE id = ?", (bid,))


def remove_bank(uid, bid):
    if own_bank(uid, bid)["is_default"] and len(banks_of(uid)) > 1:
        raise CashError("default_bank", "Set another account as default before removing your current default account.", 409)
    db.run("DELETE FROM bank_accounts WHERE id = ?", (bid,))


# ---- views -------------------------------------------------------------------------------------------------------
def deposit_view(d):
    return {"id": d["id"], "amount_kobo": int(d["amount_kobo"]), "currency": d["currency"], "status": d["status"],
            "checkout_url": d["checkout_url"] if d["status"] == "pending" else "", "created": d["created"]}


def withdrawal_view(w):
    return {"id": w["id"], "amount_kobo": int(w["amount_kobo"]), "currency": w["currency"], "status": w["status"],
            "bank_name": w["bank_name"], "account_last4": w["account_last4"], "account_name": w["account_name"],
            "reason": w["reason"], "created": w["created"]}
