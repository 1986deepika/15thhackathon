from pathlib import Path
from typing import Any

from pypdf import PdfReader


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"\n[Page {page_number}]\n{text}")
    return "\n".join(pages)


def chunk_text(
    text: str,
    source_name: str,
    chunk_size: int = 1200,
    overlap: int = 150,
) -> list[dict[str, Any]]:
    clean_text = " ".join(text.split())
    chunks: list[dict[str, Any]] = []
    start = 0
    index = 0

    while start < len(clean_text):
        end = min(start + chunk_size, len(clean_text))
        chunk = clean_text[start:end].strip()
        if chunk:
            chunks.append(
                {
                    "id": f"{source_name}-{index}",
                    "text": chunk,
                    "metadata": {
                        "document_name": source_name,
                        "chunk_index": index,
                        "programme_name": infer_programme_name(source_name, chunk),
                    },
                }
            )
        index += 1
        start = max(end - overlap, end) if end == len(clean_text) else end - overlap

    return chunks


def infer_programme_name(source_name: str, text: str) -> str:
    combined = f"{source_name} {text}".lower()
    if "maternal" in combined or "pregnan" in combined:
        return "NHM Reproductive and Child Health Programme"
    if "tb" in combined or "tuberculosis" in combined:
        return "National Tuberculosis Elimination Programme under NHM"
    if "malaria" in combined or "vector" in combined:
        return "National Vector Borne Disease Control Programme under NHM"
    if "immun" in combined or "vaccine" in combined:
        return "Universal Immunization Programme under NHM"
    return "National Health Mission"
