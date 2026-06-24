import fitz  # PyMuPDF
import json
import re
import sys
import os

# Use PDF path from command line argument, or fall back to default
if len(sys.argv) > 1:
    pdf_path = sys.argv[1]
else:
    pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"

if not os.path.isfile(pdf_path):
    print(f"ERROR: PDF file not found: {pdf_path}")
    sys.exit(1)

print(f"Opening PDF: {pdf_path}")
doc = fitz.open(pdf_path)


def extract_page_lines(page):
    """
    Extract text from a page as a list of lines, where each line is a dict with:
    - text: the merged text of all spans on that line
    - y: vertical position
    - x: horizontal start position
    - is_bold: whether any span is bold
    """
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
            
            # Merge spans into line text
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
    
    # Sort by y position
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
        return True  # Standalone page numbers
    if re.match(r"^\d{1,3}\s*\|\s*Learning Module", text):
        return True
    if re.match(r"^Learning Module\s+\d+", text):
        return True
    # Module name on its own line followed by page number
    # These are handled by context
    return False


def extract_all_text():
    """
    Extract all text from the PDF, page by page.
    Returns full cleaned text with page boundaries marked.
    """
    all_lines = []
    for i, page in enumerate(doc):
        lines = extract_page_lines(page)
        for line in lines:
            if is_header_footer(line["text"]):
                continue
            all_lines.append(line["text"])
    
    return "\n".join(all_lines)


# Updated module names from PDF analysis
MODULES = {
    1: "Rates and Returns",
    2: "Time Value of Money in Finance",
    3: "Statistical Measures of Asset Returns",
    4: "Probability Trees and Conditional Expectations",
    5: "Portfolio Mathematics",
    6: "Simulation Methods",
    7: "Estimation and Inference",
    8: "Hypothesis Testing",
    9: "Parametric and Non-Parametric Tests of Independence",
    10: "Simple Linear Regression",
    11: "Introduction to Big Data Techniques",
}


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
        content_start = end + 1  # Skip the newline after marker
        if i + 1 < len(markers):
            content_end = markers[i + 1][0]
        else:
            content_end = len(full_text)
        
        content = full_text[content_start:content_end].strip()
        sections.append((typ, content))
    
    return sections


def split_questions(content):
    """
    Split content into numbered questions.
    A question number is a number followed by a period at the START of a line,
    where the number is small (1-99) and the line is not part of a table or formula.
    """
    lines = content.split("\n")
    
    # Find all potential question starts
    # Pattern: line that starts with a number followed by period and space/tab
    # Also handles "N." on its own line (no trailing text)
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
        # Check for number alone on a line (e.g., "4.")
        m2 = q_num_alone_pattern.match(line_stripped)
        if m2:
            num = int(m2.group(1))
            if 1 <= num <= 50:
                # Make sure next line has actual content (not another number)
                if i + 1 < len(lines) and lines[i + 1].strip():
                    next_stripped = lines[i + 1].strip()
                    # Don't treat as question if next line starts with another number (could be table data)
                    if not re.match(r"^\d{1,2}\.\s", next_stripped):
                        question_starts.append((i, num, "alone"))
    
    # Group by question number and extract text
    questions = {}
    for idx, (line_idx, q_num, fmt) in enumerate(question_starts):
        if idx + 1 < len(question_starts):
            end_line = question_starts[idx + 1][0]
        else:
            end_line = len(lines)
        
        # Get the text lines
        q_lines = lines[line_idx:end_line]
        
        # Remove the number prefix from first line
        if fmt == "inline":
            # "N. text..." -> "text..."
            first_line = q_num_pattern.sub("", q_lines[0].strip(), count=1)
            q_lines[0] = first_line
        elif fmt == "alone":
            # "N." on its own line -> remove it entirely
            q_lines = q_lines[1:]
        
        text = "\n".join(q_lines).strip()
        # Clean up excessive blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        
        # Only keep if we haven't seen this number before (avoid duplicates from "1-3" patterns)
        if q_num not in questions:
            questions[q_num] = text
    
    return questions


# Main extraction
print("Extracting text...")
full_text = extract_all_text()
print(f"Total text length: {len(full_text)}")

# Also save cleaned text
with open("pdf_cleaned.txt", "w", encoding="utf-8") as f:
    f.write(full_text)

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
        questions = split_questions(content)
        pp_sections.append((module_idx, questions))
    elif section_type == "SOL":
        solutions = split_questions(content)
        sol_sections.append((module_idx, solutions))

# Build final result
all_items = []
for mod_idx, questions in pp_sections:
    module_name = MODULES.get(mod_idx, f"Module {mod_idx}")
    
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
        all_items.append(item)
    
    extra_sols = set(solutions.keys()) - set(questions.keys())
    if extra_sols:
        print(f"  WARNING: Module {mod_idx} has extra solutions: {sorted(extra_sols)}")

print(f"\nTotal questions extracted: {len(all_items)}")

# Summary
for mod_idx, questions in pp_sections:
    module_name = MODULES.get(mod_idx, f"Module {mod_idx}")
    solutions = {}
    for sol_idx, sols in sol_sections:
        if sol_idx == mod_idx:
            solutions = sols
            break
    q_nums = sorted(questions.keys())
    s_nums = sorted(solutions.keys())
    match = "OK" if set(q_nums) == set(s_nums) else "MISMATCH"
    print(f"  Module {mod_idx} ({module_name}): Q={q_nums}, S={s_nums} [{match}]")

# Save JSON
output_path = "cfa_quantitive_methods_problems.json"
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(all_items, f, ensure_ascii=False, indent=2)

print(f"\nSaved to {output_path}")
