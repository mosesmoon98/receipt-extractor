"""
extractors/base.py — '추출기'가 지켜야 할 약속(인터페이스).

핵심 아이디어 (이 프로젝트 설계의 심장):
    앱은 추출기의 내부 구현을 전혀 모른다.
    앱이 아는 것은 딱 하나:

        결과 = 추출기.extract(페이지이미지)   # -> ExtractionResult

    Mock이든 Ollama든 Claude든, 이 메서드 하나만 똑같이 제공하면
    서로 갈아끼울 수 있다. 이런 구조를 '어댑터 패턴(Adapter Pattern)'
    또는 '전략 패턴(Strategy Pattern)'이라고 부른다.

    쉽게 말하면: 콘센트 규격을 통일해두면 전구든 선풍기든 꽂을 수 있다.
"""

from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod

from fileio import PageImage
from schema import ExtractionResult, Receipt


class BaseExtractor(ABC):
    """모든 추출기의 부모. provider 이름과 extract() 를 반드시 갖는다."""

    provider: str = "base"
    model: str = ""

    @abstractmethod
    def _extract_one(self, page: PageImage) -> tuple[Receipt, str | None]:
        """
        실제 추출 로직. 하위 클래스가 구현한다.
        반환: (뽑아낸 Receipt, AI 원문응답 또는 None)
        """
        raise NotImplementedError

    def extract(self, page: PageImage) -> ExtractionResult:
        """
        공통 껍데기. 시간 측정과 에러 처리를 여기서 한 번만 한다.
        -> 하위 추출기들은 '추출'에만 집중하면 된다. (중복 코드 제거)
        """
        t0 = time.perf_counter()
        try:
            receipt, raw = self._extract_one(page)
            return ExtractionResult(
                source_file=page.source_file,
                page=page.page,
                provider=self.provider,
                model=self.model,
                elapsed_sec=time.perf_counter() - t0,
                ok=True,
                data=receipt,
                raw_text=raw,
            )
        except Exception as e:  # 한 장이 실패해도 나머지 파일은 계속 처리되게
            return ExtractionResult(
                source_file=page.source_file,
                page=page.page,
                provider=self.provider,
                model=self.model,
                elapsed_sec=time.perf_counter() - t0,
                ok=False,
                error=f"{type(e).__name__}: {e}",
                data=None,
            )

    def health_check(self) -> tuple[bool, str]:
        """이 추출기를 지금 쓸 수 있는지 확인. 화면 사이드바에 상태를 띄운다."""
        return True, "사용 가능"


# ──────────────────────────────────────────────────────────────
# AI 응답에서 JSON만 꺼내는 도우미
# LLM은 "네, 결과입니다! ```json {...} ``` 참고하세요" 처럼
# 군더더기를 붙이는 일이 흔하다. 그걸 견뎌내야 한다.
# ──────────────────────────────────────────────────────────────

def parse_json_loose(text: str) -> dict:
    """글자 더미 속에서 JSON 객체를 찾아 파싱한다."""
    if not text:
        raise ValueError("AI 응답이 비어 있습니다")

    # 1) ```json ... ``` 코드블록 안쪽을 먼저 시도
    m = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    candidates = [m.group(1)] if m else []

    # 2) 통째로
    candidates.append(text)

    # 3) 첫 '{' 부터 마지막 '}' 까지
    i, j = text.find("{"), text.rfind("}")
    if i != -1 and j > i:
        candidates.append(text[i : j + 1])

    for c in candidates:
        c = c.strip()
        for attempt in (c, _repair(c)):
            try:
                obj = json.loads(attempt)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue

    raise ValueError(f"AI 응답에서 JSON을 찾지 못했습니다. 원문 앞부분: {text[:200]}")


def _repair(s: str) -> str:
    """흔한 JSON 오류를 기계적으로 고친다 (마지막 쉼표, 작은따옴표 등)."""
    s = re.sub(r",\s*([}\]])", r"\1", s)      # {"a":1,}  ->  {"a":1}
    s = re.sub(r"//[^\n]*", "", s)            # // 주석 제거
    s = s.replace("None", "null").replace("True", "true").replace("False", "false")
    return s
