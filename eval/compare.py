r"""
eval/compare.py — 저장된 측정 결과들을 나란히 비교한다.

eval_extract.py --save 로 쌓아둔 JSON들을 읽어서
"mock vs qwen2.5vl:3b vs qwen2.5vl:7b vs claude" 를 한 표로 보여준다.
포트폴리오 README에 붙일 표를 그대로 뽑아낼 수 있다 (--markdown).

실행:
    .venv\Scripts\python eval\compare.py
    .venv\Scripts\python eval\compare.py --markdown
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "eval" / "results"
FIELDS = ["date", "vendor", "total", "tax", "currency", "account_category",
          "items_count", "items_sum"]
LABEL = {"date": "날짜", "vendor": "거래처", "total": "총액", "tax": "세액",
         "currency": "통화", "account_category": "계정과목",
         "items_count": "항목수", "items_sum": "항목금액"}


def load_all() -> list[dict]:
    rows = []
    for p in sorted(RESULTS_DIR.glob("*.json")):
        with open(p, encoding="utf-8") as f:
            payload = json.load(f)
        runs = payload.get("runs", [])
        if not runs:
            continue
        name = runs[0]["mode"] + (f":{runs[0]['model']}" if runs[0]["model"] else "")
        sset = runs[0].get("sample_set", "easy")
        rows.append({
            "file": p.name,
            "engine": name,
            "set": sset,
            "n": runs[0]["n_files"],
            "overall": statistics.mean(r["overall_accuracy"] for r in runs),
            "exact": statistics.mean(r["exact_match_rate"] for r in runs),
            "sec": statistics.mean(r["avg_sec"] for r in runs),
            "catch": runs[0].get("validator", {}).get("recall"),
            "fp": runs[0].get("validator", {}).get("n_false_positive"),
            "by_field": {f: statistics.mean(r["by_field"][f] for r in runs) for f in FIELDS},
        })
    dedup = {}
    for r in rows:                       # 같은 (엔진, 샘플셋)은 가장 나중 측정만 남긴다
        dedup[(r["engine"], r["set"])] = r
    return sorted(dedup.values(), key=lambda r: (r["set"], r["engine"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", action="store_true", help="README에 붙일 표로 출력")
    args = ap.parse_args()

    rows = load_all()
    if not rows:
        print("비교할 결과가 없습니다. 먼저 측정하세요:\n"
              "  .venv/Scripts/python eval/eval_extract.py --mode mock --save")
        return

    headers = ["엔진", "샘플"] + [LABEL[f] for f in FIELDS] + ["전체", "완벽일치", "초/건", "검산포착", "오탐"]

    def cells(r: dict) -> list[str]:
        return ([r["engine"], r["set"]]
                + [f"{r['by_field'][f] * 100:.0f}%" for f in FIELDS]
                + [f"{r['overall'] * 100:.1f}%", f"{r['exact'] * 100:.0f}%",
                   f"{r['sec']:.2f}",
                   "-" if r["catch"] is None else f"{r['catch'] * 100:.0f}%",
                   "-" if r["fp"] is None else f"{r['fp']}건"])

    if args.markdown:
        print("| " + " | ".join(headers) + " |")
        print("|" + "---|" * len(headers))
        for r in rows:
            print("| " + " | ".join(cells(r)) + " |")
    else:
        widths = [max(len(headers[i]), *(len(cells(r)[i]) for r in rows)) + 2
                  for i in range(len(headers))]
        print("".join(h.ljust(w) for h, w in zip(headers, widths)))
        print("-" * sum(widths))
        for r in rows:
            print("".join(c.ljust(w) for c, w in zip(cells(r), widths)))


if __name__ == "__main__":
    main()
