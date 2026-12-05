"""
extractors/ollama_vlm.py — 내 컴퓨터에서 돌아가는 무료 비전 AI (Ollama).

'비전(vision) 모델' = 글자뿐 아니라 이미지도 입력으로 받는 모델.
영수증은 그림이므로 반드시 비전 모델이어야 한다.
(qwen2.5vl, llama3.2-vision, minicpm-v, moondream 등)

Ollama HTTP API 를 직접 호출한다 (추가 라이브러리 불필요):
    POST http://localhost:11434/api/generate
    { "model": "...", "prompt": "...", "images": ["base64..."], "stream": false }
"""

from __future__ import annotations

import json

import requests

from extractors.base import BaseExtractor, parse_json_loose
from fileio import PageImage
from schema import ACCOUNT_CATEGORIES, JSON_TEMPLATE, Receipt

# 프롬프트 설계 메모:
#  - 역할을 먼저 준다 ("회계 담당자")  -> 말투와 관점이 고정된다
#  - 출력 형식을 예시로 보여준다       -> JSON 깨짐이 크게 줄어든다
#  - '모르면 null' 을 명시한다          -> 숫자를 지어내는 것(환각)을 억제한다
#  - 계정과목 보기를 나열한다           -> 아무 단어나 만들어내지 못하게 한다
PROMPT = f"""You are a meticulous accounting assistant. Read the receipt/invoice image and extract its data.

Rules:
- Output ONLY a single JSON object. No explanation, no markdown fences.
- If a value is not visible in the image, use null. NEVER guess or invent numbers.
- "date" must be YYYY-MM-DD. "total" and "tax" must be plain numbers (no commas, no currency symbols).
- "currency" must be an ISO code such as KRW, USD, EUR, JPY.
- "total" is the final amount paid, including tax.
- "account_category" must be exactly one of:
  {", ".join(ACCOUNT_CATEGORIES)}
- "confidence" is your own certainty from 0.0 to 1.0.
- "notes" is one short Korean sentence explaining why you chose that account_category.

Respond in exactly this shape:
{JSON_TEMPLATE}
"""


class OllamaVisionExtractor(BaseExtractor):
    provider = "ollama"

    def __init__(self, host: str = "http://localhost:11434",
                 model: str = "qwen2.5vl:3b",
                 timeout_sec: int = 300,
                 image_max_side: int = 1600):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout_sec = timeout_sec
        self.image_max_side = image_max_side

    # ── 사이드바에 "지금 쓸 수 있나?" 를 보여주기 위한 확인 ──
    def health_check(self) -> tuple[bool, str]:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=5)
            r.raise_for_status()
            names = [m.get("name", "") for m in r.json().get("models", [])]
        except Exception as e:
            return False, (f"Ollama에 연결할 수 없습니다 ({self.host}). "
                           f"터미널에서 `ollama serve` 를 실행하세요. [{type(e).__name__}]")

        if self.model in names:
            return True, f"Ollama 연결됨 · 모델 `{self.model}` 준비 완료"
        return False, (f"Ollama는 켜져 있지만 모델 `{self.model}` 이 없습니다. "
                       f"`ollama pull {self.model}` 로 받으세요. "
                       f"(설치된 모델: {', '.join(names) or '없음'})")

    def _extract_one(self, page: PageImage) -> tuple[Receipt, str | None]:
        b64 = page.to_base64_png(max_side=self.image_max_side)
        payload = {
            "model": self.model,
            "prompt": PROMPT,
            "images": [b64],
            "stream": False,
            "format": "json",       # Ollama에게 JSON만 내놓으라고 강제
            "options": {
                "temperature": 0,   # 0 = 매번 같은 답. 정보 추출은 창의성이 해롭다
                "num_predict": 1200,
            },
        }
        r = requests.post(f"{self.host}/api/generate", json=payload,
                          timeout=self.timeout_sec)
        r.raise_for_status()
        raw = r.json().get("response", "")

        obj = parse_json_loose(raw)
        # AI가 {"receipt": {...}} 처럼 한 겹 더 감싸는 경우 벗겨준다
        for k in ("receipt", "data", "result", "invoice"):
            if k in obj and isinstance(obj[k], dict):
                obj = obj[k]
                break
        return Receipt(**_only_known(obj)), raw


def _only_known(obj: dict) -> dict:
    """스키마에 없는 키는 버린다 (AI가 마음대로 추가한 필드 때문에 죽지 않게)."""
    allowed = set(Receipt.model_fields.keys())
    out = {k: v for k, v in obj.items() if k in allowed}
    items = out.get("items")
    if isinstance(items, list):
        keep = {"description", "quantity", "unit_price", "amount"}
        fixed = []
        for it in items:
            if isinstance(it, dict):
                fixed.append({k: v for k, v in it.items() if k in keep})
            elif isinstance(it, str):
                fixed.append({"description": it})
        out["items"] = fixed
    elif items is not None:
        out["items"] = []
    return out
