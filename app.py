r"""
app.py — Streamlit 웹 화면.

이 파일에서 눈여겨볼 점:
    'mock' / 'ollama' 같은 단어가 로직에 등장하지 않는다.
    get_extractor() 가 알아서 알맞은 추출기를 주고, 화면은 결과만 그린다.
    -> AI를 바꿔도 이 파일은 안 고친다. (교체 계층의 효과)

실행:
    .venv\Scripts\streamlit run app.py
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from export import (READONLY, count_flagged, df_to_csv_bytes,
                    results_to_df, summarize)
from extractors import MODES, current_mode, get_extractor
from fileio import SUPPORTED_EXTS, load_pages
from schema import ACCOUNT_CATEGORIES, CURRENCIES

load_dotenv()

st.set_page_config(page_title="영수증·인보이스 정보 추출기",
                   page_icon="🧾", layout="wide")

# ──────────────────────────────────────────────────────────────
# 사이드바: 어떤 AI를 쓸지, 지금 쓸 수 있는지
# ──────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ 설정")

    env_mode = current_mode()
    mode = st.selectbox(
        "추출 엔진",
        MODES,
        index=MODES.index(env_mode),
        help="`.env` 의 EXTRACTOR_MODE 가 기본값입니다. 여기서 임시로 바꿔볼 수 있어요.",
        format_func=lambda m: {
            "mock": "Mock — AI 없이 예시 결과 (무료·즉시)",
            "ollama": "Ollama — 내 PC 로컬 AI (무료)",
            "claude": "Claude API — 클라우드 (유료·미구현)",
        }[m],
    )

    extractor = get_extractor(mode)
    ok, msg = extractor.health_check()
    (st.success if ok else st.warning)(msg)

    if mode == "ollama":
        st.caption(f"모델: `{extractor.model}`")
        st.caption("켜는 법: 새 터미널에서 `ollama serve`")

    st.divider()
    st.caption(f"기본값(.env) : **{env_mode}**")
    st.caption(f"지원 형식 : {', '.join(sorted(e.lstrip('.') for e in SUPPORTED_EXTS))}")
    with st.expander("이 앱의 구조"):
        st.markdown(
            "```\n"
            "app.py          화면만\n"
            "  ↓ get_extractor()\n"
            "extractors/     mock / ollama / claude\n"
            "  ↓ ExtractionResult (항상 같은 모양)\n"
            "schema.py       표준 형식 + 값 정리\n"
            "export.py       표 → CSV\n"
            "```\n"
            "`.env` 의 **EXTRACTOR_MODE** 한 줄로 AI가 교체됩니다."
        )

# ──────────────────────────────────────────────────────────────
# 본문
# ──────────────────────────────────────────────────────────────
st.title("🧾 영수증·인보이스 정보 추출기")
st.caption("이미지/PDF를 올리면 날짜·거래처·총액·세액·통화·항목·계정과목을 뽑아 "
           "표로 보여주고 CSV로 내려받습니다. 표의 값은 직접 고칠 수 있습니다.")

uploads = st.file_uploader(
    "영수증 또는 인보이스 파일 (여러 개 선택 가능)",
    type=[e.lstrip(".") for e in sorted(SUPPORTED_EXTS)],
    accept_multiple_files=True,
)

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
sample_files = sorted(
    [p for p in SAMPLES_DIR.glob("*") if p.suffix.lower() in SUPPORTED_EXTS]
) if SAMPLES_DIR.exists() else []

c1, c2, c3 = st.columns([1, 1.3, 3.7])
with c1:
    run = st.button("추출 시작", type="primary", disabled=not uploads,
                    use_container_width=True)
with c2:
    demo = st.button(f"샘플 {len(sample_files)}건으로 체험", disabled=not sample_files,
                     use_container_width=True,
                     help="samples/ 폴더의 가짜 영수증을 그대로 불러와 실행합니다")
with c3:
    if uploads:
        st.info(f"{len(uploads)}개 파일 준비됨. ‘추출 시작’을 누르세요.")
    else:
        st.info("파일을 올리거나, 오른쪽 ‘샘플로 체험’ 버튼을 눌러보세요.")

# 결과는 세션에 보관한다.
# 이유: Streamlit은 버튼을 누르거나 표를 고칠 때마다 코드를 처음부터 다시 실행한다.
#       세션에 담아두지 않으면 표를 한 칸 고치는 순간 AI를 다시 돌려버린다.
if "results" not in st.session_state:
    st.session_state.results = []
    st.session_state.df = None

if run or demo:
    pdf_dpi = int(float(os.getenv("PDF_DPI", "200")))
    results = []
    prog = st.progress(0.0, text="파일을 이미지로 변환 중…")

    # 업로드 파일이든 샘플 파일이든 (이름, 바이트) 한 가지 형태로 통일한다
    if demo:
        inputs = [(p.name, p.read_bytes()) for p in sample_files]
    else:
        inputs = [(up.name, up.getvalue()) for up in uploads]

    # 1) 모든 파일을 '쪽 단위 이미지'로 펼친다 (PDF는 여러 쪽이 될 수 있다)
    pages = []
    for name, raw in inputs:
        try:
            pages.extend(load_pages(name, raw, pdf_dpi=pdf_dpi))
        except Exception as e:
            st.error(f"{name}: 읽을 수 없습니다 — {e}")

    # 2) 쪽마다 추출기를 호출한다
    total = max(1, len(pages))
    for i, pg in enumerate(pages, start=1):
        prog.progress(i / total,
                      text=f"[{i}/{total}] {pg.source_file} (p{pg.page}) 추출 중…")
        results.append(extractor.extract(pg))
    prog.empty()

    st.session_state.results = results
    st.session_state.df = results_to_df(results)
    st.session_state.images = {f"{p.source_file}#p{p.page}": p.image for p in pages}

# ──────────────────────────────────────────────────────────────
# 결과 표시
# ──────────────────────────────────────────────────────────────
df = st.session_state.get("df")
if df is not None and not df.empty:
    s = summarize(df)
    cols = st.columns(3 + len(s["통화별합계"]))
    cols[0].metric("처리 건수", s["건수"])
    cols[1].metric("성공", f"{s['성공']} / {s['건수']}")
    cols[2].metric("평균 처리 시간", f"{s['평균처리초']:.2f}초")
    for i, (cur, amt) in enumerate(s["통화별합계"].items()):
        cols[3 + i].metric(f"합계 ({cur})", f"{amt:,.2f}".rstrip("0").rstrip("."))

    # ── 검산 결과 ──────────────────────────────────────────────
    n_flag, flagged = count_flagged(st.session_state.results)
    if n_flag:
        st.warning(
            f"**검산에서 {n_flag}건이 걸렸습니다.** AI가 읽은 숫자를 산수로 다시 "
            f"확인한 결과입니다 — 이 건들부터 검수하세요.")
        with st.expander(f"🧮 검산 상세 {n_flag}건 보기", expanded=True):
            for label, issues in flagged:
                st.markdown(f"**{label}**")
                for i in issues:
                    st.markdown(f"- {i}")
    else:
        st.success("검산 통과 — 항목 합계와 총액이 모두 맞습니다.")

    failed = df[~df["상태"].astype(str).str.startswith("성공")]
    if not failed.empty:
        with st.expander(f"⚠️ 실패 {len(failed)}건 보기"):
            st.dataframe(failed[["파일", "쪽", "상태"]], use_container_width=True)

    st.subheader("추출 결과 — 틀린 값은 칸을 눌러 직접 고치세요")
    edited = st.data_editor(
        df,
        use_container_width=True,
        num_rows="dynamic",
        key="editor",
        column_config={
            "검산": st.column_config.TextColumn(
                "검산", width="medium",
                help="항목 합계 + 세액 = 총액 인지 산수로 확인한 결과"),
            "총액": st.column_config.NumberColumn("총액", format="%.2f"),
            "세액": st.column_config.NumberColumn("세액", format="%.2f"),
            "확신도": st.column_config.ProgressColumn("확신도", min_value=0.0,
                                                   max_value=1.0, format="%.2f"),
            "통화": st.column_config.SelectboxColumn("통화", options=CURRENCIES),
            "계정과목": st.column_config.SelectboxColumn("계정과목",
                                                     options=ACCOUNT_CATEGORIES),
            "날짜": st.column_config.TextColumn("날짜", help="YYYY-MM-DD"),
        },
        disabled=READONLY,   # 기계가 기록한 칸은 수정 금지
    )

    d1, d2 = st.columns([1, 4])
    with d1:
        st.download_button(
            "⬇️ CSV 다운로드",
            data=df_to_csv_bytes(edited),
            file_name=f"receipts_{datetime.now():%Y%m%d_%H%M}.csv",
            mime="text/csv",
            type="primary",
            use_container_width=True,
        )
    with d2:
        st.caption("엑셀에서 한글이 깨지지 않도록 UTF-8 BOM으로 저장됩니다. "
                   "표에서 고친 내용이 그대로 반영됩니다.")

    with st.expander("🔍 원본 이미지 / AI 응답 원문 보기 (디버깅용)"):
        results = st.session_state.results
        labels = [f"{r.source_file} (p{r.page})" for r in results]
        if labels:
            pick = st.selectbox("확인할 파일", range(len(labels)),
                                format_func=lambda i: labels[i])
            r = results[pick]
            left, right = st.columns([1, 1])
            img = st.session_state.get("images", {}).get(
                f"{r.source_file}#p{r.page}")
            if img is not None:
                left.image(img, caption=labels[pick], use_container_width=True)
            right.code(r.raw_text or "(원문 없음)", language="json")
            right.caption(f"엔진 {r.provider}:{r.model} · {r.elapsed_sec:.2f}초")

elif df is not None:
    st.warning("추출된 결과가 없습니다.")
