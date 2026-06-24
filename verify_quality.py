import json, glob, os

print("=" * 70)
print("FINAL OUTPUT QUALITY VERIFICATION")
print("=" * 70)

total = 0
total_empty = 0
total_with_formula = 0
total_with_table = 0

for f in sorted(glob.glob('extracted_json/Volume *.json')):
    data = json.load(open(f, 'r', encoding='utf-8'))
    vol_name = os.path.basename(f).replace('.json', '')
    
    vol_total = len(data)
    vol_empty = sum(1 for d in data if not d['solution'].strip())
    vol_formula = sum(1 for d in data if '$' in d.get('question', '') or '$' in d.get('solution', ''))
    vol_table = sum(1 for d in data if '<table>' in d.get('question', '').lower() or '<table>' in d.get('solution', '').lower())
    
    # Count unique modules
    modules = set(d['module_id'] for d in data)
    # Check module names
    mod_names = {}
    for d in data:
        if d['module_id'] not in mod_names:
            mod_names[d['module_id']] = d['module_name']
    
    total += vol_total
    total_empty += vol_empty
    total_with_formula += vol_formula
    total_with_table += vol_table
    
    print(f"\n{vol_name}")
    print(f"  Questions: {vol_total} | Empty solutions: {vol_empty} | Modules: {len(modules)}")
    print(f"  With formulas: {vol_formula} | With tables: {vol_table}")
    
    # Check for any module names that look wrong
    for mid in sorted(mod_names.keys()):
        name = mod_names[mid]
        if not name or name == f"Module {mid}" or 'SOLUTION' in name.upper():
            print(f"  WARNING: Module {mid} name looks wrong: '{name}'")

print(f"\n{'=' * 70}")
print(f"GRAND TOTAL: {total} questions across 10 volumes")
print(f"  Empty solutions: {total_empty} ({100*(total-total_empty)/total:.1f}% fill rate)")
print(f"  With LaTeX formulas: {total_with_formula}")
print(f"  With HTML tables: {total_with_table}")
print(f"{'=' * 70}")

# Show a sample question with formula and a sample with table
print("\n--- Sample: Question with LaTeX formula ---")
for f in sorted(glob.glob('extracted_json/Volume *.json')):
    data = json.load(open(f, 'r', encoding='utf-8'))
    for d in data:
        if '$$' in d.get('solution', ''):
            q = d['question'][:200]
            s = d['solution'][:300]
            print(f"  Vol: {os.path.basename(f)}")
            print(f"  Q: {q}...")
            print(f"  S: {s}...")
            break
    else:
        continue
    break

print("\n--- Sample: Question with HTML table ---")
for f in sorted(glob.glob('extracted_json/Volume *.json')):
    data = json.load(open(f, 'r', encoding='utf-8'))
    for d in data:
        if '<table>' in d.get('solution', '').lower():
            q = d['question'][:200]
            s = d['solution'][:300]
            print(f"  Vol: {os.path.basename(f)}")
            print(f"  Q: {q}...")
            print(f"  S: {s}...")
            break
    else:
        continue
    break
