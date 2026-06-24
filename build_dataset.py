"""
Merge all extracted JSON files into a single structured dataset for the quiz app.
Parses multiple-choice options (A/B/C) from question text and extracts correct answers.
"""
import json
import re
import os

JSON_DIR = "extracted_json"
OUTPUT_DIR = "quiz_app"

VOLUMES = [
    (1, "Quantitive Methods", "Volume 1 - Quantitive Methods 课后题.json"),
    (2, "Economics", "Volume 2 - Economic 课后题.json"),
    (3, "Corporate Issuers", "Volume 3- Corporate Issuers 课后题.json"),
    (4, "Financial Statement Analysis", "Volume 4 - Financial Statement Analysis 课后题.json"),
    (5, "Equity Investments", "Volume 5 - Equity Investments 课后题.json"),
    (6, "Fixed Income", "Volume 6 - Fixed Income 课后题.json"),
    (7, "Derivatives", "Volume 7 - Derivatives 课后题.json"),
    (8, "Alternative Investments", "Volume 8 - Alternative Investments 课后题.json"),
    (9, "Portfolio Management", "Volume 9 - Portfolio Management 课后题.json"),
    (10, "Ethical and Professional Standards", "Volume 10 - Ethical and Professional Standards 课后题.json"),
]


def parse_options(question_text):
    """
    Parse A/B/C options from question text.
    Returns (stem, options_dict) or (question_text, None) if no options found.
    
    Handles formats like:
      <sup>A.</sup> text  <sup>B.</sup> text  <sup>C.</sup> text  (inline sup tags)
      A.  text             B.  text            C.  text            (space-separated)
      A.\n text            B.\n text           C.\n text           (line-separated)
      A. text B. text C. text                                  (inline, no newlines)
      Options embedded in <table> rows with <td>A.</td> markers
    """
    original_text = question_text

    # --- Strategy 1: <sup>X.</sup> markers (need >= 2) ---
    sup_pattern = re.compile(r'<sup>\s*([ABC])\.\s*</sup>', re.IGNORECASE)
    sup_matches = list(sup_pattern.finditer(question_text))

    if len(sup_matches) >= 2:
        # Deduplicate - keep only first occurrence of each letter
        seen = set()
        filtered = []
        for m in sup_matches:
            letter = m.group(1).upper()
            if letter not in seen:
                seen.add(letter)
                filtered.append(m)

        if len(filtered) >= 2:
            stem = question_text[:filtered[0].start()].strip()
            stem = re.sub(r'\n+', '\n', stem).strip()

            options = {}
            for i, m in enumerate(filtered):
                letter = m.group(1).upper()
                content_start = m.end()
                if i + 1 < len(filtered):
                    content_end = filtered[i + 1].start()
                else:
                    content_end = len(question_text)
                content = question_text[content_start:content_end]
                # Clean: remove trailing sup tags, collapse whitespace
                content = re.sub(r'<sup>.*?</sup>', '', content, flags=re.DOTALL)
                content = re.sub(r'<sub>.*?</sub>', '', content, flags=re.DOTALL)
                content = re.sub(r'\s+', ' ', content).strip()
                options[letter] = content

            return stem, options if options else None

    # --- Strategy 2: line-based A. B. C. markers (fallback) ---
    option_pattern = re.compile(r'(?:^|\n)([ABC])\.\s*', re.MULTILINE)
    matches = list(option_pattern.finditer(question_text))

    # Deduplicate - keep only first occurrence of each letter
    seen = set()
    filtered_matches = []
    for m in matches:
        letter = m.group(1)
        if letter not in seen:
            seen.add(letter)
            filtered_matches.append(m)

    if len(filtered_matches) >= 2:
        # Stem is everything before the first option marker
        first_pos = filtered_matches[0].start()
        stem = question_text[:first_pos].strip()
        stem = re.sub(r'\n+', '\n', stem).strip()

        options = {}
        for i, m in enumerate(filtered_matches):
            letter = m.group(1)
            content_start = m.end()
            if i + 1 < len(filtered_matches):
                content_end = filtered_matches[i + 1].start()
                content = question_text[content_start:content_end]
            else:
                content = question_text[content_start:]
            content = content.strip()
            content = re.sub(r'\n+', ' ', content)
            content = re.sub(r'\s+', ' ', content).strip()
            options[letter] = content

        return stem, options if options else None

    # --- Strategy 3: Inline A. B. C. markers (all on same line) ---
    # Normalize <sup>X.</sup> to X. first so mixed formats are handled
    normalized = re.sub(r'<sup>\s*([ABC])\.\s*</sup>', r'\1.', question_text, flags=re.IGNORECASE)
    # Look for A. ... B. ... C. ... pattern inline (possibly across newlines)
    inline_re = re.compile(
        r'\bA\.\s+(.+?)\s+B\.\s+(.+?)\s+C\.\s+(.+)',
        re.DOTALL
    )
    inline_matches = list(inline_re.finditer(normalized))
    if inline_matches:
        # Take the last match (options are typically at the end)
        m = inline_matches[-1]
        stem = normalized[:m.start()].strip()
        stem = re.sub(r'\n+', '\n', stem).strip()
        # Clean option content
        options = {}
        for letter, raw in [('A', m.group(1)), ('B', m.group(2)), ('C', m.group(3))]:
            clean = re.sub(r'\s+', ' ', raw).strip()
            # Remove trailing periods
            clean = clean.rstrip('.').strip()
            options[letter] = clean
        if all(options.values()):
            return stem, options

    # --- Strategy 4: Options embedded in HTML table ---
    # Look for <table> containing rows/cells with A./B./C. markers
    table_re = re.compile(r'<table>(.*?)</table>', re.DOTALL)
    for table_m in table_re.finditer(question_text):
        table_html = table_m.group(0)
        table_inner = table_m.group(1)
        rows = re.findall(r'<tr>(.*?)</tr>', table_inner, re.DOTALL)

        options = {}
        option_rows_info = []  # (row_idx, letter) for cleanup

        for row_idx, row in enumerate(rows):
            cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
            cells_stripped = [c.strip() for c in cells]

            # Case A: <td colspan="7">A. text</td> — option text in single cell
            for cell_idx, cell in enumerate(cells_stripped):
                cm = re.match(r'^([ABC])\.\s*(.*)', cell, re.IGNORECASE)
                if cm:
                    letter = cm.group(1).upper()
                    content = cm.group(2).strip()
                    # Only store if content is non-empty
                    # (if empty, Case B will handle multi-cell rows)
                    if content and letter not in options:
                        options[letter] = content
                        option_rows_info.append((row_idx, letter))

            # Case B: <td>A.</td><td>value1</td><td>value2</td> — letter in first cell
            if cells_stripped and not any(re.match(r'^[ABC]\.', c, re.IGNORECASE) for c in cells_stripped[1:]):
                first_cell = cells_stripped[0]
                cm = re.match(r'^([ABC])\.\s*$', first_cell, re.IGNORECASE)
                if cm:
                    letter = cm.group(1).upper()
                    if letter not in options:
                        remaining = cells_stripped[1:]
                        content = ' '.join(remaining).strip()
                        options[letter] = content
                        option_rows_info.append((row_idx, letter))

        if len(options) >= 2:
            # Build cleaned stem: remove option rows from the table
            option_row_indices = set(ri for ri, _ in option_rows_info)
            if option_row_indices:
                cleaned_rows = []
                for row_idx, row in enumerate(rows):
                    if row_idx not in option_row_indices:
                        cleaned_rows.append('<tr>' + row + '</tr>')
                if cleaned_rows:
                    cleaned_table = '<table>' + ''.join(cleaned_rows) + '</table>'
                    cleaned_text = question_text[:table_m.start()] + cleaned_table + question_text[table_m.end():]
                else:
                    # All rows were options — remove the entire table
                    cleaned_text = question_text[:table_m.start()] + question_text[table_m.end():]
            else:
                cleaned_text = question_text

            stem = cleaned_text.strip()
            stem = re.sub(r'\n+', '\n', stem).strip()
            # Clean option values
            for k in options:
                options[k] = re.sub(r'\s+', ' ', options[k]).strip()

            return stem, options

    return question_text.strip(), None


def extract_correct_answer(solution_text):
    """Extract the correct answer letter from solution text like 'C is correct.'"""
    # Pattern: "X is correct" at the start
    match = re.match(r'^([ABC])\s+is\s+correct', solution_text.strip(), re.IGNORECASE)
    if match:
        return match.group(1).upper()
    
    # Fallback: look for "X is correct" anywhere
    match = re.search(r'([ABC])\s+is\s+correct', solution_text, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    
    # Another pattern: "X is the best"
    match = re.search(r'^([ABC])\s+is\s+(?:the\s+)?best', solution_text.strip(), re.IGNORECASE)
    if match:
        return match.group(1).upper()
    
    return None


def is_matching_question(question_text):
    """Check if this is a matching-type question."""
    return bool(re.match(r'^\s*Match\b', question_text.strip(), re.IGNORECASE))


def parse_matching_question(question_text, solution_text):
    """
    Parse matching question items, targets, and correct matches.
    
    Expected question format:
        Match the ...
        A. Item text
        I. Target text
        B. Item text
        II. Target text
        C. Item text
        III. Target text
    
    Expected solution format:
        A.\t III
        B.\t I
        C.\t II
    
    Returns dict with: stem, match_items, match_targets, correct_matches
    Or None if parsing fails.
    """
    # Extract letter items: A. text, B. text, C. text (up to next item/target marker)
    item_pattern = re.compile(r'(?:^|\n)([A-F])\.\s*(.+?)(?=\n[A-F]\.|\nI{1,3}\.|\nIV\.|\nV\.|\nVI{0,3}\.|\Z)', re.DOTALL)
    items = {}
    for m in item_pattern.finditer(question_text):
        letter = m.group(1)
        text = re.sub(r'\s+', ' ', m.group(2).strip())
        if letter not in items:
            items[letter] = text
    
    # Extract roman numeral targets: I. text, II. text, III. text
    target_pattern = re.compile(r'(?:^|\n)(I{1,3})\.\s*(.+?)(?=\n[A-F]\.|\nI{1,3}\.|\Z)', re.DOTALL)
    targets = {}
    for m in target_pattern.finditer(question_text):
        numeral = m.group(1)
        text = re.sub(r'\s+', ' ', m.group(2).strip())
        if numeral not in targets:
            targets[numeral] = text
    
    if len(items) < 2 or len(targets) < 2:
        return None
    
    # Parse solution: "A.\t III\nB.\t I\nC.\t II"
    correct_matches = {}
    for line in solution_text.split('\n'):
        line = line.strip()
        m = re.match(r'^([A-F])\s*[.\t:，,-]?\s*(I{1,3})\b', line)
        if m:
            correct_matches[m.group(1)] = m.group(2)
    
    if len(correct_matches) < 2:
        return None
    
    # Stem is everything before the first item marker
    first_item_pos = question_text.find('\n')
    stem_raw = question_text
    # Find the position of the first "A." that starts a line
    first_a = re.search(r'(?:^|\n)([A-F])\.', question_text)
    if first_a:
        stem_raw = question_text[:first_a.start()].strip()
    
    return {
        'stem': re.sub(r'\n+', '\n', stem_raw).strip(),
        'match_items': items,
        'match_targets': targets,
        'correct_matches': correct_matches,
    }


def process():
    all_questions = []
    
    for vol_id, vol_name, filename in VOLUMES:
        filepath = os.path.join(JSON_DIR, filename)
        if not os.path.isfile(filepath):
            print(f"WARNING: {filepath} not found, skipping")
            continue
        
        with open(filepath, "r", encoding="utf-8") as f:
            items = json.load(f)
        
        for item in items:
            q_id = f"{vol_id}-{item['module_id']}-{item['question_number']}"
            
            background_info = item.get("background_info", "")
            background_group = item.get("background_group", None)
            question_text = item["question"]
            solution_text = item["solution"]
            
            entry = {
                "id": q_id,
                "volume_id": vol_id,
                "volume_name": vol_name,
                "module_id": item["module_id"],
                "module_name": item.get("module_name", f"Module {item['module_id']}"),
                "question_number": item["question_number"],
                "background_info": background_info.strip() if background_info else None,
                "background_group": background_group,
                "solution": solution_text.strip(),
            }
            
            # Check if this is a matching question
            if is_matching_question(question_text):
                parsed = parse_matching_question(question_text, solution_text)
                if parsed:
                    entry["question_type"] = "matching"
                    entry["question_stem"] = parsed["stem"]
                    entry["match_items"] = parsed["match_items"]
                    entry["match_targets"] = parsed["match_targets"]
                    entry["correct_matches"] = parsed["correct_matches"]
                    all_questions.append(entry)
                    continue
            
            # Default: multiple-choice / open-ended
            stem, options = parse_options(question_text)
            correct = extract_correct_answer(solution_text)
            
            entry["question_type"] = "multiple_choice" if options else "open_ended"
            entry["question_stem"] = stem
            entry["options"] = options
            entry["correct_answer"] = correct
            
            all_questions.append(entry)
        
        print(f"  {vol_name}: {len(items)} questions")
    
    # Generate data.js
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, "data.js")
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("// Auto-generated CFA quiz dataset\n")
        f.write(f"// Total questions: {len(all_questions)}\n")
        f.write("const QUIZ_DATA = ")
        json.dump(all_questions, f, ensure_ascii=False, indent=2)
        f.write(";\n")
    
    # Stats
    mc_count = sum(1 for q in all_questions if q.get("question_type") == "multiple_choice")
    match_count = sum(1 for q in all_questions if q.get("question_type") == "matching")
    oe_count = sum(1 for q in all_questions if q.get("question_type") == "open_ended")
    correct_found = sum(1 for q in all_questions if q.get("correct_answer"))
    bg_count = sum(1 for q in all_questions if q.get("background_info"))
    bg_group_count = len(set(q.get("background_group") for q in all_questions if q.get("background_group")))
    
    print(f"\nDataset generated: {output_path}")
    print(f"  Total questions: {len(all_questions)}")
    print(f"  Multiple-choice: {mc_count}")
    print(f"  Matching: {match_count}")
    print(f"  Open-ended: {oe_count}")
    print(f"  Correct answer extracted: {correct_found}")
    print(f"  Missing correct answer: {mc_count - correct_found}")
    print(f"  With background_info: {bg_count}")
    print(f"  Unique background groups: {bg_group_count}")


if __name__ == "__main__":
    process()
