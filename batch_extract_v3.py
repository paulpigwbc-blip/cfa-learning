import fitz
import json
import re
import sys
import os

# Ensure UTF-8 output on Windows console
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ============================================================
# TABLE DETECTION & MARKDOWN CONVERSION
# ============================================================

def is_inside_rect(bbox, rect, margin=5):
    """Check if bbox center is inside rect."""
    cx = (bbox[0] + bbox[2]) / 2
    cy = (bbox[1] + bbox[3]) / 2
    return (cx >= rect.x0 - margin and cx <= rect.x1 + margin and
            cy >= rect.y0 - margin and cy <= rect.y1 + margin)


def clean_cell(cell):
    """Clean a table cell value."""
    if cell is None:
        return ""
    cell = str(cell).replace("\n", " ").strip()
    cell = clean_text(cell)
    return cell


def rows_to_markdown(rows):
    """Convert table rows to Markdown format."""
    if not rows:
        return ""

    cleaned_rows = []
    for row in rows:
        cleaned = [clean_cell(c) for c in row]
        cleaned_rows.append(cleaned)

    # Remove completely empty rows
    cleaned_rows = [r for r in cleaned_rows if any(c for c in r)]
    if not cleaned_rows:
        return ""

    num_cols = max(len(r) for r in cleaned_rows)
    for r in cleaned_rows:
        while len(r) < num_cols:
            r.append("")

    # Check if first row looks like a title (e.g., "Exhibit 1: ...")
    # If so, keep it as a regular header row
    lines = []
    lines.append("| " + " | ".join(cleaned_rows[0]) + " |")
    lines.append("| " + " | ".join("---" for _ in range(num_cols)) + " |")
    for row in cleaned_rows[1:]:
        lines.append("| " + " | ".join(row) + " |")

    return "\n".join(lines)


def find_tables_on_page(page):
    """Find tables on a page and return their regions and markdown."""
    table_regions = []
    table_markdowns = []

    try:
        tables = page.find_tables()
        for t in tables.tables:
            rows = t.extract()
            # Skip single-row "tables" that are likely just titles
            non_empty_rows = [r for r in rows if r and any(c for c in r if c)]
            if len(non_empty_rows) < 2:
                continue
            md = rows_to_markdown(rows)
            if md:
                table_regions.append(fitz.Rect(t.bbox))
                table_markdowns.append(md)
    except Exception:
        pass

    return table_regions, table_markdowns


# ============================================================
# FORMULA / TEXT CLEANUP
# ============================================================

def clean_text(text):
    """Remove invisible characters and normalize spacing in text."""
    # Zero-width characters
    text = text.replace("\u200b", "")   # zero-width space
    text = text.replace("\u200c", "")   # zero-width non-joiner
    text = text.replace("\u200d", "")   # zero-width joiner
    text = text.replace("\ufeff", "")   # BOM / zero-width no-break space
    # Special spaces → regular space
    text = text.replace("\u2007", " ")  # figure space
    text = text.replace("\u202f", " ")  # narrow no-break space
    text = text.replace("\u2009", " ")  # thin space
    text = text.replace("\u200a", " ")  # hair space
    text = text.replace("\u205f", " ")  # medium mathematical space
    text = text.replace("\u2002", " ")  # en space
    text = text.replace("\u2003", " ")  # em space
    text = text.replace("\u2004", " ")  # three-per-em space
    text = text.replace("\u2005", " ")  # four-per-em space
    text = text.replace("\u2006", " ")  # six-per-em space
    text = text.replace("\u2008", " ")  # punctuation space
    text = text.replace("\u00a0", " ")  # non-breaking space
    # Soft hyphen
    text = text.replace("\u00ad", "")
    return text


def reconstruct_spans(spans):
    """
    Reconstruct readable text from spans with subscript/superscript detection.

    Detects subscripts (smaller font, lower y-position) and superscripts
    (smaller font, higher y-position) and marks them with _ and ^ prefixes.
    """
    if not spans:
        return ""

    spans = sorted(spans, key=lambda s: s["x0"])

    # Clean all span texts first
    for s in spans:
        s["clean_text"] = clean_text(s["text"])

    # Filter to spans with visible content
    visible = [s for s in spans if s["clean_text"].strip()]
    if not visible:
        return ""

    # Determine base font size (most common among visible spans)
    size_counts = {}
    for s in visible:
        sz = round(s["size"], 1)
        size_counts[sz] = size_counts.get(sz, 0) + len(s["clean_text"].strip())
    base_size = max(size_counts, key=size_counts.get) if size_counts else 10.0

    # Determine baseline y from full-size spans
    full_size_spans = [s for s in visible if abs(s["size"] - base_size) < 0.6]
    if full_size_spans:
        baseline_y = sum((s["y0"] + s["y1"]) / 2 for s in full_size_spans) / len(full_size_spans)
    else:
        baseline_y = sum((s["y0"] + s["y1"]) / 2 for s in visible) / len(visible)

    result = ""
    prev_x1 = None
    prev_type = "normal"  # "normal", "sub", "sup"

    for s in spans:
        text = s["clean_text"]
        if not text:
            prev_x1 = max(prev_x1, s["x1"]) if prev_x1 else s["x1"]
            continue

        # Classify span
        span_y = (s["y0"] + s["y1"]) / 2
        size_ratio = s["size"] / base_size if base_size > 0 else 1.0

        span_type = "normal"
        if size_ratio < 0.82 and full_size_spans:
            y_offset = span_y - baseline_y
            if y_offset > 1.5:
                span_type = "sub"
            elif y_offset < -1.5:
                span_type = "sup"

        # Spacing logic between spans
        if prev_x1 is not None:
            gap = s["x0"] - prev_x1
            if gap > 1.0:
                # Add space between normal spans, or after sub/sup back to normal
                if (prev_type == "normal" and span_type == "normal") or \
                   (prev_type in ("sub", "sup") and span_type == "normal"):
                    result += " "

        # Add sub/superscript markers
        if span_type == "sub":
            if prev_type != "sub":
                # Strip trailing space before subscript marker
                result = result.rstrip()
                result += "_"
        elif span_type == "sup":
            if prev_type != "sup":
                result = result.rstrip()
                result += "^"

        # Add text
        if span_type != "normal":
            result += text.strip()
        else:
            result += text

        prev_x1 = s["x1"]
        prev_type = span_type

    # Post-processing cleanup
    result = re.sub(r" {2,}", " ", result)
    result = re.sub(r"_+", "_", result)
    result = re.sub(r"\^+", "^", result)

    return result.strip()


# ============================================================
# PAGE-LEVEL CONTENT EXTRACTION
# ============================================================

def extract_spans_from_line(line):
    """Extract span dicts from a PyMuPDF line dict, with position info."""
    spans = []
    for span in line.get("spans", []):
        text = span["text"]
        if not text:
            continue
        bbox = span["bbox"]
        font = span.get("font", "")
        spans.append({
            "text": text,
            "x0": bbox[0], "x1": bbox[2],
            "y0": bbox[1], "y1": bbox[3],
            "size": span.get("size", 10),
            "font": font,
            "is_bold": "Bold" in font or "bold" in font,
        })
    return spans


def detect_inline_fraction(spans):
    """
    Detect if a single PyMuPDF line contains a fraction (numerator over denominator
    with a fraction bar character between them).

    Returns (numerator_spans, denominator_spans) or None.
    """
    # Find fraction bar spans: large size whitespace characters
    bar_spans = []
    for s in spans:
        cleaned = clean_text(s["text"])
        if s["size"] > 14 and not cleaned.strip():
            bar_spans.append(s)

    if not bar_spans:
        return None

    # Use the first fraction bar to split
    bar = bar_spans[0]
    bar_y = (bar["y0"] + bar["y1"]) / 2
    bar_x0 = bar["x0"]
    bar_x1 = bar["x1"]

    numerator = []
    denominator = []
    for s in spans:
        if s is bar:
            continue
        s_y = (s["y0"] + s["y1"]) / 2
        # Check x-overlap with the fraction bar
        x_overlap = min(s["x1"], bar_x1) - max(s["x0"], bar_x0)
        if x_overlap <= 0:
            # Outside the fraction bar's x-range - check if it's above or below
            if s_y < bar_y - 1:
                numerator.append(s)
            elif s_y > bar_y + 1:
                denominator.append(s)
            else:
                # At same y as bar - could be operator
                numerator.append(s)
        else:
            if s_y < bar_y - 1:
                numerator.append(s)
            elif s_y > bar_y + 1:
                denominator.append(s)

    if numerator and denominator:
        return (numerator, denominator)
    return None


def extract_page_content(page):
    """
    Extract content from a single page with:
    - Table detection (via find_tables → Markdown)
    - Formula reconstruction (sub/superscript detection)
    - Fraction detection (numerator/denominator → a/b notation)
    - Zero-width space cleanup

    Returns text string with embedded Markdown tables.
    """
    # 1. Find tables
    table_regions, table_markdowns = find_tables_on_page(page)

    # 2. Extract text using PyMuPDF's native line structure
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]

    raw_lines = []  # Each: {"text": str, "y": float, "y0": float, "y1": float, "x0": float, "x1": float}

    for block in blocks:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            line_bbox = line["bbox"]

            # Skip lines inside tables
            if any(is_inside_rect(line_bbox, trect, margin=5) for trect in table_regions):
                continue

            spans = extract_spans_from_line(line)
            if not spans:
                continue

            # Check for inline fraction (numerator and denominator in same PyMuPDF line)
            frac = detect_inline_fraction(spans)
            if frac:
                num_spans, den_spans = frac
                num_text = reconstruct_spans(num_spans)
                den_text = reconstruct_spans(den_spans)
                if num_text.strip() and den_text.strip():
                    text = f"{num_text.strip()}/{den_text.strip()}"
                else:
                    text = reconstruct_spans(spans)
            else:
                text = reconstruct_spans(spans)

            if text.strip():
                y_center = (line_bbox[1] + line_bbox[3]) / 2
                raw_lines.append({
                    "text": text,
                    "y": y_center,
                    "y0": line_bbox[1],
                    "y1": line_bbox[3],
                    "x0": line_bbox[0],
                    "x1": line_bbox[2],
                })

    # 3. Group raw lines into y-bands and detect inter-line fractions
    raw_lines.sort(key=lambda l: l["y"])

    bands = []  # Each: {"items": [...], "y_avg": float}
    for rl in raw_lines:
        if bands and abs(rl["y"] - bands[-1]["y_avg"]) < 4.0:
            bands[-1]["items"].append(rl)
            bands[-1]["y_avg"] = sum(i["y"] for i in bands[-1]["items"]) / len(bands[-1]["items"])
        else:
            bands.append({"items": [rl], "y_avg": rl["y"]})

    # 4. Process bands into output line items
    line_items = []
    i = 0
    while i < len(bands):
        band = bands[i]
        items = sorted(band["items"], key=lambda x: x["x0"])

        # Check if next band forms fractions with this band
        merged_with_next = False
        if i + 1 < len(bands):
            next_band = bands[i + 1]
            y_gap = next_band["y_avg"] - band["y_avg"]

            # Fraction heuristic: y-gap between 3 and 10pt
            if 3.0 < y_gap < 10.0:
                next_items = sorted(next_band["items"], key=lambda x: x["x0"])

                # Match items by x-overlap
                fractions = []
                used_bottom = set()

                for ti in items:
                    for bi in next_items:
                        if id(bi) in used_bottom:
                            continue
                        x_overlap = min(ti["x1"], bi["x1"]) - max(ti["x0"], bi["x0"])
                        min_width = min(ti["x1"] - ti["x0"], bi["x1"] - bi["x0"])
                        if min_width > 0 and x_overlap / min_width > 0.2:
                            fractions.append((ti, bi))
                            used_bottom.add(id(bi))
                            break

                if len(fractions) >= 1:
                    # Build fraction output sorted by x-position
                    fractions.sort(key=lambda f: f[0]["x0"])
                    parts = []
                    for ti, bi in fractions:
                        parts.append(f"{ti['text'].strip()}/{bi['text'].strip()}")

                    # Add unmatched items from both bands
                    for ti in items:
                        if id(ti) not in set(id(t) for t, _ in fractions):
                            parts.append(ti["text"].strip())
                    for bi in next_items:
                        if id(bi) not in used_bottom:
                            parts.append(bi["text"].strip())

                    merged_text = " ".join(parts)
                    line_items.append({
                        "text": merged_text,
                        "y": band["y_avg"],
                        "y0": band["items"][0]["y0"],
                        "y1": next_band["items"][-1]["y1"],
                        "x0": min(it["x0"] for it in items + next_items),
                        "x1": max(it["x1"] for it in items + next_items),
                    })
                    i += 2  # Skip both bands
                    merged_with_next = True

        if not merged_with_next:
            # Merge items within band by x-position
            if len(items) == 1:
                line_items.append(items[0])
            else:
                merged_text = " ".join(it["text"].strip() for it in items)
                line_items.append({
                    "text": merged_text,
                    "y": band["y_avg"],
                    "y0": items[0]["y0"],
                    "y1": items[-1]["y1"],
                    "x0": min(it["x0"] for it in items),
                    "x1": max(it["x1"] for it in items),
                })
            i += 1

    # 5. Add table markdowns at their y positions
    for trect, tmd in zip(table_regions, table_markdowns):
        table_y = trect.y0
        already_covered = any(abs(li["y"] - table_y) < 5 for li in line_items)
        if not already_covered:
            line_items.append({
                "text": f"\n{tmd}\n",
                "y": table_y,
                "x0": trect.x0,
                "x1": trect.x1,
            })

    line_items.sort(key=lambda l: l["y"])

    return "\n".join(item["text"] for item in line_items)


# ============================================================
# FULL DOCUMENT TEXT EXTRACTION
# ============================================================

def is_header_footer(text):
    """Check if a line is a page header/footer."""
    text = text.strip()
    if text.startswith("© CFA Institute"):
        return True
    if text in ("Practice Problems", "Solutions"):
        return True
    if re.match(r"^\d{1,3}$", text):
        return True
    # "40 Learning Module 1 ..." or "40 | Learning Module 1 ..."
    if re.match(r"^\d{1,3}\s*\|?\s*Learning Module\s+\d+", text):
        return True
    if re.match(r"^Learning Module\s+\d+", text):
        return True
    # Module name in running header (e.g., "Rates and Returns" alone on a line)
    # This is tricky - we skip this to avoid filtering body text
    return False


def extract_all_text(doc):
    """Extract all text from the PDF with table and formula awareness.
    Also captures module names from page headers before filtering them out.
    Returns: (text, module_names_dict)
    """
    all_lines = []
    module_names = {}
    for page in doc:
        page_text = extract_page_content(page)
        for line in page_text.split("\n"):
            stripped = line.strip()
            # Capture module name from header before filtering
            m = re.match(r"^\d{1,3}\s*\|?\s*Learning Module\s+(\d+)\s+(.+)$", stripped)
            if m:
                mod_num = int(m.group(1))
                mod_name = m.group(2).strip()
                if mod_num not in module_names:
                    module_names[mod_num] = mod_name

            if is_header_footer(line):
                continue
            all_lines.append(line)

    return "\n".join(all_lines), module_names


# ============================================================
# QUESTION / SECTION PARSING (unchanged from v2)
# ============================================================

def split_questions(content):
    """
    Split content into numbered questions.
    Also detect 'The following information relates to questions X-Y' markers
    and extract shared background information.

    Returns: (questions_dict, background_map)
    """
    lines = content.split("\n")

    question_starts = []
    q_num_pattern = re.compile(r"^(\d{1,2})\.\s")
    q_num_alone_pattern = re.compile(r"^(\d{1,2})\.$")

    for i, line in enumerate(lines):
        line_stripped = line.strip()
        m = q_num_pattern.match(line_stripped)
        if m:
            num = int(m.group(1))
            if 1 <= num <= 50:
                question_starts.append((i, num, "inline"))
                continue
        m2 = q_num_alone_pattern.match(line_stripped)
        if m2:
            num = int(m2.group(1))
            if 1 <= num <= 50:
                if i + 1 < len(lines) and lines[i + 1].strip():
                    next_stripped = lines[i + 1].strip()
                    if not re.match(r"^\d{1,2}\.\s", next_stripped):
                        question_starts.append((i, num, "alone"))

    # --- Detect background info markers ---
    bg_pattern = re.compile(r"The following information relates to questions", re.IGNORECASE)
    range_pattern = re.compile(r"(\d+)\s*[-\u2013\u2014]\s*(\d+)")

    bg_markers = []
    background_map = {}

    for i, line in enumerate(lines):
        if bg_pattern.search(line):
            range_start = None
            range_end = None
            range_line_idx = None

            for offset in range(1, min(4, len(lines) - i)):
                next_line = lines[i + offset].strip()
                rm = range_pattern.match(next_line)
                if rm:
                    range_start = int(rm.group(1))
                    range_end = int(rm.group(2))
                    range_line_idx = i + offset
                    break

            if range_start is not None:
                bg_content_start = range_line_idx + 1
                bg_content_end = len(lines)
                for q_idx, q_num, fmt in question_starts:
                    if q_idx >= bg_content_start:
                        bg_content_end = q_idx
                        break

                bg_lines = lines[bg_content_start:bg_content_end]
                bg_text = "\n".join(bg_lines).strip()
                bg_text = re.sub(r"\n{3,}", "\n\n", bg_text)

                for q_num in range(range_start, range_end + 1):
                    if q_num not in background_map:
                        background_map[q_num] = bg_text

                bg_markers.append((i, bg_content_end))

    bg_cut_starts = sorted([m[0] for m in bg_markers])

    # --- Build question text ---
    questions = {}
    for idx, (line_idx, q_num, fmt) in enumerate(question_starts):
        if idx + 1 < len(question_starts):
            end_line = question_starts[idx + 1][0]
        else:
            end_line = len(lines)

        actual_end = end_line
        for bg_start in bg_cut_starts:
            if line_idx < bg_start < end_line:
                actual_end = bg_start
                break

        q_lines = lines[line_idx:actual_end]

        if fmt == "inline":
            first_line = q_num_pattern.sub("", q_lines[0].strip(), count=1)
            q_lines[0] = first_line
        elif fmt == "alone":
            q_lines = q_lines[1:]

        text = "\n".join(q_lines).strip()
        text = re.sub(r"\n{3,}", "\n\n", text)

        if q_num not in questions:
            questions[q_num] = text

    return questions, background_map


def extract_sections(full_text):
    """Split text into PP and SOL sections."""
    pp_pattern = re.compile(r"^PRACTICE PROBLEMS\s*$", re.MULTILINE)
    sol_pattern = re.compile(r"^SOLUTIONS\s*$", re.MULTILINE)

    markers = []
    for m in pp_pattern.finditer(full_text):
        markers.append((m.start(), m.end(), "PP"))
    for m in sol_pattern.finditer(full_text):
        markers.append((m.start(), m.end(), "SOL"))

    markers.sort(key=lambda x: x[0])

    sections = []
    for i, (start, end, typ) in enumerate(markers):
        content_start = end + 1
        if i + 1 < len(markers):
            content_end = markers[i + 1][0]
        else:
            content_end = len(full_text)

        content = full_text[content_start:content_end].strip()
        sections.append((typ, content))

    return sections


def extract_module_names(full_text):
    """Extract module names from the text."""
    module_names = {}
    pattern = re.compile(r"Learning Module\s+(\d+)[^\n]*\n([^\n]+)")
    for match in pattern.finditer(full_text):
        num = int(match.group(1))
        name = match.group(2).strip()
        if num not in module_names:
            module_names[num] = name
    return module_names


# ============================================================
# MAIN PROCESSING
# ============================================================

def process_pdf(pdf_path, output_dir):
    """Process a single PDF and save JSON output."""
    print(f"\n{'='*60}")
    print(f"Processing: {os.path.basename(pdf_path)}")
    print(f"{'='*60}")

    doc = fitz.open(pdf_path)
    full_text, module_names = extract_all_text(doc)
    doc.close()

    print(f"Text length: {len(full_text)} characters")

    # Fallback: try extracting module names from body text if headers weren't captured
    if not module_names:
        module_names = extract_module_names(full_text)
    print(f"Found {len(module_names)} modules: {list(module_names.keys())}")

    sections = extract_sections(full_text)
    print(f"Found {len(sections)} sections")

    pp_sections = []
    sol_sections = []
    module_idx = 0

    for section_type, content in sections:
        if section_type == "PP":
            module_idx += 1
            questions, background_map = split_questions(content)
            pp_sections.append((module_idx, questions, background_map))
        elif section_type == "SOL":
            solutions, _ = split_questions(content)
            sol_sections.append((module_idx, solutions))

    all_items = []
    for mod_idx, questions, background_map in pp_sections:
        module_name = module_names.get(mod_idx, f"Module {mod_idx}")

        solutions = {}
        for sol_idx, sols in sol_sections:
            if sol_idx == mod_idx:
                solutions = sols
                break

        for q_num in sorted(questions.keys()):
            item = {
                "module_id": mod_idx,
                "module_name": module_name,
                "question_number": q_num,
                "question": questions[q_num],
                "solution": solutions.get(q_num, ""),
            }
            if q_num in background_map and background_map[q_num]:
                item["background_info"] = background_map[q_num]
            all_items.append(item)

        extra_sols = set(solutions.keys()) - set(questions.keys())
        extra_qs = set(questions.keys()) - set(solutions.keys())
        if extra_sols:
            print(f"  Module {mod_idx}: Extra solutions: {sorted(extra_sols)}")
        if extra_qs:
            print(f"  Module {mod_idx}: Missing solutions: {sorted(extra_qs)}")

    # Summary
    print(f"\nTotal questions extracted: {len(all_items)}")
    for mod_idx, questions, background_map in pp_sections:
        module_name = module_names.get(mod_idx, f"Module {mod_idx}")
        solutions = {}
        for sol_idx, sols in sol_sections:
            if sol_idx == mod_idx:
                solutions = sols
                break
        q_nums = sorted(questions.keys())
        s_nums = sorted(solutions.keys())
        match = "OK" if set(q_nums) == set(s_nums) else "MISMATCH"
        bg_count = len([q for q in q_nums if q in background_map])
        print(f"  Module {mod_idx} ({module_name}): Q={q_nums[0]}-{q_nums[-1]} ({len(q_nums)}), S={len(s_nums)} [{match}], BG={bg_count}")

    # Save JSON
    pdf_name = os.path.splitext(os.path.basename(pdf_path))[0]
    output_path = os.path.join(output_dir, f"{pdf_name}.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"Saved to: {output_path}")
    return len(all_items)


def main():
    pdf_dir = r"resources\CFA2026一级原版书+课后题\课后题26"
    output_dir = r"extracted_json"

    pdf_files = [
        "Volume 1 - Quantitive Methods 课后题.pdf",
        "Volume 2 - Economic 课后题.pdf",
        "Volume 3- Corporate Issuers 课后题.pdf",
        "Volume 4 - Financial Statement Analysis 课后题.pdf",
        "Volume 5 - Equity Investments 课后题.pdf",
        "Volume 6 - Fixed Income 课后题.pdf",
        "Volume 7 - Derivatives 课后题.pdf",
        "Volume 8 - Alternative Investments 课后题.pdf",
        "Volume 9 - Portfolio Management 课后题.pdf",
        "Volume 10 - Ethical and Professional Standards 课后题.pdf",
    ]

    os.makedirs(output_dir, exist_ok=True)

    total_questions = 0
    summary = []

    for pdf_name in pdf_files:
        pdf_path = os.path.join(pdf_dir, pdf_name)
        if not os.path.isfile(pdf_path):
            print(f"ERROR: File not found: {pdf_path}")
            continue

        try:
            count = process_pdf(pdf_path, output_dir)
            total_questions += count
            summary.append((pdf_name, count, "OK"))
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"ERROR processing {pdf_name}: {e}")
            summary.append((pdf_name, 0, "FAILED"))

    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    for pdf_name, count, status in summary:
        print(f"{pdf_name}: {count} questions [{status}]")
    print(f"\nTotal questions across all volumes: {total_questions}")


if __name__ == "__main__":
    main()
