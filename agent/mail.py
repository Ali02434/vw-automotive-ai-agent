"""Send stored delta reports as SMTP messages with a table, a text version and an Excel attachment."""

import html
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
from agent.excel import report_als_bytes, report_zeilen
from agent.report import EMPTY_REPORT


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


_EXCEL_TYP = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_GRUPPEN = (("neu", "Neu"), ("geändert", "Geändert"))
MAX_ZEILEN = 20  # so viele Produkte pro Gruppe stehen in der Mail, der Rest nur im Excel-Anhang


def _kurz(text, laenge=80):
    """Kürzt lange Texte und hängt … an."""
    text = (text or "").strip()
    if len(text) <= laenge:
        return text
    return text[:laenge - 1].rstrip() + "…"


def _preis(wert):
    """1229.0 wird zu 1.229,00 €. Ohne Preis steht ein Strich da."""
    if not wert:
        return "–"
    try:
        zahl = f"{float(wert):,.2f}"
    except ValueError:
        return f"{wert} €"
    return zahl.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _als_text(body):
    """Lesbare Liste für Mailprogramme ohne HTML."""
    zeilen = report_zeilen(body)
    if not zeilen:
        return EMPTY_REPORT
    teile = []
    for status, titel in _GRUPPEN:
        passende = [zeile for zeile in zeilen if zeile["status"] == status]
        if not passende:
            continue
        teile.append(f"{titel} ({len(passende)}):")
        for zeile in passende[:MAX_ZEILEN]:
            teile.append(f"- {_kurz(zeile['name'])} | {_preis(zeile['preis'])} | {zeile['quelle']}")
            teile.append(f"  {zeile['url']}")
        if len(passende) > MAX_ZEILEN:
            teile.append(f"… und {len(passende) - MAX_ZEILEN} weitere, siehe Excel-Anhang")
        teile.append("")
    teile.append("Alle Felder stehen in der angehängten Excel-Datei.")
    return "\n".join(teile)


def _als_html(body):
    """Tabelle pro Gruppe (neu, geändert) mit den wichtigsten Spalten."""
    zeilen = report_zeilen(body)
    if not zeilen:
        return f"<p>{EMPTY_REPORT}</p>"
    teile = []
    for status, titel in _GRUPPEN:
        passende = [zeile for zeile in zeilen if zeile["status"] == status]
        if not passende:
            continue
        teile.append(f"<h3 style='margin:16px 0 6px 0'>{titel} ({len(passende)})</h3>")
        teile.append("<table cellpadding='6' cellspacing='0' border='1' "
                     "style='border-collapse:collapse;border-color:#d0d7de;font-size:13px'>")
        teile.append("<tr style='background:#1f4e79;color:#ffffff'>"
                     "<th align='left' width='320'>Name</th><th align='right' width='90'>Preis</th>"
                     "<th align='left' width='180'>Shop</th><th align='left' width='130'>Bereich</th>"
                     "<th align='left' width='100'>Link</th></tr>")
        for zeile in passende[:MAX_ZEILEN]:
            teile.append(
                "<tr>"
                f"<td>{html.escape(_kurz(zeile['name']))}</td>"
                f"<td align='right' style='white-space:nowrap'>{html.escape(_preis(zeile['preis']))}</td>"
                f"<td>{html.escape(zeile['quelle'] or '')}</td>"
                f"<td>{html.escape(zeile['bereich'] or '')}</td>"
                f"<td><a href='{html.escape(zeile['url'])}'>Zum Produkt</a></td>"
                "</tr>"
            )
        if len(passende) > MAX_ZEILEN:
            teile.append(f"<tr><td colspan='5' style='color:#57606a'>… und {len(passende) - MAX_ZEILEN} "
                         "weitere, siehe Excel-Anhang</td></tr>")
        teile.append("</table>")
    teile.append("<p style='color:#57606a'>Alle Felder stehen in der angehängten Excel-Datei.</p>")
    return "\n".join(teile)


def _message(settings: MailSettings, run_id: int, body: str) -> EmailMessage:
    message = EmailMessage(policy=SMTP)
    message["From"] = settings.sender
    message["To"] = ", ".join(settings.receivers)
    message["Subject"] = settings.subject
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=settings.sender.rsplit("@", 1)[1])
    message.set_content(settings.template.substitute(report=_als_text(body), run_id=run_id),
                        cte="quoted-printable")

    # HTML-Version: Vorlage als Text, an der Stelle von $report steht die Tabelle
    platzhalter = "@@REPORT@@"
    text = html.escape(settings.template.substitute(report=platzhalter, run_id=run_id))
    text = text.replace("\n", "<br>\n").replace(platzhalter, _als_html(body))
    message.add_alternative(
        f"<html><body style='font-family:Arial,sans-serif;font-size:14px'>{text}</body></html>",
        subtype="html", cte="quoted-printable",
    )

    if report_zeilen(body):
        message.add_attachment(report_als_bytes(body), maintype="application", subtype=_EXCEL_TYP,
                               filename=f"delta-report-lauf-{run_id}.xlsx")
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
