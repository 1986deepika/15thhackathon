import json
import logging
from pathlib import Path
from typing import Any

import requests

from config import get_settings

logger = logging.getLogger(__name__)


class SarvamAPIError(RuntimeError):
    def __init__(self, service_name: str, status_code: int, detail: str) -> None:
        self.service_name = service_name
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"{service_name} failed with status {status_code}: {detail}")


class SarvamService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.api_key = _clean_api_key(self.settings.sarvam_api_key)

    @property
    def is_configured(self) -> bool:
        placeholder_values = {
            "",
            "replace_with_your_sarvam_key",
            "put_your_sarvam_api_key_here",
        }
        return bool(
            self.api_key
            and self.api_key not in placeholder_values
        )

    def _auth_headers(self) -> dict[str, str]:
        if not self.is_configured:
            logger.warning("SARVAM_API_KEY is not configured; using local fallbacks")
        return {"api-subscription-key": self.api_key}

    def _llm_headers(self) -> dict[str, str]:
        if not self.is_configured:
            logger.warning("SARVAM_API_KEY is not configured; using local fallbacks")
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _json_headers(self) -> dict[str, str]:
        headers = self._auth_headers()
        headers["Content-Type"] = "application/json"
        return {
            **headers,
        }

    def transcribe_audio(
        self,
        audio_path: str,
        language: str = "auto",
        content_type: str = "audio/wav",
    ) -> str:
        if not self.is_configured:
            return "Demo transcript: Patient name Meena, age 32, female, village Hunsur, fever for two days, temperature 100 F, follow up tomorrow."

        with open(audio_path, "rb") as audio_file:
            files = {"file": (Path(audio_path).name, audio_file, content_type)}
            data = {
                "model": self.settings.sarvam_stt_model,
                "language_code": _sarvam_language_code(language),
            }
            response = requests.post(
                self.settings.sarvam_stt_url,
                headers=self._auth_headers(),
                files=files,
                data=data,
                timeout=60,
            )
        self._raise_for_sarvam_error(response, "Sarvam STT")
        payload = response.json()
        return (
            payload.get("transcript")
            or payload.get("text")
            or payload.get("transcription")
            or ""
        )

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        response_json: bool = False,
    ) -> str:
        if not self.is_configured:
            return self._local_llm_fallback(user_prompt, response_json)

        payload: dict[str, Any] = {
            "model": self.settings.sarvam_llm_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.settings.sarvam_llm_temperature if temperature is None else temperature,
            "max_tokens": self.settings.sarvam_llm_max_tokens,
        }
        if response_json:
            payload["response_format"] = {"type": "json_object"}

        response = requests.post(
            self.settings.sarvam_llm_url,
            headers=self._llm_headers(),
            json=payload,
            timeout=60,
        )
        self._raise_for_sarvam_error(response, "Saaras LLM")
        payload = response.json()
        return (
            payload.get("choices", [{}])[0]
            .get("message", {})
            .get("content") or ""
        )

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.is_configured:
            return [self._hash_embedding(text) for text in texts]

        response = requests.post(
            self.settings.sarvam_embedding_url,
            headers=self._json_headers(),
            json={"model": "sarvam-embedding", "input": texts},
            timeout=60,
        )
        self._raise_for_sarvam_error(response, "Sarvam Embedding")
        payload = response.json()
        return [item["embedding"] for item in payload.get("data", [])]

    def text_to_speech(self, text: str, language: str = "en-IN") -> bytes:
        if not self.is_configured:
            return b""

        response = requests.post(
            self.settings.sarvam_tts_url,
            headers=self._json_headers(),
            json={"model": "sarvam-1", "input": text, "language_code": language},
            timeout=60,
        )
        self._raise_for_sarvam_error(response, "Sarvam TTS")
        return response.content

    def _raise_for_sarvam_error(self, response: requests.Response, service_name: str) -> None:
        if response.ok:
            return
        detail = _safe_error_detail(response)
        raise SarvamAPIError(service_name, response.status_code, detail)

    def _local_llm_fallback(self, user_prompt: str, response_json: bool) -> str:
        if response_json and "Allowed decisions" in user_prompt:
            lowered = user_prompt.lower()
            if any(term in lowered for term in ["unconscious", "severe bleeding", "chest pain", "breathless"]):
                return json.dumps(
                    {
                        "decision": "EMERGENCY REFERRAL",
                        "reason": "The described danger signs need immediate transfer to a higher facility.",
                        "action": "Stabilize airway and breathing as trained, inform the PHC Medical Officer, and arrange ambulance transfer.",
                    }
                )
            if any(term in lowered for term in ["pregnant", "lab", "specialist", "persistent"]):
                return json.dumps(
                    {
                        "decision": "REFER TO CHC",
                        "reason": "The case may need investigations or specialist review beyond PHC capacity.",
                        "action": None,
                    }
                )
            return json.dumps(
                {
                    "decision": "MANAGE AT PHC",
                    "reason": "No emergency danger signs were described and the patient can be assessed at PHC.",
                    "action": None,
                }
            )

        if response_json:
            return json.dumps(
                {
                    "patient_record": {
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
                    },
                    "follow_up_question": "What is the patient's name?",
                    "needs_review": True,
                }
            )

        return "This is not in my protocol library. Please consult your PHC Medical Officer."

    def _hash_embedding(self, text: str, dimensions: int = 384) -> list[float]:
        vector = [0.0] * dimensions
        for index, byte in enumerate(text.encode("utf-8")):
            vector[index % dimensions] += float(byte)
        norm = sum(value * value for value in vector) ** 0.5 or 1.0
        return [value / norm for value in vector]


def _sarvam_language_code(language: str) -> str:
    language = (language or "unknown").strip()
    if language.lower() == "auto":
        return "unknown"
    return language


def _clean_api_key(api_key: str) -> str:
    cleaned = (api_key or "").strip()
    if cleaned.lower().startswith("bearer "):
        cleaned = cleaned[7:].strip()
    return cleaned.strip("\"'")


def _safe_error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
        detail = payload.get("detail") or payload.get("message") or payload.get("error") or payload
        return str(detail)[:500]
    except ValueError:
        return response.text[:500] or response.reason
