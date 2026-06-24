"""Debug section extraction for Volume 6."""
import re
import sys

sys.path.insert(0, ".")
from mineru_extract import extract_sections, extract_module_names

with open(
    "mineru_markdown_cache/Volume 6 - Fixed Income 课后题.md", "r", encoding="utf-8"
) as f:
    md = f.read()

# Remove title-case artifacts
md = re.sub(r"^#+\s*Practice Problems\s*$", "", md, flags=re.MULTILINE)
md = re.sub(r"^#+\s*Solutions\s*$", "", md, flags=re.MULTILINE)

sections = extract_sections(md)
print(f"Total sections: {len(sections)}")
for i, (typ, content) in enumerate(sections):
    first_line = content.split("\n")[0][:80] if content else "(empty)"
    print(f"  [{i}] {typ}: {len(content)} chars | First: {first_line}")

print()
module_names = extract_module_names(md)
print(f"Module names: {module_names}")
