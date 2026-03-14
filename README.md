# HOA Utility Bill Automation

Automates the monthly process of receiving an HOA statement, redacting personal and financial information, and forwarding a clean utility bill to a renter.

## How It Works

Each month, on the **1st**, the pipeline:

1. Connects to a Yahoo Mail inbox via IMAP
2. Finds the most recent **"Your Account Statement is Ready"** email
3. Clears the download folder of any previous PDFs
4. Downloads the statement PDF from the **DOWNLOAD STATEMENT** link in the email
5. Verifies the statement date matches the current month
6. Redacts the PDF (see [Redactions](#redactions)) → saves as `utility.pdf`
7. Emails `utility.pdf` to the renter
8. Sends a **"statement forwarded"** confirmation to your personal email
9. On any failure, sends a **"download unsuccessful"** alert to your personal email

## File Structure

```
Email_Automation/
├── automate.py          # Main pipeline — run this
├── redact_pdf.py        # PDF redaction logic (also usable standalone)
├── config.py            # Your credentials and paths (never commit real values)
├── test_instructions.md # How to test before going live
├── todo.md              # Outstanding tasks
└── pdfs/                # Created at runtime; gitignored
    ├── statement_raw.pdf
    └── utility.pdf
```

## Redactions

The following are blacked out before the PDF is sent to the renter:

| Area | What is redacted |
|---|---|
| Header box | Owner name, address, Account # value, Total Due value |
| Table | All rows except the electricity charge row (Check #/Description, Code, Amount, Balance columns); Balance column also redacted on the electricity row itself |
| Footer | Everything to the right of "Community Association Financial" (remittance block) |
| Pages | Only page 1 is retained for multi-page documents |

## Setup

### Requirements

- Python 3.10+
- `pip install pymupdf requests beautifulsoup4`

### Configuration

Fill in `config.py` before running:

```python
YAHOO_EMAIL        = "your_statement_email@yahoo.com"
YAHOO_APP_PASSWORD = "xxxx-xxxx-xxxx-xxxx"  # Yahoo App Password, not your login password
PERSONAL_EMAIL     = "your_personal_email@example.com"
RENTER_EMAIL       = "renter@example.com"
DOWNLOAD_FOLDER    = "/absolute/path/to/pdfs"        # Mac/Linux
                   # r"C:\Users\YourName\HOA_Automation\pdfs"  # Windows
TEST_MODE          = False  # Set True to skip date verification during testing
```

**Generating a Yahoo App Password:**
1. Go to [account.yahoo.com/security](https://account.yahoo.com/security)
2. Enable 2-Step Verification (required)
3. Click **Generate app password** → name it (e.g. "HOA Automation")
4. Copy the 16-character password into `config.py` (no spaces)

> ⚠️ Never commit real credentials to version control.

## Running Manually

```bash
python automate.py
```

## Scheduling

### Mac/Linux (cron)
Run at 8am on the 1st of every month:
```
0 8 1 * * /usr/bin/python3 /path/to/Email_Automation/automate.py >> /path/to/hoa.log 2>&1
```

### Windows (Task Scheduler)
Create `run_hoa.bat` in the project folder:
```bat
@echo off
python C:\path\to\Email_Automation\automate.py >> C:\path\to\Email_Automation\hoa.log 2>&1
```
Then in Task Scheduler: **Create Basic Task** → Monthly trigger on day 1 → point to `run_hoa.bat`.

## Standalone Redaction

`redact_pdf.py` can also be used independently:

```bash
python redact_pdf.py input.pdf output_redacted.pdf
```

## Known Limitations

- The **DOWNLOAD STATEMENT** link must be a direct PDF URL. If the HOA portal requires a login session to download, the script will fail with a descriptive error — browser automation (e.g. Playwright) would be needed as a fallback.
- Redaction logic is tuned for the **Shelter Creek Condominiums OA / Community Association Financial** statement format. Other HOA layouts may need adjustments to `redact_pdf.py`.
