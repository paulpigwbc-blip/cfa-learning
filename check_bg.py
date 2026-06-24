"""Check background_info and background_group in all JSON volumes."""
import json, glob, os

total_with_bg = 0
total_questions = 0
total_groups = set()

for f in sorted(glob.glob("extracted_json/Volume *.json")):
    with open(f, "r", encoding="utf-8") as fh:
        items = json.load(fh)

    vol_name = os.path.basename(f).replace(".json", "")
    bg_count = 0
    bg_groups = {}
    sample_shown = False

    for item in items:
        total_questions += 1
        if "background_info" in item and item["background_info"]:
            bg_count += 1
            total_with_bg += 1
            grp = item.get("background_group", "?")
            total_groups.add(f"{vol_name}:{grp}")
            if grp not in bg_groups:
                bg_groups[grp] = []
            bg_groups[grp].append(f"Q{item['question_number']}(M{item['module_id']})")

            # Show a sample
            if not sample_shown and len(item["background_info"]) > 50:
                sample_shown = True
                preview = item["background_info"][:200].replace("\n", " ")
                print(f"\n  Sample from {vol_name}:")
                print(f"    Group: {grp}")
                print(f"    Module: {item['module_id']}, Q: {item['question_number']}")
                print(f"    Background preview: {preview}...")

    print(f"\n{vol_name}")
    print(f"  Questions: {len(items)} | With background: {bg_count}")
    if bg_groups:
        for grp, qs in sorted(bg_groups.items()):
            print(f"    {grp}: {', '.join(qs)}")

print(f"\n{'='*60}")
print(f"TOTAL: {total_questions} questions, {total_with_bg} with background_info ({100*total_with_bg/total_questions:.1f}%)")
print(f"Unique background groups across all volumes: {len(total_groups)}")
