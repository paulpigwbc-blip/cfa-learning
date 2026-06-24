import json

with open('cfa_quantitive_methods_problems.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Check module 5 (only 1 problem)
print('=== Module 5 items ===')
for item in data:
    if item['module_id'] == 5:
        q = item['question'][:120]
        s = item['solution'][:120]
        print(f"Q{item['question_number']}: {q}...")
        print(f"  Solution: {s}...")
        print()

# Check module 9
print('=== Module 9 items ===')
for item in data:
    if item['module_id'] == 9:
        q = item['question'][:120]
        s = item['solution'][:120]
        print(f"Q{item['question_number']}: {q}...")
        print(f"  Solution: {s}...")
        print()

# Check module 10 count
print('=== Module 10 question numbers ===')
nums = [item['question_number'] for item in data if item['module_id'] == 10]
print(f'Numbers: {nums}')
print(f'Count: {len(nums)}')

# Check for items with empty solutions
print('\n=== Items with empty solutions ===')
for item in data:
    if not item['solution'].strip():
        print(f"Module {item['module_id']} Q{item['question_number']}: NO SOLUTION")

# Check for extra solutions (solution numbers not in problems)
print('\n=== Module 2 solutions check ===')
mod2_probs = set(item['question_number'] for item in data if item['module_id'] == 2)
print(f'Problem numbers: {sorted(mod2_probs)}')
