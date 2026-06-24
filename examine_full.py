"""Get full question text for remaining unparsed questions."""
import json
import sys
import os
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

targets = [
    ("Volume 4 - Financial Statement Analysis 课后题.json", 4, 9),
    ("Volume 5 - Equity Investments 课后题.json", 4, 19),
    ("Volume 7 - Derivatives 课后题.json", 5, 3),
    ("Volume 7 - Derivatives 课后题.json", 6, 1),
    ("Volume 7 - Derivatives 课后题.json", 6, 2),
    ("Volume 8 - Alternative Investments 课后题.json", 2, 6),
]

json_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extracted_json")

for filename, mod_id, qnum in targets:
    filepath = os.path.join(json_dir, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        items = json.load(f)
    
    for item in items:
        if item["module_id"] == mod_id and item["question_number"] == qnum:
            print("=" * 80)
            print("FILE: {} | M{} Q{}".format(filename, mod_id, qnum))
            print("-" * 40)
            print("FULL QUESTION TEXT:")
            print(item["question"])
            print("-" * 40)
            print("BACKGROUND_INFO:")
            bg = item.get("background_info", "")
            if bg:
                print(bg[:500])
            else:
                print("(none)")
            print()
            break
