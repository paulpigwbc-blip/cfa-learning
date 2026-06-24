"""Verify output quality across all volumes."""
import json
import os

total_q = 0
total_empty = 0
for f in sorted(os.listdir("extracted_json")):
    if not f.endswith(".json"):
        continue
    data = json.load(open(f"extracted_json/{f}", "r", encoding="utf-8"))
    empty = sum(1 for q in data if not q.get("solution", "").strip())
    has_formula = sum(
        1
        for q in data
        if "$$" in q.get("question", "") or "$$" in q.get("solution", "")
    )
    has_table = sum(
        1
        for q in data
        if "<table>" in q.get("question", "") or "<table>" in q.get("solution", "")
    )
    total_q += len(data)
    total_empty += empty
    name = f[:45]
    print(
        f"{name:45s} | Q: {len(data):4d} | Empty: {empty:3d} | Formula: {has_formula:3d} | Table: {has_table:3d}"
    )

print("-" * 90)
print(f"{'TOTAL':45s} | Q: {total_q:4d} | Empty: {total_empty:3d}")
