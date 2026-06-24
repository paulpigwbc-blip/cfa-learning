"""
Re-extract images from CFA PDFs by finding them directly on the page,
NOT using MinerU's bbox coordinates.

Strategy:
1. Search for unique question text in the PDF to find the right page
2. Use page.get_images() and page.get_image_info() to find embedded images
3. If no embedded images found, render the page and crop the image region
"""

import fitz  # PyMuPDF
import os
import json
import glob

# Map volume number to PDF path
PDF_MAP = {
    6: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 6 - Fixed Income 课后题.pdf",
    7: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 7 - Derivatives 课后题.pdf",
    8: r"resources\CFA2026一级原版书+课后题\课后题26\Volume 8 - Alternative Investments 课后题.pdf",
}

# Images to extract: (volume, search_text, image_hash, description)
IMAGES_TO_EXTRACT = [
    {
        "volume": 6,
        "search_text": "Which shape best represents the cash payments for the Leases",
        "image_hash": "a296b9fd5b8ca12c10474cafb56fe2626919521ce709b5348758ad543c908151",
        "description": "Vol6 M17 Q3 question - cash payments diagram",
        "field": "question_stem",
    },
    {
        "volume": 6,
        "search_text": "pays AR&C for the leases",
        "image_hash": "d57f599974e20cfb3b7569f3eba41f3a4cab20d329426a5ef7247fd38ecbdee4",
        "description": "Vol6 M17 Q3 solution - SPE payment diagram",
        "field": "solution",
    },
    {
        "volume": 7,
        "search_text": "Identify A, B, and C in the correct order in the following diagram",
        "image_hash": "65ecbf953e6fa7ef7a137e260f2a7befe6300b5e237d2dd4502c348d662c0d32",
        "description": "Vol7 M1 Q3 question - Exhibit 1 hedging diagram",
        "field": "question_stem",
    },
    {
        "volume": 7,
        "search_text": "C is correct as per the following diagram",
        "image_hash": "72f174e395b2bb0ae16c21a688db26bdd277c605aa9046928484763211f9b3b6",
        "description": "Vol7 M1 Q3 solution - Exhibit 2 hedging diagram",
        "field": "solution",
    },
    {
        "volume": 8,
        "search_text": "identify the label (A, B, or C) that best corresponds",
        "image_hash": "4684af4afe961b22446110cf86e3e8ce2b06c50f6103200c8534d4e0c823e77c",
        "description": "Vol8 M1 Q6 question - fee structure diagram",
        "field": "question_stem",
    },
]

OUTPUT_DIR = r"quiz_app\images"


def find_page_by_text(doc, search_text):
    """Find the page number containing the given text."""
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()
        if search_text.lower() in text.lower():
            return page_num
    return None


def extract_embedded_images(page, output_path):
    """Try to extract embedded images from a page using PyMuPDF."""
    image_list = page.get_images(full=True)
    results = []

    for img_index, img in enumerate(image_list):
        xref = img[0]
        try:
            base_image = doc.extract_image(xref)
            image_bytes = base_image["image"]
            ext = base_image["ext"]

            filepath = output_path.replace(".jpg", f"_embedded_{img_index}.{ext}")
            with open(filepath, "wb") as f:
                f.write(image_bytes)
            results.append(filepath)
            print(f"  Extracted embedded image {img_index}: {filepath} ({len(image_bytes)} bytes)")
        except Exception as e:
            print(f"  Failed to extract embedded image {img_index}: {e}")

    return results


def render_page_and_find_images(doc, page_num, output_path):
    """
    Render the page at high resolution and try to identify image regions.
    Use page.get_image_info() which gives bbox of each image on the page.
    """
    page = doc[page_num]

    # Method 1: get_image_info gives bbox of rendered images
    image_infos = page.get_image_info(xrefs=True)
    results = []

    if image_infos:
        print(f"  Found {len(image_infos)} image(s) via get_image_info on page {page_num + 1}")
        for i, info in enumerate(image_infos):
            bbox = info.get("bbox")
            if bbox:
                # Expand bbox slightly for better capture
                rect = fitz.Rect(bbox)

                # Render at high DPI
                zoom = 3.0  # 3x zoom for high quality
                mat = fitz.Matrix(zoom, zoom)
                clip = rect

                pix = page.get_pixmap(matrix=mat, clip=clip)
                filepath = output_path.replace(".jpg", f"_info_{i}.png")
                pix.save(filepath)
                results.append(filepath)
                print(f"  Saved image region {i}: {filepath} bbox={bbox} size={pix.width}x{pix.height}")

    # Method 2: If no image info found, render the full page for manual inspection
    if not results:
        print(f"  No embedded images found via get_image_info. Rendering full page for inspection.")
        zoom = 2.0
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        full_page_path = output_path.replace(".jpg", "_fullpage.png")
        pix.save(full_page_path)
        results.append(full_page_path)
        print(f"  Full page saved: {full_page_path} ({pix.width}x{pix.height})")

    return results


def render_page_region(doc, page_num, bbox, output_path, zoom=3.0):
    """Render a specific region of a page at high resolution."""
    page = doc[page_num]
    rect = fitz.Rect(bbox)
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, clip=rect)
    pix.save(output_path)
    print(f"  Saved cropped region: {output_path} ({pix.width}x{pix.height})")
    return output_path


# Main extraction
os.makedirs(OUTPUT_DIR, exist_ok=True)

for img_info in IMAGES_TO_EXTRACT:
    vol = img_info["volume"]
    pdf_path = os.path.join(os.path.dirname(__file__), PDF_MAP[vol])

    print(f"\n{'='*60}")
    print(f"Processing: {img_info['description']}")
    print(f"  PDF: {pdf_path}")
    print(f"  Search text: '{img_info['search_text'][:60]}...'")

    if not os.path.exists(pdf_path):
        print(f"  ERROR: PDF not found!")
        continue

    doc = fitz.open(pdf_path)

    # Find the page with this question
    page_num = find_page_by_text(doc, img_info["search_text"])

    if page_num is None:
        print(f"  ERROR: Could not find page with search text")
        # Try broader search
        shorter = img_info["search_text"][:30]
        page_num = find_page_by_text(doc, shorter)
        if page_num is None:
            doc.close()
            continue
        print(f"  Found with shorter search on page {page_num + 1}")

    print(f"  Found on page {page_num + 1}")

    # Check this page and the next page for images
    output_path = os.path.join(OUTPUT_DIR, img_info["image_hash"] + ".jpg")

    # Try get_image_info first (gives bbox of images on the page)
    for check_page in [page_num, page_num + 1 if page_num + 1 < len(doc) else page_num]:
        page = doc[check_page]
        image_infos = page.get_image_info(xrefs=True)

        if image_infos:
            print(f"\n  Page {check_page + 1}: Found {len(image_infos)} image(s)")

            for i, info in enumerate(image_infos):
                bbox = info["bbox"]
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]
                print(f"    Image {i}: bbox={bbox}, size={w:.0f}x{h:.0f}")

                # Render at high quality
                rect = fitz.Rect(bbox)
                # Add small padding
                pad = 5
                rect.x0 = max(0, rect.x0 - pad)
                rect.y0 = max(0, rect.y0 - pad)
                rect.x1 = min(page.rect.width, rect.x1 + pad)
                rect.y1 = min(page.rect.height, rect.y1 + pad)

                mat = fitz.Matrix(3.0, 3.0)
                pix = page.get_pixmap(matrix=mat, clip=rect)

                img_out = output_path.replace(".jpg", f"_p{check_page+1}_img{i}.png")
                pix.save(img_out)
                print(f"    Saved: {img_out} ({pix.width}x{pix.height})")

    # Also render the full page for reference
    for check_page in [page_num]:
        page = doc[check_page]
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat)
        full_path = output_path.replace(".jpg", f"_page{check_page+1}_full.png")
        pix.save(full_path)
        print(f"\n  Full page {check_page + 1} saved: {full_path}")

    doc.close()

print(f"\n{'='*60}")
print("Done! Check the output files in quiz_app/images/")
print("Review the _full.png files to identify correct image regions,")
print("then we can crop precisely.")
