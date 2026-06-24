import fitz
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

# Find pages with fraction formulas (NPV/IRR formula)
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    if "IRR" in text and ("CF" in text or "1,000" in text):
        print(f"Page {page_num}: contains NPV/IRR formula")

        # Show the block/line structure for this page
        blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
        for bi, block in enumerate(blocks):
            if block.get("type", 0) != 0:
                continue
            for li, line in enumerate(block.get("lines", [])):
                spans = line.get("spans", [])
                if not spans:
                    continue
                bbox = line["bbox"]
                combined = "".join(s["text"] for s in spans)
                if any(kw in combined for kw in ["IRR", "CF", "NPV"]):
                    print(f"  Block {bi}, Line {li}: y=[{bbox[1]:.1f}, {bbox[3]:.1f}] x=[{bbox[0]:.1f}, {bbox[2]:.1f}]")
                    for s in spans:
                        sb = s["bbox"]
                        t = s["text"][:50]
                        print(f"    span: y=[{sb[1]:.1f},{sb[3]:.1f}] x=[{sb[0]:.1f},{sb[2]:.1f}] size={s['size']:.1f} font={s['font']} text={repr(t)}")
        break

doc.close()
