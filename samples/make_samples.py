r"""
samples/make_samples.py — 테스트용 가짜 영수증/인보이스를 만든다.

왜 직접 만드나?
    1) 실제 회사 영수증은 개인정보/영업정보라서 GitHub에 올릴 수 없다.
    2) 직접 만들면 '정답'을 내가 100% 알고 있다
       -> 정확도를 숫자로 측정할 수 있다 (eval 단계의 전제조건)

실행:
    .venv\Scripts\python samples\make_samples.py
결과:
    samples/receipt_01.png ... receipt_10.png   (이미지 8장 + PDF 2개)
    samples/ground_truth.json                   (정답 모음)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

W, H = 740, 1080
BG = (252, 251, 248)
INK = (26, 26, 26)
GRAY = (120, 120, 120)

# Windows 기본 폰트. 한글이 깨지지 않게 맑은 고딕을 쓴다.
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\gulim.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
]


def font(size: int, bold: bool = False):
    paths = FONT_CANDIDATES[:]
    if bold:
        paths.insert(0, r"C:\Windows\Fonts\malgunbd.ttf")
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default(size)


# ──────────────────────────────────────────────────────────────
# 샘플 정의: (파일명, 스타일, 정답 데이터)
#   스타일을 섞는 이유 -> AI가 특정 레이아웃만 잘 읽는 '편식'을 드러내기 위해
#   store : 편의점 영수증 (좁고 긴 모노스페이스 느낌)
#   invoice: 회사 인보이스 (표 형태, 영문)
# ──────────────────────────────────────────────────────────────
SAMPLES = [
    ("receipt_01.png", "store", {
        "date": "2025-03-14", "vendor": "다이소 강남점", "total": 26400, "tax": 2400,
        "currency": "KRW", "account_category": "사무용품비",
        "items": [{"description": "A4 복사용지 500매", "quantity": 2, "unit_price": 9000, "amount": 18000},
                  {"description": "검정 볼펜 12입", "quantity": 1, "unit_price": 6000, "amount": 6000}],
    }),
    ("receipt_02.png", "store", {
        "date": "2025-03-18", "vendor": "스타벅스 역삼점", "total": 16500, "tax": 1500,
        "currency": "KRW", "account_category": "식비",
        "items": [{"description": "아메리카노 Tall", "quantity": 3, "unit_price": 4500, "amount": 13500},
                  {"description": "크루아상", "quantity": 1, "unit_price": 1500, "amount": 1500}],
    }),
    ("receipt_03.png", "store", {
        "date": "2025-04-02", "vendor": "카카오T 블루", "total": 23700, "tax": 2155,
        "currency": "KRW", "account_category": "교통비",
        "items": [{"description": "택시 이용요금 (강남->김포공항)", "quantity": 1,
                   "unit_price": 23700, "amount": 23700}],
    }),
    ("receipt_04.png", "store", {
        "date": "2025-04-11", "vendor": "GS25 테헤란로점", "total": 28000, "tax": 2545,
        "currency": "KRW", "account_category": "식비",
        "items": [{"description": "도시락", "quantity": 4, "unit_price": 5500, "amount": 22000},
                  {"description": "생수 500ml", "quantity": 6, "unit_price": 1000, "amount": 6000}],
    }),
    ("receipt_05.png", "invoice", {
        "date": "2025-04-30", "vendor": "Amazon Web Services, Inc.", "total": 318.42,
        "tax": 23.59, "currency": "USD", "account_category": "소프트웨어/구독",
        "items": [{"description": "Amazon EC2 - t3.medium", "quantity": 1,
                   "unit_price": 212.16, "amount": 212.16},
                  {"description": "Amazon S3 Storage", "quantity": 1,
                   "unit_price": 82.67, "amount": 82.67}],
    }),
    ("receipt_06.png", "invoice", {
        "date": "2025-05-07", "vendor": "Notion Labs, Inc.", "total": 96.00, "tax": 0,
        "currency": "USD", "account_category": "소프트웨어/구독",
        "items": [{"description": "Notion Plus - Annual (8 seats)", "quantity": 8,
                   "unit_price": 12.00, "amount": 96.00}],
    }),
    ("receipt_07.png", "invoice", {
        "date": "2025-05-20", "vendor": "주식회사 한국오피스퍼니처", "total": 1397000,
        "tax": 127000, "currency": "KRW", "account_category": "IT장비",
        "items": [{"description": "27인치 4K 모니터", "quantity": 4, "unit_price": 289000, "amount": 1156000},
                  {"description": "모니터 암 거치대", "quantity": 2, "unit_price": 57000, "amount": 114000}],
    }),
    ("receipt_08.png", "store", {
        "date": "2025-06-03", "vendor": "교보문고 광화문점", "total": 68400, "tax": 0,
        "currency": "KRW", "account_category": "교육훈련비",
        "items": [{"description": "밑바닥부터 시작하는 딥러닝", "quantity": 1,
                   "unit_price": 29700, "amount": 29700},
                  {"description": "클린 코드", "quantity": 1, "unit_price": 38700, "amount": 38700}],
    }),
    ("invoice_09.pdf", "invoice", {
        "date": "2025-06-25", "vendor": "KT 기업통신", "total": 462000, "tax": 42000,
        "currency": "KRW", "account_category": "통신비",
        "items": [{"description": "기업 인터넷 500M (6월)", "quantity": 1,
                   "unit_price": 220000, "amount": 220000},
                  {"description": "사무실 대표번호 요금", "quantity": 1,
                   "unit_price": 200000, "amount": 200000}],
    }),
    ("invoice_10.pdf", "invoice", {
        "date": "2025-07-08", "vendor": "Apple Store Online", "total": 2849.00, "tax": 249.00,
        "currency": "USD", "account_category": "IT장비",
        "items": [{"description": "MacBook Pro 14-inch M4", "quantity": 1,
                   "unit_price": 2599.00, "amount": 2599.00},
                  {"description": "AppleCare+ for Mac", "quantity": 1,
                   "unit_price": 1.00, "amount": 1.00}],
    }),
]


def trim(img: Image.Image, margin: int = 36) -> Image.Image:
    """내용이 끝난 아래쪽 빈 여백을 잘라낸다. 진짜 영수증처럼 보이게."""
    bg = Image.new(img.mode, img.size, img.getpixel((0, img.height - 1)))
    bbox = ImageChops.difference(img, bg).getbbox()
    if not bbox:
        return img
    bottom = min(img.height, bbox[3] + margin)
    return img.crop((0, 0, img.width, bottom))


def money(v: float, cur: str) -> str:
    if cur == "KRW":
        return f"{int(round(v)):,}"
    return f"{v:,.2f}"


def draw_store(gt: dict) -> Image.Image:
    """편의점/소매점 영수증 스타일 (가운데 정렬, 점선 구분)."""
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    cur = gt["currency"]
    f_big, f, f_s = font(40, True), font(25), font(21)
    y = 60

    d.text((W // 2, y), gt["vendor"], font=f_big, fill=INK, anchor="mm"); y += 56
    d.text((W // 2, y), "사업자등록번호 123-45-67890", font=f_s, fill=GRAY, anchor="mm"); y += 32
    d.text((W // 2, y), "TEL 02-555-0100", font=f_s, fill=GRAY, anchor="mm"); y += 46
    d.text((W // 2, y), "- - - - - - 영   수   증 - - - - - -", font=f, fill=INK, anchor="mm"); y += 50

    d.text((60, y), f"거래일시 : {gt['date']} 14:27", font=f_s, fill=INK); y += 32
    d.text((60, y), "결제수단 : 법인카드 (국민 ****1234)", font=f_s, fill=INK); y += 40
    d.line([(50, y), (W - 50, y)], fill=GRAY, width=1); y += 24

    d.text((60, y), "상품명", font=f_s, fill=GRAY)
    d.text((440, y), "수량", font=f_s, fill=GRAY, anchor="ma")
    d.text((W - 60, y), "금액", font=f_s, fill=GRAY, anchor="ra"); y += 34

    for it in gt["items"]:
        d.text((60, y), it["description"][:26], font=f_s, fill=INK)
        d.text((440, y), str(int(it["quantity"])), font=f_s, fill=INK, anchor="ma")
        d.text((W - 60, y), money(it["amount"], cur), font=f_s, fill=INK, anchor="ra")
        y += 34
    y += 10
    d.line([(50, y), (W - 50, y)], fill=GRAY, width=1); y += 26

    subtotal = gt["total"] - (gt["tax"] or 0)
    d.text((60, y), "과세 물품가액", font=f_s, fill=INK)
    d.text((W - 60, y), money(subtotal, cur), font=f_s, fill=INK, anchor="ra"); y += 34
    d.text((60, y), "부 가 세", font=f_s, fill=INK)
    d.text((W - 60, y), money(gt["tax"] or 0, cur), font=f_s, fill=INK, anchor="ra"); y += 40

    d.rectangle([(50, y - 8), (W - 50, y + 44)], outline=INK, width=2)
    d.text((66, y + 8), "합  계", font=font(30, True), fill=INK)
    unit = "원" if cur == "KRW" else cur
    d.text((W - 66, y + 8), f"{money(gt['total'], cur)} {unit}",
           font=font(30, True), fill=INK, anchor="ra"); y += 80

    d.text((W // 2, y), "교환/환불은 영수증 지참 시 7일 내 가능합니다",
           font=f_s, fill=GRAY, anchor="mm")
    return img


def draw_invoice(gt: dict) -> Image.Image:
    """회사 인보이스 스타일 (왼쪽 정렬 헤더, 표 테두리)."""
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    cur = gt["currency"]
    f_t, f_h, f, f_s = font(46, True), font(24, True), font(22), font(19)

    d.rectangle([(0, 0), (W, 10)], fill=(31, 59, 95))
    y = 54
    d.text((50, y), "INVOICE", font=f_t, fill=(31, 59, 95)); y += 64
    d.text((50, y), gt["vendor"], font=f_h, fill=INK); y += 32
    d.text((50, y), "One Market Street, Suite 300", font=f_s, fill=GRAY); y += 26
    d.text((50, y), "billing@example.com", font=f_s, fill=GRAY)

    d.text((W - 50, 120), f"Invoice No.  INV-{gt['date'].replace('-', '')}-07",
           font=f_s, fill=INK, anchor="ra")
    d.text((W - 50, 148), f"Invoice Date  {gt['date']}", font=f_s, fill=INK, anchor="ra")
    d.text((W - 50, 176), f"Currency  {cur}", font=f_s, fill=INK, anchor="ra")
    y += 70

    d.text((50, y), "BILL TO", font=f_s, fill=GRAY); y += 28
    d.text((50, y), "HG Portfolio Demo Co., Ltd.", font=f, fill=INK); y += 26
    d.text((50, y), "Seoul, Republic of Korea", font=f_s, fill=GRAY); y += 56

    # 표 머리
    d.rectangle([(50, y), (W - 50, y + 40)], fill=(31, 59, 95))
    d.text((64, y + 10), "DESCRIPTION", font=f_s, fill=(255, 255, 255))
    d.text((470, y + 10), "QTY", font=f_s, fill=(255, 255, 255), anchor="ma")
    d.text((560, y + 10), "UNIT", font=f_s, fill=(255, 255, 255), anchor="ma")
    d.text((W - 64, y + 10), "AMOUNT", font=f_s, fill=(255, 255, 255), anchor="ra")
    y += 40

    for i, it in enumerate(gt["items"]):
        if i % 2 == 0:
            d.rectangle([(50, y), (W - 50, y + 38)], fill=(246, 248, 251))
        d.text((64, y + 9), it["description"][:30], font=f_s, fill=INK)
        d.text((470, y + 9), str(int(it["quantity"])), font=f_s, fill=INK, anchor="ma")
        d.text((560, y + 9), money(it["unit_price"], cur), font=f_s, fill=INK, anchor="ma")
        d.text((W - 64, y + 9), money(it["amount"], cur), font=f_s, fill=INK, anchor="ra")
        y += 38
    d.line([(50, y), (W - 50, y)], fill=(200, 205, 212), width=1); y += 26

    subtotal = gt["total"] - (gt["tax"] or 0)
    for label, val in (("Subtotal", subtotal), ("Tax / VAT", gt["tax"] or 0)):
        d.text((W - 230, y), label, font=f_s, fill=GRAY)
        d.text((W - 64, y), money(val, cur), font=f_s, fill=INK, anchor="ra")
        y += 32
    y += 8
    d.rectangle([(W - 390, y), (W - 50, y + 48)], fill=(31, 59, 95))
    d.text((W - 372, y + 14), "TOTAL DUE", font=f_s, fill=(255, 255, 255))
    d.text((W - 66, y + 10), f"{cur} {money(gt['total'], cur)}",
           font=font(24, True), fill=(255, 255, 255), anchor="ra")
    y += 90
    d.text((50, y), "Payment due within 30 days. Thank you for your business.",
           font=f_s, fill=GRAY)
    return img


def main() -> None:
    truth: dict[str, dict] = {}
    for name, style, gt in SAMPLES:
        img = draw_store(gt) if style == "store" else draw_invoice(gt)
        img = trim(img)
        out = HERE / name
        if name.lower().endswith(".pdf"):
            # PDF 2개를 섞어 넣어서 'PDF도 처리된다'를 증명한다
            img.convert("RGB").save(out, "PDF", resolution=150.0)
        else:
            img.save(out, "PNG")
        truth[name] = gt
        print(f"  생성: {name}")

    with open(HERE / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
    print(f"\n완료: 샘플 {len(SAMPLES)}건 + ground_truth.json")


if __name__ == "__main__":
    main()
