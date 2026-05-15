import json
import logging

from models import ReferralGuidanceRequest, ReferralGuidanceResponse
from services.sarvam_service import SarvamAPIError, SarvamService

logger = logging.getLogger(__name__)


class ReferralGuidanceWorkflow:
    def __init__(self, sarvam_service: SarvamService) -> None:
        self.sarvam_service = sarvam_service
        self.system_prompt = _read_prompt("prompts/referral_guidance_prompt.txt")

    def run(self, request: ReferralGuidanceRequest) -> ReferralGuidanceResponse:
        logger.info(
            "Referral guidance | session=%s | role=%s",
            request.session_id,
            request.worker_role,
        )
        user_prompt = (
            f"Worker role: {request.worker_role}\n"
            f"Patient context: {json.dumps(request.patient_context)}\n"
            f"Symptoms/condition: {request.symptoms}\n\n"
            f"{self.system_prompt}"
        )
        try:
            raw_response = self.sarvam_service.generate_text(
                system_prompt=self.system_prompt,
                user_prompt=user_prompt,
                temperature=0,
                response_json=True,
            )
        except SarvamAPIError as exc:
            logger.warning("Referral guidance LLM failed; using local fallback: %s", exc)
            return _local_referral_guidance(request.symptoms)
        try:
            payload = json.loads(raw_response)
        except json.JSONDecodeError:
            logger.warning("Referral guidance returned non-JSON response")
            payload = {
                "decision": "REFER TO CHC",
                "reason": "The available information is insufficient for local management guidance.",
                "action": "Consult the PHC Medical Officer and arrange referral if danger signs are present.",
            }

        decision = payload.get("decision", "REFER TO CHC")
        if decision not in {"MANAGE AT PHC", "REFER TO CHC", "EMERGENCY REFERRAL"}:
            decision = "REFER TO CHC"

        return ReferralGuidanceResponse(
            decision=decision,
            reason=payload.get("reason", "Please consult the PHC Medical Officer."),
            action=payload.get("action"),
        )


def _read_prompt(path: str) -> str:
    with open(path, "r", encoding="utf-8") as prompt_file:
        return prompt_file.read()


def _local_referral_guidance(symptoms: str) -> ReferralGuidanceResponse:
    lowered = symptoms.lower()
    emergency_terms = [
        "unconscious",
        "severe bleeding",
        "chest pain",
        "breathless",
        "convulsion",
        "fits",
        "not breathing",
        "heavy bleeding",
    ]
    chc_terms = [
        "pregnant",
        "persistent",
        "lab",
        "specialist",
        "blurred vision",
        "severe headache",
        "swelling",
    ]
    if any(term in lowered for term in emergency_terms):
        return ReferralGuidanceResponse(
            decision="EMERGENCY REFERRAL",
            reason="The described danger signs may require immediate transfer to a higher facility.",
            action="Inform the PHC Medical Officer and arrange ambulance transfer while providing first aid within training.",
        )
    if any(term in lowered for term in chc_terms):
        return ReferralGuidanceResponse(
            decision="REFER TO CHC",
            reason="The patient may need investigations or specialist review beyond routine PHC management.",
            action=None,
        )
    return ReferralGuidanceResponse(
        decision="MANAGE AT PHC",
        reason="No emergency danger signs were described, so PHC assessment is appropriate.",
        action=None,
    )
