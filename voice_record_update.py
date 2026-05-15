import json
import logging
from typing import Any

from models import VoiceRecordResponse
from services.sarvam_service import SarvamService

logger = logging.getLogger(__name__)


EMPTY_PATIENT_RECORD: dict[str, Any] = {
    "patient_name": "",
    "age": "",
    "gender": "",
    "village": "",
    "visit_date": "",
    "chief_complaint": "",
    "vitals": {
        "temperature": "",
        "bp": "",
        "weight": "",
        "spo2": "",
    },
    "diagnosis": "",
    "treatment_given": "",
    "medicines_prescribed": [],
    "follow_up_date": "",
    "referred": False,
    "referred_to": "",
}


class VoiceRecordUpdateWorkflow:
    def __init__(self, sarvam_service: SarvamService) -> None:
        self.sarvam_service = sarvam_service
        self.system_prompt = _read_prompt("prompts/record_extraction_prompt.txt")

    def run(
        self,
        audio_path: str,
        worker_role: str,
        session_id: str,
        language: str,
        content_type: str = "audio/wav",
    ) -> VoiceRecordResponse:
        logger.info("Voice record update | session=%s | role=%s", session_id, worker_role)
        transcript = self.sarvam_service.transcribe_audio(
            audio_path,
            language,
            content_type,
        )
        extraction = self._extract_patient_record(transcript, worker_role)
        return VoiceRecordResponse(
            patient_record=extraction["patient_record"],
            follow_up_question=extraction.get("follow_up_question"),
            needs_review=extraction.get("needs_review", False),
            transcript=transcript,
        )

    def _extract_patient_record(self, transcript: str, worker_role: str) -> dict[str, Any]:
        user_prompt = (
            f"Worker role: {worker_role}\n"
            f"Transcript:\n{transcript}\n\n"
            f"{self.system_prompt}"
        )
        raw_response = self.sarvam_service.generate_text(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            temperature=0,
            response_json=True,
        )
        try:
            payload = json.loads(raw_response)
        except json.JSONDecodeError:
            logger.warning("Record extraction returned non-JSON response")
            return {
                "patient_record": EMPTY_PATIENT_RECORD.copy(),
                "follow_up_question": "Please repeat the patient name and age.",
                "needs_review": True,
            }
        return self._normalize_record_payload(payload)

    def _normalize_record_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        record = EMPTY_PATIENT_RECORD.copy()
        record["vitals"] = EMPTY_PATIENT_RECORD["vitals"].copy()
        incoming = payload.get("patient_record", {})

        for key in record:
            if key == "vitals":
                record["vitals"].update(incoming.get("vitals") or {})
            elif key in incoming:
                record[key] = incoming[key]

        if not record["diagnosis"]:
            payload["needs_review"] = True

        return {
            "patient_record": record,
            "follow_up_question": payload.get("follow_up_question")
            or _critical_follow_up(record),
            "needs_review": bool(payload.get("needs_review", False)),
        }


def _critical_follow_up(record: dict[str, Any]) -> str | None:
    critical_fields = [
        ("patient_name", "What is the patient's name?"),
        ("age", "What is the patient's age?"),
        ("gender", "What is the patient's gender?"),
        ("village", "Which village is the patient from?"),
        ("chief_complaint", "What is the main complaint?"),
    ]
    for field, question in critical_fields:
        if not record.get(field):
            return question
    return None


def _read_prompt(path: str) -> str:
    with open(path, "r", encoding="utf-8") as prompt_file:
        return prompt_file.read()
