"""Sends account emails (password reset). Works with any one of these, checked in order:

- Brevo (free: 300 emails/day, verify a single sender address, no domain needed):
  SENSEI_BREVO_API_KEY and SENSEI_MAIL_FROM
- Resend (free: 100 emails/day; needs a verified domain to email other people):
  SENSEI_RESEND_API_KEY and SENSEI_MAIL_FROM
- SMTP (e.g. a Gmail app password; Render's free tier blocks SMTP ports, so prefer an API above):
  SENSEI_SMTP_HOST, SENSEI_SMTP_PORT (587), SENSEI_SMTP_USER, SENSEI_SMTP_PASSWORD, SENSEI_MAIL_FROM
"""

import os
import smtplib
import ssl
from email.message import EmailMessage

import requests

from app.utils.logger import get_logger

logger = get_logger(__name__)


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def sender() -> str:
    return _env("SENSEI_MAIL_FROM") or _env("SENSEI_SMTP_USER")


def provider() -> str:
    if _env("SENSEI_BREVO_API_KEY") and sender():
        return "brevo"
    if _env("SENSEI_RESEND_API_KEY") and sender():
        return "resend"
    if _env("SENSEI_SMTP_HOST") and sender():
        return "smtp"
    return ""


def configured() -> bool:
    return bool(provider())


def send(to: str, subject: str, text: str, html: str) -> None:
    """Raises on failure; callers log it (the user is never told whether an email exists)."""
    kind = provider()
    from_addr = sender()
    if kind == "brevo":
        resp = requests.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": _env("SENSEI_BREVO_API_KEY"), "accept": "application/json"},
            json={"sender": {"email": from_addr, "name": "Sensei"}, "to": [{"email": to}],
                  "subject": subject, "textContent": text, "htmlContent": html},
            timeout=20,
        )
        resp.raise_for_status()
    elif kind == "resend":
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {_env('SENSEI_RESEND_API_KEY')}"},
            json={"from": f"Sensei <{from_addr}>", "to": [to], "subject": subject, "text": text, "html": html},
            timeout=20,
        )
        resp.raise_for_status()
    elif kind == "smtp":
        msg = EmailMessage()
        msg["From"] = f"Sensei <{from_addr}>"
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        port = int(_env("SENSEI_SMTP_PORT") or 587)
        context = ssl.create_default_context()
        if port == 465:
            server = smtplib.SMTP_SSL(_env("SENSEI_SMTP_HOST"), port, timeout=20, context=context)
        else:
            server = smtplib.SMTP(_env("SENSEI_SMTP_HOST"), port, timeout=20)
            server.starttls(context=context)
        with server:
            if _env("SENSEI_SMTP_USER"):
                server.login(_env("SENSEI_SMTP_USER"), _env("SENSEI_SMTP_PASSWORD"))
            server.send_message(msg)
    else:
        raise RuntimeError("No email service is configured")
