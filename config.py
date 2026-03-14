# ── HOA Automation Configuration ─────────────────────────────────────────────
# Fill in all values before running automate.py.
# Generate a Yahoo App Password at: https://account.yahoo.com/security
# (requires 2-step verification to be enabled on your Yahoo account)

# Yahoo statement email account
YAHOO_EMAIL        = "your_statement_email@yahoo.com"
YAHOO_APP_PASSWORD = "xxxx-xxxx-xxxx-xxxx"   # 16-char app password, not your login password

# Where notifications go
PERSONAL_EMAIL = "your_personal_email@example.com"
RENTER_EMAIL   = "renter@example.com"

# Set to True to skip the statement-month verification check (useful for testing)
TEST_MODE = False

# Local folder where PDFs are downloaded and utility.pdf is written
# Must be an absolute path.
# Windows example: r"C:\Users\YourName\HOA_Automation\pdfs"
# Mac/Linux example: "/Users/yourname/HOA_Automation/pdfs"
DOWNLOAD_FOLDER = r"C:\Users\YourName\HOA_Automation\pdfs"
