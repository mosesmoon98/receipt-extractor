"""
extractors/mock.py — AI 없이 '그럴듯한 결과'를 돌려주는 가짜 추출기.

왜 Mock 부터 만드나?
    1) 돈/시간이 전혀 안 든다. 즉시 응답.
    2) 화면(표 수정, CSV 다운로드, 여러 파일 업로드)을 완성하는 동안
       AI가 느리거나 틀려서 생기는 혼란이 없다.
    3) 나중에 Ollama가 이상하게 동작할 때, Mock으로 바꿔보면
       "AI 문제인지 화면 문제인지" 바로 가려낼 수 있다. (문제 범위 좁히기)

동작 두 가지:
    A. 우리가 만든 샘플 파일이면 -> samples/ground_truth.json 의 정답을 읽고,
       MOCK_ERROR_RATE 확률로 일부 필드를 일부러 틀리게 만든다.
       -> 정확도 측정 도구(eval)가 '맞음/틀림'을 제대로 세는지 검증할 수 있다.
    B. 처음 보는 파일이면 -> 파일 이름을 씨앗(seed)으로 삼아
       매번 똑같은 가짜 영수증을 만들어낸다. (같은 파일 = 같은 결과 -> 테스트 가능)
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
from datetime import date, timedelta
from pathlib import Path

from extractors.base import BaseExtractor
from fileio import PageImage
from schema import ACCOUNT_CATEGORIES, LineItem, Receipt

_GT_PATH = Path(__file__).resolve().parent.parent / "samples" / "ground_truth.json"

_VENDORS = [
    ("다이소 강남점", "KRW", "사무용품비"),
    ("스타벅스 역삼점", "KRW", "식비"),
    ("카카오T 택시", "KRW", "교통비"),
    ("쿠팡", "KRW", "사무용품비"),
    ("Apple Store", "USD", "IT장비"),
    ("Amazon Web Services", "USD", "소프트웨어/구독"),
    ("GS25 테헤란로점", "KRW", "식비"),
    ("KT 통신요금", "KRW", "통신비"),
    ("교보문고", "KRW", "교육훈련비"),
    ("Notion Labs Inc.", "USD", "소프트웨어/구독"),
]

_ITEMS = [
    ("A4 복사용지 2500매", 1, 24000), ("볼펜 12개입", 2, 7200),
    ("아메리카노 Tall", 3, 4500), ("택시 요금", 1, 18700),
    ("USB-C 허브", 1, 39000), ("모니터 27인치", 1, 289000),
    ("도시락", 4, 6500), ("클라우드 서버 사용료", 1, 142.37),
    ("무선 마우스", 1, 29900), ("프린터 토너", 1, 86000),
]


class MockExtractor(BaseExtractor):
    provider = "mock"
    model = "fixture-v1"

    def __init__(self, error_rate: float = 0.25, delay_sec: float = 0.3):
        self.error_rate = max(0.0, min(1.0, error_rate))
        self.delay_sec = delay_sec
        self._gt = self._load_ground_truth()

    @staticmethod
    def _load_ground_truth() -> dict:
        if _GT_PATH.exists():
            with open(_GT_PATH, encoding="utf-8") as f:
                return json.load(f)
        return {}

    def health_check(self) -> tuple[bool, str]:
        n = len(self._gt)
        return True, f"Mock 준비됨 (정답 샘플 {n}건, 오류율 {self.error_rate:.0%})"

    def _extract_one(self, page: PageImage) -> tuple[Receipt, str | None]:
        if self.delay_sec:
            time.sleep(self.delay_sec)

        # 파일 이름 + 쪽번호로 고정된 난수 씨앗 -> 실행할 때마다 같은 결과
        seed = int(hashlib.sha256(
            f"{page.source_file}#{page.page}".encode()).hexdigest()[:12], 16)
        rng = random.Random(seed)

        key = os.path.basename(page.source_file)
        if key in self._gt:
            receipt = self._from_ground_truth(self._gt[key], rng)
            note = "mock: 정답 기반(일부 오류 주입)"
        else:
            receipt = self._invent(rng)
            note = "mock: 임의 생성 (파일 이름 기반 고정)"

        receipt.notes = note
        return receipt, json.dumps(receipt.model_dump(), ensure_ascii=False)

    # ── A. 정답 + 일부러 오류 주입 ────────────────────────────
    def _from_ground_truth(self, gt: dict, rng: random.Random) -> Receipt:
        r = Receipt(**gt)
        if self.error_rate <= 0:
            r.confidence = 0.99
            return r

        # 각 필드마다 error_rate 확률로 '현실적인 실수'를 저지른다
        if rng.random() < self.error_rate and r.total is not None:
            r.total = round(r.total * rng.choice([0.9, 1.1, 10, 0.1]), 2)  # 자리수/오독
        if rng.random() < self.error_rate and r.date:
            y, m, d = (r.date.split("-") + ["01", "01"])[:3]
            try:  # 하루 밀림 (영수증에서 흔한 실수)
                nd = date(int(y), int(m), int(d)) + timedelta(days=rng.choice([1, -1]))
                r.date = nd.isoformat()
            except Exception:
                pass
        if rng.random() < self.error_rate and r.vendor:
            r.vendor = r.vendor.replace(" ", "")[:-1]       # 글자 누락
        if rng.random() < self.error_rate:
            r.tax = None                                     # 세액 못 찾음
        if rng.random() < self.error_rate:
            r.account_category = rng.choice(ACCOUNT_CATEGORIES)  # 분류 오류
        r.confidence = round(rng.uniform(0.6, 0.95), 2)
        return r

    # ── B. 완전 임의 생성 ───────────────────────────────────
    def _invent(self, rng: random.Random) -> Receipt:
        vendor, currency, category = rng.choice(_VENDORS)
        n = rng.randint(1, 3)
        items: list[LineItem] = []
        for desc, qty, price in rng.sample(_ITEMS, n):
            items.append(LineItem(description=desc, quantity=qty,
                                  unit_price=price, amount=round(qty * price, 2)))
        subtotal = round(sum(i.amount or 0 for i in items), 2)
        tax = round(subtotal * 0.1, 2) if currency == "KRW" else round(subtotal * 0.08, 2)
        d = date.today() - timedelta(days=rng.randint(0, 120))
        return Receipt(
            date=d.isoformat(), vendor=vendor,
            total=round(subtotal + tax, 2), tax=tax, currency=currency,
            items=items, account_category=category,
            confidence=round(rng.uniform(0.7, 0.98), 2),
        )
