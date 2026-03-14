# Test Instructions

Follow these steps to verify the pipeline end-to-end before scheduling it for live monthly runs.

## Prerequisites

- `config.py` is filled in with real credentials
- Dependencies installed: `pip install pymupdf requests beautifulsoup4`
- You have at least one **"Your Account Statement is Ready"** email in the Yahoo inbox

---

## Step 1 — Test redaction in isolation

This confirms `redact_pdf.py` works correctly on a known PDF before involving email at all.

```bash
cd /path/to/Email_Automation
python redact_pdf.py CAF_Mariam.pdf test_redacted.pdf
```

Open `test_redacted.pdf` and verify:
- [ ] Owner name, address are blacked out in the header box
- [ ] Account # and Total Due values are blacked out (labels remain)
- [ ] Only the electricity charge row is visible in the table; all other rows are blacked out in the Check #/Description, Code, Amount, Balance columns
- [ ] Balance column is also blacked out on the electricity row
- [ ] Footer remittance block (Account #, Due Date, Total Due values) is blacked out
- [ ] Only page 1 exists if the original had multiple pages
- [ ] No black boxes bleed outside the page border
- [ ] Text below the table ("Late fees apply…", "Electricity Usage…", etc.) is untouched

---

## Step 2 — Enable test mode

In `config.py`, set:

```python
TEST_MODE = True
```

This skips the statement-month verification check, so testing with a PDF from a prior month won't fail.

---

## Step 3 — Run the full pipeline

```bash
python automate.py
```

Watch the terminal output. Expected output:
```
Cleaning download folder…
Connecting to Yahoo Mail…
Found statement email. Extracting download link…
Downloading PDF…
  TEST_MODE: skipping statement date verification.
Applying Rule 1: personal info…
  ...
Applying Rule 2: table rows…
  ...
Applying Rule 3: footer block…
Done → /path/to/pdfs/utility.pdf
Sending utility bill to renter@example.com…
  Sent.
  Confirmation sent to personal email.
```

---

## Step 4 — Verify outcomes

- [ ] `pdfs/utility.pdf` exists and looks correct (same checks as Step 1)
- [ ] Renter email received `utility.pdf` as an attachment with subject "utility bill"
- [ ] Your personal email received "statement forwarded"

---

## Step 5 — Test failure handling

Temporarily break something (e.g. set `YAHOO_APP_PASSWORD` to a wrong value) and re-run:

```bash
python automate.py
```

- [ ] Your personal email receives "download unsuccessful" with an error description
- [ ] No partial/corrupt PDF is sent to the renter

Restore the correct password afterwards.

---

## Step 6 — Disable test mode before going live

In `config.py`, set:

```python
TEST_MODE = False
```

---

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `No statement email found` | Subject line mismatch or wrong inbox — check Yahoo inbox manually |
| `No DOWNLOAD STATEMENT link found` | Email HTML structure changed — inspect the raw email |
| `URL did not return a PDF` | Download link requires portal login — browser automation needed |
| `Could not find 'Statement of Account as of'` | PDF format changed — check `redact_pdf.py` |
| `Statement date does not match current month` | Running with `TEST_MODE = False` on a prior-month PDF — set `TEST_MODE = True` for testing |
| SMTP auth error | App password incorrect or Yahoo 2-Step Verification not enabled |
