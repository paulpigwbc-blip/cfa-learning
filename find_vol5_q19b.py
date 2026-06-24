"""Get the full page after Q19 for options."""
import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import fitz

pdf_path = "resources/CFA2026一级原版书+课后题/课后题26/Volume 5 - Equity Investments 课后题.pdf"
doc = fitz.open(pdf_path)

# Page 34 was found, check page 35 for continuation
page = doc[35]
text = page.get_text()
print("PAGE 35:")
print(text[:2000])

doc.close()
