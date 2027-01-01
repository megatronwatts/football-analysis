"""Send a plain-text email. Uses the first configured option:

  RESEND_API_KEY (+ MAIL_FROM)                      Resend's HTTPS API. Works on Render's free tier.
  SMTP_HOST, SMTP_USER, SMTP_PASSWORD (+ SMTP_PORT) any SMTP server, e.g. Gmail with an app password.
                                                    Render's free web services block SMTP ports, so use
                                                    this locally or on a paid host.
  DEV_LOG_EMAILS=1                                  no sending: print the message in the server log (local demo).

Returns True if the message was sent or logged, False if nothing is configured.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage

import requests

E = os.environ.get


def ready():
    """True when send() can deliver (or log) a message."""
    return bool(E("RESEND_API_KEY") or E("SMTP_HOST") or E("DEV_LOG_EMAILS") == "1")


def send(to, subject, text):
    sender = E("MAIL_FROM", "FastBet <onboarding@resend.dev>")
    if E("RESEND_API_KEY"):
        r = requests.post("https://api.resend.com/emails", timeout=15,
                          headers={"Authorization": "Bearer " + E("RESEND_API_KEY")},
                          json={"from": sender, "to": [to], "subject": subject, "text": text})
        r.raise_for_status()
        return True
    if E("SMTP_HOST"):
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = E("SMTP_FROM") or E("SMTP_USER") or sender, to, subject
        msg.set_content(text)
        port = int(E("SMTP_PORT", "465"))
        if port == 465:
            with smtplib.SMTP_SSL(E("SMTP_HOST"), port, context=ssl.create_default_context(), timeout=20) as s:
                s.login(E("SMTP_USER", ""), E("SMTP_PASSWORD", ""))
                s.send_message(msg)
        else:
            with smtplib.SMTP(E("SMTP_HOST"), port, timeout=20) as s:
                s.starttls(context=ssl.create_default_context())
                s.login(E("SMTP_USER", ""), E("SMTP_PASSWORD", ""))
                s.send_message(msg)
        return True
    if E("DEV_LOG_EMAILS") == "1":
        for line in (f"to {to}: {subject}", *text.splitlines()):
            if line.strip():
                print("[mail] " + line, flush=True)       # every line marked, so a log filter keeps the link
        return True
    return False
