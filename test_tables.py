import fitz
import json

pdf_path = r"resources\CFA2026一级原版书+课后题\课后题26\Volume 1 - Quantitive Methods 课后题.pdf"
doc = fitz.open(pdf_path)

# Test table extraction on page 1 (0-indexed) which has the garbled table
page = doc[0]
tables = page.find_tables()
print(f"Found {len(tables.tables)} tables on page 1")
for ti, table in enumerate(tables.tables):
    print(f"\nTable {ti}:")
    data = table.extract()
    for row in data:
        print(row)

print("\n\n=== Page 2 ===")
page2 = doc[1]
tables2 = page2.find_tables()
print(f"Found {len(tables2.tables)} tables on page 2")
for ti, table in enumerate(tables2.tables):
    print(f"\nTable {ti}:")
    data = table.extract()
    for row in data:
        print(row)
