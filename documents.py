from pathlib import Path
import io
import os
from PIL import Image


def extract_text(filename: str, data: bytes) -> str:
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".css", ".log"}:
        return data.decode("utf-8", errors="ignore")[:100000]
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)[:100000]
    if ext == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs)[:100000]
    if ext == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        parts = []
        for ws in wb.worksheets:
            parts.append(f"[Sheet: {ws.title}]")
            for row in ws.iter_rows(values_only=True):
                parts.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(parts)[:100000]
    if ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        try:
            import pytesseract
            return pytesseract.image_to_string(Image.open(io.BytesIO(data)))[:100000]
        except Exception:
            return "[Image received. OCR is unavailable; use Kinnu's vision analysis endpoint for image understanding.]"
    return ""
