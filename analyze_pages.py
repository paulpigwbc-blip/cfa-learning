"""
Analyze PDF pages to find image/diagram regions by examining
text blocks and drawing areas. Output to file to avoid encoding issues.
"""
import fitz
import os
import sys

# Force UTF-8 output
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

PDF_MAP = {
    6: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 6 - Fixed Income 课后题.pdf",
    7: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 7 - Derivatives 课后题.pdf",
    8: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 8 - Alternative Investments 课后题.pdf",
}

PAGES = [
    (6, 64, "a296b9fd", "Vol6 p65 - cash payments for Leases"),
    (6, 67, "d57f5999", "Vol6 p68 - SPE payment diagram"),
    (7, 1, "65ecbf953", "Vol7 p2 - Exhibit 1 hedging"),
    (7, 2, "72f174e3", "Vol7 p3 - Exhibit 2 hedging"),
    (8, 1, "4684af4a", "Vol8 p2 - fee structure diagram"),
]

base_dir = os.path.dirname(os.path.abspath(__file__))
output_lines = []

def log(msg):
    output_lines.append(msg)
    print(msg)

for vol, page_idx, hash_prefix, desc in PAGES:
    pdf_path = os.path.join(base_dir, PDF_MAP[vol])
    doc = fitz.open(pdf_path)
    page = doc[page_idx]

    log(f"\n{'='*70}")
    log(f"Page {page_idx + 1} of Volume {vol}: {desc}")
    log(f"Page size: {page.rect.width:.0f} x {page.rect.height:.0f}")
    log(f"{'='*70}")

    # Get text blocks with positions
    blocks = page.get_text("dict")["blocks"]
    log(f"\nText blocks ({len(blocks)}):")
    for i, block in enumerate(blocks):
        if "lines" in block:
            bbox = block["bbox"]
            first_text = ""
            for line in block["lines"]:
                for span in line["spans"]:
                    first_text += span["text"]
                if first_text.strip():
                    break
            first_text = first_text[:80].replace("\n", " ").replace("\xa9", "(c)")
            log(f"  Block {i}: bbox=({bbox[0]:.0f},{bbox[1]:.0f},{bbox[2]:.0f},{bbox[3]:.0f}) text='{first_text}'")
        elif block.get("type") == 1:
            bbox = block["bbox"]
            log(f"  IMAGE Block {i}: bbox=({bbox[0]:.0f},{bbox[1]:.0f},{bbox[2]:.0f},{bbox[3]:.0f})")

    # Get drawings
    drawings = page.get_drawings()
    if drawings:
        log(f"\nDrawings: {len(drawings)} vector graphics")
        min_x, min_y, max_x, max_y = float('inf'), float('inf'), 0, 0
        for d in drawings:
            rect = d.get("rect")
            if rect:
                min_x = min(min_x, rect.x0)
                min_y = min(min_y, rect.y0)
                max_x = max(max_x, rect.x1)
                max_y = max(max_y, rect.y1)
        log(f"  All drawings span: ({min_x:.0f},{min_y:.0f}) to ({max_x:.0f},{max_y:.0f})")

        # Find significant drawing clusters
        y_coords = []
        for d in drawings:
            rect = d.get("rect")
            if rect and rect.height > 5 and rect.width > 20:
                y_coords.append((rect.y0, rect.y1, rect.x0, rect.x1))

        y_coords.sort()
        log(f"\n  Significant drawing rects (width>20, height>5):")
        for y0, y1, x0, x1 in y_coords[:30]:
            log(f"    ({x0:.0f},{y0:.0f}) to ({x1:.0f},{y1:.0f}) - {x1-x0:.0f}x{y1-y0:.0f}")

    doc.close()

# Write to file
with open(os.path.join(base_dir, "page_analysis.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(output_lines))

log(f"\n\nOutput written to page_analysis.txt")
