"""
HOA Automation — monthly utility bill pipeline

Intended to run on the 1st of each month (via cron or Task Scheduler).

What it does:
  1. Connects to Yahoo Mail (IMAP) and finds the most recent
     "Your Account Statement is Ready" email
  2. Clears any existing PDFs from DOWNLOAD_FOLDER
  3. Downloads the PDF from the DOWNLOAD STATEMENT link in the email
  4. Verifies the statement month matches the current month
  5. Redacts the PDF → utility.pdf
  6. Emails utility.pdf to RENTER_EMAIL
  7. Sends "statement forwarded" to PERSONAL_EMAIL on success,
     or "download unsuccessful" on any failure

Usage:
    python automate.py

Dependencies:
    pip install pymupdf requests beautifulsoup4

Scheduling on Windows (Task Scheduler):
  1. Open Task Scheduler → "Create Basic Task"
  2. Trigger: Monthly, on day 1, at your preferred time (e.g. 8:00 AM)
  3. Action: "Start a program"
       Program:   C:\Python3xx\python.exe   (wherever python.exe lives — run `where python`)
       Arguments: C:\Users\YourName\HOA_Automation\automate.py
       Start in:  C:\Users\YourName\HOA_Automation
  4. To log output, change Arguments to:
       C:\Users\YourName\HOA_Automation\automate.py >> C:\Users\YourName\HOA_Automation\hoa.log 2>&1
     and set Program to cmd.exe with /c prefix, or use a .bat wrapper (see below).

  Simplest approach — create run_hoa.bat alongside this file:
       @echo off
       python C:\Users\YourName\HOA_Automation\automate.py >> C:\Users\YourName\HOA_Automation\hoa.log 2>&1
  Then point Task Scheduler at run_hoa.bat instead.

Requires Python 3.10+ (uses X | Y union type hints).
"""

import imaplib
import smtplib
import email as email_lib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import os
import glob
import re
import requests
from datetime import datetime
from bs4 import BeautifulSoup
import fitz

from config import (
    YAHOO_EMAIL, YAHOO_APP_PASSWORD,
    PERSONAL_EMAIL, RENTER_EMAIL,
    DOWNLOAD_FOLDER, TEST_MODE,
)
from redact_pdf import redact_hoa

# ── constants ─────────────────────────────────────────────────────────────────

IMAP_HOST = "imap.mail.yahoo.com"
IMAP_PORT = 993
SMTP_HOST = "smtp.mail.yahoo.com"
SMTP_PORT = 465

STATEMENT_SUBJECT = "Your Account Statement is Ready"
RAW_PDF_PATH      = os.path.join(DOWNLOAD_FOLDER, "statement_raw.pdf")
REDACTED_PDF_PATH = os.path.join(DOWNLOAD_FOLDER, "utility.pdf")


# ── email helpers ─────────────────────────────────────────────────────────────

def imap_connect() -> imaplib.IMAP4_SSL:
    mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    mail.login(YAHOO_EMAIL, YAHOO_APP_PASSWORD)
    return mail


def find_statement_email(mail: imaplib.IMAP4_SSL) -> bytes | None:
    """Return the UID of the most recent statement email from the last 30 days, or None.

    The 30-day window ensures we never accidentally pick up an email from a
    prior billing cycle (e.g. if the inbox has 12 months of old statements).
    """
    from datetime import timedelta
    since_date = (datetime.now() - timedelta(days=30)).strftime("%d-%b-%Y")
    mail.select("INBOX")
    _, data = mail.search(None, f'SUBJECT "{STATEMENT_SUBJECT}" SINCE {since_date}')
    ids = data[0].split()
    return ids[-1] if ids else None


def extract_download_link(mail: imaplib.IMAP4_SSL, uid: bytes) -> str | None:
    """Parse the email HTML body and return the DOWNLOAD STATEMENT href."""
    _, data = mail.fetch(uid, "(RFC822)")
    raw_msg = data[0][1]
    msg = email_lib.message_from_bytes(raw_msg)

    for part in msg.walk():
        if part.get_content_type() != "text/html":
            continue
        html = part.get_payload(decode=True).decode("utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.find_all("a"):
            text = (anchor.get_text(strip=True) or "").upper()
            if "DOWNLOAD STATEMENT" in text:
                href = anchor.get("href")
                if href:
                    return href
    return None


def send_email(subject: str, body: str, to_addr: str, attachment_path: str | None = None) -> None:
    """Send an email from the Yahoo statement account."""
    msg = MIMEMultipart()
    msg["From"]    = YAHOO_EMAIL
    msg["To"]      = to_addr
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    if attachment_path:
        with open(attachment_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f'attachment; filename="{os.path.basename(attachment_path)}"',
        )
        msg.attach(part)

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(YAHOO_EMAIL, YAHOO_APP_PASSWORD)
        server.sendmail(YAHOO_EMAIL, to_addr, msg.as_string())


# ── PDF helpers ───────────────────────────────────────────────────────────────

def download_pdf(url: str, dest: str) -> None:
    """Download PDF from url to dest path. Raises on HTTP error."""
    resp = requests.get(url, timeout=30, allow_redirects=True)
    resp.raise_for_status()
    if "pdf" not in resp.headers.get("Content-Type", "").lower():
        raise ValueError(
            f"URL did not return a PDF (Content-Type: {resp.headers.get('Content-Type')}). "
            "The link may require portal login — see README for browser-automation fallback."
        )
    with open(dest, "wb") as f:
        f.write(resp.content)


def verify_statement_month(pdf_path: str) -> str:
    """
    Confirm the PDF contains 'Statement of Account as of M/D/YYYY'
    and that the month matches the current calendar month.
    Returns the date string on success, raises ValueError on mismatch.
    """
    doc = fitz.open(pdf_path)
    text = doc[0].get_text()
    doc.close()

    match = re.search(r"Statement of Account as of (\d{1,2}/\d{1,2}/\d{4})", text)
    if not match:
        raise ValueError("Could not find 'Statement of Account as of <date>' in PDF.")

    date_str = match.group(1)
    statement_date = datetime.strptime(date_str, "%m/%d/%Y")
    now = datetime.now()

    if statement_date.month != now.month or statement_date.year != now.year:
        raise ValueError(
            f"Statement date {date_str} does not match current month "
            f"{now.month}/{now.year}."
        )
    return date_str


def clean_folder(folder: str) -> None:
    """Remove any existing PDFs from the folder."""
    for path in glob.glob(os.path.join(folder, "*.pdf")):
        os.remove(path)
        print(f"  Removed: {path}")


# ── main pipeline ─────────────────────────────────────────────────────────────

def run() -> None:
    os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)

    try:
        # Step 2: clear folder
        print("Cleaning download folder…")
        clean_folder(DOWNLOAD_FOLDER)

        # Step 1/3: find email and download PDF
        print("Connecting to Yahoo Mail…")
        mail = imap_connect()

        uid = find_statement_email(mail)
        if not uid:
            raise RuntimeError("No statement email found in inbox.")

        print("Found statement email. Extracting download link…")
        link = extract_download_link(mail, uid)
        if not link:
            raise RuntimeError("Could not find a DOWNLOAD STATEMENT link in the email.")

        print(f"Downloading PDF…")
        download_pdf(link, RAW_PDF_PATH)

        # Step 3: verify date
        if TEST_MODE:
            print("  TEST_MODE: skipping statement date verification.")
        else:
            print("Verifying statement date…")
            date_str = verify_statement_month(RAW_PDF_PATH)
            print(f"  Verified: Statement of Account as of {date_str}")

        # Step 4: redact
        print("Redacting PDF…")
        redact_hoa(RAW_PDF_PATH, REDACTED_PDF_PATH)

        # Step 5: send to renter
        print(f"Sending utility bill to {RENTER_EMAIL}…")
        send_email(
            subject="utility bill",
            body="Please find your utility bill attached.",
            to_addr=RENTER_EMAIL,
            attachment_path=REDACTED_PDF_PATH,
        )
        print("  Sent.")

        mail.logout()

        # Step 7: confirm to self
        send_email(
            subject="statement forwarded",
            body="statement forwarded",
            to_addr=PERSONAL_EMAIL,
        )
        print("  Confirmation sent to personal email.")

    except Exception as exc:
        print(f"ERROR: {exc}")
        # Step 6: notify self of failure
        try:
            send_email(
                subject="download unsuccessful",
                body=f"download unsuccessful\n\nError details:\n{exc}",
                to_addr=PERSONAL_EMAIL,
            )
            print("  Failure notification sent to personal email.")
        except Exception as notify_err:
            print(f"  Also failed to send failure notification: {notify_err}")


if __name__ == "__main__":
    run()
