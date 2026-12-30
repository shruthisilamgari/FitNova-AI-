"""Sends email through SMTP when it is configured. Nothing here pretends to have sent a message."""
import logging
import smtplib
from email.message import EmailMessage

from ..config import get_settings

log = logging.getLogger("fitnova.mail")


def send(to: str, subject: str, body: str) -> bool:
    s = get_settings()
    if not s.email_configured:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as server:
            server.starttls()
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("email could not be sent: %s", type(exc).__name__)
        return False
