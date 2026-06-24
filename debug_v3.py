import sys
sys.path.insert(0, r"c:\Users\wbc\OneDrive\桌面\AI\cfa_improv")
import batch_extract_v3 as be
import fitz
import re

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)
full_text = be.extract_all_text(doc)
doc.close()

# Check for "Learning Module" in text
lines = full_text.split("\n")
for i, line in enumerate(lines):
    if "Learning Module" in line:
        print(f"Line {i}: {repr(line[:100])}")
        if i + 1 < len(lines):
            print(f"  Next: {repr(lines[i+1][:100])}")

print("\n--- Checking PRACTICE PROBLEMS / SOLUTIONS ---")
for i, line in enumerate(lines):
    stripped = line.strip()
    if stripped == "PRACTICE PROBLEMS" or stripped == "SOLUTIONS":
        print(f"Line {i}: {repr(stripped)}")

print(f"\nTotal lines: {len(lines)}")

# Check module names
module_names = be.extract_module_names(full_text)
print(f"\nModule names found: {module_names}")

# Check what lines look like around "Learning Module"
for i, line in enumerate(lines):
    if re.match(r"^\d+\s*\|\s*Learning Module", line):
        print(f"\nHeader/Footer not filtered at line {i}: {repr(line[:120])}")
