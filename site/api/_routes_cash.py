"""Real-money (Naira) wallet routes: deposits, withdrawals, limits, KYC, self-exclusion and the payment webhook.

Everything here answers 403 {"code": "cash_disabled"} unless the server runs with CASH_ENABLED=1. Money is integer kobo in
every request and response (fields end in _kobo); the app formats it. Deposits, withdrawals and cash bets need an
Idempotency-Key header: send the same key again after a timeout and you get the same result, never a second charge.
Real money only moves through a payment provider (see _payments.py); the default sandbox provider moves none.
"""
import json
import os
import re
import time

from fastapi import Depends, Header, HTTPException, Request

import _cash as cash
import _ledger as ledger
import _payments as pay
import _security as sec
import _store as db

E = os.environ.get


def fail(e):
    """CashError -> HTTP error the app can read ({"code", "message", ...})."""
    return HTTPException(e.status, {"code": e.code, "message": e.message, **e.extra})


def setup(app, d):
    me = Depends(d.current_user)

    def guarded(fn, *a, **k):
        try:
            return fn(*a, **k)
        except cash.CashError as e:
            raise fail(e)
        except ledger.LedgerError as e:
            raise HTTPException(400, {"code": "ledger", "message": str(e)})
        except pay.PaymentError as e:
            raise HTTPException(503, {"code": "payments_unavailable", "message": str(e)})

    def amount(body, field="amount_kobo"):
        try:
            v = body.get(field)
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError
            return v
        except (ValueError, AttributeError):
            raise HTTPException(400, {"code": "bad_amount", "message": "Amounts are whole kobo (1 naira = 100 kobo)."})

    def throttle(user, what, limit=20, window=3600):
        key = f"cash:{what}:{user['id']}"
        if d.limiter.blocked(key):
            raise HTTPException(429, "too many attempts; wait a while")
        d.limiter.failed(key)

    @app.get("/api/cash/status")
    def cash_status():
        provider = E("PAYMENT_PROVIDER", "sandbox")
        return {"enabled": cash.enabled(), "currency": "NGN", "provider": provider, "sandbox": provider == "sandbox",
                "test_deposits": provider == "sandbox" and E("SANDBOX_AUTOCOMPLETE") == "1",
                "min_deposit_kobo": cash.MIN_DEPOSIT, "max_deposit_kobo": cash.MAX_DEPOSIT,
                "min_withdrawal_kobo": cash.MIN_WITHDRAWAL, "min_stake_kobo": cash.MIN_STAKE, "max_stake_kobo": cash.MAX_STAKE}

    @app.get("/api/cash/wallet")
    def cash_wallet(user=me):
        ex = cash.active_exclusion(user["id"])
        age = cash.age_of(user.get("dob"))
        return {"enabled": cash.enabled(), "currency": "NGN", "balance_kobo": ledger.balance(user["id"]),
                "kyc": cash.kyc_of(user["id"])["status"], "limits": cash.limits_of(user["id"]),
                "excluded_until": ex["until"] if ex else None, "age_confirmed": bool(age is not None and age >= cash.MIN_AGE),
                "withdrawn_kobo": cash.withdrawn_total(user["id"]), "kyc_free_withdrawal_kobo": cash.KYC_FREE_WITHDRAWN}

    @app.put("/api/cash/profile")
    async def cash_profile(request: Request, user=me):
        body = await request.json()
        dob = str(body.get("dob", ""))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob):
            raise HTTPException(400, {"code": "bad_dob", "message": "Enter your date of birth as YYYY-MM-DD."})
        age = cash.age_of(dob)
        if age is None or age < cash.MIN_AGE:
            raise HTTPException(403, {"code": "under_age", "message": "FastBet is for people aged 18 or over."})
        db.run("UPDATE users SET dob = ? WHERE id = ?", (dob, user["id"]))
        return {"ok": True}

    @app.post("/api/cash/deposits")
    async def new_deposit(request: Request, user=me, idempotency_key: str = Header("")):
        body = await request.json()
        throttle(user, "deposit")
        row, replayed = guarded(cash.create_deposit, user["id"], amount(body), idempotency_key)
        return {**cash.deposit_view(row), "replayed": replayed, "transfer": guarded(lambda: pay.get_provider(row["provider"]).transfer_details(row))}

    @app.get("/api/cash/deposits/{dep_id}")
    def one_deposit(dep_id: str, user=me):
        r = db.one("SELECT * FROM deposits WHERE id = ? AND user_id = ?", (dep_id, user["id"]))
        if not r:
            raise HTTPException(404, "no such deposit")
        return cash.deposit_view(r)

    # ---- saved bank accounts ----
    def banks(user):
        return {"items": [cash.bank_view(a) for a in cash.banks_of(user["id"])]}

    @app.get("/api/cash/banks")
    def my_banks(user=me):
        return banks(user)

    @app.post("/api/cash/banks")
    async def new_bank(request: Request, user=me):
        body = await request.json()
        throttle(user, "bank")
        guarded(cash.add_bank, user["id"], str(body.get("bank_code", "")), str(body.get("bank_name", "")), str(body.get("account_number", "")),
                str(body.get("account_name", "")), bool(body.get("default")))
        return banks(user)

    @app.put("/api/cash/banks/{bank_id}/default")
    def set_default_bank(bank_id: str, user=me):
        guarded(cash.default_bank, user["id"], bank_id)
        return banks(user)

    @app.delete("/api/cash/banks/{bank_id}")
    def delete_bank(bank_id: str, user=me):
        guarded(cash.remove_bank, user["id"], bank_id)
        return banks(user)

    @app.get("/api/cash/deposits")
    def my_deposits(user=me):
        return {"items": [cash.deposit_view(r) for r in db.run(
            "SELECT * FROM deposits WHERE user_id = ? ORDER BY created DESC, id DESC LIMIT 100", (user["id"],))]}

    @app.post("/api/cash/withdrawals")
    async def new_withdrawal(request: Request, user=me, idempotency_key: str = Header("")):
        body = await request.json()
        throttle(user, "withdraw")
        if body.get("bank_id"):                                     # a saved account: its number never goes back to the browser
            a = guarded(cash.own_bank, user["id"], str(body["bank_id"]))
            body = {**body, "bank_code": a["bank_code"], "bank_name": a["bank_name"], "account_name": a["account_name"],
                    "account_number": sec.unseal(a["account_ref"], cash.data_key())}
        row, replayed = guarded(cash.request_withdrawal, user["id"], amount(body), str(body.get("bank_code", "")),
                                str(body.get("bank_name", "")), str(body.get("account_number", "")),
                                str(body.get("account_name", "")), idempotency_key)
        return {**cash.withdrawal_view(row), "replayed": replayed, "balance_kobo": ledger.balance(user["id"])}

    @app.get("/api/cash/withdrawals")
    def my_withdrawals(user=me):
        return {"items": [cash.withdrawal_view(r) for r in db.run(
            "SELECT * FROM withdrawals WHERE user_id = ? ORDER BY created DESC, id DESC LIMIT 100", (user["id"],))]}

    @app.get("/api/cash/transactions")
    def my_transactions(limit: int = 100, user=me):
        rows = ledger.entries_of(user["id"], min(max(limit, 1), 300))
        return {"balance_kobo": ledger.balance(user["id"]), "currency": "NGN",
                "items": [{"id": r["id"], "kind": r["kind"], "memo": r["memo"], "amount_kobo": int(r["amount_kobo"]),
                           "created": r["created"], "ref": r["ref_id"]} for r in rows]}

    @app.put("/api/cash/limits")
    async def put_limits(request: Request, user=me):
        body = await request.json()

        def val(k):
            v = body.get(k)
            return None if v is None else amount(body, k)
        return guarded(cash.set_limits, user["id"], val("daily_deposit_kobo"), val("weekly_deposit_kobo"), val("daily_stake_kobo"))

    @app.post("/api/cash/self-exclude")
    async def self_exclude(request: Request, user=me):
        body = await request.json()
        try:
            days = int(body.get("days"))
        except (TypeError, ValueError):
            raise HTTPException(400, {"code": "bad_period", "message": "Choose how long a break you want."})
        until = guarded(cash.self_exclude, user["id"], days, str(body.get("reason", "")))
        return {"until": until}

    @app.post("/api/cash/kyc")
    async def submit_kyc(request: Request, user=me):
        body = await request.json()
        throttle(user, "kyc", 10)
        row = guarded(cash.kyc_submit, user["id"], str(body.get("full_name", "")), str(body.get("dob", "")),
                      str(body.get("id_type", "")), str(body.get("id_number", "")), str(body.get("doc_ref", "")))
        return {"status": row["status"]}

    # ---- provider webhook: no login, the signature is the credential --------------------------------------------
    @app.post("/api/webhooks/payments/{provider}")
    async def payment_webhook(provider: str, request: Request):
        raw = await request.body()
        try:
            prov = pay.get_provider(provider)
            ev = prov.verify_webhook({k.lower(): v for k, v in request.headers.items()}, raw)
        except pay.BadWebhook:
            raise HTTPException(400, "bad webhook")
        except pay.PaymentError as e:
            raise HTTPException(503, str(e))
        return {"ok": True, "outcome": cash.apply_event(prov.name, ev)}

    # ---- sandbox only: finish a deposit without a real payment page -----------------------------------------------
    @app.post("/api/cash/sandbox/complete-deposit")
    async def sandbox_complete(request: Request, user=me):
        if E("PAYMENT_PROVIDER", "sandbox") != "sandbox" or E("SANDBOX_AUTOCOMPLETE") != "1":
            raise HTTPException(404, "not found")
        body = await request.json()
        dep = db.one("SELECT * FROM deposits WHERE id = ? AND user_id = ?", (str(body.get("deposit_id", "")), user["id"]))
        if not dep:
            raise HTTPException(404, "no such deposit")
        prov = pay.get_provider("sandbox")
        ev = {"event_id": f"sbx-{dep['id']}-{int(time.time() * 1000)}", "type": "deposit.succeeded",
              "provider_ref": dep["provider_ref"], "amount_kobo": int(dep["amount_kobo"]), "currency": "NGN"}
        return {"outcome": cash.apply_event("sandbox", ev)}
