"""Find questions marked as open_ended but have a correct_answer (indicating parsing failure)."""
import json
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

with open('quiz_app/data.js', 'r', encoding='utf-8') as f:
    content = f.read()

start = content.index('[')
end = content.rindex(']') + 1
data = json.loads(content[start:end])

count = 0
for q in data:
    if q.get('question_type') == 'open_ended' and q.get('correct_answer'):
        count += 1
        stem = q['question_stem'][:150]
        print("ID: {} | Vol{} M{} Q{}".format(
            q['id'], q['volume_id'], q['module_id'], q['question_number']))
        print("  correct_answer: {}".format(q['correct_answer']))
        print("  stem: {}...".format(stem))
        print()

print("Total unparsed MC questions: {}".format(count))
