"""
Fix cross-page artifacts in all extracted JSON files:
1. Remove "© CFA Institute. For candidate use only. Not for distribution." page break markers
   (including combined with "## Learning Module X" headers and module names)
2. Remove "## Learning Module X" headers inserted mid-text
3. Merge tables that were split across pages (same header row)
4. Fix hyphenated words split across page breaks
5. Clean up excessive whitespace
"""
import json
import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

base_dir = os.path.dirname(os.path.abspath(__file__))
json_dir = os.path.join(base_dir, "extracted_json")


def clean_page_artifacts(text):
    """Remove page break markers and fix split content."""
    if not text:
        return text

    # ── 1. Combined: "## Learning Module X [name]\n+[##] © CFA Institute...[module name]" ──
    # This handles the double-header pattern where both a module header and CFA text appear
    pattern_combined = (
        r'##\s*Learning Module\s+\d+[^\n]*'          # "## Learning Module X ModuleName"
        r'\s*\n+\s*'                                   # newlines between
        r'#{0,2}\s*©\s*CFA Institute\.?\s*'            # "## © CFA Institute."
        r'For candidate use only\.?\s*'                # "For candidate use only."
        r'Not for distribution\.?[^\n<]*'              # "Not for distribution. [module name]"
    )
    text = re.sub(pattern_combined, '\n\n', text)

    # ── 2. Standalone CFA page break markers ──
    # Matches: "[# or ##] © CFA Institute. For candidate use only. Not for distribution. [optional module name]"
    # The [^\n<]* captures an optional module name, stopping at newline or HTML tag
    pattern_cfa = (
        r'\s*#{0,2}\s*©\s*CFA Institute\.?\s*'
        r'For candidate use only\.?\s*'
        r'Not for distribution\.?[^\n<]*'
    )
    text = re.sub(pattern_cfa, '\n\n', text)

    # ── 3. Standalone "## Learning Module X" headers mid-text ──
    # These are page break artifacts where the module header was inserted
    pattern_module = r'##\s*Learning Module\s+\d+[^\n]*'
    text = re.sub(pattern_module, '\n\n', text)

    # ── 4. Fix hyphenated words split across pages ──
    # Pattern: "word-\n\nword" where the second part starts lowercase
    text = re.sub(r'(\w)-\n+([a-z])', r'\1\2', text)

    # ── 5. Clean up excessive whitespace ──
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


def merge_split_tables(text):
    """Merge tables that were split across pages (same header row)."""
    if not text:
        return text

    max_iterations = 100
    for _ in range(max_iterations):
        # Find directly adjacent tables: </table> followed by whitespace then <table>
        match = re.search(r'</table>\s*<table>', text)
        if not match:
            break

        # Locate first table boundaries
        first_close_end = match.start() + len('</table>')  # end of </table>
        first_open = text.rfind('<table>', 0, match.start())
        if first_open == -1:
            break

        # Locate second table boundaries
        second_open = match.end() - len('<table>')
        second_close = text.find('</table>', second_open + len('<table>'))
        if second_close == -1:
            break
        second_close_end = second_close + len('</table>')

        first_table = text[first_open:first_close_end]
        second_table = text[second_open:second_close_end]

        # Extract first <tr> (header row) from each
        m1 = re.search(r'<tr>(.*?)</tr>', first_table, re.DOTALL)
        m2 = re.search(r'<tr>(.*?)</tr>', second_table, re.DOTALL)

        if m1 and m2 and m1.group(1).strip() == m2.group(1).strip():
            # Headers match — merge by appending second table's rows (minus header) to first
            all_rows_2 = re.findall(r'<tr>.*?</tr>', second_table, re.DOTALL)
            extra_rows = ''.join(all_rows_2[1:])  # skip header row
            merged = first_table[:-len('</table>')] + extra_rows + '</table>'
            text = text[:first_open] + merged + text[second_close_end:]
        else:
            # Headers differ — not a split table, stop merging
            break

    return text


def remove_module_name_headers(text, module_names):
    """Remove standalone module name headings left by page breaks.
    
    These appear as:
      ## ModuleName          (markdown heading)
      # ModuleName           (markdown heading)
      Learning Module X      (plain text, already cleaned but just in case)
      ModuleName             (standalone line matching a known module name)
    """
    if not text:
        return text

    for mn in module_names:
        if not mn or mn.startswith("Module "):
            continue
        escaped = re.escape(mn)
        # Remove "## ModuleName" or "# ModuleName" as a standalone heading line
        text = re.sub(r'\n\s*#{1,3}\s*' + escaped + r'\s*(?=\n|$)', '', text)
        # Remove standalone "Learning Module X ModuleName" on its own line
        text = re.sub(r'\n\s*Learning Module\s+\d+\s*' + escaped + r'\s*(?=\n|$)', '', text)
        # Remove standalone module name on its own line (only if surrounded by newlines)
        text = re.sub(r'\n\s*' + escaped + r'\s*\n', '\n\n', text)

    # Clean up excessive whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text


def collect_module_names(json_dir):
    """Collect all unique module_name values from all JSON files."""
    names = set()
    for json_path in sorted(glob.glob(os.path.join(json_dir, "*.json"))):
        with open(json_path, "r", encoding="utf-8") as f:
            questions = json.load(f)
        for q in questions:
            mn = q.get("module_name", "")
            if mn:
                names.add(mn.strip())
    return names


def process_json(json_path, module_names):
    """Process a single JSON file, cleaning all text fields."""
    with open(json_path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    changes = 0
    for q in questions:
        for field in ["question", "solution", "background_info"]:
            original = q.get(field, "")
            if not original:
                continue

            cleaned = clean_page_artifacts(original)
            cleaned = merge_split_tables(cleaned)
            cleaned = remove_module_name_headers(cleaned, module_names)

            if cleaned != original:
                q[field] = cleaned
                changes += 1

    if changes > 0:
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(questions, f, ensure_ascii=False, indent=2)

    return changes


def main():
    module_names = collect_module_names(json_dir)
    print(f"Collected {len(module_names)} module names for artifact detection")

    total_changes = 0
    for json_path in sorted(glob.glob(os.path.join(json_dir, "*.json"))):
        vol_name = os.path.basename(json_path).replace(".json", "")
        changes = process_json(json_path, module_names)
        if changes > 0:
            print(f"  {vol_name}: {changes} field(s) cleaned")
            total_changes += changes
        else:
            print(f"  {vol_name}: no changes needed")

    print(f"\nTotal fields cleaned: {total_changes}")


if __name__ == "__main__":
    main()
