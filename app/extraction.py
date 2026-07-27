import fitz # PyMuPDF
import pytesseract
from PIL import Image
import io

def extract_text(filepath: str, filename: str) -> str:
    """Route to the correct extractor based on file extension."""
    ext = filename.rsplit('.', 1)[-1].lower()
    if ext == "pdf":
        return _extract_pdf(filepath)
    elif ext in ("png", "jpg", "jpeg", "tiff", "bmp", "webp"):
        return _extract_image(filepath)
    else:
        # Plain text fallback (.txt , .md, etc.)
        with open(filepath, 'r', errors="ignore") as f:
            raw = f.read()
        if raw.startswith("{\\rtf"):          # ← RTF disguised as .txt
            return _extract_rtf(raw)
        return raw
        
def _extract_pdf(filepath: str) -> str:
    """
    Per-page text extraction with PyMuPDF.
    Falls back to OCR for pages with little/no selectable text (scanned PDFs).
    """
    doc = fitz.open(filepath)
    pages = []

    for i, page in enumerate(doc):
        text = page.get_text().strip()

        if len(text) < 50:
            # Likely a scanned page — rasterize at 200 DPI and OCR
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            text = pytesseract.image_to_string(img).strip()

        if text:
            pages.append(f"[Page {i + 1}]\n{text}")

    doc.close()
    return "\n\n".join(pages)

def _extract_image(filepath: str) -> str:
    """Direct OCR on a standalone image file."""
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        raise RuntimeError(
            "Tesseract is not installed or not on PATH. "
            "Install it with: brew install tesseract"
        )
    img = Image.open(filepath)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    return pytesseract.image_to_string(img).strip()

def _extract_rtf(raw: str) -> str:
    """Strip RTF control words and return plain text."""
    import re
    # remove RTF groups and control words
    text = re.sub(r"\{[^{}]*\}", "", raw)          # remove {...} groups
    text = re.sub(r"\\[a-z]+\-?[0-9]*\s?", " ", text)  # remove control words
    text = re.sub(r"[{}\\]", "", text)              # remove leftover braces/backslashes
    text = re.sub(r"\s+", " ", text).strip()
    return text

def extract_pdf_pages(file_path):
    """Return [(page_num, text)] for page-aware chunking.
    OCR fallback fires per page when PyMuPDF extracts < 50 chars (scanned pages).
    """

    doc = fitz.open(file_path)
    pages = []
    for page_num, page in enumerate(doc, start=1):
        text = page.get_text()
        if len(text.strip()) < 50:                          # scanned page
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            text = pytesseract.image_to_string(img)
        pages.append((page_num, text.strip()))
    doc.close()
    return [(n, t) for n, t in pages if t]                 # skip blank pages

def extract_pdf_lines(file_path):
    """
    Return [(page_num, line_num, line_text)] for line-aware chunking.
    line_num is 1-indexed and relative to each page.
    get_text("dict") gives block → line → span structure with real line boundaries.
    OCR fallback fires per page when structured extraction yields < 50 total chars.
    """

    doc    = fitz.open(file_path)
    result = []

    for page_num, page in enumerate(doc, start=1):
        # "dict" mode returns spatial blocks; type 0 = text, type 1 = image
        page_dict = page.get_text("dict")
        lines = []

        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:      # skip image blocks
                continue
            for line in block.get("lines", []):
                # each line has multiple spans (bold, italic, etc.) — join them
                line_text = " ".join(
                    span["text"] for span in line.get("spans", [])
                ).strip()
                if line_text:
                    lines.append(line_text)

        # OCR fallback for scanned pages
        if sum(len(l) for l in lines) < 50:
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_text = pytesseract.image_to_string(img)
            lines = [l.strip() for l in ocr_text.split('\n') if l.strip()]

        for line_num, line_text in enumerate(lines, start=1):
            result.append((page_num, line_num, line_text))

    doc.close()
    return result