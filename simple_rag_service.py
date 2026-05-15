import json
import re
from pathlib import Path
from typing import Any


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "for",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "or",
    "should",
    "the",
    "to",
    "what",
    "when",
}


class SimpleRagService:
    def __init__(self, data_path: str = "data/demo_nhm_protocols.json") -> None:
        self.data_path = Path(data_path)
        self.documents = self._load_documents()

    def search(self, query: str, limit: int = 3, language: str = "english") -> list[dict[str, Any]]:
        query_tokens = _tokens(query)
        if not query_tokens:
            return []

        target_language = normalize_language(language, query)
        query_lower = query.lower()
        scored: list[tuple[float, dict[str, Any]]] = []
        for document in self.documents:
            searchable_text = " ".join(
                [
                    document.get("text", ""),
                    document.get("text_tamil", ""),
                    document.get("text_kannada", ""),
                    document.get("programme_name", ""),
                    " ".join(document.get("keywords", [])),
                ]
            )
            document_tokens = _tokens(searchable_text)
            overlap = query_tokens & document_tokens
            keywords = [keyword.lower() for keyword in document.get("keywords", [])]
            keyword_overlap = query_tokens & _tokens(" ".join(keywords))
            keyword_substring_hits = sum(1 for keyword in keywords if keyword in query_lower)
            score = (
                len(overlap) / max(len(query_tokens), 1)
                + (0.5 * len(keyword_overlap))
                + (3 * keyword_substring_hits)
            )
            if score > 0:
                scored.append((score, document))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "text": _localized_text(document, target_language),
                "metadata": {
                    "document_name": document["document_name"],
                    "programme_name": document["programme_name"],
                    "chunk_index": document["id"],
                    "source_type": document["source_type"],
                    "answer_language": target_language,
                },
                "distance": round(max(0, 1 - score), 4),
                "source": "simple_local_rag",
            }
            for score, document in scored[:limit]
        ]

    def list_sources(self) -> dict[str, Any]:
        programmes = sorted({document["programme_name"] for document in self.documents})
        return {
            "name": "Simple local demo RAG",
            "path": str(self.data_path),
            "document_count": len(self.documents),
            "programmes": programmes,
            "note": "This is demo seed data for local testing. Replace it with official NHM PDFs for production.",
        }

    def _load_documents(self) -> list[dict[str, Any]]:
        if not self.data_path.exists():
            return []
        with self.data_path.open("r", encoding="utf-8") as data_file:
            return json.load(data_file)


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[\w]+", text.lower(), flags=re.UNICODE)
        if token not in STOPWORDS and len(token) > 2
    }


def normalize_language(language: str, text: str = "") -> str:
    language = (language or "").lower()
    if language.startswith("ta") or language == "tamil":
        return "tamil"
    if language.startswith("kn") or language == "kannada":
        return "kannada"
    if language == "auto":
        return detect_script_language(text)
    return detect_script_language(text) if text else "english"


def detect_script_language(text: str) -> str:
    for char in text:
        codepoint = ord(char)
        if 0x0B80 <= codepoint <= 0x0BFF:
            return "tamil"
        if 0x0C80 <= codepoint <= 0x0CFF:
            return "kannada"
    return "english"


def _localized_text(document: dict[str, Any], language: str) -> str:
    if language == "tamil":
        return document.get("text_tamil") or document["text"]
    if language == "kannada":
        return document.get("text_kannada") or document["text"]
    return document["text"]
