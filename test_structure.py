import fitz
import os

pdf_dir = r"resources\CFA2026一级原版书+课后题\课后题26"

pdfs = [
    "Volume 1 - Quantitive Methods 课后题.pdf",
    "Volume 2 - Economic 课后题.pdf",
    "Volume 3- Corporate Issuers 课后题.pdf",
    "Volume 4 - Financial Statement Analysis 课后题.pdf",
    "Volume 5 - Equity Investments 课后题.pdf",
    "Volume 6 - Fixed Income 课后题.pdf",
    "Volume 7 - Derivatives 课后题.pdf",
    "Volume 8 - Alternative Investments 课后题.pdf",
    "Volume 9 - Portfolio Management 课后题.pdf",
    "Volume 10 - Ethical and Professional Standards 课后题.pdf",
]

with open("pdf_structure_test.txt", "w", encoding="utf-8") as f:
    for pdf_name in pdfs:
        pdf_path = os.path.join(pdf_dir, pdf_name)
        if not os.path.isfile(pdf_path):
            f.write(f"{pdf_name}: FILE NOT FOUND\n")
            continue
        
        doc = fitz.open(pdf_path)
        # Get text from first 3 pages to check structure
        text = ""
        for page in doc[:3]:
            text += page.get_text("text")
        
        pp_count = text.count("PRACTICE PROBLEMS")
        sol_count = text.count("SOLUTIONS")
        pages = len(doc)
        
        f.write(f"{pdf_name}\n")
        f.write(f"  Pages: {pages}\n")
        f.write(f"  PRACTICE PROBLEMS: {pp_count}\n")
        f.write(f"  SOLUTIONS: {sol_count}\n")
        
        # Check for Learning Module pattern
        if "Learning Module" in text:
            f.write(f"  Has Learning Module: Yes\n")
            # Find module names
            for line in text.split("\n"):
                if "Learning Module" in line:
                    f.write(f"    {line.strip()}\n")
        f.write("\n")
        
        doc.close()

print("Done. See pdf_structure_test.txt")