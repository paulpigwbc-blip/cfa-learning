import fitz  # PyMuPDF
import json

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"

doc = fitz.open(pdf_path)
print(f"Total pages: {doc.page_count}")

# Extract text from all pages
all_text = []
for i, page in enumerate(doc):
    text = page.get_text("text")
    all_text.append(text)

full_text = "\n\n".join(all_text)

# Save full text
with open("pdf_full_text.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

print(f"Total text length: {len(full_text)}")
print(f"\n=== FIRST 3000 chars ===")
print(full_text[:3000])
print(f"\n=== LAST 2000 chars ===")
print(full_text[-2000:])
