r"""
eval/eval_extract.py — 추출 정확도를 숫자로 측정한다.

왜 중요한가?
    "AI가 잘 되는 것 같아요" 는 포트폴리오에서 아무 의미가 없다.
    "qwen2.5vl:3b 는 총액 90%, 거래처 70%, 전체 평균 81% 였다" 가 의미가 있다.
    또 이 도구가 있어야 Ollama 와 Claude 를 같은 기준으로 비교할 수 있다.

필드별로 '맞음'의 기준을 다르게 둔 이유:
    - 총액/세액: 숫자 -> 1원 미만 오차는 맞음으로 본다 (소수점 표기 차이)
    - 날짜      : 정규화된 YYYY-MM-DD 가 정확히 같아야 맞음
    - 거래처    : 띄어쓰기/대소문자/(주),Inc. 같은 장식을 뗀 뒤 비교
                  -> '스타벅스 역삼점' vs '스타벅스역삼점' 을 틀렸다고 하면 억울하다
    - 계정과목  : 완전일치 (목록에서 고르는 값이므로)
    - 항목 개수 : 줄 수가 같은지만 본다 (품목명 일일이 비교는 과도)

실행:
    .venv\Scripts\python eval\eval_extract.py --mode mock
    .venv\Scripts\python eval\eval_extract.py --mode ollama --model qwen2.5vl:7b
    .venv\Scripts\python eval\eval_extract.py --mode mock --repeat 3
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from extractors import get_extractor            # noqa: E402
from fileio import load_pages_from_path          # noqa: E402
from schema import Receipt                       # noqa: E402
from validators import check as validate         # noqa: E402

SAMPLES_DIR = ROOT / "samples"
GT_PATH = SAMPLES_DIR / "ground_truth.json"
RESULTS_DIR = ROOT / "eval" / "results"

FIELDS = ["date", "vendor", "total", "tax", "currency", "account_category",
          "items_count", "items_sum"]


# ──────────────────────────────────────────────────────────────
# 채점 규칙
# ──────────────────────────────────────────────────────────────
def norm_vendor(s: str | None) -> str:
    """거래처 이름을 비교 가능한 형태로 깎는다."""
    if not s:
        return ""
    s = s.lower()
    for junk in ["(주)", "주식회사", "co., ltd.", "co.,ltd", "ltd.", "inc.", "inc",
                 "corp.", "corp", "llc", ",", ".", "-", "·"]:
        s = s.replace(junk, " ")
    return re.sub(r"\s+", "", s)


def num_close(a, b, tol: float = 1.0) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) < tol


def _sum_amounts(r: Receipt) -> float | None:
    vals = [i.amount for i in r.items if i.amount is not None]
    return sum(vals) if vals else None


def score_one(pred: Receipt | None, gt: dict) -> dict[str, bool]:
    """필드별 맞음/틀림. 추출 자체가 실패하면 전부 틀림."""
    if pred is None:
        return {f: False for f in FIELDS}

    gt_r = Receipt(**gt)   # 정답도 같은 정규화 규칙을 통과시켜 공정하게 비교
    return {
        "date": (pred.date or "") == (gt_r.date or ""),
        "vendor": norm_vendor(pred.vendor) == norm_vendor(gt_r.vendor),
        "total": num_close(pred.total, gt_r.total),
        "tax": num_close(pred.tax, gt_r.tax),
        "currency": (pred.currency or "") == (gt_r.currency or ""),
        "account_category": (pred.account_category or "") == (gt_r.account_category or ""),
        "items_count": len(pred.items) == len(gt_r.items),
        # 항목 '금액'까지 맞는지. 7개 필드만 볼 때는 이 오류를 놓쳤다:
        # 7b가 금액 칸(18,000)을 단가로 읽고 2x18,000=36,000 을 만들어도
        # 날짜/거래처/총액/세액/통화/계정과목/항목수는 전부 정답이었다.
        "items_sum": num_close(_sum_amounts(pred), _sum_amounts(gt_r), tol=1.0),
    }


# ──────────────────────────────────────────────────────────────
def run_once(mode: str, overrides: dict, only: str | None = None,
             samples_dir: Path = SAMPLES_DIR) -> dict:
    with open(samples_dir / "ground_truth.json", encoding="utf-8") as f:
        truth = json.load(f)

    extractor = get_extractor(mode, **overrides)
    healthy, msg = extractor.health_check()
    print(f"  엔진 상태: {msg}")
    if not healthy and mode != "mock":
        print("  ! 엔진을 쓸 수 없어 중단합니다.")
        sys.exit(1)

    per_file, times = [], []
    for name, gt in truth.items():
        if only and only not in name:
            continue
        path = samples_dir / name
        if not path.exists():
            print(f"  건너뜀(파일 없음): {name}")
            continue

        pages = load_pages_from_path(str(path))
        res = extractor.extract(pages[0])          # 샘플은 1쪽짜리
        marks = score_one(res.data, gt)
        issues = validate(res.data)
        times.append(res.elapsed_sec)

        got = res.data
        per_file.append({
            "file": name,
            "ok": res.ok,
            "n_issues": len(issues),
            "issues": [str(i) for i in issues],
            "error": res.error,
            "elapsed_sec": round(res.elapsed_sec, 2),
            "marks": marks,
            "accuracy": sum(marks.values()) / len(FIELDS),
            "pred": got.model_dump() if got else None,
        })
        hit = sum(marks.values())
        wrong = [k for k, v in marks.items() if not v]
        flag = f"  [검산 {len(issues)}건]" if issues else ""
        print(f"  {name:<18} {hit}/{len(FIELDS)} 정답"
              f"{'  (틀림: ' + ', '.join(wrong) + ')' if wrong else ''}"
              f"{flag}   {res.elapsed_sec:.2f}s")

    n = len(per_file) or 1
    by_field = {f: sum(1 for r in per_file if r["marks"][f]) / n for f in FIELDS}

    # 검산 규칙이 실제 오류를 얼마나 잡아내는가
    wrong = [r for r in per_file if r["accuracy"] < 1.0]
    right = [r for r in per_file if r["accuracy"] == 1.0]
    caught = sum(1 for r in wrong if r["n_issues"] > 0)
    false_pos = sum(1 for r in right if r["n_issues"] > 0)
    return {
        "mode": mode,
        "model": extractor.model,
        "sample_set": samples_dir.name if samples_dir != SAMPLES_DIR else "easy",
        "n_files": len(per_file),
        "overall_accuracy": sum(r["accuracy"] for r in per_file) / n,
        "by_field": by_field,
        "exact_match_rate": sum(1 for r in per_file if r["accuracy"] == 1.0) / n,
        "avg_sec": statistics.mean(times) if times else 0.0,
        "validator": {
            "n_wrong": len(wrong), "n_caught": caught,
            "recall": caught / len(wrong) if wrong else None,
            "n_right": len(right), "n_false_positive": false_pos,
        },
        "per_file": per_file,
    }


def print_report(runs: list[dict]) -> None:
    print("\n" + "=" * 62)
    r0 = runs[0]
    print(f"엔진: {r0['mode']}" + (f" / {r0['model']}" if r0["model"] else ""))
    print(f"샘플: {r0['n_files']}건 ({r0.get('sample_set', 'easy')}) · 반복: {len(runs)}회")
    print("-" * 62)
    print(f"{'필드':<20}{'정확도':>10}")
    for f in FIELDS:
        vals = [r["by_field"][f] for r in runs]
        spread = f"  (±{(max(vals) - min(vals)) * 100:.0f}%p)" if len(runs) > 1 else ""
        print(f"{f:<20}{statistics.mean(vals) * 100:>9.1f}%{spread}")
    print("-" * 62)
    ov = [r["overall_accuracy"] for r in runs]
    em = [r["exact_match_rate"] for r in runs]
    sec = [r["avg_sec"] for r in runs]
    print(f"{'전체 평균 정확도':<20}{statistics.mean(ov) * 100:>9.1f}%")
    print(f"{'완벽 일치율':<20}{statistics.mean(em) * 100:>9.1f}%   "
          f"({len(FIELDS)}필드 전부 맞은 비율)")
    print(f"{'파일당 평균 시간':<20}{statistics.mean(sec):>9.2f}초")
    print("-" * 62)
    v = runs[0]["validator"]
    rec = f"{v['recall'] * 100:.0f}%" if v["recall"] is not None else "-"
    print(f"{'검산 포착률':<20}{rec:>10}   "
          f"(틀린 {v['n_wrong']}건 중 {v['n_caught']}건)")
    print(f"{'검산 오탐':<20}{v['n_false_positive']:>10}건   "
          f"(맞은 {v['n_right']}건 중)")
    print("=" * 62)


def main() -> None:
    ap = argparse.ArgumentParser(description="영수증 추출 정확도 측정")
    ap.add_argument("--mode", default=None, help="mock | ollama | claude (기본: .env)")
    ap.add_argument("--model", default=None, help="모델 이름을 덮어쓴다")
    ap.add_argument("--repeat", type=int, default=1, help="반복 횟수 (결과 흔들림 확인)")
    ap.add_argument("--only", default=None, help="파일 이름에 이 글자가 든 샘플만")
    ap.add_argument("--error-rate", type=float, default=None, help="mock 전용")
    ap.add_argument("--dir", default=None,
                    help="샘플 하위 폴더 (예: hard). 기본은 samples/ 전체")
    ap.add_argument("--save", action="store_true", help="eval/results/ 에 JSON 저장")
    args = ap.parse_args()

    samples_dir = SAMPLES_DIR / args.dir if args.dir else SAMPLES_DIR
    if not (samples_dir / "ground_truth.json").exists():
        print(f"{samples_dir}/ground_truth.json 이 없습니다. 먼저 생성하세요:\n"
              "  .venv/Scripts/python samples/make_samples.py   (기본 샘플)\n"
              "  .venv/Scripts/python samples/make_hard.py      (어려운 샘플)")
        sys.exit(1)

    overrides = {}
    if args.model:
        overrides["model"] = args.model
    if args.error_rate is not None:
        overrides["error_rate"] = args.error_rate

    runs = []
    for i in range(args.repeat):
        print(f"\n[{i + 1}/{args.repeat}] 측정 시작")
        t0 = time.time()
        runs.append(run_once(args.mode, overrides, only=args.only,
                             samples_dir=samples_dir))
        print(f"  소요 {time.time() - t0:.1f}초")

    print_report(runs)

    if args.save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        tag = (f"{runs[0]['mode']}_{(runs[0]['model'] or 'na').replace(':', '-')}"
               f"_{runs[0].get('sample_set', 'easy')}")
        out = RESULTS_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{tag}.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"args": vars(args), "runs": runs}, f, ensure_ascii=False, indent=2)
        print(f"저장: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
