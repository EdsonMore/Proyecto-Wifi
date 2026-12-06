import smtplib
from email.message import EmailMessage
from typing import Iterable

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AlertEvent, NotificationChannel

ALERT_NAMES = {
    "unknown_devices": "Equipo desconocido conectado",
    "critical_device": "Equipo crítico presente",
    "internet_down": "Internet sin conexión",
    "site_offline": "Sede sin señal",
}


def compute_transitions(previous: dict, current: dict) -> list[tuple[str, str]]:
    before = set(previous.get("alerts", []))
    after = set(current.get("alerts", []))
    events = [("raised", alert) for alert in sorted(after - before)]
    events += [("resolved", alert) for alert in sorted(before - after)]
    return events


def format_message(site_name: str, transition: str, alert: str) -> str:
    verb = "Nueva alerta" if transition == "raised" else "Alerta resuelta"
    return f"{verb} en {site_name}: {ALERT_NAMES.get(alert, alert)}"


def send_webhook(url: str, text: str, client: httpx.Client | None = None) -> None:
    http = client or httpx
    response = http.post(url, json={"text": text}, timeout=10)
    response.raise_for_status()


def send_telegram(bot_token: str, chat_id: str, text: str, client: httpx.Client | None = None) -> None:
    http = client or httpx
    response = http.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=10,
    )
    response.raise_for_status()


def send_whatsapp(phone_number_id: str, access_token: str, to: str, text: str, client: httpx.Client | None = None) -> None:
    http = client or httpx
    response = http.post(
        f"https://graph.facebook.com/v20.0/{phone_number_id}/messages",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
        timeout=10,
    )
    response.raise_for_status()


def dispatch_alert(db: Session, site_name: str, transition: str, alert: str, site_id: str | None = None) -> None:
    text = format_message(site_name, transition, alert)
    if site_id is not None:
        db.add(AlertEvent(site_id=site_id, site_name=site_name, transition=transition, alert=alert))
    for channel in db.scalars(select(NotificationChannel).where(NotificationChannel.enabled.is_(True))):
        try:
            send_channel(channel, text)
        except Exception:
            continue


def send_channel(channel: NotificationChannel, text: str) -> None:
    if channel.kind == "webhook":
        send_webhook(channel.target, text)
    elif channel.kind == "telegram":
        bot_token, chat_id = channel.target.split("|", 1)
        send_telegram(bot_token, chat_id, text)
    elif channel.kind == "whatsapp":
        phone_number_id, access_token, to = channel.target.split("|", 2)
        send_whatsapp(phone_number_id, access_token, to, text)
    elif channel.kind == "email":
        host, port, username, password, sender, recipients = channel.target.split("|", 5)
        send_email(host, int(port), username or None, password or None, sender, recipients.split(","), "Alerta de continuidad", text)


def send_email(host: str, port: int, username: str | None, password: str | None, sender: str, recipients: Iterable[str], subject: str, text: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message.set_content(text)
    with smtplib.SMTP(host, port, timeout=10) as smtp:
        smtp.starttls()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(message)
