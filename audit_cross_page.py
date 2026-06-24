"""
Audit all extracted JSON files for cross-page artifacts:
1. "© CFA Institute. For candidate use only. Not for distribution." page break markers
2. Split tables (same table headers repeated or consecutive tables)
3. Split words (hyphenated words broken across pages)
4. "## Learning Module X" headers inserted mid-text (page break artifacts)
"""
import json
import glob
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

base_dir = os.path.dirname(os.path.abspath(__file__))
json_dir = os.path.join(base_dir, "extracted_json")

results = []

for json_path in sorted(glob.glob(os.path.join(json_dir, "*.json"))):
    vol_name = os.path.basename(json_path).replace(".json", "")
    with open(json_path, "r", encoding="utf-8") as f:
        questions = json.load(f)

    for q in questions:
        qid = f"Vol{q.get('volume_id','?')} M{q.get('module_id','?')} Q{q.get('question_number','?')}"
        
        for field in ["question", "solution", "background_info"]:
            text = q.get(field, "")
            if not text:
                continue
            
            issues = []
            
            # 1. Check for © CFA Institute page break markers
            cfa_matches = list(re.finditer(r'©\s*CFA Institute[^\n]*Not for distribution', text))
            if cfa_matches:
                issues.append(f"  [{field}] {len(cfa_matches)}x '© CFA Institute' page break marker")
                # Show context around each
                for m in cfa_matches:
                    start = max(0, m.start() - 40)
                    end = min(len(text), m.end() + 40)
                    context = text[start:end].replace('\n', '\\n')
                    issues.append(f"    context: ...{context}...")
            
            # 2. Check for "## Learning Module" headers inserted mid-text
            module_headers = re.findall(r'##\s*Learning Module\s+\d+', text)
            if module_headers:
                issues.append(f"  [{field}] {len(module_headers)}x 'Learning Module' header mid-text")
            
            # 3. Check for split words (word ending with - followed by page break marker then continuation)
            # Pattern: "word-\n\n## ... \n\nrestofword" or "word-\n\n© CFA..."
            split_words = re.findall(r'(\w+)-\n\s*(?:##|©|<table)', text)
            if split_words:
                issues.append(f"  [{field}] Split words: {split_words}")
            
            # 4. Check for consecutive tables (split table indicator)
            # Pattern: </table>\n\n[text]\n\n<table> with same first row
            table_splits = re.findall(r'</table>\s*\n[^<]*?\n<table>', text)
            if table_splits:
                issues.append(f"  [{field}] {len(table_splits)}x consecutive tables (possible split)")
                for ts in table_splits:
                    issues.append(f"    between: {ts[:80]}")
            
            # 5. Check for "## © CFA Institute" headers (combined page break)
            combined_headers = re.findall(r'##\s*©\s*CFA Institute', text)
            if combined_headers:
                issues.append(f"  [{field}] {len(combined_headers)}x '## © CFA Institute' combined header")
            
            if issues:
                results.append(f"\n{qid}:")
                results.extend(issues)

# Write results
output = "\n".join(results)
with open(os.path.join(base_dir, "cross_page_audit.txt"), "w", encoding="utf-8") as f:
    f.write(output)

print(f"Found {len(results)} issue lines across all volumes")
print(f"Full audit written to cross_page_audit.txt")
# Print summary
for line in results[:100]:
    print(line)
