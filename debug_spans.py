import fitz

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

page = doc[0]  # First page

# Get all text with detailed info
rawdict = page.get_text("rawdict")

output = []
output.append("=== All text spans on page 1 with positions ===\n")

for block in rawdict["blocks"]:
    if block.get("type", 0) != 0:
        continue
    for line in block.get("lines", []):
        bbox = line["bbox"]
        output.append(f"Line at y={bbox[1]:.1f}-{bbox[3]:.1f}, x={bbox[0]:.1f}-{bbox[2]:.1f}")
        line_text = ""
        for span in line.get("spans", []):
            char_text = ""
            for char in span.get("chars", []):
                char_text += char["c"]
            sbbox = span["bbox"]
            output.append(f"  Span: '{char_text}' font={span.get('font','')} size={span.get('size',0):.1f} at x={sbbox[0]:.1f}-{sbbox[2]:.1f} y={sbbox[1]:.1f}-{sbbox[3]:.1f}")
            line_text += char_text
        output.append(f"  => Full line text: '{line_text}'\n")

with open("raw_spans_page1.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Done - written to raw_spans_page1.txt")
