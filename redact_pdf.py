"""
HOA Statement PDF Redaction Script

Redactions applied per page 1 only:
  1. Header box  — name, address, Account # value, Total Due value
  2. Table rows  — all rows except the electricity charge row (identified by "kWh")
                   have their Check #/Description, Code, Amount, and Balance columns
                   blacked out; the header row and the electricity row are untouched
  3. Footer      — everything to the right of "Community Association Financial"
                   (the Account # / Due Date / Total Due remittance block)
  4. Page count  — only page 1 is kept if the document has multiple pages

Usage:
    python redact_pdf.py input.pdf output_redacted.pdf

Install:
    pip install pymupdf
"""

import sys
import fitz  # pymupdf


Y_TOL = 4  # pts tolerance when grouping words into the same visual line


# ── helpers ──────────────────────────────────────────────────────────────────

def words_to_lines(words, y_tol=Y_TOL):
    """Return words grouped into visual lines, sorted top-to-bottom.

    Each line is a dict with keys: y0, y1, words (list of word tuples).
    """
    buckets: dict[float, dict] = {}
    for w in words:
        x0, y0, x1, y1, text, *_ = w
        matched = next((ky for ky in buckets if abs(ky - y0) <= y_tol), None)
        if matched is None:
            buckets[y0] = {"y0": y0, "y1": y1, "words": []}
            matched = y0
        buckets[matched]["words"].append(w)
        buckets[matched]["y1"] = max(buckets[matched]["y1"], y1)
    return sorted(buckets.values(), key=lambda l: l["y0"])


def first_rect(page, text):
    """Return the first fitz.Rect matching text on the page, or None."""
    results = page.search_for(text)
    return results[0] if results else None


def bottom_rect(page, text):
    """Return the lowest (highest y) fitz.Rect matching text, or None."""
    results = page.search_for(text)
    return max(results, key=lambda r: r.y0) if results else None


def add_redact(page, rect, color=(0, 0, 0)):
    # Clip to page bounds so the black box never bleeds outside the border
    clipped = fitz.Rect(rect) & page.rect
    if not clipped.is_empty:
        page.add_redact_annot(clipped, fill=color)


# ── main redaction logic ──────────────────────────────────────────────────────

def redact_hoa(input_path: str, output_path: str) -> None:
    doc = fitz.open(input_path)
    page = doc[0]
    pw = page.rect.width   # page width in pts
    ph = page.rect.height  # page height in pts

    all_words = page.get_text("words")  # (x0,y0,x1,y1,text,block,line,word)

    # ── Locate table header ───────────────────────────────────────────────────
    check_hdr = first_rect(page, "Check #/Description")
    if not check_hdr:
        print("ERROR: could not find table header — aborting.")
        return

    hdr_y0 = check_hdr.y0          # top of header row
    hdr_y1 = check_hdr.y1          # bottom of header row (table content starts below)
    redact_col_x0 = check_hdr.x0   # left edge of the columns we want to redact

    # Find Code / Amount / Balance column x-ranges from header row
    code_hdr_x0 = check_hdr.x1   # fallback: right edge of Check# header
    amount_hdr_x0 = pw            # fallback
    balance_hdr_x0 = pw           # fallback
    for r in page.search_for("Code"):
        if abs(r.y0 - hdr_y0) < 8:
            code_hdr_x0 = r.x0 - 5
            break
    for r in page.search_for("Amount"):
        if abs(r.y0 - hdr_y0) < 8:
            amount_hdr_x0 = r.x0
            break
    for r in page.search_for("Balance"):
        if abs(r.y0 - hdr_y0) < 8:
            balance_hdr_x0 = r.x0
            break

    # ── Find electricity charge row y-range ──────────────────────────────────
    # The electricity CHARGE row (not a payment allocation) is identified by
    # the word "kWh" in the Check#/Description column.
    kwh_rects = page.search_for("kWh")
    elec_y0 = elec_y1 = None

    if kwh_rects:
        elec_y0 = kwh_rects[0].y0 - 2

        # The electricity block ends just before the first Code-column word
        # that appears strictly below the kWh line (e.g. "A1" from "A1 - Dues").
        code_col_words_below = sorted(
            [
                w for w in all_words
                if w[1] > kwh_rects[0].y1 + 2   # strictly below kWh line
                and w[0] >= code_hdr_x0
                and w[0] < amount_hdr_x0
            ],
            key=lambda w: w[1],
        )

        elec_y1 = (code_col_words_below[0][1] - 2) if code_col_words_below else ph
        print(f"  Electricity block: y={elec_y0:.1f} → {elec_y1:.1f}")
    else:
        print("  WARNING: 'kWh' not found — table rows will not be individually redacted.")

    # ── RULE 1: Personal info in header box ───────────────────────────────────
    print("Applying Rule 1: personal info…")
    for term in ["Rui Yang", "1025 Sumac Drive", "Sunnyvale CA 94086"]:
        for r in page.search_for(term):
            add_redact(page, r)
            print(f"    redacted: '{term}'")

    # Redact the VALUE to the right of each label (all instances on the page)
    for label in ["Account #:", "Total Due:"]:
        for r in page.search_for(label):
            add_redact(page, fitz.Rect(r.x1, r.y0 - 1, pw, r.y1 + 1))
            print(f"    redacted value after: '{label}'")

    # ── RULE 2: Table rows ────────────────────────────────────────────────────
    print("Applying Rule 2: table rows…")
    if elec_y0 is not None:
        # Detect table bottom: take the minimum (closest to top) of:
        #   1. find_tables() bounding box bottom
        #   2. y0 of "Late fees apply" sentinel text
        table_bottom_y = ph

        try:
            tabs = page.find_tables()
            for t in tabs.tables:
                if t.bbox[1] <= hdr_y0 + 5 <= t.bbox[3]:
                    table_bottom_y = min(table_bottom_y, t.bbox[3])
                    print(f"  find_tables() bottom: y={t.bbox[3]:.1f}")
                    break
        except Exception:
            pass

        sentinel_r = first_rect(page, "Late fees apply")
        if sentinel_r:
            print(f"  'Late fees apply' top:  y={sentinel_r.y0:.1f}")
            table_bottom_y = min(table_bottom_y, sentinel_r.y0 - 2)

        print(f"  Table bottom (using min): y={table_bottom_y:.1f}")

        table_words = [w for w in all_words if hdr_y1 - 2 <= w[1] <= table_bottom_y]
        lines = words_to_lines(table_words)

        for line in lines:
            y0, y1 = line["y0"], line["y1"]

            # Skip lines that fall inside the electricity block
            if elec_y0 - 1 <= y0 <= elec_y1 + 1:
                continue

            # Only redact if the line has content in the Check#/Description column
            has_check_content = any(
                redact_col_x0 - 5 <= w[0] < code_hdr_x0
                for w in line["words"]
            )
            if has_check_content:
                add_redact(page, fitz.Rect(redact_col_x0, y0 - 1, pw, y1 + 1))

    # Redact the Balance column value on the electricity row itself
    if elec_y0 is not None:
        add_redact(page, fitz.Rect(balance_hdr_x0, elec_y0, pw, elec_y1 + 2))

    # ── RULE 3: Footer — redact right of "Community Association Financial" ────
    print("Applying Rule 3: footer block…")
    caf = bottom_rect(page, "Community Association Financial")
    if caf:
        # Redact from the right edge of the CAF text to the page edge,
        # tall enough to cover the Account # / Due Date / Total Due block
        # (three lines ≈ 50 pts; use 80 for safety)
        add_redact(page, fitz.Rect(caf.x1, caf.y0 - 2, pw, caf.y0 + 80))
        print(f"    redacted right of 'Community Association Financial' at y={caf.y0:.1f}")
    else:
        print("    WARNING: 'Community Association Financial' not found in footer.")

    # ── Apply all annotations ─────────────────────────────────────────────────
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

    # ── RULE 4: Keep only page 1 ──────────────────────────────────────────────
    if len(doc) > 1:
        print(f"  Removing {len(doc) - 1} extra page(s)…")
        for i in range(len(doc) - 1, 0, -1):
            doc.delete_page(i)

    doc.save(output_path, garbage=4, deflate=True)
    doc.close()
    print(f"\nDone → {output_path}")


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python redact_pdf.py input.pdf output_redacted.pdf")
        sys.exit(1)
    redact_hoa(sys.argv[1], sys.argv[2])
