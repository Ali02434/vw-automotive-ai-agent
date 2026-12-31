from contextlib import closing
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock

import pytest

import main
from agent import database, mail, report


@pytest.fixture
def settings():
    return {
        "EMAIL_HOST": "smtp.example",
        "EMAIL_SENDER": "agent@example.com",
        "EMAIL_RECEIVERS": "report@example.com, pruefung@example.com",
        "EMAIL_PASSWORD": "test-secret",
    }


@pytest.fixture
def connection(tmp_path):
    with closing(database.connect(tmp_path / "products.db")) as conn:
        database.init_db(conn)
        yield conn


@pytest.fixture
def smtp(monkeypatch):
    client = Mock()
    client.mail.return_value = (250, b"accepted")
    client.rcpt.return_value = (250, b"accepted")
    client.data.return_value = (250, b"queued")
    monkeypatch.setattr(mail.smtplib, "SMTP", Mock(return_value=client))
    return client


def _stored_report(connection):
    run_id = report.start_search_run(connection)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        for kind, name in [("new", "Neu: Ambientelicht"), ("changed", "Geändert: Auspuff")]:
            product = database.save_product({"url": f"https://test.example/{kind}", "name": name}, connection)
            report.record_product_change(connection, run_id, product, kind)
    return run_id, report.finish_search_run(connection, run_id)


def test_sends_table_text_and_excel_with_configured_template_once(connection, settings, smtp, tmp_path):
    template = tmp_path / "vorlage.txt"
    template.write_text("Hallo Team,\nSuchlauf $run_id\n\n$report\n\nViele Grüße\n", encoding="utf-8")
    mail_settings = mail.load_mail_settings({**settings, "EMAIL_SUBJECT": "VW – Tagesübersicht",
                                            "EMAIL_TEMPLATE": str(template)})
    run_id, body = _stored_report(connection)

    assert mail.send_delta_report(connection, run_id, mail_settings) is True
    assert mail.send_delta_report(connection, run_id, mail_settings) is False

    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with("agent@example.com", "test-secret")
    smtp.data.assert_called_once()
    message = BytesParser(policy=policy.default).parsebytes(smtp.data.call_args.args[0])
    assert message["Subject"] == "VW – Tagesübersicht"
    assert str(message["To"]) == "report@example.com, pruefung@example.com"
    assert message.get_content_type() == "multipart/mixed"
    text = message.get_body(preferencelist=("plain",)).get_content().replace("\r\n", "\n")
    assert f"Hallo Team,\nSuchlauf {run_id}" in text
    assert "Neu (1):\n- Neu: Ambientelicht" in text
    assert "Geändert (1):\n- Geändert: Auspuff" in text
    assert "https://test.example/new" in text
    html_text = message.get_body(preferencelist=("html",)).get_content()
    assert "<table" in html_text and "Neu: Ambientelicht" in html_text
    assert "href='https://test.example/changed'" in html_text
    anhaenge = list(message.iter_attachments())
    assert [anhang.get_filename() for anhang in anhaenge] == [f"delta-report-lauf-{run_id}.xlsx"]
    status = connection.execute("SELECT message_body, delivery_status, sent_at FROM delta_reports").fetchone()
    assert status["message_body"] == body
    assert status["delivery_status"] == "sent"
    assert status["sent_at"]


def test_rejected_recipient_prevents_submission_and_report_can_be_retried(connection, settings, smtp):
    mail_settings = mail.load_mail_settings(settings)
    run_id, body = _stored_report(connection)
    smtp.rcpt.side_effect = [(250, b"accepted"), (550, b"refused")]

    with pytest.raises(mail.MailError, match="Empfänger abgelehnt"):
        mail.send_delta_report(connection, run_id, mail_settings)

    smtp.data.assert_not_called()
    row = connection.execute("SELECT message_body, delivery_status, sent_at FROM delta_reports").fetchone()
    assert tuple(row) == (body, "failed", None)
    assert connection.execute("SELECT status FROM search_runs").fetchone()[0] == "succeeded"

    smtp.rcpt.side_effect = None
    assert mail.send_delta_report(connection, run_id, mail_settings) is True
    smtp.data.assert_called_once()


def test_mail_settings_require_valid_address_and_report_placeholder(settings, tmp_path):
    assert mail.load_mail_settings({}) is None
    with pytest.raises(mail.MailError, match="gültige E-Mail-Adressen"):
        mail.load_mail_settings({**settings, "EMAIL_SENDER": "kein-absender"})
    with pytest.raises(mail.MailError, match="TLS-Verbindung"):
        mail.load_mail_settings({**settings, "EMAIL_SECURITY": "none"})

    template = tmp_path / "ohne-report.txt"
    template.write_text("Hallo Team!", encoding="utf-8")
    with pytest.raises(mail.MailError, match=r"\$report"):
        mail.load_mail_settings({**settings, "EMAIL_TEMPLATE": str(template)})


def test_cli_can_retry_failed_delivery_without_new_search(monkeypatch, tmp_path, smtp, settings, capsys):
    path = tmp_path / "cli.db"
    config = {"database": {"path": str(path)}, "shop_source": "config", "shops": [],
              "report_folder": str(tmp_path / "reports")}
    monkeypatch.setattr(main, "loadconfig", lambda: config)
    monkeypatch.setattr(main, "load_mail_settings", lambda: mail.load_mail_settings(settings))
    smtp.data.return_value = (451, b"try again later")

    assert main.main([]) == 1
    assert "--send-report 1" in capsys.readouterr().err

    smtp.data.return_value = (250, b"queued")
    assert main.main(["--send-report", "1"]) == 0
    with closing(database.connect(path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM search_runs").fetchone()[0] == 1
        assert connection.execute("SELECT delivery_status FROM delta_reports").fetchone()[0] == "sent"


def test_long_names_are_shortened_and_empty_report_has_no_attachment(settings):
    mail_settings = mail.load_mail_settings(settings)
    langer_name = "Sehr langer Produktname " * 10
    body = ("status,name,beschreibung,preis,url,bereich,kategorie,modifikation,legalitaet,quelle,quellentyp,tags\n"
            f"neu,{langer_name},,1229.0,https://shop.example/a,Exterieur,,,,shop.example,Shop,\n")
    message = mail._message(mail_settings, 3, body)
    text = message.get_body(preferencelist=("plain",)).get_content()
    assert "…" in text and langer_name not in text
    assert "1.229,00 €" in text

    leer = mail._message(mail_settings, 4, report.EMPTY_REPORT)
    assert list(leer.iter_attachments()) == []
    assert report.EMPTY_REPORT in leer.get_body(preferencelist=("plain",)).get_content()


def test_mail_shows_at_most_max_rows_per_group(settings):
    mail_settings = mail.load_mail_settings(settings)
    kopf = "status,name,beschreibung,preis,url,bereich,kategorie,modifikation,legalitaet,quelle,quellentyp,tags\n"
    zeilen = "".join(f"neu,Produkt {i},,10,https://shop.example/{i},,,,,shop.example,Shop,\n" for i in range(25))
    message = mail._message(mail_settings, 5, kopf + zeilen)
    text = message.get_body(preferencelist=("plain",)).get_content()
    assert "Neu (25):" in text
    assert "Produkt 19" in text and "Produkt 20" not in text
    assert "… und 5 weitere, siehe Excel-Anhang" in text
    html_text = message.get_body(preferencelist=("html",)).get_content()
    assert "Produkt 20" not in html_text and "und 5 weitere" in html_text
