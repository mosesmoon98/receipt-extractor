"""
extractors/__init__.py — 추출기 '공장(factory)'.

앱은 이 한 줄만 호출한다:

    from extractors import get_extractor
    extractor = get_extractor()          # .env 의 EXTRACTOR_MODE 를 읽어 알맞은 걸 준다

-> 앱 코드에는 'mock' 이나 'ollama' 라는 단어가 단 한 번도 등장하지 않는다.
   이것이 '느슨한 결합(loose coupling)'이다.
   쉽게 말하면: 앱은 누가 일하는지 모르고, 결과만 받는다.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from extractors.base import BaseExtractor

load_dotenv()  # .env 파일을 읽어 환경변수로 올린다

MODES = ("mock", "ollama", "claude")


def _env(key: str, default: str) -> str:
    v = os.getenv(key)
    return default if v is None or v.strip() == "" else v.strip()


def _env_float(key: str, default: float) -> float:
    try:
        return float(_env(key, str(default)))
    except ValueError:
        return default


def _env_int(key: str, default: int) -> int:
    try:
        return int(float(_env(key, str(default))))
    except ValueError:
        return default


def current_mode() -> str:
    mode = _env("EXTRACTOR_MODE", "mock").lower()
    return mode if mode in MODES else "mock"


def get_extractor(mode: str | None = None, **overrides) -> BaseExtractor:
    """
    mode 를 직접 넘기면 그걸 쓰고, 없으면 .env 를 따른다.
    (화면의 선택 상자나 평가 스크립트의 --mode 옵션에서 직접 넘긴다)
    """
    mode = (mode or current_mode()).lower()

    if mode == "mock":
        from extractors.mock import MockExtractor
        return MockExtractor(
            error_rate=overrides.get("error_rate", _env_float("MOCK_ERROR_RATE", 0.25)),
            delay_sec=overrides.get("delay_sec", _env_float("MOCK_DELAY_SEC", 0.3)),
        )

    if mode == "ollama":
        from extractors.ollama_vlm import OllamaVisionExtractor
        return OllamaVisionExtractor(
            host=overrides.get("host", _env("OLLAMA_HOST", "http://localhost:11434")),
            model=overrides.get("model", _env("OLLAMA_VISION_MODEL", "qwen2.5vl:3b")),
            timeout_sec=overrides.get("timeout_sec", _env_int("OLLAMA_TIMEOUT_SEC", 300)),
            image_max_side=overrides.get("image_max_side", _env_int("IMAGE_MAX_SIDE", 1600)),
        )

    if mode == "claude":
        from extractors.claude_api import ClaudeExtractor
        return ClaudeExtractor(
            api_key=overrides.get("api_key") or os.getenv("ANTHROPIC_API_KEY"),
            model=overrides.get("model", _env("CLAUDE_MODEL", "claude-sonnet-5-5")),
            image_max_side=overrides.get("image_max_side", _env_int("IMAGE_MAX_SIDE", 1600)),
        )

    raise ValueError(f"알 수 없는 EXTRACTOR_MODE: {mode} (가능: {', '.join(MODES)})")


__all__ = ["get_extractor", "current_mode", "MODES", "BaseExtractor"]
