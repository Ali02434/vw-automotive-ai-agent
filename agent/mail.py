"""Send stored delta reports as configurable plain-text SMTP messages."""

import os
import smtplib
import sqlite3
import ssl
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid
from pathlib import Path
from string import Template

from dotenv import dotenv_values

from agent.database import utc_now


_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_TEMPLATE = "templates/delta-report.txt"


class MailError(RuntimeError):
    """The report could not be handed to the SMTP server."""


@dataclass(frozen=True)
class MailSettings:
    host: str
    port: int
    security: str
    sender: str
    receivers: tuple[str, ...]
    username: str | None
    password: str | None = field(repr=False)
    subject: str
    template: Template


def _address(value: str) -> str:
    try:
        value.encode("ascii")
        address = Address(addr_spec=value)
        if not address.username or not address.domain:
            raise ValueError
    except (ValueError, HeaderParseError) as exc:
        raise MailError("EMAIL_SENDER und EMAIL_RECEIVERS benötigen gültige E-Mail-Adressen.") from exc
    return address.addr_spec


def load_mail_settings(environment: Mapping[str, str | None] | None = None) -> MailSettings | None:
    """Read SMTP settings. With no recipients configured, mailing is disabled."""
    values = {**dotenv_values(_ROOT / ".env"), **os.environ} if environment is None else environment
    addresses = [item.strip() for item in (values.get("EMAIL_RECEIVERS") or "").split(",") if item.strip()]
    if not addresses:
        return None

    host = (values.get("EMAIL_HOST") or "").strip()
    if not host:
        raise MailError("EMAIL_HOST fehlt.")
    sender = _address((values.get("EMAIL_SENDER") or "").strip())
    receivers = tuple(dict.fromkeys(_address(address) for address in addresses))
    security = (values.get("EMAIL_SECURITY") or "starttls").strip().lower()
    if security not in {"starttls", "ssl", "none"}:
        raise MailError("EMAIL_SECURITY muss starttls, ssl oder none sein.")
    try:
        default_port = {"starttls": 587, "ssl": 465, "none": 25}[security]
        port = int(values.get("EMAIL_PORT") or default_port)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError as exc:
        raise MailError("EMAIL_PORT muss eine Zahl zwischen 1 und 65535 sein.") from exc

    password = values.get("EMAIL_PASSWORD") or None
    username = (values.get("EMAIL_USERNAME") or "").strip() or (sender if password else None)
    if username and (not password or security == "none"):
        raise MailError("SMTP-Anmeldung benötigt ein Passwort und eine TLS-Verbindung.")
    subject = values.get("EMAIL_SUBJECT") or "VW KI-Agent | Delta-Report"
    if "\n" in subject or "\r" in subject:
        raise MailError("EMAIL_SUBJECT muss einzeilig sein.")

    path = _ROOT / (values.get("EMAIL_TEMPLATE") or _DEFAULT_TEMPLATE)
    try:
        template = Template(path.read_text(encoding="utf-8"))
        template.substitute(report="Beispiel", run_id=0)
    except (OSError, ValueError, KeyError) as exc:
        raise MailError("EMAIL_TEMPLATE muss eine UTF-8-Textvorlage mit gültigen Platzhaltern sein.") from exc
    if "report" not in template.get_identifiers():
        raise MailError("Die E-Mail-Vorlage muss den Platzhalter $report enthalten.")

    return MailSettings(host, port, security, sender, receivers, username, password, subject, template)


def _message(settings: MailSettings, run_id: int, body: str) -> EmailMessage:
    message = EmailMessage(policy=SMTP)
    message["From"] = settings.sender
    message["To"] = ", ".join(settings.receivers)
    message["Subject"] = settings.subject
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=settings.sender.rsplit("@", 1)[1])
    message.set_content(settings.template.substitute(report=body, run_id=run_id), cte="quoted-printable")
    return message


def _submit(settings: MailSettings, message: EmailMessage) -> None:
    if settings.security == "ssl":
        smtp = smtplib.SMTP_SSL(settings.host, settings.port, timeout=15, context=ssl.create_default_context())
    else:
        smtp = smtplib.SMTP(settings.host, settings.port, timeout=15)

    try:
        smtp.ehlo_or_helo_if_needed()
        if settings.security == "starttls":
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo_or_helo_if_needed()
        if settings.username:
            smtp.login(settings.username, settings.password)

        code, reply = smtp.mail(settings.sender)
        if code != 250:
            raise smtplib.SMTPSenderRefused(code, reply, settings.sender)
        for receiver in settings.receivers:
            code, reply = smtp.rcpt(receiver)
            if code not in (250, 251, 252):
                # Submit DATA only after the server accepts every envelope recipient.
                raise smtplib.SMTPRecipientsRefused({receiver: (code, reply)})
        code, reply = smtp.data(message.as_bytes())
        if code != 250:
            raise smtplib.SMTPDataError(code, reply)
    finally:
        try:
            smtp.quit()
        except OSError:
            smtp.close()


def send_delta_report(connection: sqlite3.Connection, run_id: int, settings: MailSettings) -> bool:
    """Submit a stored report once. Return False if it was already sent."""
    error = None
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        report = connection.execute(
            "SELECT message_body, delivery_status FROM delta_reports WHERE run_id = ?", (run_id,),
        ).fetchone()
        if report is None:
            raise MailError(f"Für Suchlauf {run_id} liegt kein Delta-Report vor.")
        if report[1] == "sent":
            return False

        try:
            _submit(settings, _message(settings, run_id, report[0]))
        except OSError as exc:
            error = exc
            connection.execute(
                "UPDATE delta_reports SET delivery_status = 'failed', sent_at = NULL WHERE run_id = ?", (run_id,),
            )
        else:
            connection.execute(
                "UPDATE delta_reports SET delivery_status = 'sent', sent_at = ? WHERE run_id = ?", (utc_now(), run_id),
            )

    if error is not None:
        if isinstance(error, smtplib.SMTPRecipientsRefused):
            detail = "Der SMTP-Server hat einen Empfänger abgelehnt."
        elif isinstance(error, smtplib.SMTPResponseException):
            detail = f"Der SMTP-Server meldet Fehlercode {error.smtp_code}."
        else:
            detail = "Die SMTP-Verbindung oder der TLS-Aufbau ist fehlgeschlagen."
        raise MailError(detail) from error
    return True
