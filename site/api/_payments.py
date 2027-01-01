"""Payment provider interface for Naira deposits and withdrawals, plus a sandbox that moves no real money.

A provider turns "collect N kobo from this user" and "pay N kobo to this bank account" into calls to a payment company,
and tells us the outcome by signed webhook. To plug a real Nigerian provider in, write a class with the same four methods
(see PaystackProvider below for the shape), register it in PROVIDERS and set PAYMENT_PROVIDER plus the provider's keys in the
server's environment. No key is read, stored or committed anywhere in this repository, and the default is the sandbox.

    create_deposit(deposit)  -> {"provider_ref", "checkout_url"}   start a card/bank/transfer payment the user completes
    verify_webhook(headers, raw_body) -> event dict, or raises BadWebhook    check the signature, parse the payload
    payout(withdrawal)       -> {"provider_ref"}                   send money to the user's bank account
    event dict: {"event_id", "type": "deposit.succeeded|deposit.failed|payout.succeeded|payout.failed",
                 "provider_ref", "amount_kobo", "currency"}

Whatever the provider says, the API re-checks the amount and currency against its own deposit/withdrawal row before the ledger
moves, and handles each event_id once.
"""
import hashlib
import hmac
import json
import os
import secrets

E = os.environ.get


class PaymentError(Exception):
    pass


class BadWebhook(PaymentError):
    pass


class NotConfigured(PaymentError):
    pass


class SandboxProvider:
    """Pretend provider for development and tests. Webhooks are signed with PAYMENT_WEBHOOK_SECRET
    (HMAC-SHA256 of the raw body in the X-Sandbox-Signature header), the same way a real provider signs them."""
    name = "sandbox"

    def __init__(self):
        self.secret = E("PAYMENT_WEBHOOK_SECRET", "")

    def create_deposit(self, deposit):
        ref = "sbx_dep_" + secrets.token_hex(8)
        base = E("WEB_URL", "http://localhost:3001").rstrip("/")
        return {"provider_ref": ref, "checkout_url": f"{base}/sandbox-pay?ref={ref}"}

    def transfer_details(self, deposit):
        """The account the bettor sends the money to. This one is made up: there is nothing to pay into in the sandbox."""
        return {"bank_name": "Test Bank (no real money)", "account_number": "0000000000", "account_name": "FastBet Test", "reference": deposit["provider_ref"][-8:].upper()}

    def sign(self, raw):
        return hmac.new(self.secret.encode(), raw, hashlib.sha256).hexdigest()

    def verify_webhook(self, headers, raw):
        if not self.secret:
            raise NotConfigured("PAYMENT_WEBHOOK_SECRET is not set")
        got = headers.get("x-sandbox-signature", "")
        if not hmac.compare_digest(got, self.sign(raw)):
            raise BadWebhook("bad signature")
        try:
            ev = json.loads(raw)
            return {"event_id": str(ev["event_id"]), "type": str(ev["type"]), "provider_ref": str(ev["provider_ref"]),
                    "amount_kobo": int(ev["amount_kobo"]), "currency": str(ev.get("currency", "NGN"))}
        except (ValueError, KeyError, TypeError):
            raise BadWebhook("malformed event")

    def payout(self, withdrawal):
        return {"provider_ref": "sbx_out_" + secrets.token_hex(8)}


class PaystackProvider:
    """Shape of a real integration (not implemented: needs PAYSTACK_SECRET_KEY, which must only ever live in the server
    environment). create_deposit -> POST /transaction/initialize with the amount in kobo; verify_webhook -> HMAC-SHA512 of
    the raw body with the secret key, compared with the x-paystack-signature header; payout -> /transfer after creating a
    transfer recipient from the bank code + account number."""
    name = "paystack"

    def _no(self, *a, **k):
        raise NotConfigured("the Paystack provider is not implemented in this build")

    create_deposit = verify_webhook = payout = transfer_details = _no


PROVIDERS = {"sandbox": SandboxProvider, "paystack": PaystackProvider}


def get_provider(name=None):
    name = (name or E("PAYMENT_PROVIDER", "sandbox")).lower()
    if name not in PROVIDERS:
        raise NotConfigured("unknown payment provider " + name)
    return PROVIDERS[name]()
