"""Double-entry ledger for real-money (Naira) wallets. All amounts are integer kobo (1 NGN = 100 kobo).

Accounts (ledger_accounts), one currency each:
  user:<uid>         what a player can bet or withdraw (never negative)
  escrow             stakes of open bets
  withdrawal_hold    withdrawals asked for and not yet paid out or rejected
  external           money outside the platform (the payment provider / banks). Negative = money users paid in.
  house              the platform's own float and winnings; may go negative (it is the counterparty of winning bets)

Every money movement is one `post()`: a set of (account, signed kobo) lines that add up to zero, written together
with the balance changes in ONE database transaction, with an idempotency key so repeating the same call (a retried
request, a repeated webhook) changes nothing the second time. Balances are a cache of SUM(entries) that `reconcile()`
checks. Nothing here edits or deletes an entry; a mistake is fixed by posting the opposite entries.
"""
import _store as db

CURRENCY = "NGN"
KOBO = 100
MAX_KOBO = 10_000_000_000                 # 100 million naira in one posting: a sanity cap, not a business limit


class LedgerError(Exception):
    pass


class InsufficientFunds(LedgerError):
    pass


def naira(kobo):
    """12345 -> '₦123.45' (display only)."""
    sign = "-" if kobo < 0 else ""
    kobo = abs(int(kobo))
    return f"{sign}₦{kobo // KOBO:,}.{kobo % KOBO:02d}"


def to_kobo(value):
    """Naira given as a string or number -> integer kobo, exactly (no float arithmetic on money)."""
    from decimal import Decimal, InvalidOperation
    try:
        d = Decimal(str(value))
    except InvalidOperation:
        raise LedgerError("not a valid amount")
    k = d * KOBO
    if k != k.to_integral_value():
        raise LedgerError("amounts have at most 2 decimal places")
    return int(k)


# ---- accounts ----------------------------------------------------------------------------------------------------
SYSTEM = {"escrow": 0, "withdrawal_hold": 0, "external": 1, "house": 1}      # kind -> may go negative


def _account(t, kind, owner="", currency=CURRENCY):
    row = t.one("SELECT id FROM ledger_accounts WHERE kind = ? AND owner_id = ? AND currency = ?", (kind, owner, currency))
    if row:
        return row["id"]
    aid = db.new_id()
    neg = 1 if (kind in SYSTEM and SYSTEM[kind]) else 0
    t.run("INSERT INTO ledger_accounts (id, kind, owner_id, currency, balance_kobo, allow_negative, created) "
          "VALUES (?, ?, ?, ?, 0, ?, ?)", (aid, kind, owner, currency, neg, db.now()))
    return aid


def user_account(t, uid, currency=CURRENCY):
    return _account(t, "user", uid, currency)


def system_account(t, kind, currency=CURRENCY):
    if kind not in SYSTEM:
        raise LedgerError("unknown system account " + kind)
    return _account(t, kind, "", currency)


def balance(uid, currency=CURRENCY, t=None):
    """Spendable kobo of a user (0 if they never had a cash wallet). Pass the open transaction `t` when inside one."""
    r = (t.one if t else db.one)("SELECT balance_kobo FROM ledger_accounts WHERE kind = 'user' AND owner_id = ? AND currency = ?", (uid, currency))
    return int(r["balance_kobo"]) if r else 0


def system_balance(kind, currency=CURRENCY):
    r = db.one("SELECT balance_kobo FROM ledger_accounts WHERE kind = ? AND owner_id = '' AND currency = ?", (kind, currency))
    return int(r["balance_kobo"]) if r else 0


# ---- posting -----------------------------------------------------------------------------------------------------
def post(t, kind, lines, key, ref_type="", ref_id="", memo="", actor="", currency=CURRENCY):
    """Write one balanced transaction inside the caller's transaction `t`.

    lines: [(account_id, signed_kobo), ...] summing to zero.   key: idempotency key, unique for ever.
    -> (txn_id, replayed). When the key was already used nothing is written and the first txn is returned.
    Raises InsufficientFunds if a non-negative account would go below zero."""
    lines = [(a, int(k)) for a, k in lines if int(k) != 0]
    if not lines or sum(k for _, k in lines) != 0:
        raise LedgerError("entries must add up to zero")
    if any(abs(k) > MAX_KOBO for _, k in lines):
        raise LedgerError("amount too large")
    if not key:
        raise LedgerError("an idempotency key is required")
    old = t.one("SELECT id FROM ledger_txns WHERE idempotency_key = ?", (key,))
    if old:
        return old["id"], True
    tid, ts = db.ordered_id(), db.now()
    t.run("INSERT INTO ledger_txns (id, kind, idempotency_key, ref_type, ref_id, memo, actor, currency, created) "
          "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (tid, kind, key, ref_type, str(ref_id), memo[:200], actor, currency, ts))
    merged = {}
    for a, k in lines:                                  # one balance update per account, debits applied first
        merged[a] = merged.get(a, 0) + k
    for a, k in sorted(merged.items(), key=lambda x: x[1]):
        t.run("INSERT INTO ledger_entries (id, txn_id, account_id, amount_kobo, currency, created) VALUES (?, ?, ?, ?, ?, ?)",
              (db.ordered_id(), tid, a, k, currency, ts))
        # the guard is in the UPDATE itself: two requests can never both spend the same kobo
        _, n = t.execute("UPDATE ledger_accounts SET balance_kobo = balance_kobo + ? WHERE id = ? AND currency = ? "
                         "AND (allow_negative = 1 OR balance_kobo + ? >= 0)", (k, a, currency, k))
        if n != 1:
            raise InsufficientFunds("not enough balance")
    return tid, False


def run_post(kind, builder, key, **kw):
    """Open a transaction, let `builder(t) -> lines` pick the accounts, post it. -> (txn_id, replayed).
    InsufficientFunds rolls everything back."""
    with db.transaction() as t:
        return post(t, kind, builder(t), key, **kw)


# ---- the movements ---------------------------------------------------------------------------------------------
def credit_deposit(t, uid, kobo, deposit_id, provider):
    return post(t, "deposit", [(system_account(t, "external"), -kobo), (user_account(t, uid), kobo)],
                f"deposit:{deposit_id}", "deposit", deposit_id, f"Deposit via {provider}")


def hold_withdrawal(t, uid, kobo, wid):
    return post(t, "withdrawal_hold", [(user_account(t, uid), -kobo), (system_account(t, "withdrawal_hold"), kobo)],
                f"withdrawal-hold:{wid}", "withdrawal", wid, "Withdrawal requested")


def pay_withdrawal(t, kobo, wid, actor=""):
    return post(t, "withdrawal_paid", [(system_account(t, "withdrawal_hold"), -kobo), (system_account(t, "external"), kobo)],
                f"withdrawal-paid:{wid}", "withdrawal", wid, "Withdrawal paid out", actor)


def release_withdrawal(t, uid, kobo, wid, why, actor=""):
    return post(t, "withdrawal_released", [(system_account(t, "withdrawal_hold"), -kobo), (user_account(t, uid), kobo)],
                f"withdrawal-release:{wid}", "withdrawal", wid, f"Withdrawal not paid: {why}"[:200], actor)


def stake_bet(t, uid, kobo, bet_id):
    return post(t, "bet_stake", [(user_account(t, uid), -kobo), (system_account(t, "escrow"), kobo)],
                f"bet-stake:{bet_id}", "bet", bet_id, "Bet placed")


def bet_won(t, uid, stake, payout, bet_id):
    """The stake comes back from escrow; the profit (payout - stake) is paid by the house."""
    return post(t, "bet_win", [(system_account(t, "escrow"), -stake), (system_account(t, "house"), -(payout - stake)),
                               (user_account(t, uid), payout)], f"bet-settle:{bet_id}", "bet", bet_id, "Bet won")


def bet_lost(t, stake, bet_id):
    return post(t, "bet_loss", [(system_account(t, "escrow"), -stake), (system_account(t, "house"), stake)],
                f"bet-settle:{bet_id}", "bet", bet_id, "Bet lost")


def bet_void(t, uid, stake, bet_id, why=""):
    return post(t, "bet_refund", [(system_account(t, "escrow"), -stake), (user_account(t, uid), stake)],
                f"bet-settle:{bet_id}", "bet", bet_id, ("Bet refunded " + why).strip())


def adjust(t, uid, kobo, key, memo, actor):
    """Support/finance correction between the house and a user (positive = user gains). Audited by the caller."""
    if kobo == 0:
        raise LedgerError("zero adjustment")
    return post(t, "adjustment", [(system_account(t, "house"), -kobo), (user_account(t, uid), kobo)],
                key, "adjustment", key, memo, actor)


# ---- reading and checking --------------------------------------------------------------------------------------
def entries_of(uid, limit=100, currency=CURRENCY):
    return db.run("SELECT e.amount_kobo, e.created, e.id, t.kind, t.memo, t.ref_type, t.ref_id FROM ledger_entries e "
                  "JOIN ledger_accounts a ON a.id = e.account_id JOIN ledger_txns t ON t.id = e.txn_id "
                  "WHERE a.kind = 'user' AND a.owner_id = ? AND a.currency = ? ORDER BY e.created DESC, e.id DESC LIMIT ?",
                  (uid, currency, limit))


def reconcile(currency=CURRENCY):
    """The books must balance. -> dict(ok, problems[]): every txn sums to zero, every cached balance equals the sum of its
    entries, and all accounts together sum to zero (money is only ever moved, never created)."""
    problems = []
    for r in db.run("SELECT txn_id, SUM(amount_kobo) AS s FROM ledger_entries WHERE currency = ? GROUP BY txn_id "
                    "HAVING SUM(amount_kobo) <> 0", (currency,)):
        problems.append(f"txn {r['txn_id']} sums to {r['s']}")
    for r in db.run("SELECT a.id, a.kind, a.owner_id, a.balance_kobo, COALESCE(SUM(e.amount_kobo), 0) AS s FROM ledger_accounts a "
                    "LEFT JOIN ledger_entries e ON e.account_id = a.id WHERE a.currency = ? "
                    "GROUP BY a.id, a.kind, a.owner_id, a.balance_kobo", (currency,)):
        if int(r["balance_kobo"]) != int(r["s"]):
            problems.append(f"account {r['kind']}:{r['owner_id']} balance {r['balance_kobo']} != entries {r['s']}")
        if r["kind"] == "user" and int(r["balance_kobo"]) < 0:
            problems.append(f"user account {r['owner_id']} is negative")
    total = int(db.one("SELECT COALESCE(SUM(balance_kobo), 0) AS s FROM ledger_accounts WHERE currency = ?", (currency,))["s"])
    if total != 0:
        problems.append(f"all accounts sum to {total}, not 0")
    return {"ok": not problems, "problems": problems}
