"""
Extract images from CFA PDFs using bbox/page_idx from MinerU content_list.json.
Saves images to quiz_app/images/ so they can be served by the web app.
"""
import json
import glob
import os
import fitz  # PyMuPDF

PDF_DIR = r"resources\CFA2026一级原版书+课后题\课后题26"
CACHE_DIR = "mineru_markdown_cache"
OUTPUT_DIR = "quiz_app/images"

# Volume name mapping (cache filename prefix -> PDF filename)
VOLUME_MAP = {
    "Volume 1 - Quantitive Methods": "Volume 1 - Quantitive Methods 课后题.pdf",
    "Volume 2 - Economic": "Volume 2 - Economic 课后题.pdf",
    "Volume 3- Corporate Issuers": "Volume 3- Corporate Issuers 课后题.pdf",
    "Volume 4 - Financial Statement Analysis": "Volume 4 - Financial Statement Analysis 课后题.pdf",
    "Volume 5 - Equity Investments": "Volume 5 - Equity Investments 课后题.pdf",
    "Volume 6 - Fixed Income": "Volume 6 - Fixed Income 课后题.pdf",
    "Volume 7 - Derivatives": "Volume 7 - Derivatives 课后题.pdf",
    "Volume 8 - Alternative Investments": "Volume 8 - Alternative Investments 课后题.pdf",
    "Volume 9 - Portfolio Management": "Volume 9 - Portfolio Management 课后题.pdf",
    "Volume 10 - Ethical and Professional Standards": "Volume 10 - Ethical and Professional Standards 课后题.pdf",
}


def find_pdf_for_cache(cache_filename):
    """Find the corresponding PDF for a content_list cache file."""
    base = cache_filename.replace("_content_list.json", "")
    for prefix, pdf_name in VOLUME_MAP.items():
        if base.startswith(prefix) or prefix.startswith(base[:20]):
            pdf_path = os.path.join(PDF_DIR, pdf_name)
            if os.path.isfile(pdf_path):
                return pdf_path
    return None


def extract_images():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    content_files = glob.glob(os.path.join(CACHE_DIR, "*_content_list.json"))
    print(f"Found {len(content_files)} content_list.json files")

    total_extracted = 0
    total_skipped = 0

    for cf in content_files:
        cache_name = os.path.basename(cf)
        pdf_path = find_pdf_for_cache(cache_name)

        if not pdf_path:
            print(f"  WARNING: No PDF found for {cache_name}")
            continue

        with open(cf, "r", encoding="utf-8") as f:
            content_list = json.load(f)

        images = [
            item for item in content_list
            if isinstance(item, dict) and item.get("type") == "image"
        ]

        if not images:
            continue

        vol_name = os.path.basename(pdf_path)
        print(f"\nProcessing: {vol_name} ({len(images)} images)")

        doc = fitz.open(pdf_path)

        for img in images:
            img_path = img.get("img_path", "")
            if not img_path:
                continue

            img_filename = os.path.basename(img_path)
            output_path = os.path.join(OUTPUT_DIR, img_filename)

            if os.path.isfile(output_path):
                total_skipped += 1
                continue

            page_idx = img.get("page_idx", 0)
            bbox = img.get("bbox", None)

            if bbox is None or page_idx >= len(doc):
                print(f"  SKIP: {img_filename} (no bbox or invalid page)")
                continue

            page = doc[page_idx]
            # bbox is [x0, y0, x1, y1] in PDF coordinates
            clip = fitz.Rect(bbox[0], bbox[1], bbox[2], bbox[3])

            # Render the clipped region at high resolution
            zoom = 3.0  # 3x zoom for better quality
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, clip=clip)

            pix.save(output_path)
            total_extracted += 1
            print(f"  SAVED: {img_filename} (page {page_idx}, {pix.width}x{pix.height})")

        doc.close()

    print(f"\n{'='*50}")
    print(f"Total: {total_extracted} extracted, {total_skipped} already existed")


if __name__ == "__main__":
    extract_images()
