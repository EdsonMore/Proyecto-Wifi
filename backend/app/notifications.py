import smtplib
from email.message import EmailMessage
from typing import Iterable

import httpx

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
