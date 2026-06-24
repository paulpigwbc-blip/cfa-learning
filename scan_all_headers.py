"""Scan data.js for ALL ## or # heading artifacts in content fields."""
import json, re, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

with open('quiz_app/data.js', 'r', encoding='utf-8') as f:
    content = f.read()

start = content.index('[')
end = content.rindex(']') + 1
data = json.loads(content[start:end])

found = 0
for q in data:
    vol = q.get('volume_id', '?')
    mid = q.get('module_id', '?')
    qnum = q.get('question_number', '?')

    for field in ['question_stem', 'solution', 'background_info']:
        text = q.get(field, '')
        if not text or not isinstance(text, str):
            continue

        # Find ALL ## or # headings (markdown headers)
        headings = re.findall(r'(?:^|\n)\s*(#{1,3}\s+[^\n]+)', text)
        if headings:
            for h in headings:
                print("Vol{} M{} Q{} [{}]: '{}'".format(vol, mid, qnum, field, h.strip()[:80]))
                found += 1

if found == 0:
    print("No heading artifacts found.")
else:
    print("\nTotal heading artifacts: {}".format(found))
