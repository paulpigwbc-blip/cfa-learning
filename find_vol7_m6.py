"""Extract M6 questions from Vol7 PDF."""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import fitz

pdf_path = "resources/CFA2026一级原版书+课后题/课后题26/Volume 7 - Derivatives 课后题.pdf"
doc = fitz.open(pdf_path)

# Search for M6 Q1
search_text = "Identify which of the following statements is associated"

for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    if search_text.lower() in text.lower():
        print("=" * 60)
        print("PAGE {} (0-indexed)".format(page_num))
        print(text[:3000])
        print()
        # Also print next page
        if page_num + 1 < len(doc):
            next_text = doc[page_num + 1].get_text()
            print("=" * 60)
            print("PAGE {} (next)".format(page_num + 1))
            print(next_text[:2000])
        break

doc.close()
