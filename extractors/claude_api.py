r"""
extractors/claude_api.py — Claude API 모드 (클라우드, 유료).

왜 만들었나?
    로컬 모델(Ollama)의 정확도 상한선을 재기 위한 비교군이다.
    그리고 교체 계층이 진짜로 동작하는지 증명하는 조각이기도 하다 —
    이 파일을 추가하면서 app.py / schema.py / export.py / validators.py 는
    한 줄도 고치지 않았다.

프롬프트는 Ollama 모드와 '같은 것'을 쓴다 (ollama_vlm.PROMPT 를 가져온다).
    이유: 프롬프트가 다르면 정확도 차이가 모델 차이인지 프롬프트 차이인지
    알 수 없게 된다. 비교의 공정성을 위해 반드시 공유해야 한다.

쓰려면:
    1) .venv\Scripts\python -m pip install anthropic
    2) .env 에  ANTHROPIC_API_KEY=sk-ant-...  추가
    3) .env 의  EXTRACTOR_MODE=claude
"""

from __future__ import annotations

import os

from extractors.base import BaseExtractor, parse_json_loose
from extractors.ollama_vlm import PROMPT, _only_known   # 같은 프롬프트를 공유
from fileio import PageImage
from schema import Receipt


class ClaudeExtractor(BaseExtractor):
    provider = "claude"

    def __init__(self, api_key: str | None = None,
                 model: str = "claude-sonnet-5-5",
                 image_max_side: int = 1600,
                 max_tokens: int = 2000):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.model = model
        self.image_max_side = image_max_side
        self.max_tokens = max_tokens
        self._client = None

    # ── 사이드바 상태 표시 ───────────────────────────────────
    def health_check(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, ("Claude 모드: `.env` 에 ANTHROPIC_API_KEY 가 없습니다. "
                           "키 없이 쓰려면 Ollama 모드를 선택하세요.")
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return False, ("`anthropic` 패키지가 없습니다. "
                           "`pip install anthropic` 후 다시 시도하세요.")
        return True, f"Claude API 준비됨 · 모델 `{self.model}` (호출당 비용 발생)"

    def _get_client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(api_key=self.api_key)
        return self._client

    def _extract_one(self, page: PageImage) -> tuple[Receipt, str | None]:
        if not self.api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY 가 없습니다. .env 에 키를 넣거나 "
                "EXTRACTOR_MODE 를 ollama 로 바꾸세요."
            )

        b64 = page.to_base64_png(max_side=self.image_max_side)
        client = self._get_client()

        msg = client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=0,          # Ollama 모드와 동일 조건 (재현성)
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image",
                     "source": {"type": "base64",
                                "media_type": "image/png",
                                "data": b64}},
                    {"type": "text", "text": PROMPT},
                ],
            }],
        )

        raw = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        obj = parse_json_loose(raw)
        for k in ("receipt", "data", "result", "invoice"):
            if k in obj and isinstance(obj[k], dict):
                obj = obj[k]
                break
        return Receipt(**_only_known(obj)), raw
