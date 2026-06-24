import json, glob

for f in sorted(glob.glob('extracted_json/Volume 6*.json')):
    data = json.load(open(f, 'r', encoding='utf-8'))
    mods = {}
    for item in data:
        mid = item['module_id']
        if mid not in mods:
            mods[mid] = {'name': item['module_name'], 'qs': []}
        mods[mid]['qs'].append(item['question_number'])
    for k in sorted(mods.keys()):
        v = mods[k]
        print(f'  Module {k}: {v["name"]} - Qs: {v["qs"]}')
    print(f'  Total modules: {len(mods)}, Total questions: {len(data)}')
    print()

    # Show empty solutions
    for item in data:
        if not item['solution'].strip():
            print(f'  EMPTY: Module {item["module_id"]} Q{item["question_number"]}')
