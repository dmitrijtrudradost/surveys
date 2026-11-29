import smtplib
from email.message import EmailMessage

from flask import current_app


class MailDeliveryError(Exception):
    pass


class TokenNotSent(Exception):
    pass


def deliver(payload: dict) -> None:
    sender = current_app.extensions.get("smtp_sender")
    if sender is not None:
        sender(payload)
        return
    message = EmailMessage()
    message["Subject"] = payload["subject"]
    message["From"] = current_app.config["SMTP_FROM"]
    message["To"] = payload["to"]
    message.set_content(payload["body"])
    try:
        with smtplib.SMTP(
            current_app.config["SMTP_HOST"],
            int(current_app.config["SMTP_PORT"]),
            timeout=10,
        ) as smtp:
            if current_app.config["SMTP_USE_TLS"]:
                smtp.starttls()
            username = current_app.config["SMTP_USERNAME"]
            if username:
                smtp.login(username, current_app.config["SMTP_PASSWORD"])
            smtp.send_message(message)
    except OSError as exc:
        raise MailDeliveryError(type(exc).__name__) from exc
