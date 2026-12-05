r"""
validators.py — 추출 결과를 '산수로 교차 검증'한다.

왜 필요한가?
    생성 AI는 숫자를 지어낸다. 실제로 qwen2.5vl:3b 가 영수증에 2,400원이라고
    적힌 세액을 읽지 않고 '총액 ÷ 1.1 = 2,181원'을 만들어낸 사례가 있었다.
    숫자가 그럴듯해서 사람이 눈으로 검수해도 못 알아챈다.

    그래서 AI의 판단을 'AI가 아닌 산수'로 다시 확인한다.
    모델을 키우지 않고, 돈도 들지 않고, 결과가 항상 같다.

    쉽게 말하면: 계산기로 영수증을 다시 두드려보는 것.

핵심 주의 — 영수증의 세금 표기는 두 가지다:
    A) 세금 별도: 항목 합계 + 세액 = 총액   (예: 24,000 + 2,400 = 26,400)
    B) 세금 포함: 항목 합계 = 총액          (예: 택시비 23,700, 그 안에 부가세 포함)
    둘 중 하나라도 맞으면 정상이다. 한 쪽만 검사하면 멀쩡한 영수증의 절반에
    경고가 뜬다 -> 경고가 너무 많으면 사람이 전부 무시하게 된다. (경고 피로)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from schema import CURRENCIES, Receipt

# 심각도: 높을수록 먼저 봐야 한다
ERROR = "error"   # 숫자가 안 맞는다 — 거의 확실히 틀렸다
WARN = "warn"     # 수상하다 — 사람이 확인해야 한다
INFO = "info"     # 참고 — 비어 있거나 통상값과 다르다

ICON = {ERROR: "🔴", WARN: "🟠", INFO: "🔵"}

# 금액 비교 허용 오차. 소수점/반올림 표기 차이를 흡수한다.
MONEY_TOL = 1.0
# 한국 부가가치세율 10% -> 세금 포함 금액에서 세액은 총액의 1/11
VAT_DIVISOR = 11.0


@dataclass
class Issue:
    severity: str   # error / warn / info
    field: str      # 어느 칸 문제인지 (화면에서 강조할 때 쓴다)
    message: str    # 사람이 읽을 설명

    def __str__(self) -> str:
        return f"{ICON[self.severity]} {self.message}"


def _close(a: float, b: float, tol: float = MONEY_TOL) -> bool:
    return abs(a - b) < tol


def _fmt(v) -> str:
    if v is None:
        return "없음"
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def check(r: Receipt | None) -> list[Issue]:
    """Receipt 하나를 검산해 문제 목록을 돌려준다. 문제 없으면 빈 목록."""
    if r is None:
        return [Issue(ERROR, "전체", "추출에 실패했습니다")]

    issues: list[Issue] = []
    issues += _check_totals(r)
    issues += _check_items(r)
    issues += _check_tax_rate(r)
    issues += _check_required(r)
    issues += _check_date(r)
    return issues


# ──────────────────────────────────────────────────────────────
# 1) 가장 중요한 검산: 항목 합계가 총액과 맞는가
# ──────────────────────────────────────────────────────────────
def _check_totals(r: Receipt) -> list[Issue]:
    if r.total is None or not r.items:
        return []
    amounts = [i.amount for i in r.items if i.amount is not None]
    if not amounts:
        return []

    subtotal = sum(amounts)
    tax = r.tax or 0.0

    pattern_a = _close(subtotal + tax, r.total)   # 세금 별도
    pattern_b = _close(subtotal, r.total)         # 세금 포함
    if pattern_a or pattern_b:
        return []

    return [Issue(
        ERROR, "총액",
        f"합계 불일치: 항목합 {_fmt(subtotal)}"
        + (f" + 세액 {_fmt(r.tax)}" if r.tax else "")
        + f" ≠ 총액 {_fmt(r.total)}"
        f" (차이 {_fmt(abs(subtotal + tax - r.total))})",
    )]


# ──────────────────────────────────────────────────────────────
# 2) 항목 한 줄 안에서 수량 × 단가 = 금액 인가
# ──────────────────────────────────────────────────────────────
def _check_items(r: Receipt) -> list[Issue]:
    out = []
    for n, it in enumerate(r.items, start=1):
        if it.quantity is None or it.unit_price is None or it.amount is None:
            continue
        expect = it.quantity * it.unit_price
        if not _close(expect, it.amount, max(MONEY_TOL, abs(it.amount) * 0.005)):
            out.append(Issue(
                WARN, "항목",
                f"{n}번 항목 '{it.description[:18]}': "
                f"{_fmt(it.quantity)} × {_fmt(it.unit_price)} = {_fmt(expect)} "
                f"인데 금액은 {_fmt(it.amount)}",
            ))
    return out


# ──────────────────────────────────────────────────────────────
# 3) 세액이 통상 부가세율과 크게 다른가 (한국 원화만)
# ──────────────────────────────────────────────────────────────
def _check_tax_rate(r: Receipt) -> list[Issue]:
    # 세액이 0이거나 없으면 건너뛴다 — 도서처럼 면세 품목이 실제로 있다
    if r.currency != "KRW" or not r.tax or r.total is None or r.total <= 0:
        return []

    expected = r.total / VAT_DIVISOR          # 세금 포함 총액 기준
    expected_ex = r.total * 0.1 / 1.1 * 1.1   # 세금 별도 기준에서도 비슷해진다
    best = min(abs(r.tax - expected), abs(r.tax - r.total * 0.1 / 1.1))
    if best <= max(2.0, expected * 0.02):     # 2% 이내면 정상
        return []

    return [Issue(
        INFO, "세액",
        f"세액 {_fmt(r.tax)}가 통상 부가세(총액의 1/11 ≈ {_fmt(expected)})와 다릅니다. "
        f"면세·영세율이면 정상입니다",
    )]


# ──────────────────────────────────────────────────────────────
# 4) 꼭 있어야 할 값이 비었는가
# ──────────────────────────────────────────────────────────────
def _check_required(r: Receipt) -> list[Issue]:
    out = []
    if r.total is None:
        out.append(Issue(ERROR, "총액", "총액을 찾지 못했습니다"))
    if not r.date:
        out.append(Issue(WARN, "날짜", "날짜를 찾지 못했습니다"))
    if not r.vendor:
        out.append(Issue(WARN, "거래처", "거래처를 찾지 못했습니다"))
    if not r.currency:
        out.append(Issue(WARN, "통화", "통화를 알 수 없습니다"))
    elif r.currency not in CURRENCIES:
        out.append(Issue(WARN, "통화", f"알 수 없는 통화 코드: {r.currency}"))
    if not r.account_category:
        out.append(Issue(INFO, "계정과목", "계정과목이 비었습니다"))
    if r.confidence is not None and r.confidence < 0.6:
        out.append(Issue(INFO, "확신도",
                         f"AI 확신도가 낮습니다 ({r.confidence:.2f}) — 우선 검수 대상"))
    return out


# ──────────────────────────────────────────────────────────────
# 5) 날짜가 말이 되는가
# ──────────────────────────────────────────────────────────────
def _check_date(r: Receipt) -> list[Issue]:
    if not r.date:
        return []
    try:
        y, m, d = (int(x) for x in r.date.split("-"))
        dt = date(y, m, d)
    except (ValueError, TypeError):
        return [Issue(WARN, "날짜", f"날짜 형식이 이상합니다: {r.date}")]

    today = date.today()
    if dt > today + timedelta(days=1):
        return [Issue(WARN, "날짜", f"미래 날짜입니다: {r.date}")]
    if dt < today - timedelta(days=365 * 10):
        return [Issue(WARN, "날짜", f"10년 이상 지난 날짜입니다: {r.date}")]
    return []


# ──────────────────────────────────────────────────────────────
# 화면/표에서 쓰기 좋은 요약
# ──────────────────────────────────────────────────────────────
def summarize(issues: list[Issue]) -> str:
    """표의 '검산' 칸에 넣을 한 줄. 문제 없으면 체크 표시."""
    if not issues:
        return "✅"
    worst = ERROR if any(i.severity == ERROR for i in issues) else (
        WARN if any(i.severity == WARN for i in issues) else INFO)
    head = next(i for i in issues if i.severity == worst)
    more = f" 외 {len(issues) - 1}건" if len(issues) > 1 else ""
    return f"{ICON[worst]} {head.message}{more}"


def worst_severity(issues: list[Issue]) -> str | None:
    for s in (ERROR, WARN, INFO):
        if any(i.severity == s for i in issues):
            return s
    return None
