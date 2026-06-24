"""Examine raw question text for unparsed MC questions to understand patterns."""
import json
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

targets = [
    ("Volume 1 - Quantitive Methods 课后题.json", 10, 34),
    ("Volume 4 - Financial Statement Analysis 课后题.json", 4, 9),
    ("Volume 5 - Equity Investments 课后题.json", 4, 19),
    ("Volume 7 - Derivatives 课后题.json", 4, 1),
    ("Volume 7 - Derivatives 课后题.json", 5, 3),
    ("Volume 7 - Derivatives 课后题.json", 6, 1),
    ("Volume 7 - Derivatives 课后题.json", 6, 2),
    ("Volume 7 - Derivatives 课后题.json", 6, 3),
    ("Volume 8 - Alternative Investments 课后题.json", 2, 6),
    ("Volume 9 - Portfolio Management 课后题.json", 1, 5),
]

import os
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
            print("QUESTION:")
            print(repr(item["question"][:600]))
            print("-" * 40)
            print("SOLUTION (first 200 chars):")
            print(repr(item["solution"][:200]))
            print()
            break
