import json

# Check Vol 9 Q14/Q15 solutions
d = json.load(open("extracted_json/Volume 9 - Portfolio Management 课后题.json", "r", encoding="utf-8"))
for q in d:
    if q["module_id"] == 3 and q["question_number"] in (14, 15):
        print(f'Vol9 M3 Q{q["question_number"]}: {q["solution"][:100]}...')

# Check Vol 3 Q2 solution
d2 = json.load(open("extracted_json/Volume 3- Corporate Issuers 课后题.json", "r", encoding="utf-8"))
for q in d2:
    if q["module_id"] == 2 and q["question_number"] == 2:
        print(f'Vol3 M2 Q2: {q["solution"][:100]}...')
