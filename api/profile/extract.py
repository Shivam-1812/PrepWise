"""Resume text extraction (PDF via pdfplumber)."""

import io

import pdfplumber


class ExtractionError(ValueError):
    pass


def extract_pdf_text(data: bytes) -> str:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = [(page.extract_text() or "") for page in pdf.pages]
    except Exception as exc:  # pdfplumber/pdfminer raise many error types
        raise ExtractionError(f"Could not read PDF: {exc}") from exc
    text = "\n".join(pages).strip()
    if len(text) < 30:
        raise ExtractionError("No readable text found in PDF (scanned image PDFs are not supported).")
    return text
