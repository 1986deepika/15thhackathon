import json
import io
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import wave
from typing import Any

import requests
import streamlit as st

try:
    from streamlit_mic_recorder import mic_recorder
except ImportError:
    mic_recorder = None

st.set_page_config(page_title="AAROGYA AI", layout="wide")

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_OUT_LOG = PROJECT_ROOT / "logs" / "frontend_started_backend.out.log"
BACKEND_ERR_LOG = PROJECT_ROOT / "logs" / "frontend_started_backend.err.log"

st.markdown(
    """
    <style>
        .stApp {
            background:
                radial-gradient(circle at top left, rgba(20, 184, 166, 0.22), transparent 34rem),
                radial-gradient(circle at top right, rgba(249, 115, 22, 0.18), transparent 30rem),
                linear-gradient(135deg, #f8fafc 0%, #eef2ff 42%, #fff7ed 100%);
            color: #102033;
        }

        [data-testid="stHeader"] {
            background: rgba(248, 250, 252, 0.78);
            backdrop-filter: blur(12px);
        }

        .block-container {
            padding-top: 2.25rem;
            padding-bottom: 3rem;
        }

        h1 {
            color: #0f172a;
            font-size: clamp(2.1rem, 4vw, 3.8rem);
            font-weight: 800;
        }

        h2, h3 {
            color: #14315f;
        }

        [data-testid="stCaptionContainer"] {
            color: #475569;
            font-size: 1.02rem;
        }

        [data-testid="stTabs"] [role="tablist"] {
            gap: 0.65rem;
            border-bottom: 0;
        }

        [data-testid="stTabs"] [role="tab"] {
            background: rgba(255, 255, 255, 0.82);
            border: 1px solid rgba(37, 99, 235, 0.14);
            border-radius: 8px;
            color: #24415f;
            padding: 0.55rem 1rem;
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.07);
        }

        [data-testid="stTabs"] [aria-selected="true"] {
            background: linear-gradient(135deg, #0ea5e9, #14b8a6);
            color: #ffffff;
            border-color: transparent;
        }

        [data-testid="stVerticalBlockBorderWrapper"],
        [data-testid="stForm"] {
            border-radius: 8px;
        }

        .stTextArea textarea,
        .stTextInput input,
        .stSelectbox div[data-baseweb="select"] > div,
        .stFileUploader section {
            border-color: rgba(14, 165, 233, 0.35);
            border-radius: 8px;
            background-color: rgba(255, 255, 255, 0.92);
        }

        .stTextArea textarea:focus,
        .stTextInput input:focus {
            border-color: #14b8a6;
            box-shadow: 0 0 0 2px rgba(20, 184, 166, 0.15);
        }

        .stButton > button,
        .stDownloadButton > button {
            border: 0;
            border-radius: 8px;
            background: linear-gradient(135deg, #f97316, #ec4899);
            color: #ffffff;
            font-weight: 700;
            box-shadow: 0 14px 28px rgba(236, 72, 153, 0.22);
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover {
            color: #ffffff;
            filter: saturate(1.08) brightness(1.02);
            transform: translateY(-1px);
        }

        [data-testid="stMetric"] {
            background: linear-gradient(135deg, rgba(20, 184, 166, 0.13), rgba(14, 165, 233, 0.16));
            border: 1px solid rgba(20, 184, 166, 0.22);
            border-radius: 8px;
            padding: 1rem;
        }

        [data-testid="stAlert"] {
            border-radius: 8px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("AAROGYA AI")
st.caption("Health Worker AI for NHM protocol lookup, patient record updates, and referral guidance.")


def backend_health() -> tuple[bool, str]:
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=3)
        response.raise_for_status()
        data = response.json()
        return True, f"{data.get('service', 'backend')} is running"
    except requests.RequestException:
        return False, f"Backend is not reachable at {API_BASE_URL}"


def start_backend_if_needed() -> None:
    is_ready, _ = backend_health()
    if is_ready:
        return

    backend_process = st.session_state.get("backend_process")
    if backend_process is not None and backend_process.poll() is None:
        return

    BACKEND_OUT_LOG.parent.mkdir(exist_ok=True)
    stdout = BACKEND_OUT_LOG.open("a", encoding="utf-8")
    stderr = BACKEND_ERR_LOG.open("a", encoding="utf-8")
    st.session_state["backend_process"] = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ],
        cwd=PROJECT_ROOT,
        stdout=stdout,
        stderr=stderr,
    )

    for _ in range(20):
        time.sleep(0.5)
        is_ready, _ = backend_health()
        if is_ready:
            return


start_backend_if_needed()


with st.sidebar:
    st.write("Backend")
    is_backend_ready, backend_message = backend_health()
    if is_backend_ready:
        st.success(backend_message)
    else:
        st.error(backend_message)
        st.caption(
            "FastAPI could not be started automatically. "
            "Check logs/frontend_started_backend.err.log for the backend error."
        )


def post_json(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    response = requests.post(f"{API_BASE_URL}{path}", json=payload, timeout=90)
    response.raise_for_status()
    return response.json()


def request_error_message(exc: requests.RequestException) -> str:
    if isinstance(exc, requests.ConnectionError):
        return (
            f"Cannot connect to the FastAPI backend at {API_BASE_URL}. "
            "Start it with `python -m uvicorn main:app --host 127.0.0.1 --port 8000`, "
            "then retry."
        )
    response = getattr(exc, "response", None)
    if response is None:
        return str(exc)
    try:
        detail = response.json().get("detail")
        if detail:
            return str(detail)
    except ValueError:
        pass
    return str(exc)


def protocol_steps_only(answer: str) -> str:
    step_prefixes = ("step ", "படி ", "ಹಂತ ")
    step_lines = [
        line.strip()
        for line in answer.splitlines()
        if line.strip().lower().startswith(step_prefixes)
    ]
    if step_lines:
        return "\n".join(step_lines)

    visible_lines = [
        line.strip()
        for line in answer.splitlines()
        if line.strip() and not line.strip().lower().startswith("reference:")
    ]
    return "\n".join(visible_lines)


def protocol_steps_from_result(
    result: dict[str, Any],
    worker_role: str,
    session_id: str,
    language: str,
) -> str:
    answer = str(result.get("answer") or "").strip()
    if answer:
        return protocol_steps_only(answer)

    transcript = str(result.get("transcript") or "").strip()
    if not transcript:
        return ""

    fallback_result = post_json(
        "/api/protocol-lookup",
        {
            "question": transcript,
            "worker_role": worker_role,
            "session_id": session_id,
            "language": language,
        },
    )
    return protocol_steps_only(str(fallback_result.get("answer") or ""))


def recorder_mime(audio: dict[str, Any]) -> str:
    audio_format = audio.get("format") or "webm"
    return f"audio/{audio_format}"


def recorder_filename(prefix: str, audio: dict[str, Any]) -> str:
    audio_format = audio.get("format") or "webm"
    return f"{prefix}.{audio_format}"


def capture_recording(key: str, current_audio: dict[str, Any] | None) -> dict[str, Any] | None:
    if current_audio and current_audio.get("bytes"):
        st.session_state[key] = current_audio
    return st.session_state.get(key)


def render_recording_playback(label: str, audio: dict[str, Any] | None) -> None:
    if not audio or not audio.get("bytes"):
        return
    mime_type = recorder_mime(audio)
    st.audio(audio["bytes"], format=mime_type)
    stats = recording_stats(audio)
    st.caption(f"{label}: {mime_type}, {len(audio['bytes'])} bytes | {stats}")
    st.download_button(
        "Download recording",
        data=audio["bytes"],
        file_name=recorder_filename(label.lower().replace(" ", "_"), audio),
        mime=mime_type,
        key=f"download_{label.lower().replace(' ', '_')}",
    )


def render_voice_input(label: str, key_prefix: str) -> tuple[dict[str, Any] | None, Any | None]:
    recording = None
    uploaded_audio = None
    voice_source = st.radio(
        "Voice source",
        ["Record in browser", "Upload audio file"],
        horizontal=True,
        key=f"{key_prefix}_voice_source",
    )
    if voice_source == "Record in browser":
        if mic_recorder is None:
            st.error("Voice recorder package is not installed. Run `pip install -r requirements.txt`.")
        else:
            recording = mic_recorder(
                start_prompt="Start recording",
                stop_prompt="Stop recording",
                just_once=False,
                use_container_width=True,
                format="wav",
                key=f"{key_prefix}_recorder",
            )
            recording = capture_recording(f"last_{key_prefix}_recording", recording)
            render_recording_playback(label, recording)
    else:
        uploaded_audio = st.file_uploader(
            f"Upload {label.lower()} audio",
            type=["wav", "mp3", "m4a", "webm"],
            key=f"{key_prefix}_uploaded_audio",
        )
    return recording, uploaded_audio


def audio_payload_from(
    recording: dict[str, Any] | None,
    uploaded_audio: Any | None,
    prefix: str,
) -> tuple[str, bytes, str] | None:
    if recording and recording.get("bytes"):
        return (
            recorder_filename(prefix, recording),
            recording["bytes"],
            recorder_mime(recording),
        )
    if uploaded_audio is not None:
        return (
            uploaded_audio.name,
            uploaded_audio.getvalue(),
            uploaded_audio.type or "audio/wav",
        )
    return None


def recording_stats(audio: dict[str, Any]) -> str:
    audio_bytes = audio.get("bytes") or b""
    if not audio_bytes:
        return "no audio bytes captured"

    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav_file:
            frame_count = wav_file.getnframes()
            frame_rate = wav_file.getframerate()
            sample_width = wav_file.getsampwidth()
            frames = wav_file.readframes(frame_count)
        if not frame_count or not frame_rate:
            return "no audio frames captured"
        duration = frame_count / frame_rate
        rms = _pcm_rms(frames, sample_width)
        if rms < 100:
            return f"{duration:.1f}s, very low voice level"
        return f"{duration:.1f}s, voice level ok"
    except wave.Error:
        return "recording captured; browser playback/download can verify sound"


def _pcm_rms(frames: bytes, sample_width: int) -> float:
    if sample_width != 2 or not frames:
        return 0.0
    sample_count = len(frames) // 2
    samples = [
        int.from_bytes(frames[index : index + 2], "little", signed=True)
        for index in range(0, len(frames), 2)
    ]
    return math.sqrt(sum(sample * sample for sample in samples) / max(sample_count, 1))


tab_protocol, tab_voice, tab_referral = st.tabs(
    ["NHM Protocol Lookup", "Voice Patient Record", "Referral Guidance"]
)

with tab_protocol:
    st.subheader("NHM Protocol Lookup")
    protocol_input_mode = st.radio(
        "Question source",
        ["Type question", "Record or upload voice"],
        horizontal=True,
        key="protocol_input_mode",
    )

    question = ""
    protocol_recording = None
    protocol_uploaded_audio = None
    if protocol_input_mode == "Type question":
        question = st.text_area(
            "Worker question",
            placeholder="Example: What are the steps for antenatal danger sign counselling?",
        )
    else:
        protocol_recording, protocol_uploaded_audio = render_voice_input(
            "Protocol question",
            "protocol_question",
        )

    worker_role = st.selectbox("Worker role", ["ASHA", "ANM", "Staff Nurse", "PHC Doctor"])
    session_id = st.text_input("Session ID", value="demo-session", key="protocol_session")
    protocol_language = st.selectbox(
        "Question language",
        ["auto", "ta-IN", "kn-IN", "en-IN"],
        key="protocol_language",
    )

    if st.button("Search Protocol", type="primary"):
        if not question.strip():
            if protocol_input_mode == "Type question":
                st.warning("Enter a protocol question.")
            else:
                audio_payload = audio_payload_from(
                    protocol_recording,
                    protocol_uploaded_audio,
                    "protocol_question",
                )
                if audio_payload is None:
                    st.warning("Record or upload a protocol question first.")
                else:
                    try:
                        response = requests.post(
                            f"{API_BASE_URL}/api/protocol-lookup-voice",
                            files={"audio": audio_payload},
                            data={
                                "worker_role": worker_role,
                                "session_id": session_id,
                                "language": protocol_language,
                            },
                            timeout=120,
                        )
                        response.raise_for_status()
                        result = response.json()
                        st.write("Transcribed question")
                        st.info(result["transcript"])
                        steps = protocol_steps_from_result(
                            result,
                            worker_role,
                            session_id,
                            protocol_language,
                        )
                        if steps:
                            st.write("Protocol steps")
                            st.markdown(steps)
                        else:
                            st.warning("No NHM protocol steps were returned for this question.")
                    except requests.RequestException as exc:
                        st.error(f"Voice protocol lookup failed: {request_error_message(exc)}")
        elif protocol_input_mode == "Type question":
            try:
                result = post_json(
                    "/api/protocol-lookup",
                    {
                        "question": question,
                        "worker_role": worker_role,
                        "session_id": session_id,
                        "language": protocol_language,
                    },
                )
                steps = protocol_steps_only(result["answer"])
                if steps:
                    st.markdown(steps)
                else:
                    st.warning("No NHM protocol steps were returned for this question.")
            except requests.RequestException as exc:
                st.error(f"Protocol lookup failed: {request_error_message(exc)}")

with tab_voice:
    st.subheader("Voice Patient Record Update")
    record_source = st.radio(
        "Audio source",
        ["Record patient voice", "Upload audio file"],
        horizontal=True,
    )

    recorded_audio = None
    uploaded_audio = None
    if record_source == "Record patient voice":
        if mic_recorder is None:
            st.error("Voice recorder package is not installed. Run `pip install -r requirements.txt`.")
        else:
            recorded_audio = mic_recorder(
                start_prompt="Start recording",
                stop_prompt="Stop recording",
                just_once=False,
                use_container_width=True,
                format="wav",
                key="patient_voice_recorder",
            )
            recorded_audio = capture_recording("last_patient_recording", recorded_audio)
            render_recording_playback("Patient recording", recorded_audio)
    else:
        uploaded_audio = st.file_uploader(
            "Upload Tamil/Kannada patient visit audio",
            type=["wav", "mp3", "m4a", "webm"],
        )

    voice_worker_role = st.selectbox(
        "Worker role",
        ["ASHA", "ANM", "Staff Nurse", "PHC Doctor"],
        key="voice_role",
    )
    voice_session_id = st.text_input("Session ID", value="demo-session", key="voice_session")
    language = st.selectbox("Audio language", ["auto", "ta-IN", "kn-IN", "en-IN"])

    if st.button("Generate HMIS JSON", type="primary"):
        audio_payload = None
        if recorded_audio and recorded_audio.get("bytes"):
            audio_payload = (
                recorder_filename("patient_recording", recorded_audio),
                recorded_audio["bytes"],
                recorder_mime(recorded_audio),
            )
        elif uploaded_audio is not None:
            audio_payload = (
                uploaded_audio.name,
                uploaded_audio.getvalue(),
                uploaded_audio.type or "audio/wav",
            )

        if audio_payload is None:
            st.warning("Record patient voice or upload an audio file.")
        else:
            try:
                files = {"audio": audio_payload}
                data = {
                    "worker_role": voice_worker_role,
                    "session_id": voice_session_id,
                    "language": language,
                }
                response = requests.post(
                    f"{API_BASE_URL}/api/voice-record",
                    files=files,
                    data=data,
                    timeout=120,
                )
                response.raise_for_status()
                result = response.json()
                st.write("Transcript")
                st.info(result["transcript"])
                if result.get("follow_up_question"):
                    st.warning(result["follow_up_question"])
                st.code(json.dumps(result["patient_record"], indent=2), language="json")
            except requests.RequestException as exc:
                st.error(f"Voice record update failed: {request_error_message(exc)}")

with tab_referral:
    st.subheader("Referral Guidance")
    referral_input_mode = st.radio(
        "Condition source",
        ["Type condition", "Record or upload voice"],
        horizontal=True,
        key="referral_input_mode",
    )
    symptoms = ""
    referral_recording = None
    referral_uploaded_audio = None
    if referral_input_mode == "Type condition":
        symptoms = st.text_area(
            "Patient condition",
            placeholder="Example: Pregnant woman with severe headache and blurred vision.",
        )
    else:
        referral_recording, referral_uploaded_audio = render_voice_input(
            "Referral condition",
            "referral_condition",
        )

    referral_worker_role = st.selectbox(
        "Worker role",
        ["ASHA", "ANM", "Staff Nurse", "PHC Doctor"],
        key="referral_role",
    )
    referral_session_id = st.text_input("Session ID", value="demo-session", key="referral_session")
    referral_language = st.selectbox(
        "Condition language",
        ["auto", "ta-IN", "kn-IN", "en-IN"],
        key="referral_language",
    )

    if st.button("Get Referral Guidance", type="primary"):
        if referral_input_mode == "Type condition" and not symptoms.strip():
            st.warning("Describe the patient condition.")
        elif referral_input_mode == "Type condition":
            try:
                result = post_json(
                    "/api/referral-guidance",
                    {
                        "symptoms": symptoms,
                        "worker_role": referral_worker_role,
                        "session_id": referral_session_id,
                        "patient_context": {},
                        "language": referral_language,
                    },
                )
                st.metric("Decision", result["decision"])
                st.write(f"Reason: {result['reason']}")
                if result.get("action"):
                    st.info(f"Action: {result['action']}")
            except requests.RequestException as exc:
                st.error(f"Referral guidance failed: {request_error_message(exc)}")
        else:
            audio_payload = audio_payload_from(
                referral_recording,
                referral_uploaded_audio,
                "referral_condition",
            )
            if audio_payload is None:
                st.warning("Record or upload the patient condition first.")
            else:
                try:
                    response = requests.post(
                        f"{API_BASE_URL}/api/referral-guidance-voice",
                        files={"audio": audio_payload},
                        data={
                            "worker_role": referral_worker_role,
                            "session_id": referral_session_id,
                            "language": referral_language,
                        },
                        timeout=120,
                    )
                    response.raise_for_status()
                    result = response.json()
                    st.write("Transcribed condition")
                    st.info(result["transcript"])
                    st.metric("Decision", result["decision"])
                    st.write(f"Reason: {result['reason']}")
                    if result.get("action"):
                        st.info(f"Action: {result['action']}")
                except requests.RequestException as exc:
                    st.error(f"Voice referral guidance failed: {request_error_message(exc)}")
