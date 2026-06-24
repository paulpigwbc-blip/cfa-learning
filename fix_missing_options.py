"""
Manually fix questions with missing options in the extracted JSON files.
These questions had their options on separate PDF pages or in shared exhibits
that weren't captured by the extraction pipeline.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

base_dir = os.path.dirname(os.path.abspath(__file__))
json_dir = os.path.join(base_dir, "extracted_json")


def fix_vol5_m4_q19(items):
    """Vol5 M4 Q19: Options were on the next PDF page, not captured."""
    for item in items:
        if item["module_id"] == 4 and item["question_number"] == 19:
            old_q = item["question"]
            # Add options after the table
            item["question"] = old_q + "\n\nA. €4,500,000.\nB. €5,200,000.\nC. €6,500,000."
            print("Fixed Vol5 M4 Q19: added options A/B/C")
            return True
    return False


def fix_vol7_m5_q3(items):
    """Vol7 M5 Q3: Matching question with items and options on shared layout."""
    for item in items:
        if item["module_id"] == 5 and item["question_number"] == 3:
            item["question"] = (
                "Identify which of the following corresponds to which description.\n\n"
                "1. Long interest rate futures position\n\n"
                "A. Results in a gain when MRR settles above the initial forward commitment rate at maturity\n"
                "B. Results in a loss when MRR settles above the initial forward commitment rate at maturity\n"
                "C. Has a forward commitment price that will increase as short-term interest rates fall"
            )
            print("Fixed Vol7 M5 Q3: added items and options")
            return True
    return False


def fix_vol7_m6_q1(items):
    """Vol7 M6 Q1: Matching question - only intro text was captured."""
    for item in items:
        if item["module_id"] == 6 and item["question_number"] == 1:
            item["question"] = (
                "Ace's counterparty with this swap position will realize an MTM gain "
                "if implied forward rates rise.\n\n"
                "A. A receive-fixed interest rate swap\n"
                "B. A pay-fixed interest rate swap\n"
                "C. Both a receive-fixed and a pay-fixed interest rate swap"
            )
            print("Fixed Vol7 M6 Q1: added statement and options")
            return True
    return False


def fix_vol7_m6_q2(items):
    """Vol7 M6 Q2: Only option B was captured, need full A/B/C."""
    for item in items:
        if item["module_id"] == 6 and item["question_number"] == 2:
            item["question"] = (
                "Ace's counterparty with this swap position will make a net payment "
                "if the initial market reference rate sets above the fixed swap rate.\n\n"
                "A. A receive-fixed interest rate swap\n"
                "B. A pay-fixed interest rate swap\n"
                "C. Both a receive-fixed and a pay-fixed interest rate swap"
            )
            print("Fixed Vol7 M6 Q2: added full options A/B/C")
            return True
    return False


def fix_vol7_m6_q3(items):
    """Vol7 M6 Q3: Only option C was captured, need full A/B/C."""
    for item in items:
        if item["module_id"] == 6 and item["question_number"] == 3:
            item["question"] = (
                "Ace's counterparty with this position will face an initial swap contract "
                "value (ignoring transaction and counterparty credit costs) of zero.\n\n"
                "A. A receive-fixed interest rate swap\n"
                "B. A pay-fixed interest rate swap\n"
                "C. Both a receive-fixed and a pay-fixed interest rate swap"
            )
            print("Fixed Vol7 M6 Q3: added full options A/B/C")
            return True
    return False


# --- Process files ---

# Vol5
vol5_path = os.path.join(json_dir, "Volume 5 - Equity Investments 课后题.json")
with open(vol5_path, "r", encoding="utf-8") as f:
    items = json.load(f)
fix_vol5_m4_q19(items)
with open(vol5_path, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

# Vol7
vol7_path = os.path.join(json_dir, "Volume 7 - Derivatives 课后题.json")
with open(vol7_path, "r", encoding="utf-8") as f:
    items = json.load(f)
fix_vol7_m5_q3(items)
fix_vol7_m6_q1(items)
fix_vol7_m6_q2(items)
fix_vol7_m6_q3(items)
with open(vol7_path, "w", encoding="utf-8") as f:
    json.dump(items, f, ensure_ascii=False, indent=2)

print("\nAll manual fixes applied.")
