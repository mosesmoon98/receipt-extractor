"""
schema.py — 추출 결과의 '표준 모양'을 정의한다.

왜 필요한가?
    Mock / Ollama / Claude 중 무엇이 일을 하든, 앱(app.py)은 항상
    똑같은 모양의 데이터를 받아야 한다. 그래야 AI를 갈아끼울 때
    화면 코드를 하나도 안 고칠 수 있다.
    이 파일이 그 '계약서' 역할을 한다.

pydantic 을 쓰는 이유:
    AI가 돌려준 JSON이 약속과 다르면(숫자 자리에 글자가 오면 등)
    앱이 죽기 전에 이 단계에서 걸러내고 고쳐준다.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

# ──────────────────────────────────────────────────────────────
# 계정과목 (회계에서 '이 돈을 어떤 항목으로 기록할지')
# 실무 분류를 단순화한 12개. 고치고 싶으면 이 목록만 바꾸면 된다.
# ──────────────────────────────────────────────────────────────
ACCOUNT_CATEGORIES: list[str] = [
    "사무용품비",      # 종이, 펜, 토너
    "식비",            # 회식, 야근 식사
    "교통비",          # 택시, 주차, 기차
    "IT장비",          # 노트북, 모니터
    "소프트웨어/구독", # SaaS, 라이선스
    "통신비",          # 인터넷, 휴대폰
    "임차료",          # 사무실 월세
    "접대비",          # 거래처 접대
    "교육훈련비",      # 강의, 도서
    "지급수수료",      # 은행, 법률, 용역
    "광고선전비",      # 마케팅
    "기타",            # 위에 없으면
]

CURRENCIES = ["KRW", "USD", "EUR", "JPY", "CNY", "GBP"]


class LineItem(BaseModel):
    """영수증의 개별 항목 한 줄. (예: 'A4 용지 2박스  24,000원')"""

    description: str = Field(default="", description="품목명")
    quantity: Optional[float] = Field(default=None, description="수량")
    unit_price: Optional[float] = Field(default=None, description="단가")
    amount: Optional[float] = Field(default=None, description="금액(수량x단가)")

    @field_validator("quantity", "unit_price", "amount", mode="before")
    @classmethod
    def _to_number(cls, v):
        return _parse_number(v)


class Receipt(BaseModel):
    """영수증/인보이스 한 건에서 뽑아낸 정보. 이게 '최종 산출물'이다."""

    date: Optional[str] = Field(default=None, description="거래일자 YYYY-MM-DD")
    vendor: Optional[str] = Field(default=None, description="거래처(가게/회사 이름)")
    total: Optional[float] = Field(default=None, description="총액(세금 포함)")
    tax: Optional[float] = Field(default=None, description="세액(부가세 등)")
    currency: Optional[str] = Field(default=None, description="통화 (KRW, USD ...)")
    items: list[LineItem] = Field(default_factory=list, description="항목 목록")
    account_category: Optional[str] = Field(default=None, description="추천 계정과목")
    confidence: Optional[float] = Field(default=None, description="AI 자기확신도 0~1")
    notes: Optional[str] = Field(default=None, description="비고 / 판단 근거")

    # ── 아래 validator 들이 'AI가 대충 준 값'을 깔끔하게 정리한다 ──

    @field_validator("date", mode="before")
    @classmethod
    def _normalize_date(cls, v):
        return _parse_date(v)

    @field_validator("total", "tax", "confidence", mode="before")
    @classmethod
    def _norm_number(cls, v):
        return _parse_number(v)

    @field_validator("currency", mode="before")
    @classmethod
    def _norm_currency(cls, v):
        if v is None:
            return None
        s = str(v).strip().upper()
        table = {"₩": "KRW", "원": "KRW", "WON": "KRW", "$": "USD",
                 "€": "EUR", "¥": "JPY", "£": "GBP", "KRW.": "KRW"}
        s = table.get(s, s)
        return s if s in CURRENCIES else (s[:3] if s else None)

    @field_validator("account_category", mode="before")
    @classmethod
    def _norm_category(cls, v):
        """AI가 '사무용품' 이라고 하면 '사무용품비' 로 맞춰준다."""
        if v is None:
            return None
        s = str(v).strip()
        if s in ACCOUNT_CATEGORIES:
            return s
        for c in ACCOUNT_CATEGORIES:
            if s and (s in c or c in s):
                return c
        return "기타"

    @field_validator("vendor", "notes", mode="before")
    @classmethod
    def _strip_text(cls, v):
        if v is None:
            return None
        s = str(v).strip()
        return s or None


class ExtractionResult(BaseModel):
    """
    '파일 1장을 처리한 결과' 한 건.
    성공했는지(ok), 누가 처리했는지(provider/model), 얼마나 걸렸는지까지 담는다.
    -> 나중에 Mock vs Ollama vs Claude 를 비교할 때 이 메타데이터가 근거가 된다.
    """

    source_file: str                       # 원본 파일 이름
    page: int = 1                          # PDF 몇 번째 쪽인지 (이미지는 1)
    provider: str = "unknown"              # mock / ollama / claude
    model: str = ""                        # 실제 사용 모델 이름
    elapsed_sec: float = 0.0               # 처리 시간
    ok: bool = True                        # 성공 여부
    error: Optional[str] = None            # 실패 사유
    data: Optional[Receipt] = None         # 뽑아낸 내용
    raw_text: Optional[str] = None         # AI 원문 응답 (디버깅용)

    def to_row(self) -> dict:
        """표(DataFrame) 한 줄로 납작하게 펴준다. 항목 목록은 한 칸에 몰아 넣는다."""
        d = self.data or Receipt()
        items_str = " | ".join(
            f"{i.description}"
            + (f" x{_fmt(i.quantity)}" if i.quantity is not None else "")
            + (f" = {_fmt(i.amount)}" if i.amount is not None else "")
            for i in d.items
        )
        return {
            "파일": self.source_file,
            "쪽": self.page,
            "날짜": d.date or "",
            "거래처": d.vendor or "",
            "총액": d.total,
            "세액": d.tax,
            "통화": d.currency or "",
            "계정과목": d.account_category or "",
            "항목": items_str,
            "확신도": d.confidence,
            "엔진": f"{self.provider}:{self.model}" if self.model else self.provider,
            "처리초": round(self.elapsed_sec, 2),
            "상태": "성공" if self.ok else f"실패: {self.error}",
        }


# ──────────────────────────────────────────────────────────────
# 값 정리용 도우미 함수들
# ──────────────────────────────────────────────────────────────

def _fmt(n) -> str:
    if n is None:
        return ""
    if float(n).is_integer():
        return f"{int(n):,}"
    return f"{n:,.2f}"


def _parse_number(v):
    """'24,000원', '$1,234.56', ' 1 234 ' -> 숫자로."""
    if v is None or isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    if not s:
        return None
    s = re.sub(r"[^\d.\-]", "", s.replace(",", ""))
    if s in ("", "-", ".", "-."):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_date(v):
    """'2025. 3. 14', '14/03/2025', '2025년 3월 14일' -> '2025-03-14'."""
    if v is None:
        return None
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    if not s:
        return None

    # 한국식 '2025년 3월 14일'
    m = re.search(r"(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", s)
    if m:
        y, mo, d = map(int, m.groups())
        return f"{y:04d}-{mo:02d}-{d:02d}"

    # 2025-03-14 / 2025.03.14 / 2025/3/14
    m = re.search(r"(\d{4})[-./\s]+(\d{1,2})[-./\s]+(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        return f"{y:04d}-{mo:02d}-{d:02d}"

    # 14/03/2025 (일/월/년) 또는 03/14/2025 (월/일/년)
    m = re.search(r"(\d{1,2})[-./](\d{1,2})[-./](\d{4})", s)
    if m:
        a, b, y = map(int, m.groups())
        mo, d = (b, a) if a > 12 else (a, b)
        return f"{y:04d}-{mo:02d}-{d:02d}"

    for fmt in ("%d %b %Y", "%b %d, %Y", "%d %B %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return s  # 못 알아보면 원문 그대로 둔다 (사용자가 표에서 직접 고칠 수 있다)


# AI에게 "이 모양으로 대답해" 라고 보여줄 JSON 예시 (프롬프트에 넣는다)
JSON_TEMPLATE = """{
  "date": "2025-03-14",
  "vendor": "상점 또는 회사 이름",
  "total": 24000,
  "tax": 2181,
  "currency": "KRW",
  "items": [
    {"description": "품목명", "quantity": 2, "unit_price": 12000, "amount": 24000}
  ],
  "account_category": "사무용품비",
  "confidence": 0.9,
  "notes": "판단 근거 한 줄"
}"""
