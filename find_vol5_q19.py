"""Extract Vol5 M4 Q19 from PDF to find missing options."""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import fitz

pdf_path = "resources/CFA2026一级原版书+课后题/课后题26/Volume 5 - Equity Investments 课后题.pdf"
doc = fitz.open(pdf_path)

search_text = "Calculate the book value of a company"
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text()
    if search_text.lower() in text.lower():
        print("PAGE {}:".format(page_num))
        print(text[:2000])
        print()
        break

doc.close()
