import fitz
import json
import re
import sys
import os

def extract_page_lines(page):
    """Extract text from a page as a list of lines."""
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
    
    line_items = []
    for block in blocks:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            spans_data = []
            for span in line.get("spans", []):
                text = span["text"]
                if not text:
                    continue
                bbox = span["bbox"]
                font = span.get("font", "")
                is_bold = "Bold" in font or "bold" in font
                spans_data.append({
                    "text": text,
                    "x0": bbox[0],
                    "x1": bbox[2],
                    "y0": bbox[1],
                    "y1": bbox[3],
                    "size": span.get("size", 10),
                    "font": font,
                    "is_bold": is_bold,
                })
            
            if not spans_data:
                continue
            
            spans_data.sort(key=lambda s: s["x0"])
            
            merged = ""
            prev_x1 = None
            has_bold = False
            for s in spans_data:
                if prev_x1 is not None:
                    gap = s["x0"] - prev_x1
                    if gap > 1.0:
                        merged += " "
                merged += s["text"]
                prev_x1 = s["x1"]
                if s["is_bold"]:
                    has_bold = True
            
            merged = merged.strip()
            if not merged:
                continue
            
            y_center = sum(s["y0"] + s["y1"] for s in spans_data) / (2 * len(spans_data))
            x_start = min(s["x0"] for s in spans_data)
            
            line_items.append({
                "text": merged,
                "y": y_center,
                "x": x_start,
                "is_bold": has_bold,
                "size": spans_data[0]["size"],
            })
    
    line_items.sort(key=lambda l: l["y"])
    return line_items


def is_header_footer(text):
    """Check if a line is a page header/footer."""
    text = text.strip()
    if text.startswith("© CFA Institute"):
        return True
    if text in ("Practice Problems", "Solutions"):
        return True
    if re.match(r"^\d{1,3}$", text):
        return True
    if re.match(r"^\d{1,3}\s*\|\s*Learning Module", text):
        return True
    if re.match(r"^Learning Module\s+\d+", text):
        return True
    return False


def extract_all_text(doc):
    """Extract all text from the PDF."""
    all_lines = []
    for i, page in enumerate(doc):
        lines = extract_page_lines(page)
        for line in lines:
            if is_header_footer(line["text"]):
                continue
            all_lines.append(line["text"])
    
    return "\n".join(all_lines)


def split_questions(content):
    """
    Split content into numbered questions.
    Also detect 'The following information relates to questions X-Y' markers
    and extract shared background information.
    
    Returns: (questions_dict, background_map)
        questions_dict: {q_num: question_text}
        background_map: {q_num: background_text}  (only for questions that have background info)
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
    
    # --- Detect "The following information relates to questions X-Y" markers ---
    bg_pattern = re.compile(r"The following information relates to questions", re.IGNORECASE)
    range_pattern = re.compile(r"(\d+)\s*[-\u2013\u2014]\s*(\d+)")
    
    # bg_markers: list of (marker_line_idx, content_end_line_idx, range_start, range_end)
    bg_markers = []
    background_map = {}  # {q_num: background_text}
    
    for i, line in enumerate(lines):
        if bg_pattern.search(line):
            # Look for the range on the next 1-3 lines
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
                # Background content starts after the range line
                bg_content_start = range_line_idx + 1
                
                # Find the next question start at or after bg_content_start
                bg_content_end = len(lines)
                for q_idx, q_num, fmt in question_starts:
                    if q_idx >= bg_content_start:
                        bg_content_end = q_idx
                        break
                
                bg_lines = lines[bg_content_start:bg_content_end]
                bg_text = "\n".join(bg_lines).strip()
                bg_text = re.sub(r"\n{3,}", "\n\n", bg_text)
                
                # Assign to all questions in range
                for q_num in range(range_start, range_end + 1):
                    if q_num not in background_map:
                        background_map[q_num] = bg_text
                
                # Record marker position for cutting question text later
                bg_markers.append((i, bg_content_end))
    
    # Build a set of line indices where background markers start
    # These are used to cut question text (remove embedded background info)
    bg_cut_starts = sorted([m[0] for m in bg_markers])
    
    # --- Build question text, cutting at background markers ---
    questions = {}
    for idx, (line_idx, q_num, fmt) in enumerate(question_starts):
        if idx + 1 < len(question_starts):
            end_line = question_starts[idx + 1][0]
        else:
            end_line = len(lines)
        
        # If a background marker appears within this question's line range,
        # cut the question text at the marker position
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
    # Pattern: "Learning Module N" followed by the module name
    pattern = re.compile(r"Learning Module\s+(\d+)[^\n]*\n([^\n]+)")
    for match in pattern.finditer(full_text):
        num = int(match.group(1))
        name = match.group(2).strip()
        if num not in module_names:
            module_names[num] = name
    return module_names


def process_pdf(pdf_path, output_dir):
    """Process a single PDF and save JSON output."""
    print(f"\n{'='*60}")
    print(f"Processing: {os.path.basename(pdf_path)}")
    print(f"{'='*60}")
    
    doc = fitz.open(pdf_path)
    full_text = extract_all_text(doc)
    doc.close()
    
    print(f"Text length: {len(full_text)} characters")
    
    # Extract module names dynamically
    module_names = extract_module_names(full_text)
    print(f"Found {len(module_names)} modules: {list(module_names.keys())}")
    
    # Extract sections
    sections = extract_sections(full_text)
    print(f"Found {len(sections)} sections")
    
    # Pair PP and SOL sections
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
    
    # Build final result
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
            # Add background_info only if this question has shared context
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