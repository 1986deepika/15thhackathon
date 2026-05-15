import argparse
import logging
from pathlib import Path

from logging_config import configure_logging
from services.chroma_service import ChromaService
from services.pdf_service import chunk_text, extract_pdf_text

logger = logging.getLogger(__name__)


def ingest_pdf_directory(input_dir: Path) -> int:
    chroma_service = ChromaService()
    pdf_paths = sorted(input_dir.glob("*.pdf"))
    total_chunks = 0

    for pdf_path in pdf_paths:
        logger.info("Ingesting %s", pdf_path)
        text = extract_pdf_text(pdf_path)
        chunks = chunk_text(text, source_name=pdf_path.name)
        chroma_service.add_documents(chunks)
        total_chunks += len(chunks)

    return total_chunks


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Ingest NHM protocol PDFs into ChromaDB")
    parser.add_argument("--input-dir", default="data/protocols")
    args = parser.parse_args()

    total_chunks = ingest_pdf_directory(Path(args.input_dir))
    logger.info("Ingestion complete: %s chunks indexed", total_chunks)


if __name__ == "__main__":
    main()
