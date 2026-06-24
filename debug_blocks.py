"""Debug: show PyMuPDF block/line structure for fraction formulas."""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import fitz

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

# Look for the NPV formula page (around the money-weighted return solution)
# The formula appears after "CF_0 = -1,000, CF_1 = -2,850..."
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    if "IRR" in text and "CF" in text and "40,440" in text:
        print(f"\n{'='*60}")
        print(f"Page {page_num}: Found NPV formula")
        print(f"{'='*60}")

        blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
        for bi, block in enumerate(blocks):
            if block.get("type", 0) != 0:
                continue
            lines = block.get("lines", [])
            for li, line in enumerate(lines):
                spans = line.get("spans", [])
                has_irr = any("IRR" in s.get("text", "") for s in spans)
                has_cf = any("CF" in s.get("text", "") for s in spans)
                has_large_ws = any(
                    s.get("size", 0) > 14 and not s.get("text", "").strip()
                    for s in spans
                )
                if has_irr or has_cf or has_large_ws:
                    print(f"\n  Block {bi}, Line {li}: bbox={line['bbox']}")
                    for si, span in enumerate(spans):
                        text = span["text"]
                        size = span.get("size", 0)
                        bbox = span["bbox"]
                        font = span.get("font", "")
                        y_center = (bbox[1] + bbox[3]) / 2
                        print(f"    Span {si}: text={text!r} size={size:.1f} "
                              f"x=[{bbox[0]:.1f},{bbox[2]:.1f}] y=[{bbox[1]:.1f},{bbox[3]:.1f}] "
                              f"y_c={y_center:.1f} font={font}")

        # Also look at the leverage formula (R_L = R_p + V_E/V_B * ...)
        # And the "as follows:" + fraction case
        for bi, block in enumerate(blocks):
            if block.get("type", 0) != 0:
                continue
            lines = block.get("lines", [])
            for li, line in enumerate(lines):
                spans = line.get("spans", [])
                has_follows = any("follows" in s.get("text", "") for s in spans)
                if has_follows:
                    print(f"\n  --- 'as follows' context ---")
                    print(f"  Block {bi}, Line {li}: bbox={line['bbox']}")
                    for si, span in enumerate(spans):
                        text = span["text"]
                        size = span.get("size", 0)
                        bbox = span["bbox"]
                        print(f"    Span {si}: text={text!r} size={size:.1f} "
                              f"x=[{bbox[0]:.1f},{bbox[2]:.1f}] y=[{bbox[1]:.1f},{bbox[3]:.1f}]")
                    # Show next 2 lines in same block
                    for next_li in range(li+1, min(li+3, len(lines))):
                        nl = lines[next_li]
                        print(f"  Block {bi}, Line {next_li}: bbox={nl['bbox']}")
                        for si, span in enumerate(nl.get("spans", [])):
                            text = span["text"]
                            size = span.get("size", 0)
                            bbox = span["bbox"]
                            print(f"    Span {si}: text={text!r} size={size:.1f} "
                                  f"x=[{bbox[0]:.1f},{bbox[2]:.1f}] y=[{bbox[1]:.1f},{bbox[3]:.1f}]")

        # Also look at leverage formula R_L = R_p + V_E/V_B
        for bi, block in enumerate(blocks):
            if block.get("type", 0) != 0:
                continue
            lines = block.get("lines", [])
            for li, line in enumerate(lines):
                spans = line.get("spans", [])
                has_rl = any("R_L" in s.get("text", "") or "V_E" in s.get("text", "") or
                            ("V" in s.get("text", "") and "E" in s.get("text", ""))
                            for s in spans)
                if has_rl:
                    print(f"\n  --- Leverage formula context ---")
                    print(f"  Block {bi}, Line {li}: bbox={line['bbox']}")
                    for si, span in enumerate(spans):
                        text = span["text"]
                        size = span.get("size", 0)
                        bbox = span["bbox"]
                        print(f"    Span {si}: text={text!r} size={size:.1f} "
                              f"x=[{bbox[0]:.1f},{bbox[2]:.1f}] y=[{bbox[1]:.1f},{bbox[3]:.1f}]")
                    for next_li in range(li+1, min(li+3, len(lines))):
                        nl = lines[next_li]
                        print(f"  Block {bi}, Line {next_li}: bbox={nl['bbox']}")
                        for si, span in enumerate(nl.get("spans", [])):
                            text = span["text"]
                            size = span.get("size", 0)
                            bbox = span["bbox"]
                            print(f"    Span {si}: text={text!r} size={size:.1f} "
                                  f"x=[{bbox[0]:.1f},{bbox[2]:.1f}] y=[{bbox[1]:.1f},{bbox[3]:.1f}]")

        break  # Only first page with NPV formula

doc.close()
