import fitz  # PyMuPDF
import json
import re

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

# Extract text using "blocks" mode for better reading order
all_blocks_text = []
for i, page in enumerate(doc):
    blocks = page.get_text("blocks")
    # Sort blocks by y position, then x position
    blocks.sort(key=lambda b: (round(b[1], 1), b[0]))
    
    page_text_parts = []
    for block in blocks:
        # block = (x0, y0, x1, y1, text, block_no, block_type)
        text = block[4].strip()
        if text:
            page_text_parts.append(text)
    
    page_text = "\n".join(page_text_parts)
    all_blocks_text.append(page_text)

full_text = "\n\n".join(all_blocks_text)

# Save blocks-based text
with open("pdf_blocks_text.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

print(f"Total pages: {doc.page_count}")
print(f"Total text length: {len(full_text)}")

# Print first 2000 chars safely
safe = full_text[:2000].encode('ascii', 'replace').decode('ascii')
print(safe)
