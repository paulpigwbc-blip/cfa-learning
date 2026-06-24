import fitz  # PyMuPDF
import json
import re

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

def extract_text_with_table_awareness(page):
    """
    Extract text from a page, attempting to preserve table structure by
    grouping text spans into rows based on y-coordinates.
    """
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
    
    # Collect all text spans with their positions
    spans = []
    for block in blocks:
        if block.get("type", 0) != 0:  # Skip non-text blocks
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span["text"].strip()
                if text:
                    bbox = span["bbox"]
                    # Use the vertical center of the span for row grouping
                    y_center = (bbox[1] + bbox[3]) / 2
                    spans.append({
                        "text": text,
                        "x0": bbox[0],
                        "x1": bbox[2],
                        "y0": bbox[1],
                        "y1": bbox[3],
                        "y_center": y_center,
                    })
    
    if not spans:
        return ""
    
    # Group spans into rows based on y-coordinate proximity
    spans.sort(key=lambda s: s["y_center"])
    
    rows = []
    current_row = [spans[0]]
    current_y = spans[0]["y_center"]
    
    for span in spans[1:]:
        # If span is on approximately the same line (within 3 points)
        if abs(span["y_center"] - current_y) < 3:
            current_row.append(span)
        else:
            rows.append(current_row)
            current_row = [span]
            current_y = span["y_center"]
    rows.append(current_row)
    
    # Sort each row by x position and join with appropriate spacing
    lines = []
    for row in rows:
        row.sort(key=lambda s: s["x0"])
        
        # Check if this looks like a table row (multiple columns with significant x gaps)
        if len(row) > 1:
            # Join with tab or appropriate spacing
            parts = []
            for i, span in enumerate(row):
                if i > 0:
                    gap = span["x0"] - row[i-1]["x1"]
                    if gap > 15:  # Significant horizontal gap - likely table column
                        parts.append("\t")
                    elif gap > 3:
                        parts.append(" ")
                parts.append(span["text"])
            lines.append("".join(parts))
        else:
            lines.append(row[0]["text"])
    
    return "\n".join(lines)

# Extract text from all pages
all_pages_text = []
for i, page in enumerate(doc):
    text = extract_text_with_table_awareness(page)
    all_pages_text.append(text)

full_text = "\n".join(all_pages_text)

# Save
with open("pdf_table_aware.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

# Print first part safely
safe = full_text[:3000].encode('ascii', 'replace').decode('ascii')
print(safe)
