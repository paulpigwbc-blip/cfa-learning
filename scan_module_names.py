"""Scan data.js for standalone module name lines that are page-break artifacts."""
import json, re, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

with open('quiz_app/data.js', 'r', encoding='utf-8') as f:
    content = f.read()

# Extract the JSON array
start = content.index('[')
end = content.rindex(']') + 1
data = json.loads(content[start:end])

# Collect all module names
module_names = set()
for q in data:
    mn = q.get('module_name', '')
    if mn and not mn.startswith('Module '):
        module_names.add(mn.strip())

# For each question, check if the module name appears as a standalone line
found = 0
for q in data:
    vol = q.get('volume_id', '?')
    mid = q.get('module_id', '?')
    qnum = q.get('question_number', '?')
    own_module_name = q.get('module_name', '')

    for field in ['question_stem', 'solution', 'background_info']:
        text = q.get(field, '')
        if not text or not isinstance(text, str):
            continue

        for mn in module_names:
            if mn == own_module_name:
                continue  # Skip own module name - unlikely to be artifact
            # Check if module name appears as a standalone line or heading
            # Pattern: \n + module_name + \n (possibly with # prefix)
            patterns = [
                r'\n\s*##\s*' + re.escape(mn) + r'\s*\n',
                r'\n\s*#\s*' + re.escape(mn) + r'\s*\n',
                r'\n\s*' + re.escape(mn) + r'\s*\n',
            ]
            for pat in patterns:
                matches = list(re.finditer(pat, text))
                if matches:
                    for m in matches:
                        ctx_start = max(0, m.start() - 20)
                        ctx_end = min(len(text), m.end() + 20)
                        ctx = text[ctx_start:ctx_end].replace('\n', '\\n')
                        print("Vol{} M{} Q{} [{}]: '{}' found standalone".format(vol, mid, qnum, field, mn[:50]))
                        print("  context: ...{}...".format(ctx))
                        found += 1

if found == 0:
    print("No standalone module name lines found.")
else:
    print("\nTotal found: {}".format(found))
