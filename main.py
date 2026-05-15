import logging
from tempfile import NamedTemporaryFile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from logging_config import configure_logging
from models import (
    ProtocolLookupRequest,
    ProtocolLookupResponse,
    ProtocolVoiceLookupResponse,
    ReferralGuidanceRequest,
    ReferralGuidanceResponse,
    ReferralVoiceGuidanceResponse,
    VoiceRecordResponse,
)
from services.chroma_service import ChromaService
from services.sarvam_service import SarvamAPIError, SarvamService
from workflows.protocol_lookup import ProtocolLookupWorkflow
from workflows.referral_guidance import ReferralGuidanceWorkflow
from workflows.voice_record_update import VoiceRecordUpdateWorkflow

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="AAROGYA AI", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

sarvam_service = SarvamService()
chroma_service = ChromaService()
protocol_workflow = ProtocolLookupWorkflow(chroma_service, sarvam_service)
voice_workflow = VoiceRecordUpdateWorkflow(sarvam_service)
referral_workflow = ReferralGuidanceWorkflow(sarvam_service)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "aarogya-ai",
        "sarvam_configured": str(sarvam_service.is_configured).lower(),
    }


@app.get("/api/data-sources")
def data_sources() -> dict[str, object]:
    return protocol_workflow.data_sources()


@app.post("/api/protocol-lookup", response_model=ProtocolLookupResponse)
def protocol_lookup(request: ProtocolLookupRequest) -> ProtocolLookupResponse:
    try:
        return protocol_workflow.run(request)
    except Exception as exc:
        logger.exception("Protocol lookup failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/protocol-lookup-voice", response_model=ProtocolVoiceLookupResponse)
async def protocol_lookup_voice(
    audio: UploadFile = File(...),
    worker_role: str = Form("ASHA"),
    session_id: str = Form("local-session"),
    language: str = Form("auto"),
) -> ProtocolVoiceLookupResponse:
    try:
        suffix = f".{audio.filename.split('.')[-1]}" if audio.filename else ".wav"
        with NamedTemporaryFile(delete=True, suffix=suffix) as temp_file:
            temp_file.write(await audio.read())
            temp_file.flush()
            transcript = sarvam_service.transcribe_audio(
                temp_file.name,
                language,
                audio.content_type or "audio/wav",
            )

        if not transcript.strip():
            raise HTTPException(status_code=400, detail="Unable to transcribe protocol question")

        result = protocol_workflow.run(
            ProtocolLookupRequest(
                question=transcript,
                worker_role=worker_role,
                session_id=session_id,
                language=language,
            )
        )
        return ProtocolVoiceLookupResponse(
            transcript=transcript,
            answer=result.answer,
            citations=result.citations,
            found=result.found,
        )
    except HTTPException:
        raise
    except SarvamAPIError as exc:
        logger.warning("Voice protocol lookup Sarvam error: %s", exc)
        detail = f"{exc.service_name} error ({exc.status_code}): {exc.detail}"
        if exc.status_code == 403 and "invalid_api_key" in exc.detail:
            detail = (
                "Sarvam rejected the API key for Speech-to-Text. "
                "Check SARVAM_API_KEY in .env and confirm the key has STT access. "
                f"Provider detail: {exc.detail}"
            )
        raise HTTPException(
            status_code=502,
            detail=detail,
        ) from exc
    except Exception as exc:
        logger.exception("Voice protocol lookup failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/voice-record", response_model=VoiceRecordResponse)
async def voice_record(
    audio: UploadFile = File(...),
    worker_role: str = Form("ASHA"),
    session_id: str = Form("local-session"),
    language: str = Form("auto"),
) -> VoiceRecordResponse:
    try:
        suffix = f".{audio.filename.split('.')[-1]}" if audio.filename else ".wav"
        with NamedTemporaryFile(delete=True, suffix=suffix) as temp_file:
            temp_file.write(await audio.read())
            temp_file.flush()
            return voice_workflow.run(
                audio_path=temp_file.name,
                worker_role=worker_role,
                session_id=session_id,
                language=language,
                content_type=audio.content_type or "audio/wav",
            )
    except SarvamAPIError as exc:
        logger.warning("Voice record Sarvam error: %s", exc)
        detail = f"{exc.service_name} error ({exc.status_code}): {exc.detail}"
        if exc.status_code == 403 and "invalid_api_key" in exc.detail:
            detail = (
                "Sarvam rejected the API key for Speech-to-Text. "
                "Check SARVAM_API_KEY in .env and confirm the key has STT access. "
                f"Provider detail: {exc.detail}"
            )
        raise HTTPException(
            status_code=502,
            detail=detail,
        ) from exc
    except Exception as exc:
        logger.exception("Voice record update failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/referral-guidance", response_model=ReferralGuidanceResponse)
def referral_guidance(
    request: ReferralGuidanceRequest,
) -> ReferralGuidanceResponse:
    try:
        return referral_workflow.run(request)
    except Exception as exc:
        logger.exception("Referral guidance failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/referral-guidance-voice", response_model=ReferralVoiceGuidanceResponse)
async def referral_guidance_voice(
    audio: UploadFile = File(...),
    worker_role: str = Form("ASHA"),
    session_id: str = Form("local-session"),
    language: str = Form("auto"),
) -> ReferralVoiceGuidanceResponse:
    try:
        suffix = f".{audio.filename.split('.')[-1]}" if audio.filename else ".wav"
        with NamedTemporaryFile(delete=True, suffix=suffix) as temp_file:
            temp_file.write(await audio.read())
            temp_file.flush()
            transcript = sarvam_service.transcribe_audio(
                temp_file.name,
                language,
                audio.content_type or "audio/wav",
            )

        if not transcript.strip():
            raise HTTPException(status_code=400, detail="Unable to transcribe referral condition")

        result = referral_workflow.run(
            ReferralGuidanceRequest(
                symptoms=transcript,
                worker_role=worker_role,
                session_id=session_id,
                patient_context={},
                language=language,
            )
        )
        return ReferralVoiceGuidanceResponse(
            transcript=transcript,
            decision=result.decision,
            reason=result.reason,
            action=result.action,
        )
    except HTTPException:
        raise
    except SarvamAPIError as exc:
        logger.warning("Voice referral guidance Sarvam error: %s", exc)
        detail = f"{exc.service_name} error ({exc.status_code}): {exc.detail}"
        if exc.status_code == 403 and "invalid_api_key" in exc.detail:
            detail = (
                "Sarvam rejected the API key for Speech-to-Text. "
                "Check SARVAM_API_KEY in .env and confirm the key has STT access. "
                f"Provider detail: {exc.detail}"
            )
        raise HTTPException(status_code=502, detail=detail) from exc
    except Exception as exc:
        logger.exception("Voice referral guidance failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
