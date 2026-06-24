import fitz
import json

pdf = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf)

# Look at solution pages for formula analysis
for page_num in range(5, 15):
    page = doc[page_num]
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
    for block in blocks:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            line_text = "".join(s["text"] for s in spans)
            # Look for formula indicators
            if "IRR" in line_text or "geometric" in line_text.lower() or "\u200b" in line_text or "R\u200b" in line_text:
                y_val = line["bbox"][1]
                print(f"--- Page {page_num+1}, y={y_val:.1f} ---")
                for s in spans:
                    t = s["text"]
                    if t.strip() or "\u200b" in t:
                        printable = repr(t)
                        x0 = s["bbox"][0]
                        y0 = s["bbox"][1]
                        y1 = s["bbox"][3]
                        sz = s["size"]
                        fn = s["font"]
                        print(f"  text={printable} font={fn} size={sz:.1f} x0={x0:.1f} y0={y0:.1f} y1={y1:.1f}")
                print()

doc.close()
