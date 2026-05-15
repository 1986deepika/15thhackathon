import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    sarvam_api_key: str = ""
    sarvam_stt_url: str = "https://api.sarvam.ai/speech-to-text"
    sarvam_llm_url: str = "https://api.sarvam.ai/v1/chat/completions"
    sarvam_embedding_url: str = "https://api.sarvam.ai/v1/embeddings"
    sarvam_tts_url: str = "https://api.sarvam.ai/text-to-speech"
    sarvam_stt_model: str = "saarika:v2"
    sarvam_llm_model: str = "sarvam-m"
    sarvam_llm_temperature: float = 0.2
    sarvam_llm_max_tokens: int = 900
    chroma_persist_dir: str = "chroma_store"
    chroma_collection: str = "nhm_protocol_chunks"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    env = _load_env_file(Path(".env"))
    return Settings(
        sarvam_api_key=_env("SARVAM_API_KEY", env, Settings.sarvam_api_key),
        sarvam_stt_url=_env("SARVAM_STT_URL", env, Settings.sarvam_stt_url),
        sarvam_llm_url=_env("SARVAM_LLM_URL", env, Settings.sarvam_llm_url),
        sarvam_embedding_url=_env("SARVAM_EMBEDDING_URL", env, Settings.sarvam_embedding_url),
        sarvam_tts_url=_env("SARVAM_TTS_URL", env, Settings.sarvam_tts_url),
        sarvam_stt_model=_env("SARVAM_STT_MODEL", env, Settings.sarvam_stt_model),
        sarvam_llm_model=_env("SARVAM_LLM_MODEL", env, Settings.sarvam_llm_model),
        sarvam_llm_temperature=float(
            _env("SARVAM_LLM_TEMPERATURE", env, str(Settings.sarvam_llm_temperature))
        ),
        sarvam_llm_max_tokens=int(
            _env("SARVAM_LLM_MAX_TOKENS", env, str(Settings.sarvam_llm_max_tokens))
        ),
        chroma_persist_dir=_env("CHROMA_PERSIST_DIR", env, Settings.chroma_persist_dir),
        chroma_collection=_env("CHROMA_COLLECTION", env, Settings.chroma_collection),
        log_level=_env("LOG_LEVEL", env, Settings.log_level),
    )


def _env(key: str, env_file: dict[str, str], default: str) -> str:
    return os.getenv(key, env_file.get(key, default))


def _load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values
