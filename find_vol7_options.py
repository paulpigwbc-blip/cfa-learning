"""Extract text from Vol7 PDF to find missing options for M5 Q3."""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

try:
    import fitz  # PyMuPDF
except ImportError:
    print("PyMuPDF not available")
    sys.exit(1)

pdf_path = "resources/CFA2026一级原版书+课后题/课后题26/Volume 7 - Derivatives 课后题.pdf"
doc = fitz.open(pdf_path)

# Search for the M5 Q3 question text
search_text = "Identify which of the following corresponds"
found_pages = []

for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    if search_text.lower() in text.lower():
        found_pages.append(page_num)
        # Print this page and the next page
        print("=" * 60)
        print("PAGE {} (0-indexed)".format(page_num))
        print(text[:2000])
        print()

if not found_pages:
    # Try broader search
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()
        if "corresponds to which description" in text.lower():
            found_pages.append(page_num)
            print("=" * 60)
            print("PAGE {} (0-indexed)".format(page_num))
            print(text[:2000])
            print()

doc.close()
