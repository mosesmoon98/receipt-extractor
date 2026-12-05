"""
export.py — 추출 결과를 표(DataFrame)와 CSV로 바꾼다.

왜 따로 뺐나?
    화면(app.py)은 '보여주기'만, 변환 규칙은 여기서만 담당한다.
    나중에 Excel 내보내기나 회계 프로그램 양식을 추가할 때
    이 파일만 고치면 된다. (관심사의 분리 / separation of concerns)

CSV 인코딩 주의:
    Windows 엑셀은 UTF-8 CSV를 열 때 한글을 깨뜨린다.
    맨 앞에 BOM(utf-8-sig)을 붙이면 엑셀이 알아서 UTF-8로 읽는다.
    -> 실무에서 제일 많이 겪는 함정이라 기본값으로 처리해 둔다.
"""

from __future__ import annotations

import pandas as pd

import validators
from schema import ExtractionResult

COLUMNS = ["검산", "파일", "쪽", "날짜", "거래처", "총액", "세액", "통화",
           "계정과목", "항목", "확신도", "엔진", "처리초", "상태"]

# 사용자가 표에서 직접 못 고치게 할 칸 (기계가 기록한 사실이므로)
READONLY = ["검산", "파일", "쪽", "확신도", "엔진", "처리초", "상태"]


def results_to_df(results: list[ExtractionResult]) -> pd.DataFrame:
    """결과 목록 -> 표. 각 행마다 검산(validators)을 돌려 첫 칸에 요약을 넣는다."""
    rows = []
    for r in results:
        row = r.to_row()
        row["검산"] = validators.summarize(validators.check(r.data))
        rows.append(row)
    df = pd.DataFrame(rows, columns=COLUMNS) if rows else pd.DataFrame(columns=COLUMNS)
    return df


def df_to_csv_bytes(df: pd.DataFrame, excel_friendly: bool = True) -> bytes:
    """DataFrame -> CSV 바이트. Streamlit download_button 에 바로 넘긴다."""
    enc = "utf-8-sig" if excel_friendly else "utf-8"
    return df.to_csv(index=False).encode(enc)


def count_flagged(results: list[ExtractionResult]) -> tuple[int, list[tuple[str, list]]]:
    """검산에 걸린 건수와 상세 목록. 화면 위쪽 경고와 펼침 목록에 쓴다."""
    flagged = []
    for r in results:
        issues = validators.check(r.data)
        if issues:
            flagged.append((f"{r.source_file} (p{r.page})", issues))
    return len(flagged), flagged


def summarize(df: pd.DataFrame) -> dict:
    """화면 위쪽에 띄울 요약 숫자. 통화가 섞여 있으면 통화별로 합친다."""
    if df.empty:
        return {"건수": 0, "성공": 0, "통화별합계": {}, "평균처리초": 0.0}

    ok = df["상태"].astype(str).str.startswith("성공")
    by_cur: dict[str, float] = {}
    for cur, g in df[ok].groupby(df["통화"].fillna("")):
        total = pd.to_numeric(g["총액"], errors="coerce").sum()
        by_cur[cur or "(미확인)"] = float(total)

    return {
        "건수": int(len(df)),
        "성공": int(ok.sum()),
        "통화별합계": by_cur,
        "평균처리초": float(pd.to_numeric(df["처리초"], errors="coerce").mean() or 0),
    }
