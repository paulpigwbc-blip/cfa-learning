"""
Extract diagram images from CFA PDFs using precise bbox coordinates
determined by analyzing vector graphics and text positions on each page.
NOT using MinerU's coordinates.
"""
import fitz
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

PDF_MAP = {
    6: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 6 - Fixed Income 课后题.pdf",
    7: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 7 - Derivatives 课后题.pdf",
    8: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 8 - Alternative Investments 课后题.pdf",
}

# Precise bbox for each diagram, determined from text block + drawing analysis
IMAGES = [
    {
        "vol": 6, "page_idx": 64,
        "hash": "a296b9fd5b8ca12c10474cafb56fe2626919521ce709b5348758ad543c908151",
        "desc": "Vol6 p65 Q3 question - Cash payments for Leases diagram",
        "bbox": (185, 490, 520, 735),  # drawings (188,491)-(514,729), text to y=723
    },
    {
        "vol": 6, "page_idx": 67,
        "hash": "d57f599974e20cfb3b7569f3eba41f3a4cab20d329426a5ef7247fd38ecbdee4",
        "desc": "Vol6 p68 Q3 solution - SPE payment diagram",
        "bbox": (95, 450, 430, 695),   # drawings (98,453)-(424,690), solution pg layout
    },
    {
        "vol": 7, "page_idx": 1,
        "hash": "65ecbf953e6fa7ef7a137e260f2a7befe6300b5e237d2dd4502c348d662c0d32",
        "desc": "Vol7 p2 Q3 question - Exhibit 1 hedging diagram",
        "bbox": (175, 170, 530, 335),  # header bar (174,171)-(528,189), diagram to y=320
    },
    {
        "vol": 7, "page_idx": 2,
        "hash": "72f174e395b2bb0ae16c21a688db26bdd277c605aa9046928484763211f9b3b6",
        "desc": "Vol7 p3 Q3 solution - Exhibit 2 hedging diagram",
        "bbox": (85, 378, 440, 535),   # header bar (84,379)-(438,397), diagram to y=528
    },
    {
        "vol": 8, "page_idx": 1,
        "hash": "4684af4afe961b22446110cf86e3e8ce2b06c50f6103200c8534d4e0c823e77c",
        "desc": "Vol8 p2 Q6 question - Fee structure diagram",
        "bbox": (215, 83, 490, 237),   # drawings (219,86)-(483,232)
    },
]

base_dir = os.path.dirname(os.path.abspath(__file__))
output_dir = os.path.join(base_dir, "quiz_app", "images")
os.makedirs(output_dir, exist_ok=True)

for img in IMAGES:
    pdf_path = os.path.join(base_dir, PDF_MAP[img["vol"]])
    doc = fitz.open(pdf_path)
    page = doc[img["page_idx"]]

    # Add small padding
    pad = 3
    x0 = max(0, img["bbox"][0] - pad)
    y0 = max(0, img["bbox"][1] - pad)
    x1 = min(page.rect.width, img["bbox"][2] + pad)
    y1 = min(page.rect.height, img["bbox"][3] + pad)

    rect = fitz.Rect(x0, y0, x1, y1)

    # Render at high DPI (3x = ~216 DPI)
    zoom = 3.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, clip=rect)

    output_path = os.path.join(output_dir, img["hash"] + ".jpg")
    pix.save(output_path)

    w_pt = x1 - x0
    h_pt = y1 - y0
    print(f"Extracted: {img['desc']}")
    print(f"  Page {img['page_idx']+1}, bbox=({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}) = {w_pt:.0f}x{h_pt:.0f} pt")
    print(f"  Output: {output_path} ({pix.width}x{pix.height} px)")
    print()

    doc.close()

print("All images extracted successfully!")
