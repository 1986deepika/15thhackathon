import logging

from models import ProtocolLookupRequest, ProtocolLookupResponse
from services.chroma_service import ChromaService
from services.sarvam_service import SarvamAPIError, SarvamService
from services.simple_rag_service import SimpleRagService, normalize_language

logger = logging.getLogger(__name__)


class ProtocolLookupWorkflow:
    def __init__(
        self,
        chroma_service: ChromaService,
        sarvam_service: SarvamService,
    ) -> None:
        self.chroma_service = chroma_service
        self.sarvam_service = sarvam_service
        self.simple_rag_service = SimpleRagService()
        self.system_prompt = _read_prompt("prompts/protocol_lookup_prompt.txt")

    def run(self, request: ProtocolLookupRequest) -> ProtocolLookupResponse:
        logger.info(
            "Protocol lookup | session=%s | role=%s",
            request.session_id,
            request.worker_role,
        )
        target_language = normalize_language(request.language, request.question)
        retrieved = self.chroma_service.search(request.question, limit=4)
        useful_context = [item for item in retrieved if item.get("text")]
        if not useful_context:
            simple_context_language = "english" if self.sarvam_service.is_configured else target_language
            useful_context = self.simple_rag_service.search(
                request.question,
                limit=3,
                language=simple_context_language,
            )

        if not useful_context:
            return ProtocolLookupResponse(
                answer="This is not in my protocol library. Please consult your PHC Medical Officer.",
                citations=[],
                found=False,
                data_sources=[],
            )

        context_text = "\n\n".join(
            f"Document: {item['metadata'].get('document_name', 'Unknown')}\n"
            f"Programme: {item['metadata'].get('programme_name', 'National Health Mission')}\n"
            f"Content: {item['text']}"
            for item in useful_context
        )
        user_prompt = (
            f"Worker role: {request.worker_role}\n"
            f"Answer language: {target_language}\n"
            f"Question: {request.question}\n\n"
            f"NHM protocol context:\n{context_text}"
        )
        if self.sarvam_service.is_configured:
            try:
                answer = self.sarvam_service.generate_text(
                    system_prompt=self.system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.1,
                )
                if not answer.strip():
                    logger.warning("Saaras returned an empty protocol answer; using extractive fallback")
                    answer = self._build_simple_answer(useful_context, target_language)
            except SarvamAPIError as exc:
                logger.warning("Saaras answer generation failed; using extractive fallback: %s", exc)
                answer = self._build_simple_answer(useful_context, target_language)
        else:
            answer = self._build_simple_answer(useful_context, target_language)

        citations = [
            {
                "document_name": item["metadata"].get("document_name", ""),
                "programme_name": item["metadata"].get("programme_name", ""),
                "chunk_index": item["metadata"].get("chunk_index", ""),
                "source_type": item["metadata"].get("source_type", "ingested_pdf"),
                "retriever": item.get("source", "chroma_db"),
                "distance": item.get("distance"),
            }
            for item in useful_context
        ]
        found = "not in my protocol library" not in answer.lower()
        data_sources = sorted({citation["document_name"] for citation in citations})
        return ProtocolLookupResponse(
            answer=answer,
            citations=citations,
            found=found,
            data_sources=data_sources,
        )

    def data_sources(self) -> dict[str, object]:
        return {
            "active_order": [
                "1. ChromaDB chunks from PDFs in data/protocols",
                "2. Simple local demo RAG from data/demo_nhm_protocols.json",
            ],
            "sarvam": {
                "configured": self.sarvam_service.is_configured,
                "usage": [
                    "Sarvam-2 STT for voice question transcription",
                    "Saaras LLM for protocol answer formatting and Tamil/Kannada generation",
                    "Sarvam Embedding API for ChromaDB PDF ingestion/retrieval when configured",
                    "Sarvam-1 TTS service is available for voice output integration",
                ],
                "note": "Local translated chunks are used only as a fallback when SARVAM_API_KEY is not configured.",
            },
            "chroma": self.chroma_service.list_sources(),
            "simple_demo": self.simple_rag_service.list_sources(),
        }

    def _build_simple_answer(
        self,
        contexts: list[dict[str, object]],
        language: str,
    ) -> str:
        top = contexts[0]
        metadata = top["metadata"]
        text = str(top["text"])
        sentences = [sentence.strip() for sentence in text.split(".") if sentence.strip()]
        steps = sentences[:3] or [text]
        programme = metadata.get("programme_name", "National Health Mission")
        document = metadata.get("document_name", "Unknown source")

        labels = {
            "tamil": ("படி", "இவ்வாறு"),
            "kannada": ("ಹಂತ", "ಪ್ರಕಾರ"),
            "english": ("Step", "As per"),
        }
        step_label, as_per = labels.get(language, labels["english"])
        step_lines = "\n".join(
            f"{step_label} {index}: {sentence}."
            for index, sentence in enumerate(steps, start=1)
        )
        return f"{as_per} {programme}:\n{step_lines}\nReference: {document}"


def _read_prompt(path: str) -> str:
    with open(path, "r", encoding="utf-8") as prompt_file:
        return prompt_file.read()
