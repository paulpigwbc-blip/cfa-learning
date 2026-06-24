"""Check empty solutions across volumes."""
import json
import os

for f in sorted(os.listdir("extracted_json")):
    if not f.endswith(".json"):
        continue
    data = json.load(open(f"extracted_json/{f}", "r", encoding="utf-8"))
    empties = [q for q in data if not q.get("solution", "").strip()]
    if empties:
        print(f"\n=== {f[:50]} ({len(empties)} empty) ===")
        for q in empties:
            qtext = q["question"][:100].replace("\n", " ")
            print(f"  Module {q['module_id']} Q{q['question_number']}: {qtext}...")
