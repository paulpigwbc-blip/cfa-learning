"""Scan all JSONs for 'Learning Module' header artifacts."""
import json, glob, re, os, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

for json_path in sorted(glob.glob(os.path.join(os.path.dirname(__file__), 'extracted_json', '*.json'))):
    vol_name = os.path.basename(json_path).replace('.json', '')
    with open(json_path, 'r', encoding='utf-8') as f:
        questions = json.load(f)
    for q in questions:
        for field in ['question', 'solution', 'background_info']:
            text = q.get(field, '')
            if not text:
                continue
            matches = list(re.finditer(r'Learning Module\s+\d+', text))
            if matches:
                for m in matches:
                    start = max(0, m.start() - 40)
                    end = min(len(text), m.end() + 80)
                    ctx = text[start:end].replace('\n', '\\n')
                    qid = "Vol{} M{} Q{}".format(vol_name.split()[1], q.get('module_id','?'), q.get('question_number','?'))
                    print("{} [{}]: ...{}...".format(qid, field, ctx))
