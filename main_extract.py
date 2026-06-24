import fitz  # PyMuPDF
import json
import re

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)


def extract_page_text(page):
    """
    Extract text from a page using dict mode, grouping spans into rows
    based on y-coordinate proximity. Handles table columns by detecting
    significant horizontal gaps.
    """
    blocks = page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]
    
    spans = []
    for block in blocks:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            line_spans = []
            for span in line.get("spans", []):
                text = span["text"]
                if not text:
                    continue
                bbox = span["bbox"]
                y_center = (bbox[1] + bbox[3]) / 2
                line_spans.append({
                    "text": text,
                    "x0": bbox[0],
                    "x1": bbox[2],
                    "y0": bbox[1],
                    "y1": bbox[3],
                    "y_center": y_center,
                    "size": span.get("size", 10),
                    "font": span.get("font", ""),
                })
            if line_spans:
                # Merge adjacent spans on the same line into one line
                line_spans.sort(key=lambda s: s["x0"])
                merged_text = ""
                prev_x1 = None
                for s in line_spans:
                    if prev_x1 is not None:
                        gap = s["x0"] - prev_x1
                        if gap > 1.5:
                            merged_text += " "
                    merged_text += s["text"]
                    prev_x1 = s["x1"]
                
                y_center = line_spans[0]["y_center"]
                x0 = line_spans[0]["x0"]
                spans.append({
                    "text": merged_text.strip(),
                    "x0": min(s["x0"] for s in line_spans),
                    "x1": max(s["x1"] for s in line_spans),
                    "y_center": y_center,
                })
    
    if not spans:
        return ""
    
    # Group into rows by y-coordinate
    spans.sort(key=lambda s: s["y_center"])
    
    rows = []
    current_row = [spans[0]]
    current_y = spans[0]["y_center"]
    
    for span in spans[1:]:
        if abs(span["y_center"] - current_y) < 4:
            current_row.append(span)
        else:
            rows.append(current_row)
            current_row = [span]
            current_y = span["y_center"]
    rows.append(current_row)
    
    # Build output lines
    lines = []
    for row in rows:
        row.sort(key=lambda s: s["x0"])
        
        if len(row) == 1:
            lines.append(row[0]["text"])
        else:
            # Multiple items on same line - could be table columns
            parts = []
            for i, span in enumerate(row):
                if i > 0:
                    gap = span["x0"] - row[i-1]["x1"]
                    if gap > 20:
                        parts.append(" | ")
                    elif gap > 2:
                        parts.append(" ")
                parts.append(span["text"])
            lines.append("".join(parts))
    
    return "\n".join(lines)


def clean_text(text):
    """Clean up extracted text: remove headers/footers, normalize whitespace."""
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        line = line.strip()
        # Skip page headers/footers
        if line.startswith("© CFA Institute"):
            continue
        if line in ("Practice Problems", "Solutions"):
            continue
        if re.match(r"^\d+$", line) and len(line) <= 3:
            # Skip standalone page numbers
            continue
        if re.match(r"^Learning Module \d+", line):
            continue
        if line:
            cleaned.append(line)
    return "\n".join(cleaned)


# Module info derived from PDF analysis
MODULES = [
    {"id": 1, "name": "Rates and Returns"},
    {"id": 2, "name": "Time Value of Money in Finance"},
    {"id": 3, "name": "Statistical Measures of Asset Returns"},
    {"id": 4, "name": "Probability Trees and Conditional Expectations"},
    {"id": 5, "name": "Portfolio Mathematics"},
    {"id": 6, "name": "Simulation Methods"},
    {"id": 7, "name": "Estimation and Inference"},
    {"id": 8, "name": "Hypothesis Testing"},
    {"id": 9, "name": "Correlation and Regression"},  # Placeholder name
    {"id": 10, "name": "Simple Linear Regression"},
    {"id": 11, "name": "Introduction to Big Data Techniques"},
]


def extract_sections(text):
    """
    Split the full text into sections by PRACTICE PROBLEMS and SOLUTIONS markers.
    Returns a list of (module_index, section_type, content) tuples.
    """
    # Find all PRACTICE PROBLEMS and SOLUTIONS markers
    pp_pattern = re.compile(r"^PRACTICE PROBLEMS\s*$", re.MULTILINE)
    sol_pattern = re.compile(r"^SOLUTIONS\s*$", re.MULTILINE)
    
    markers = []
    for m in pp_pattern.finditer(text):
        markers.append((m.start(), "PP"))
    for m in sol_pattern.finditer(text):
        markers.append((m.start(), "SOL"))
    
    markers.sort(key=lambda x: x[0])
    
    sections = []
    for i, (pos, typ) in enumerate(markers):
        # Content goes from end of marker to start of next marker (or end of text)
        content_start = text.index("\n", pos) + 1 if "\n" in text[pos:] else len(text)
        if i + 1 < len(markers):
            content_end = markers[i + 1][0]
        else:
            content_end = len(text)
        
        content = text[content_start:content_end]
        sections.append((typ, content))
    
    return sections


def split_numbered_items(text):
    """
    Split text into numbered items.
    Handles patterns like "1. text", "2. text", etc.
    Returns a dict mapping number -> text.
    """
    # Pattern: number followed by period or tab at start of line
    # The number may have leading whitespace
    pattern = re.compile(r"(?:^|\n)\s*(\d+)\.\s*", re.MULTILINE)
    
    matches = list(pattern.finditer(text))
    items = {}
    
    for i, match in enumerate(matches):
        num = int(match.group(1))
        start = match.end()
        if i + 1 < len(matches):
            end = matches[i + 1].start()
        else:
            end = len(text)
        
        item_text = text[start:end].strip()
        # Clean up the item text
        item_text = re.sub(r"\n{3,}", "\n\n", item_text)
        items[num] = item_text
    
    return items


# Main extraction
print("Extracting text from all pages...")
all_pages_text = []
for i, page in enumerate(doc):
    text = extract_page_text(page)
    all_pages_text.append(text)

full_text = "\n".join(all_pages_text)
full_text = clean_text(full_text)

print(f"Total cleaned text length: {len(full_text)}")

# Extract sections
sections = extract_sections(full_text)
print(f"Found {len(sections)} sections")

# Parse sections into modules
# Sections alternate: PP, SOL, PP, SOL, ...
results = []
current_module_idx = 0

for section_type, content in sections:
    if section_type == "PP":
        current_module_idx += 1
        problems = split_numbered_items(content)
        
        # Find corresponding solutions
    elif section_type == "SOL":
        solutions = split_numbered_items(content)
        
        # Match with current module
        if current_module_idx > 0:
            module_info = MODULES[current_module_idx - 1] if current_module_idx <= len(MODULES) else {"id": current_module_idx, "name": f"Module {current_module_idx}"}
            
            # Get all problem numbers
            all_nums = sorted(set(list(problems.keys()) + list(solutions.keys())) if section_type == "SOL" else list(problems.keys()))
            
            # Actually we need to handle this differently - problems and solutions are in different sections
            pass

# Redesign: collect PP and SOL sections, then pair them
pp_sections = []
sol_sections = []
current_module_idx = 0

for section_type, content in sections:
    if section_type == "PP":
        current_module_idx += 1
        problems = split_numbered_items(content)
        pp_sections.append((current_module_idx, problems))
    elif section_type == "SOL":
        solutions = split_numbered_items(content)
        sol_sections.append((current_module_idx, solutions))

print(f"Found {len(pp_sections)} problem sections and {len(sol_sections)} solution sections")

# Build final result
all_items = []
for mod_idx, problems in pp_sections:
    module_info = MODULES[mod_idx - 1] if mod_idx <= len(MODULES) else {"id": mod_idx, "name": f"Module {mod_idx}"}
    
    # Find matching solutions
    solutions = {}
    for sol_idx, sols in sol_sections:
        if sol_idx == mod_idx:
            solutions = sols
            break
    
    for q_num in sorted(problems.keys()):
        item = {
            "module_id": module_info["id"],
            "module_name": module_info["name"],
            "question_number": q_num,
            "question": problems[q_num],
            "solution": solutions.get(q_num, ""),
        }
        all_items.append(item)

print(f"Total questions extracted: {len(all_items)}")

# Save to JSON
output_path = "cfa_quantitive_methods_problems.json"
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(all_items, f, ensure_ascii=False, indent=2)

print(f"Saved to {output_path}")

# Print summary
for mod_idx, problems in pp_sections:
    module_info = MODULES[mod_idx - 1] if mod_idx <= len(MODULES) else {"id": mod_idx, "name": f"Module {mod_idx}"}
    solutions = {}
    for sol_idx, sols in sol_sections:
        if sol_idx == mod_idx:
            solutions = sols
            break
    print(f"  Module {mod_idx} ({module_info['name']}): {len(problems)} problems, {len(solutions)} solutions")
