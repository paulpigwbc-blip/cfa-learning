"""Check all M5 and M6 questions in Vol7 for shared option context."""
import json
import sys
import os
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

json_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extracted_json")
filepath = os.path.join(json_dir, "Volume 7 - Derivatives 课后题.json")

with open(filepath, "r", encoding="utf-8") as f:
    items = json.load(f)

for item in items:
    if item["module_id"] in [5, 6]:
        print("=" * 70)
        print("M{} Q{}".format(item["module_id"], item["question_number"]))
        print("QUESTION: {}".format(item["question"][:300]))
        print("SOLUTION: {}".format(item["solution"][:200]))
        bg = item.get("background_info", "")
        if bg:
            print("BG_GROUP: {}".format(item.get("background_group", "")))
        print()
