"""Send the emails that wait in the notices table: to the operator (a payment to check, a
result to review, a worker that stopped) and to the customer (paid, delivered, refunded).

    python -m worker.mail            one pass; worker/schedule.py runs it every 5 minutes

The database adds a notice when an order changes (the order_changed trigger) and the worker
adds one when it stops. An email holds an order code, a status, an amount and a link. It
never holds a file name, a failure reason or anything else from the document (G2.2).
"""
import argparse
import re
import smtplib
import socket
import ssl
import sys
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from worker import load_config, read_secret
from worker.supa import Supabase, SupaError

LOCK_PORT = 8766  # one mail pass at a time, but never behind a long worker pass
TOO_OLD = timedelta(hours=48)
MAX_TRIES = 5
DHAKA = timezone(timedelta(hours=6))

CUSTOMER, OPERATOR = "customer", "operator"
MESSAGES = {
    "payment_confirmed": (CUSTOMER, "Payment received for order {code}",
                          "We confirmed your payment, and your document is in the queue. We deliver within 24 hours."),
    "payment_rejected": (CUSTOMER, "We couldn't find the payment for order {code}",
                         "Please check the TrxID in your bKash message and enter it again on your order page. "
                         "Your order stays open while you do."),
    "delivered": (CUSTOMER, "Your document is ready: order {code}",
                  "A person on our side checked the result, and you can download it now. Read it through before you "
                  "use it.\n\nWe delete your files on {deleted_on}, so download the result before then."),
    "corrected": (CUSTOMER, "A corrected document: order {code}",
                  "We corrected your document, and the new version is on your order page. It replaces the earlier one."
                  "\n\nWe delete your files on {deleted_on}, so download it before then."),
    "refunded": (CUSTOMER, "Refund for order {code}",
                 "We refunded ৳{refund} to the bKash number you paid from."),
    "payment_to_check": (OPERATOR, "Check a payment: order {code}, ৳{price}",
                         "A customer entered a TrxID. Find it in bKash, then mark the order paid or reject it."),
    "ready_for_review": (OPERATOR, "Ready for review: order {code}",
                         "The result waits for you. The customer gets nothing before you approve it."),
    "order_failed": (OPERATOR, "Failed: order {code}",
                     "The order page shows the reason. Retry it or refund it there."),
    "stealthwriter_stopped": (OPERATOR, "The worker stopped at StealthWriter",
                              "Order {code} waits: {detail}\n\nFor a login or a check, act on the worker PC. After a "
                              "daily limit it goes on by itself."),
    "order_stuck": (OPERATOR, "StealthWriter gives no result for order {code}",
                    "The worker tried it and stopped: {detail}\n\nThe other orders go on. This one is tried again "
                    "every hour, and after 36 hours it fails. Look at its text, or refund it."),
    "engines_paused": (OPERATOR, "The worker waits for the AI engine",
                       "Order {code} waits: {detail}\n\nAfter a limit or a lost connection it goes on by itself. "
                       "For a login, a key or a model, do what the reason says on the worker PC."),
    "budget_spent": (OPERATOR, "Order {code} used up its budget",
                     "The worker stopped this order: {detail}\n\nLook at it, then press Retry for a new budget or "
                     "refund it."),
    "no_engine": (OPERATOR, "The worker runs no orders",
                  "Paid orders wait, but no AI engine may run: {detail}\n\nThis happens after Claude Code, the model "
                  "or our own checks change. In the project folder on the worker PC run: python3 -m worker.golive\n\n"
                  "It asks you before it does the quality check again."),
    "files_not_deleted": (OPERATOR, "Customer files are not deleted yet",
                          "We promise to delete a customer's files after 14 days, or earlier when they ask. For more than a "
                          "day this did not work for {detail}\n\nThe worker tries again at every pass. Close files of these "
                          "orders that are open on the worker PC, then read the last lines of worker.log."),
}
STILL_OPEN = {  # the operator may have done it before the email goes out
    "payment_to_check": lambda o: o["status"] == "awaiting_payment" and o["trx_id"],
    "ready_for_review": lambda o: o["status"] == "review",
    "order_failed": lambda o: o["status"] == "failed",
}


def message(notice, order, cfg):
    to, subject, text = MESSAGES[notice["kind"]]
    site = cfg["site_url"].rstrip("/")
    values = {"detail": notice["detail"] or "see the worker log", "code": ""}
    link = f"{site}/admin"
    if order:
        placed = datetime.fromisoformat(order["created_at"]).astimezone(DHAKA) + timedelta(days=cfg["retention_days"])
        values.update(code=order["id"][:8].upper(), price=f"{order['price_bdt']:,}", refund=f"{order['refund_bdt'] or 0:,}",
                      deleted_on=f"{placed.day} {placed:%B %Y}")
        link = f"{site}/{'orders' if to == CUSTOMER else 'admin/orders'}/{order['id']}"
    msg = EmailMessage()
    msg["From"] = cfg["mail_from"] or cfg["smtp_user"] or "humanizer@localhost"
    msg["To"] = order["email"] if to == CUSTOMER else cfg["operator_email"]
    msg["Subject"] = subject.format(**values)
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain=re.sub(r".*@|>.*", "", msg["From"]) or "localhost")
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(f"{text.format(**values)}\n\n{link}\n")
    return msg


def _not_needed(notice, order, now):
    if now - datetime.fromisoformat(notice["created_at"]) > TOO_OLD:
        return "not sent: older than 48 hours"
    if notice["order_id"] and not order:
        return "not sent: the order is gone"
    if notice["kind"] in STILL_OPEN and not STILL_OPEN[notice["kind"]](order):
        return "not sent: already done"
    return None


def _try_later(err):
    """Does the server only ask us to wait? A 4xx answer, or Gmail's daily limit, which is a 550 with 5.4.5.
    Such a pass is not a try: the notice waits, 48 hours at most."""
    if isinstance(err, smtplib.SMTPRecipientsRefused):
        answers = list(err.recipients.values())
    elif isinstance(err, smtplib.SMTPResponseException):
        answers = [(err.smtp_code, err.smtp_error)]
    else:
        return False
    return bool(answers) and all(400 <= code < 500 or "5.4.5" in str(text) for code, text in answers)


def run(db, cfg, send, now=None, log=print):
    """Send every open notice and close it. Returns how many were sent. A refused message is
    tried on 5 passes. A lost connection raises: the notices stay open for the next pass."""
    now = now or datetime.now(timezone.utc)
    sent = 0
    for n in db.open_notices():
        order = next(iter(db.orders(id=n["order_id"])), None) if n["order_id"] else None
        result, tries = _not_needed(n, order, now), n["tries"]
        if result is None:
            tries += 1
            try:
                send(message(n, order, cfg))
                result, sent = "sent", sent + 1
            except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError,
                    smtplib.SMTPNotSupportedError, ValueError) as err:
                if _try_later(err):
                    log(f"notice {n['id']} ({n['kind']}) waits, the mail server asks to try later: {type(err).__name__}")
                    continue
                log(f"notice {n['id']} ({n['kind']}) refused, try {tries} of {MAX_TRIES}: {type(err).__name__}")
                if tries < MAX_TRIES:
                    db.update_notice(n["id"], {"tries": tries})
                    continue
                result = f"not sent: {type(err).__name__}, {MAX_TRIES} tries"
        # After the sending: if this write fails, the email goes out twice. Better than never.
        db.update_notice(n["id"], {"closed_at": now.isoformat(), "result": result, "tries": tries})
    return sent


def to_folder(folder):
    """A `send` that writes .eml files, for the local copy and for a look before going live."""
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)

    def send(msg):
        (folder / f"{time.time_ns()}.eml").write_bytes(msg.as_bytes())
    return send


def _connect(cfg, password):
    context = ssl.create_default_context()
    if cfg["smtp_port"] == 465:
        server = smtplib.SMTP_SSL(cfg["smtp_host"], 465, timeout=60, context=context)
    else:
        server = smtplib.SMTP(cfg["smtp_host"], cfg["smtp_port"], timeout=60)
    with_tls = cfg["smtp_port"] != 465
    try:
        if with_tls:
            server.starttls(context=context)
        server.login(cfg["smtp_user"], password)
    except BaseException:
        server.__exit__(None, None, None)
        raise
    return server


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--log", type=Path, help="add the output to this file (pythonw has no window to print to)")
    args = ap.parse_args(argv)
    if args.log:
        sys.stdout = sys.stderr = args.log.open("a", encoding="utf-8", buffering=1)
    cfg = load_config(args.config) if args.config else load_config()
    if not cfg["supabase_url"]:
        sys.exit("set supabase_url in worker/config.toml")
    if not cfg["smtp_user"] and not cfg["mail_dir"]:
        print("email is not set up: set smtp_user (or mail_dir) in worker/config.toml")
        return 0
    for key in ("operator_email", "site_url"):
        if not cfg[key]:
            sys.exit(f"set {key} in worker/config.toml: the emails need it")
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return 0  # the last pass is still sending
    try:
        db = Supabase(cfg["supabase_url"], read_secret(cfg))
        if not db.open_notices():
            return 0
        if cfg["mail_dir"]:
            sent = run(db, cfg, to_folder(cfg["mail_dir"]))
        else:
            with _connect(cfg, read_secret(cfg, "smtp_password_file", "mail password")) as server:
                sent = run(db, cfg, server.send_message)
        print(f"{datetime.now():%Y-%m-%d %H:%M} sent {sent} email(s)")
        return 0
    except (OSError, smtplib.SMTPException, SupaError) as err:  # the next pass tries again
        print(f"{datetime.now():%Y-%m-%d %H:%M} no email sent, tried again next pass: {type(err).__name__}: {err}")
        return 1
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
