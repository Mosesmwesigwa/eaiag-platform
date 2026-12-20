"""Send email through Brevo's free tier, or write it to a local outbox while sending is off."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path

import httpx

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


class MailError(RuntimeError):
    pass


@dataclass
class Mail:
    to: str
    subject: str
    html: str
    text: str
    headers: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)


class BrevoMailer:
    """Brevo transactional API. The free plan sends 300 emails a day."""

    live = True

    def __init__(self, api_key: str, sender_email: str, sender_name: str, client: httpx.Client | None = None):
        if not api_key:
            raise MailError("Set EAIAG_BREVO_API_KEY (free Brevo account) before sending")
        self.api_key, self.sender = api_key, {"email": sender_email, "name": sender_name}
        self.client = client or httpx.Client(timeout=20)

    def send(self, mail: Mail) -> str:
        payload = {"sender": self.sender, "to": [{"email": mail.to}], "subject": mail.subject,
                   "htmlContent": mail.html, "textContent": mail.text, "headers": mail.headers, "tags": mail.tags}
        r = self.client.post(BREVO_URL, json=payload, headers={"api-key": self.api_key, "accept": "application/json"})
        if r.status_code >= 300:
            raise MailError(f"Brevo {r.status_code}: {r.text[:200]}")
        return str(r.json().get("messageId", ""))


class OutboxMailer:
    """Writes each email as an .eml file, so the owner can read exactly what would be sent."""

    live = False

    def __init__(self, folder: Path, sender_email: str, sender_name: str):
        self.folder, self.sender = folder, f"{sender_name} <{sender_email}>"

    def send(self, mail: Mail) -> str:
        self.folder.mkdir(parents=True, exist_ok=True)
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, mail.to, mail.subject
        for k, v in mail.headers.items():
            msg[k] = v
        msg.set_content(mail.text)
        msg.add_alternative(mail.html, subtype="html")
        message_id = f"<outbox-{uuid.uuid4().hex}@eaiag.local>"
        safe = re.sub(r"[^a-z0-9]+", "-", mail.to.lower())[:60]
        (self.folder / f"{(mail.tags or ['mail'])[0]}-{safe}.eml").write_bytes(bytes(msg))
        return message_id


def get_mailer(settings, client: httpx.Client | None = None):
    if settings.newsletter_sending:
        return BrevoMailer(settings.brevo_api_key, settings.sender_email, settings.sender_name, client)
    return OutboxMailer(settings.email_outbox, settings.sender_email, settings.sender_name)
