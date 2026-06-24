"""Test the updated parse_options on the 10 problematic questions."""
import json
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from build_dataset import parse_options, extract_correct_answer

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

json_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extracted_json")

for filename, mod_id, qnum in targets:
    filepath = os.path.join(json_dir, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        items = json.load(f)
    
    for item in items:
        if item["module_id"] == mod_id and item["question_number"] == qnum:
            q_text = item["question"]
            stem, options = parse_options(q_text)
            correct = extract_correct_answer(item["solution"])
            
            status = "PARSED" if options else "STILL OPEN"
            print("=" * 60)
            print("[{}] M{} Q{}".format(status, mod_id, qnum))
            if options:
                print("  Options:")
                for k in sorted(options.keys()):
                    print("    {}: {}".format(k, options[k][:80]))
                print("  Stem (last 80 chars): ...{}".format(stem[-80:]))
            else:
                print("  (no options found)")
            print("  Correct: {}".format(correct))
            print()
            break
