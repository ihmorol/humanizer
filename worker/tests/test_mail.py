import re
import smtplib
from datetime import datetime, timedelta, timezone
from email import message_from_bytes, policy

import pytest

from worker import ROOT, mail

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
CFG = {"operator_email": "owner@example.com", "site_url": "https://example.com/", "mail_from": "Humanizer <hi@example.com>",
       "smtp_user": "hi@example.com", "mail_dir": "", "retention_days": 14}
ID = "a1b2c3d4-0000-4000-8000-000000000001"


def order(**kw):
    return {"id": ID, "email": "customer@example.com", "status": "awaiting_payment", "trx_id": "9AB3CD45EF",
            "price_bdt": 1500, "refund_bdt": None, "filename": "Secret merger plan.docx", "created_at": "2026-12-23T10:00:00+00:00",
            "fail_reason": "S3: Northwind is new", **kw}


class DB:
    def __init__(self, kind, row=None, **kw):
        self.row = row
        self.notices = [{"id": 1, "kind": kind, "order_id": ID if row else None, "detail": None, "tries": 0,
                         "created_at": (NOW - timedelta(minutes=2)).isoformat(), "closed_at": None, "result": None, **kw}]

    def open_notices(self):
        return [dict(n) for n in self.notices if not n["closed_at"]]

    def orders(self, **f):
        return [self.row] if self.row and self.row["id"] == f["id"] else []

    def update_notice(self, nid, values):
        self.notices[nid - 1].update(values)


def run(db, send=None):
    sent = []
    count = mail.run(db, CFG, send or sent.append, now=NOW, log=lambda m: None)
    return sent, count


CUSTOMER = {"payment_confirmed": order(status="paid"), "payment_rejected": order(trx_id=None),
            "delivered": order(status="delivered"), "corrected": order(status="delivered"), "refunded": order(status="refunded", refund_bdt=1500)}
OPERATOR = {"payment_to_check": order(), "ready_for_review": order(status="review"), "order_failed": order(status="failed"),
            "stealthwriter_stopped": order(status="processing"), "engines_paused": order(status="processing"),
            "order_stuck": order(status="processing"),
            "budget_spent": order(status="processing"), "no_engine": None, "files_not_deleted": None}


@pytest.mark.parametrize("kind", [*CUSTOMER, *OPERATOR])
def test_each_notice_goes_to_the_right_person_with_a_link(kind):
    db = DB(kind, CUSTOMER.get(kind) or OPERATOR.get(kind))
    sent, count = run(db)
    assert count == 1
    msg = sent[0]
    body = msg.get_content()
    if kind in CUSTOMER:
        assert msg["To"] == "customer@example.com"
        assert f"https://example.com/orders/{ID}" in body and "/admin" not in body
    else:
        assert msg["To"] == "owner@example.com"
        assert "https://example.com/admin" in body
    if db.row:
        assert "A1B2C3D4" in msg["Subject"] + body
    assert msg["From"] == "Humanizer <hi@example.com>"
    assert db.notices[0]["result"] == "sent" and db.notices[0]["closed_at"] == NOW.isoformat()


@pytest.mark.parametrize("kind", [*CUSTOMER, *OPERATOR])
def test_no_email_holds_anything_from_the_document(kind):
    """The file name and the failure reason can name words of the document (G2.2)."""
    sent, _ = run(DB(kind, CUSTOMER.get(kind) or OPERATOR.get(kind)))
    text = sent[0].as_string()
    assert "merger" not in text and "Northwind" not in text


def test_every_kind_the_database_allows_has_a_message():
    sql = "\n".join(f.read_text(encoding="utf-8") for f in sorted((ROOT / "web" / "supabase" / "migrations").glob("*.sql")))
    kinds = [k for k in re.findall(r"check \(kind in \((.+?)\)\)", sql, re.S) if "payment_to_check" in k][-1]  # the last word
    assert set(mail.MESSAGES) == set(re.findall(r"'(\w+)'", kinds)) == set(CUSTOMER) | set(OPERATOR)


def test_the_workers_reason_reaches_the_operator():
    sent, _ = run(DB("stealthwriter_stopped", order(status="processing"), detail="StealthWriter needs a login"))
    assert "StealthWriter needs a login" in sent[0].get_content()


def test_amounts_and_the_deletion_date():
    assert "1,500" in run(DB("refunded", CUSTOMER["refunded"]))[0][0].get_content()
    assert "6 January 2027" in run(DB("delivered", CUSTOMER["delivered"]))[0][0].get_content()


def test_an_old_notice_is_closed_unsent():
    db = DB("delivered", CUSTOMER["delivered"], created_at=(NOW - timedelta(hours=49)).isoformat())
    assert run(db) == ([], 0)
    assert db.notices[0]["result"] == "not sent: older than 48 hours"


@pytest.mark.parametrize("kind,row", [
    ("payment_to_check", order(status="paid")), ("ready_for_review", order(status="delivered")),
    ("order_failed", order(status="paid"))])
def test_work_the_operator_already_did_is_not_announced(kind, row):
    db = DB(kind, row)
    assert run(db) == ([], 0)
    assert db.notices[0]["result"] == "not sent: already done"


def test_a_refused_address_stops_after_five_tries():
    db = DB("delivered", CUSTOMER["delivered"])

    def refuse(msg):
        raise smtplib.SMTPRecipientsRefused({"customer@example.com": (550, b"no such user")})

    for n in range(1, 5):
        run(db, refuse)
        assert (db.notices[0]["tries"], db.notices[0]["closed_at"]) == (n, None)
    run(db, refuse)
    assert db.notices[0]["result"] == "not sent: SMTPRecipientsRefused, 5 tries"
    assert db.notices[0]["closed_at"]


@pytest.mark.parametrize("err", [
    smtplib.SMTPDataError(451, b"4.3.0 Mail server temporarily rejected message"),
    smtplib.SMTPSenderRefused(452, b"4.5.3 try again later", "hi@example.com"),
    smtplib.SMTPRecipientsRefused({"customer@example.com": (450, b"4.2.1 try again later")}),
    smtplib.SMTPDataError(550, b"5.4.5 Daily user sending limit exceeded")])
def test_try_again_later_does_not_lose_the_email(err):
    db = DB("delivered", CUSTOMER["delivered"])

    def busy(msg):
        raise err

    for _ in range(8):
        assert run(db, busy)[1] == 0
    assert (db.notices[0]["tries"], db.notices[0]["closed_at"]) == (0, None)
    assert run(db)[1] == 1  # the first pass after it


def test_one_email_that_cannot_be_sent_does_not_hold_the_others():
    db = DB("delivered", CUSTOMER["delivered"])
    db.notices.append({**db.notices[0], "id": 2, "kind": "refunded"})
    sent = []

    def odd(msg):
        if "Refund" not in msg["Subject"]:
            raise smtplib.SMTPNotSupportedError("SMTPUTF8 not supported by server")
        sent.append(msg)

    assert run(db, odd)[1] == 1 and len(sent) == 1
    assert (db.notices[0]["tries"], db.notices[0]["closed_at"]) == (1, None) and db.notices[1]["result"] == "sent"


def test_a_lost_connection_keeps_the_notice_open():
    db = DB("delivered", CUSTOMER["delivered"])

    def drop(msg):
        raise smtplib.SMTPServerDisconnected("gone")

    with pytest.raises(smtplib.SMTPServerDisconnected):
        run(db, drop)
    assert (db.notices[0]["tries"], db.notices[0]["closed_at"]) == (0, None)


def config(tmp_path, **kw):
    values = {"supabase_url": "https://x.supabase.co", "operator_email": "owner@example.com", "site_url": "https://example.com", **kw}
    f = tmp_path / "c.toml"
    f.write_text("\n".join(f'{k} = "{v}"' for k, v in values.items()), encoding="utf-8")
    return ["--config", str(f)]


@pytest.fixture
def db(monkeypatch):
    fake = DB("delivered", CUSTOMER["delivered"], created_at=datetime.now(timezone.utc).isoformat())
    monkeypatch.setattr(mail, "Supabase", lambda url, key: fake)
    monkeypatch.setattr(mail, "LOCK_PORT", 0)
    monkeypatch.setattr(mail, "read_secret", lambda cfg, *a: "secret")
    return fake


def test_mail_dir_writes_files_instead_of_sending(tmp_path, db, monkeypatch):
    monkeypatch.setattr(mail.smtplib, "SMTP", lambda *a, **k: pytest.fail("connected"))
    assert mail.main(config(tmp_path, mail_dir=(tmp_path / "out").as_posix())) == 0
    [file] = (tmp_path / "out").glob("*.eml")
    msg = message_from_bytes(file.read_bytes(), policy=policy.default)
    assert msg["To"] == "customer@example.com" and "ready" in msg["Subject"]


def test_without_a_mail_account_it_says_so(tmp_path, db, capsys):
    assert mail.main(config(tmp_path)) == 0
    assert "not set up" in capsys.readouterr().out
    assert db.notices[0]["closed_at"] is None


class FakeSMTP:
    log, fail = [], None

    def __init__(self, host, port, timeout):
        self.log.append((host, port))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def starttls(self, context):
        assert context.verify_mode.name == "CERT_REQUIRED"
        self.log.append("tls")

    def login(self, user, password):
        if self.fail:
            raise self.fail
        self.log.append((user, password))

    def send_message(self, msg):
        self.log.append(msg["To"])


def test_it_logs_in_over_tls_and_sends(tmp_path, db, monkeypatch):
    monkeypatch.setattr(FakeSMTP, "log", [])
    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    assert mail.main(config(tmp_path, smtp_user="hi@example.com")) == 0
    assert FakeSMTP.log == [("smtp.gmail.com", 587), "tls", ("hi@example.com", "secret"), "customer@example.com"]
    assert db.notices[0]["result"] == "sent"


def test_a_failed_login_closes_nothing_and_prints_no_secret(tmp_path, db, monkeypatch, capsys):
    monkeypatch.setattr(FakeSMTP, "fail", smtplib.SMTPAuthenticationError(535, b"bad credentials"))
    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    assert mail.main(config(tmp_path, smtp_user="hi@example.com")) == 1
    assert db.notices[0]["closed_at"] is None
    out = capsys.readouterr().out
    assert "SMTPAuthenticationError" in out and "secret" not in out


def test_nothing_to_send_opens_no_connection(tmp_path, db, monkeypatch):
    db.notices[0]["closed_at"] = "x"
    monkeypatch.setattr(mail.smtplib, "SMTP", lambda *a, **k: pytest.fail("connected"))
    assert mail.main(config(tmp_path, smtp_user="hi@example.com")) == 0


def test_the_operator_address_and_the_site_are_required(tmp_path, db):
    with pytest.raises(SystemExit, match="operator_email"):
        mail.main(config(tmp_path, smtp_user="hi@example.com", operator_email=""))
    with pytest.raises(SystemExit, match="site_url"):
        mail.main(config(tmp_path, smtp_user="hi@example.com", site_url=""))


def test_the_email_about_a_missing_engine_names_the_command_that_helps():
    sent, _ = run(DB("no_engine"))
    assert "python3 -m worker.golive" in sent[0].get_content()
