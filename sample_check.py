import json

with open('cfa_quantitive_methods_problems.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

output = []

# Show samples from different modules
samples = [
    (1, 1),  # Module 1, Q1 - basic question
    (1, 4),  # Module 1, Q4 - the one that was on its own line
    (4, 1),  # Module 4, Q1 - has table data
    (5, 1),  # Module 5, Q1 - has joint probability table
    (10, 1), # Module 10, Q1 - regression
    (11, 1), # Module 11, Q1
]

for mod_id, q_num in samples:
    for item in data:
        if item['module_id'] == mod_id and item['question_number'] == q_num:
            output.append(f"{'='*60}")
            output.append(f"Module {mod_id} ({item['module_name']}) - Question {q_num}")
            output.append(f"{'='*60}")
            output.append(f"\nQUESTION:\n{item['question'][:600]}")
            output.append(f"\nSOLUTION:\n{item['solution'][:600]}")
            output.append("")

with open("sample_check.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Written to sample_check.txt")
