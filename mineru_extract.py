"""
MinerU API Integration for CFA PDF Extraction.

Uploads PDFs to MinerU's precision parsing API (VLM model with formula + table support),
downloads the resulting Markdown, and parses it into structured JSON.

Workflow:
  1. Batch upload local PDFs → get upload URLs → PUT files
  2. Poll for completion
  3. Download result zip → extract full.md (Markdown with LaTeX formulas + tables)
  4. Parse Markdown into question/solution JSON

Usage:
  python mineru_extract.py              # Process all 10 volumes
  python mineru_extract.py --vol 1      # Process specific volume
"""

import sys
import os
import io
import re
import json
import time
import zipfile
import requests
import argparse

if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ============================================================
# CONFIGURATION
# ============================================================

TOKEN = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiI5NDEwMDQ5OCIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc4MjIxMjQ3MCwiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiIiwib3BlbklkIjpudWxsLCJ1dWlkIjoiNWFiZmRmNTMtMDk5My00MjE0LThhNWQtYjBhNTUyZGI5NTc1IiwiZW1haWwiOiIiLCJleHAiOjE3ODk5ODg0NzB9.eNSkRnqjtSKPgaCgh4EY18C74QpZmrlU7jLlo2LDOzPc55hXUU3Kl7-QYpZsZI3fgt0FDPmKIkMIw8wFhe4fNA"

API_BASE = "https://mineru.net/api/v4"
PDF_DIR = r"resources\CFA2026一级原版书+课后题\课后题26"
OUTPUT_DIR = r"extracted_json"
MD_CACHE_DIR = r"mineru_markdown_cache"  # Cache downloaded markdown

PDF_FILES = [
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

POLL_INTERVAL = 10  # seconds
POLL_TIMEOUT = 600  # 10 minutes per batch


def get_headers():
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {TOKEN}",
    }


# ============================================================
# STEP 1: Batch Upload
# ============================================================

def batch_upload(files_info):
    """
    Upload local files using MinerU's batch upload API.

    Args:
        files_info: list of (file_path, file_name) tuples

    Returns:
        batch_id: str or None
    """
    print(f"\n{'='*60}")
    print(f"Uploading {len(files_info)} files to MinerU...")
    print(f"{'='*60}")

    url = f"{API_BASE}/file-urls/batch"
    data = {
        "files": [
            {"name": fname}
            for _, fname in files_info
        ],
        "model_version": "vlm",
        "enable_formula": True,
        "enable_table": True,
        "language": "en",
    }

    resp = requests.post(url, headers=get_headers(), json=data)
    result = resp.json()

    if result.get("code") != 0:
        print(f"ERROR: Upload request failed: {result.get('msg', 'Unknown error')}")
        print(f"  Full response: {json.dumps(result, indent=2)}")
        return None

    batch_id = result["data"]["batch_id"]
    upload_urls = result["data"]["file_urls"]
    print(f"Batch ID: {batch_id}")

    # Upload each file
    for i, (file_path, file_name) in enumerate(files_info):
        upload_url = upload_urls[i]
        print(f"  Uploading {file_name}...", end=" ")

        try:
            with open(file_path, "rb") as f:
                put_resp = requests.put(upload_url, data=f)
            if put_resp.status_code in (200, 201):
                print("OK")
            else:
                print(f"FAILED (HTTP {put_resp.status_code})")
                print(f"  Response: {put_resp.text[:200]}")
        except Exception as e:
            print(f"ERROR: {e}")
            return None

    print("All files uploaded successfully.")
    return batch_id


# ============================================================
# STEP 2: Poll for Results
# ============================================================

def poll_batch_results(batch_id, file_names, timeout=POLL_TIMEOUT):
    """
    Poll MinerU batch processing until all files are done.

    Returns:
        dict: {file_name: full_zip_url} for completed files
    """
    print(f"\n{'='*60}")
    print(f"Waiting for MinerU to process {len(file_names)} files...")
    print(f"{'='*60}")

    url = f"{API_BASE}/extract-results/batch/{batch_id}"
    start_time = time.time()

    while time.time() - start_time < timeout:
        resp = requests.get(url, headers=get_headers())
        result = resp.json()

        if result.get("code") != 0:
            print(f"ERROR polling: {result.get('msg')}")
            time.sleep(POLL_INTERVAL)
            continue

        extract_results = result["data"].get("extract_result", [])

        # Count states
        done = 0
        failed = 0
        running = 0
        pending = 0

        for er in extract_results:
            state = er.get("state", "")
            if state == "done":
                done += 1
            elif state == "failed":
                failed += 1
            elif state == "running":
                running += 1
            else:
                pending += 1

        elapsed = int(time.time() - start_time)
        progress_info = ""
        for er in extract_results:
            if er.get("state") == "running":
                ep = er.get("extract_progress", {})
                if ep:
                    progress_info = f" ({ep.get('extracted_pages', '?')}/{ep.get('total_pages', '?')} pages)"
                break

        print(f"  [{elapsed}s] Done: {done}/{len(extract_results)}, "
              f"Running: {running}{progress_info}, Pending: {pending}, Failed: {failed}")

        if done == len(file_names):
            print("All files processed!")
            break

        if failed > 0 and done + failed == len(file_names):
            print(f"Processing complete with {failed} failures.")
            break

        time.sleep(POLL_INTERVAL)

    # Collect results
    results = {}
    for er in extract_results:
        fname = er.get("file_name", "")
        state = er.get("state", "")
        if state == "done":
            results[fname] = er.get("full_zip_url", "")
            print(f"  {fname}: DONE")
        elif state == "failed":
            err = er.get("err_msg", "Unknown error")
            print(f"  {fname}: FAILED - {err}")
        else:
            print(f"  {fname}: Still {state} (timeout)")

    return results


# ============================================================
# STEP 3: Download and Extract Markdown
# ============================================================

def download_and_extract_markdown(zip_url, output_path):
    """
    Download the result zip and extract full.md (the Markdown content).
    Also extracts any JSON content_list if available.

    Returns:
        markdown_text: str or None
    """
    try:
        resp = requests.get(zip_url, timeout=120)
        if resp.status_code != 200:
            print(f"  Download failed: HTTP {resp.status_code}")
            return None

        zf = zipfile.ZipFile(io.BytesIO(resp.content))

        # Find the markdown file (full.md)
        md_files = [n for n in zf.namelist() if n.endswith(".md")]
        if not md_files:
            print(f"  No markdown file found in zip. Contents: {zf.namelist()}")
            return None

        md_content = zf.read(md_files[0]).decode("utf-8")

        # Save markdown
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        print(f"  Saved markdown ({len(md_content)} chars) to {output_path}")

        # Also check for content_list.json (structured content)
        json_files = [n for n in zf.namelist() if "content_list" in n and n.endswith(".json")]
        if json_files:
            json_content = zf.read(json_files[0]).decode("utf-8")
            json_path = output_path.replace(".md", "_content_list.json")
            with open(json_path, "w", encoding="utf-8") as f:
                f.write(json_content)
            print(f"  Saved content_list.json to {json_path}")

        return md_content

    except Exception as e:
        print(f"  Download error: {e}")
        return None


# ============================================================
# STEP 4: Parse Markdown into Question/Solution JSON
# ============================================================

def is_header_footer(line):
    """Check if a line is a page header/footer."""
    text = line.strip()
    if text.startswith("© CFA Institute"):
        return True
    if text in ("Practice Problems", "Solutions"):
        return True
    if re.match(r"^\d{1,3}$", text):
        return True
    if re.match(r"^\d{1,3}\s*\|?\s*Learning Module\s+\d+", text):
        return True
    if re.match(r"^Learning Module\s+\d+", text):
        return True
    return False


def extract_module_names_from_content_list(content_list_path):
    """Extract module number -> name mapping from MinerU's content_list.json.

    MinerU outputs two different content_list formats:
    Format A (flat): [{"type": "text", "text": "Learning Module 1"}, ...]
    Format B (nested): [[{"type": "title", "content": {"title_content": [{"content": "..."}]}}, ...]]

    We track the current module number from "Learning Module N" entries,
    then capture module names from copyright footer lines that contain them.
    """
    if not content_list_path or not os.path.exists(content_list_path):
        return {}

    try:
        with open(content_list_path, "r", encoding="utf-8") as f:
            items = json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}

    # Flatten nested lists (Format B: list of lists)
    flat_items = []
    for item in items:
        if isinstance(item, list):
            flat_items.extend(item)
        elif isinstance(item, dict):
            flat_items.append(item)

    def extract_text(item):
        """Extract text from both flat and nested content_list formats."""
        # Format A: flat {"text": "..."}
        text = item.get("text", "")
        if text:
            return text.strip()

        # Format B: nested {"content": {"title_content": [{"content": "..."}]}}
        content = item.get("content", {})
        if isinstance(content, dict):
            for key in ("title_content", "paragraph_content"):
                arr = content.get(key, [])
                if isinstance(arr, list):
                    for sub in arr:
                        if isinstance(sub, dict):
                            t = sub.get("content", "")
                            if t:
                                return t.strip()
        return ""

    module_names = {}
    current_module = None

    for item in flat_items:
        if not isinstance(item, dict):
            continue
        text = extract_text(item)
        if not text:
            continue

        # Track current module number
        m = re.match(r"Learning Module\s+(\d+)$", text)
        if m:
            current_module = int(m.group(1))
            continue

        # Extract module name from copyright footer
        # Pattern: "© CFA Institute. For candidate use only. Not for distribution. <Module Name>"
        m2 = re.search(
            r"Not for distribution\.?\s+([A-Z][A-Za-z0-9\s,\-:&/()]+?)\s*$",
            text,
        )
        if m2 and current_module is not None:
            name = m2.group(1).strip()
            # Filter out section markers and false positives
            if (len(name) > 3
                    and name.upper() not in ("PRACTICE PROBLEMS", "SOLUTIONS")
                    and not name.lower().startswith("learning module")):
                if current_module not in module_names:
                    module_names[current_module] = name

    return module_names


def extract_module_names(full_text):
    """Extract module names from markdown headers (fallback).

    Primary source should be content_list.json. This is a secondary fallback
    that scans the markdown text for module header patterns.
    """
    lines = full_text.split("\n")
    module_names = {}

    # Skip these ALL CAPS section markers when looking for module names
    SECTION_MARKERS = {"PRACTICE PROBLEMS", "SOLUTIONS", "SOLUTION", "LEARNING MODULE"}

    for i, line in enumerate(lines):
        stripped = line.strip()
        # Match "## Learning Module N" (number only, name on next line)
        m = re.match(r"^#+\s*Learning Module\s+(\d+)\s*$", stripped, re.IGNORECASE)
        if not m:
            # Also try "N | Learning Module N Name" (single-line format)
            m2 = re.match(r"^#+?\s*(\d{1,3})\s*\|?\s*Learning Module\s+\d+\s+(.+)$", stripped)
            if m2:
                mod_num = int(m2.group(1))
                mod_name = m2.group(2).strip()
                mod_name = _clean_module_name(mod_name)
                if mod_num not in module_names and mod_name:
                    module_names[mod_num] = mod_name
            continue

        mod_num = int(m.group(1))

        # Find the module name on the next non-empty ## line
        # Skip lines that are ALL CAPS section markers
        for j in range(i + 1, min(i + 5, len(lines))):
            next_line = lines[j].strip()
            if not next_line:
                continue
            m2 = re.match(r"^#+\s*(.+)$", next_line)
            if m2:
                name = _clean_module_name(m2.group(1))
                # Skip section markers, "Learning Module" lines, and very short names
                if (name
                        and not name.lower().startswith("learning module")
                        and name.upper() not in SECTION_MARKERS):
                    if mod_num not in module_names:
                        module_names[mod_num] = name
                break  # Only check the first ## line after the module header

    return module_names


def _clean_module_name(name):
    """Remove copyright notices and artifacts from a module name."""
    name = re.sub(
        r"^©\s*CFA Institute\.?\s*For candidate use only\.?\s*Not for distribution\.?\s*",
        "",
        name,
    ).strip()
    name = re.sub(r"^©.*?distribution\.\s*", "", name).strip()
    # Remove trailing page numbers or artifacts
    name = re.sub(r"\s*\d{1,3}$", "", name).strip()
    return name if len(name) > 2 else ""


def _extract_module_name_from_content(content):
    """Try to extract a module name from copyright text within section content.

    CFA page footers contain: "© CFA Institute. For candidate use only.
    Not for distribution. <Module Name>"
    """
    # Look for the copyright pattern followed by a module name
    for line in content.split("\n"):
        m = re.search(
            r"Not for distribution\.?\s+([A-Z][A-Za-z\s,\-]+?)(?:\s*<sup>|$)",
            line,
        )
        if m:
            name = m.group(1).strip()
            # Filter out common false positives
            if len(name) > 5 and not name.lower().startswith("learning"):
                return name
    return None


def extract_module_names_from_pdf(pdf_path):
    """Extract module number -> name mapping from the original PDF.

    CFA practice question PDFs have page headers like:
        Learning Module 1\tIntroduction to Financial Statement Analysis
    or:
        Learning Module 1\t\nMarket Organization and Structure

    MinerU often omits these headers, so we read them directly from the PDF.
    """
    if not pdf_path or not os.path.exists(pdf_path):
        return {}

    try:
        import fitz
    except ImportError:
        return {}

    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return {}

    modules = {}
    for i in range(doc.page_count):
        text = doc[i].get_text()
        # Match: Learning Module N <tab/newline> <Name>
        for m in re.finditer(r"Learning Module\s+(\d+)\s*[\t\n]+(.+?)(?:\n|$)", text):
            num = int(m.group(1))
            mod_name = m.group(2).strip()
            if num not in modules and mod_name and len(mod_name) > 3:
                if not mod_name.isdigit() and mod_name.upper() not in (
                    "PRACTICE PROBLEMS", "SOLUTIONS", "SOLUTION",
                ):
                    modules[num] = mod_name

    doc.close()
    return modules


def extract_sections(full_text):
    """Split text into Practice Problems and Solutions sections.

    IMPORTANT: Only matches ALL CAPS headers. MinerU outputs title-case
    duplicates ('## Practice Problems', '## Solutions') as page-break
    artifacts that must NOT be treated as section boundaries.
    """
    pp_pattern = re.compile(r"^#+\s*PRACTICE PROBLEMS\s*$", re.MULTILINE)
    sol_pattern = re.compile(r"^#+\s*SOLUTIONS?\s*$", re.MULTILINE)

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


def split_questions(content):
    """
    Split content into numbered questions.
    Also detect shared background information.

    Returns: (questions_dict, background_map)
    """
    lines = content.split("\n")

    question_starts = []
    q_num_pattern = re.compile(r"^(\d{1,2})\.\s")
    q_num_alone_pattern = re.compile(r"^(\d{1,2})\.\s*$")
    # MinerU sometimes wraps question numbers in <sup> tags: <sup>1.</sup>
    q_num_sup_pattern = re.compile(r"^<sup>(\d{1,2})\.</sup>\s*")
    # MinerU sometimes wraps question numbers in <sub> tags: <sub>33.</sub>
    q_num_sub_pattern = re.compile(r"^<sub>(\d{1,2})\.</sub>\s*")
    # MinerU sometimes puts solution numbers inside markdown headers: ## 3. B is correct.
    # or ## 7. Solution: or ## 1. The correct answer is C. or just ## 2. (table follows)
    q_num_header_pattern = re.compile(r"^#+\s*(\d{1,2})\.(?:\s|$)")

    for i, line in enumerate(lines):
        line_stripped = line.strip()
        # Check <sup>N.</sup> format first (before normal patterns)
        m3 = q_num_sup_pattern.match(line_stripped)
        if m3:
            num = int(m3.group(1))
            if 1 <= num <= 50:
                question_starts.append((i, num, "sup"))
                continue
        # Check <sub>N.</sub> format
        m5 = q_num_sub_pattern.match(line_stripped)
        if m5:
            num = int(m5.group(1))
            if 1 <= num <= 50:
                question_starts.append((i, num, "sub"))
                continue
        # Check ## N. header format (solutions with tables often use this)
        m4 = q_num_header_pattern.match(line_stripped)
        if m4:
            num = int(m4.group(1))
            if 1 <= num <= 50:
                question_starts.append((i, num, "header"))
                continue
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
                # Look ahead past blank lines to see if there's real content
                next_stripped = ""
                for j in range(i + 1, min(i + 4, len(lines))):
                    if lines[j].strip():
                        next_stripped = lines[j].strip()
                        break
                if next_stripped and not re.match(r"^\d{1,2}\.\s", next_stripped):
                    question_starts.append((i, num, "alone"))

    # Detect background info markers
    bg_pattern = re.compile(r"The following information relates to questions", re.IGNORECASE)
    range_pattern = re.compile(r"(\d+)\s*[-–—]\s*(\d+)")

    bg_markers = []
    background_map = {}

    for i, line in enumerate(lines):
        if bg_pattern.search(line):
            range_start = None
            range_end = None
            range_line_idx = None

            # First: check the marker line itself for the range (e.g., "...questions 6-7")
            rm = range_pattern.search(line)
            if rm:
                range_start = int(rm.group(1))
                range_end = int(rm.group(2))
                range_line_idx = i
            else:
                # Fallback: look at subsequent lines for the range
                for offset in range(1, min(4, len(lines) - i)):
                    next_line = lines[i + offset].strip()
                    rm = range_pattern.search(next_line)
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
                # Clean noise from background content
                bg_text = re.sub(r"©.*?Not for distribution\..*?(?:\n|$)", "", bg_text, flags=re.DOTALL)
                bg_text = re.sub(r"^#+\s*Practice Problems\s*$", "", bg_text, flags=re.MULTILINE)
                bg_text = re.sub(r"^#+\s*$", "", bg_text, flags=re.MULTILINE)
                bg_text = bg_text.strip()
                bg_text = re.sub(r"\n{3,}", "\n\n", bg_text)

                for q_num in range(range_start, range_end + 1):
                    if q_num not in background_map:
                        background_map[q_num] = bg_text

                bg_markers.append((i, bg_content_end))

    bg_cut_starts = sorted([m[0] for m in bg_markers])

    # Build question text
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
        elif fmt == "sup":
            first_line = q_num_sup_pattern.sub("", q_lines[0].strip(), count=1)
            q_lines[0] = first_line
        elif fmt == "sub":
            first_line = q_num_sub_pattern.sub("", q_lines[0].strip(), count=1)
            q_lines[0] = first_line
        elif fmt == "header":
            # Strip the ## N. prefix, keeping the rest of the header line
            first_line = q_num_header_pattern.sub("", q_lines[0].strip(), count=1)
            q_lines[0] = first_line
        elif fmt == "alone":
            q_lines = q_lines[1:]

        text = "\n".join(q_lines).strip()
        text = re.sub(r"\n{3,}", "\n\n", text)

        if q_num not in questions:
            questions[q_num] = text

    # Fallback: if Q1 is missing, recover unnumbered content before first question
    # This handles MinerU cases where solution Q1 starts with a table or garbled text (no "1." prefix)
    if 1 not in questions and question_starts:
        first_q_line = question_starts[0][0]
        pre_lines = lines[:first_q_line]
        pre_content = "\n".join(pre_lines).strip()
        # Remove noise: empty markdown headers (from stripped title-case headers), copyright text
        pre_content = re.sub(r"^#+\s*$", "", pre_content, flags=re.MULTILINE)
        pre_content = re.sub(r"©.*?Not for distribution\..*?(?:\n|$)", "", pre_content, flags=re.DOTALL)
        pre_content = pre_content.strip()
        pre_content = re.sub(r"\n{3,}", "\n\n", pre_content)
        # Only assign if substantial content remains (>20 chars)
        if pre_content and len(pre_content) > 20:
            questions[1] = pre_content

    return questions, background_map


def markdown_to_json(md_text, volume_name, content_list_path=None, pdf_path=None):
    """
    Parse MinerU Markdown into structured JSON with questions and solutions.
    """
    # Clean up markdown - remove excessive blank lines
    md_text = re.sub(r"\n{4,}", "\n\n\n", md_text)

    # Remove title-case page-break artifacts from within content
    # These are MinerU-captured page headers like "## Practice Problems" / "## Solutions"
    # (NOT the ALL CAPS "## PRACTICE PROBLEMS" / "## SOLUTIONS" which are real section markers)
    md_text = re.sub(r"^#+\s*Practice Problems\s*$", "", md_text, flags=re.MULTILINE)
    md_text = re.sub(r"^#+\s*Solutions\s*$", "", md_text, flags=re.MULTILINE)

    # Extract module names: primary from content_list.json, fallback from markdown, then PDF
    module_names = extract_module_names_from_content_list(content_list_path)
    md_module_names = extract_module_names(md_text)
    # Merge: fill in any gaps from markdown scan
    for k, v in md_module_names.items():
        if k not in module_names and v:
            module_names[k] = v
    # Final fallback: extract from original PDF page headers
    if pdf_path:
        pdf_module_names = extract_module_names_from_pdf(pdf_path)
        for k, v in pdf_module_names.items():
            if k not in module_names and v:
                module_names[k] = v

    # Extract sections (ALL CAPS headers only - title-case variants already removed above)
    sections = extract_sections(md_text)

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
            # Pair SOL with the most recent PP module
            sol_mod_idx = module_idx if module_idx > 0 else 1
            sol_sections.append((sol_mod_idx, solutions))

    all_items = []
    bg_text_to_id = {}   # Maps background text → unique group ID
    bg_counter = [0]     # Mutable counter for sequential group IDs

    for mod_idx, questions, background_map in pp_sections:
        module_name = module_names.get(mod_idx)

        # Fallback: extract module name from copyright text within the section content
        if not module_name:
            combined_content = "\n".join(questions.values())
            for sol_idx, sols in sol_sections:
                if sol_idx == mod_idx:
                    combined_content += "\n".join(sols.values())
                    break
            module_name = _extract_module_name_from_content(combined_content) or f"Module {mod_idx}"
            module_names[mod_idx] = module_name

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
                bg_text = background_map[q_num]
                item["background_info"] = bg_text
                # Assign a background_group ID shared by questions with the same background
                if bg_text not in bg_text_to_id:
                    bg_counter[0] += 1
                    bg_text_to_id[bg_text] = f"bg_{bg_counter[0]}"
                item["background_group"] = bg_text_to_id[bg_text]
            all_items.append(item)

    return all_items, module_names


# ============================================================
# MAIN PROCESSING
# ============================================================

def process_volume(pdf_path, pdf_name, md_cache_dir, output_dir):
    """Process a single PDF volume through MinerU and save JSON."""
    volume_name = os.path.splitext(pdf_name)[0]
    md_path = os.path.join(md_cache_dir, f"{volume_name}.md")
    json_path = os.path.join(output_dir, f"{volume_name}.json")

    # Check if markdown is already cached
    if os.path.exists(md_path):
        print(f"  Using cached markdown: {md_path}")
        with open(md_path, "r", encoding="utf-8") as f:
            md_text = f.read()
    else:
        return None  # Will be handled by batch process

    # Check for content_list.json (structured metadata for module names)
    content_list_path = md_path.replace(".md", "_content_list.json")

    # Parse markdown into JSON
    all_items, module_names = markdown_to_json(md_text, volume_name, content_list_path, pdf_path)

    # Save JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False, indent=2)

    print(f"  Saved {len(all_items)} questions to {json_path}")
    print(f"  Modules: {list(module_names.keys())}")

    return len(all_items)


def main():
    parser = argparse.ArgumentParser(description="Extract CFA PDFs via MinerU API")
    parser.add_argument("--vol", type=int, help="Process specific volume (1-10)")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(MD_CACHE_DIR, exist_ok=True)

    # Determine which files to process
    if args.vol:
        if args.vol < 1 or args.vol > 10:
            print(f"Invalid volume number: {args.vol}. Must be 1-10.")
            return
        files_to_process = [(args.vol - 1, PDF_FILES[args.vol - 1])]
    else:
        files_to_process = list(enumerate(PDF_FILES))

    # Check which files need MinerU processing (not cached)
    files_info = []
    for idx, pdf_name in files_to_process:
        pdf_path = os.path.join(PDF_DIR, pdf_name)
        volume_name = os.path.splitext(pdf_name)[0]
        md_path = os.path.join(MD_CACHE_DIR, f"{volume_name}.md")

        if not os.path.exists(pdf_path):
            print(f"ERROR: PDF not found: {pdf_path}")
            continue

        if os.path.exists(md_path):
            print(f"  Already cached: {pdf_name}")
            continue

        files_info.append((pdf_path, pdf_name))

    # Upload and process via MinerU if needed
    if files_info:
        # MinerU batch limit is 50 files per batch; we have at most 10
        batch_id = batch_upload(files_info)
        if not batch_id:
            print("ERROR: Batch upload failed.")
            return

        # Poll for results
        file_names = [fname for _, fname in files_info]
        results = poll_batch_results(batch_id, file_names)

        # Download markdown for each completed file
        for pdf_path, pdf_name in files_info:
            volume_name = os.path.splitext(pdf_name)[0]
            md_path = os.path.join(MD_CACHE_DIR, f"{volume_name}.md")

            zip_url = results.get(pdf_name)
            if zip_url:
                print(f"\n  Downloading results for {pdf_name}...")
                download_and_extract_markdown(zip_url, md_path)
            else:
                print(f"\n  No result for {pdf_name}")

    # Convert all markdown to JSON
    print(f"\n{'='*60}")
    print("Converting Markdown to JSON...")
    print(f"{'='*60}")

    total_questions = 0
    for idx, pdf_name in files_to_process:
        pdf_path = os.path.join(PDF_DIR, pdf_name)
        count = process_volume(pdf_path, pdf_name, MD_CACHE_DIR, OUTPUT_DIR)
        if count is not None:
            total_questions += count

    print(f"\n{'='*60}")
    print(f"DONE. Total questions: {total_questions}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
