import fitz
import json

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

output = []

# Test table extraction on several pages
for page_num in range(min(5, doc.page_count)):
    page = doc[page_num]
    tables = page.find_tables()
    output.append(f"=== Page {page_num+1}: Found {len(tables.tables)} tables ===")
    for ti, table in enumerate(tables.tables):
        output.append(f"\n  Table {ti}:")
        data = table.extract()
        for row in data:
            output.append(f"    {row}")

# Write to file to avoid encoding issues
with open("table_test_output.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Done - written to table_test_output.txt")
