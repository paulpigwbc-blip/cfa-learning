"""Test the rewritten extract_page_content on Volume 1."""
import sys
import os
import re

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import fitz
import batch_extract_v3 as be

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

# Extract full text
full_text, module_names = be.extract_all_text(doc)
doc.close()

# Write full text for inspection
with open("test_v3_fulltext.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

print(f"Text length: {len(full_text)}")
print(f"Module names: {module_names}")

# Find lines containing fraction indicators (/ in formula context)
formula_lines = []
for line in full_text.split("\n"):
    stripped = line.strip()
    # Look for formula-like lines with fractions
    if re.search(r'[A-Za-z]\s*[=±]\s*\S+/\S+', stripped):
        formula_lines.append(stripped)
    # Lines with subscript/superscript markers
    if "_" in stripped or "^" in stripped:
        if any(c in stripped for c in ['=', '+', '−', '-', 'CF', 'NPV', 'IRR', 'P', 'R', 'r', 'σ']):
            formula_lines.append(stripped)

# Deduplicate
formula_lines = list(dict.fromkeys(formula_lines))

print(f"\n--- Formula lines found ({len(formula_lines)}): ---")
for fl in formula_lines[:50]:
    print(f"  {fl!r}")

# Check for tables
table_lines = [l for l in full_text.split("\n") if l.strip().startswith("|")]
table_count = 0
in_table = False
for l in full_text.split("\n"):
    if l.strip().startswith("|"):
        if not in_table:
            table_count += 1
            in_table = True
    else:
        in_table = False

print(f"\n--- Tables found: {table_count} ---")

# Show first 3 tables
tables_shown = 0
lines = full_text.split("\n")
for i, l in enumerate(lines):
    if l.strip().startswith("| ---"):
        # Print the table (from 1 line before to a few lines after)
        start = i - 1
        end = i + 1
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        if tables_shown < 3:
            print(f"\nTable {tables_shown + 1}:")
            print("\n".join(lines[start:end]))
            tables_shown += 1

print("\nDone. Full text written to test_v3_fulltext.txt")
