import json

with open('cfa_quantitive_methods_problems.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

output = []

# Summary per module
for mod_id in range(1, 12):
    items = [item for item in data if item['module_id'] == mod_id]
    nums = sorted(item['question_number'] for item in items)
    empty_sol = [item['question_number'] for item in items if not item['solution'].strip()]
    output.append(f"Module {mod_id}: questions={nums}, count={len(items)}, empty_solutions={empty_sol}")

output.append("\n=== Module 5 full content ===")
for item in data:
    if item['module_id'] == 5:
        output.append(f"--- Q{item['question_number']} ---")
        output.append(f"QUESTION:\n{item['question'][:500]}")
        output.append(f"\nSOLUTION:\n{item['solution'][:500]}")
        output.append("")

output.append("\n=== Module 9 full content ===")
for item in data:
    if item['module_id'] == 9:
        output.append(f"--- Q{item['question_number']} ---")
        output.append(f"QUESTION:\n{item['question'][:500]}")
        output.append(f"\nSOLUTION:\n{item['solution'][:500]}")
        output.append("")

output.append("\n=== Module 10 question numbers ===")
nums = [item['question_number'] for item in data if item['module_id'] == 10]
output.append(f"Numbers: {nums}")

with open("check_output.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Written to check_output.txt")
