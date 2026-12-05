"""
extractors/claude_api.py — Claude API 모드 (7단계, 아직 구현 안 함).

지금은 '자리'만 만들어 둔다. 왜 미리 만드나?
    - 교체 계층이 정말로 교체 가능한지 증명하기 위해.
      EXTRACTOR_MODE=claude 로 바꾸면 앱은 멈추지 않고
      "아직 구현 안 됨"이라는 친절한 안내를 보여준다.
    - 나중에 아래 _extract_one 의 TODO 부분만 채우면 끝난다.
      app.py / schema.py / export.py 는 한 줄도 고칠 필요가 없다. <- 이게 설계의 목적

구현할 때 할 일 (3줄 요약):
    1) pip install anthropic
    2) client.messages.create(...) 로 이미지 + PROMPT 전송
       (이미지는 base64, media_type="image/png" 블록으로 넣는다)
    3) 응답 텍스트를 parse_json_loose() -> Receipt(**obj) 로 변환
"""

from __future__ import annotations

import os

from extractors.base import BaseExtractor
from fileio import PageImage
from schema import Receipt


class ClaudeExtractor(BaseExtractor):
    provider = "claude"

    def __init__(self, api_key: str | None = None,
                 model: str = "claude-sonnet-5-5",
                 image_max_side: int = 1600):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.model = model
        self.image_max_side = image_max_side

    def health_check(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "Claude 모드: .env 에 ANTHROPIC_API_KEY 가 없습니다 (현재 미구현)"
        return False, "Claude 모드는 7단계에서 구현 예정입니다 (키는 확인됨)"

    def _extract_one(self, page: PageImage) -> tuple[Receipt, str | None]:
        raise NotImplementedError(
            "Claude API 모드는 아직 구현되지 않았습니다. "
            ".env 의 EXTRACTOR_MODE 를 mock 또는 ollama 로 바꿔 주세요."
        )
