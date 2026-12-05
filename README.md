# 🧾 영수증·인보이스 정보 추출기 (Receipt & Invoice Extractor)

> 영수증/인보이스 이미지·PDF를 올리면 **날짜·거래처·총액·세액·통화·항목·계정과목**을 자동으로 뽑아
> 표로 보여주고, 손으로 고친 뒤 CSV로 내려받는 웹앱.
> **AI 엔진은 `.env` 한 줄로 교체**된다 — Mock ↔ 로컬 Ollama ↔ Claude API.

*Upload receipt/invoice images or PDFs, get structured fields in an editable table, export to CSV.
The extraction engine is a swappable adapter — switch between a mock fixture, a local Ollama vision
model, and the Claude API by changing one line in `.env`.*

---

## 1. 해결하려는 문제 / The problem

회계·총무 실무에서 영수증 정리는 **사람이 눈으로 읽고 엑셀에 옮겨 적는 일**이다.
한 장에 1~2분, 월 200장이면 매달 3~6시간이 사라진다. 그리고 숫자를 잘못 옮겨 적는다.

이 프로젝트는 그 과정을 **"AI가 초안을 만들고, 사람은 검수만 하는"** 구조로 바꾼다.
AI가 틀릴 수 있다는 전제를 설계에 넣었다 — 그래서 **표를 직접 고칠 수 있고**,
**AI 자기확신도를 같이 보여주고**, **정확도를 숫자로 측정하는 도구**가 함께 들어 있다.

*Manual receipt entry costs an accounting team hours every month and introduces transcription errors.
This tool makes the AI produce a draft and the human only review it — which is why the table is
editable, the model's own confidence is displayed, and a measurement harness ships with the app.*

---

## 2. 화면 / Screenshots

**① 여러 파일을 한 번에 추출 → 표에서 직접 수정 → CSV 다운로드**

![결과 표](docs/screenshot_table.png)

**② 원본 이미지와 AI 응답 원문을 나란히 확인 (PDF도 그대로 처리)**

![상세 보기](docs/screenshot_detail.png)

> 샘플 영수증은 `samples/` 폴더에 들어 있다 (직접 생성한 가짜 데이터 — 실제 회사 데이터 없음).
> 클론한 뒤 **‘샘플 10건으로 체험’** 버튼만 누르면 위 화면이 그대로 재현된다.

---

## 3. 기술 스택 / Stack

| 역할 | 선택 | 왜 이걸 골랐나 |
|---|---|---|
| 화면 | **Streamlit** | 파이썬만으로 업로드·표 수정·다운로드가 전부 됨. `st.data_editor`가 "사람이 고치는" 요구사항에 정확히 맞다 |
| 데이터 형식 | **Pydantic v2** | AI가 돌려준 JSON이 약속과 다르면 앱이 죽기 전에 걸러내고 자동 보정한다 |
| PDF → 이미지 | **PyMuPDF** | 많이 쓰는 `pdf2image`는 **poppler** 외부 프로그램을 따로 설치해야 한다. PyMuPDF는 `pip` 하나로 끝 → Windows에서 설치 장벽 없음 |
| 로컬 AI | **Ollama** + 비전 모델 | 무료, 완전 로컬. 영수증은 개인정보라 외부 전송 없이 처리할 수 있다는 점이 실무적으로 중요 |
| 클라우드 AI | **Claude API** (자리만) | 정확도 상한선을 보기 위한 비교군 |
| 설정 | **python-dotenv** | 비밀값(API 키)을 코드에서 분리. `.env`는 `.gitignore`로 차단 |

---

## 4. 이 구조를 왜 이렇게 설계했나 (핵심)

```
            app.py  ─── 화면만 담당. 'mock'/'ollama' 라는 단어가 로직에 없다
               │
               │  get_extractor()        ← .env 의 EXTRACTOR_MODE 한 줄을 읽는다
               ▼
        ┌──────────────────────────────┐
        │   BaseExtractor (약속)        │   extract(page) -> ExtractionResult
        └──────────────────────────────┘
          ▲            ▲            ▲
      MockExtractor  Ollama…    Claude…      ← 셋 다 같은 메서드 하나만 제공
               │
               ▼
        schema.py  ─── 결과는 항상 똑같은 모양 (Receipt / ExtractionResult)
               │
               ▼
        export.py  ─── 표 → CSV
```

**교체 계층(Adapter Pattern)을 쓴 이유 3가지**

1. **개발 순서를 뒤집을 수 있다.** Mock으로 화면을 100% 완성한 뒤 AI를 붙였다.
   AI가 느리거나 틀려서 생기는 혼란 없이 UI를 끝낼 수 있었다.
2. **문제를 격리할 수 있다.** 결과가 이상할 때 Mock으로 바꿔보면
   "AI 문제인지 화면 문제인지"가 즉시 갈린다.
3. **공정한 비교가 가능하다.** 입력(이미지)과 채점 기준이 똑같으므로
   Ollama와 Claude의 정확도 차이가 **모델 차이**임을 보장할 수 있다.

> 쉽게 말하면: 콘센트 규격을 먼저 통일해두면 전구든 선풍기든 그냥 꽂힌다.

---

## 5. 실행 방법 / How to run

### 준비 (최초 1회)

```powershell
git clone https://github.com/mosesmoon98/receipt-extractor.git
cd receipt-extractor

python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

Copy-Item .env.example .env          # 설정 파일 생성
.\.venv\Scripts\python.exe samples\make_samples.py   # 테스트용 샘플 10건 생성
```

### 앱 실행

```powershell
.\.venv\Scripts\streamlit.exe run app.py
# 브라우저에서 http://localhost:8501
```

**‘샘플 10건으로 체험’** 버튼을 누르면 바로 동작을 볼 수 있다.
직접 올리려면 `samples/` 폴더의 파일을 여러 개 한 번에 끌어다 놓고 **추출 시작**을 누른다.

### 엔진 바꾸기

`.env` 파일의 **딱 한 줄**:

```ini
EXTRACTOR_MODE=mock      # AI 없이 예시 결과 (무료·즉시)
EXTRACTOR_MODE=ollama    # 내 PC 로컬 비전 AI (무료)
EXTRACTOR_MODE=claude    # Claude API (유료, 7단계 예정)
```

### Ollama 모드 쓰기

```powershell
# 1) Ollama 실행
ollama serve

# 2) 비전 모델 받기 (아래 '모델 선택' 참고)
ollama pull qwen2.5vl:3b

# 3) .env 수정
#    EXTRACTOR_MODE=ollama
#    OLLAMA_VISION_MODEL=qwen2.5vl:3b
```

---

## 6. 정확도 측정 / Evaluation

"잘 되는 것 같다"가 아니라 **숫자**로 말하기 위한 도구.
`samples/ground_truth.json`의 정답과 추출 결과를 **7개 필드별로** 비교한다.

```powershell
.\.venv\Scripts\python.exe eval\eval_extract.py --mode mock --save
.\.venv\Scripts\python.exe eval\eval_extract.py --mode ollama --model qwen2.5vl:3b --save
.\.venv\Scripts\python.exe eval\compare.py --markdown     # 엔진별 비교표
```

**채점 기준을 필드마다 다르게 둔 이유**

| 필드 | 기준 | 왜 |
|---|---|---|
| 날짜 | `YYYY-MM-DD` 정규화 후 완전일치 | `2025.3.14` / `14 Mar 2025` 는 같은 날이다 |
| 거래처 | 공백·`(주)`·`Inc.` 제거 후 비교 | `스타벅스 역삼점` vs `스타벅스역삼점`을 오답 처리하면 억울하다 |
| 총액·세액 | 오차 1 미만이면 정답 | 소수점 표기 차이를 흡수 |
| 통화·계정과목 | 완전일치 | 정해진 목록에서 고르는 값 |
| 항목 수 | 줄 수 일치 | 품목명 전체 비교는 과도한 기준 |

### 측정 결과

| 엔진 | 날짜 | 거래처 | 총액 | 세액 | 통화 | 계정과목 | 항목수 | 전체 | 완벽일치 | 초/건 |
|---|---|---|---|---|---|---|---|---|---|---|
| mock (오류율 25%) | 90% | 100% | 80% | 50% | 100% | 90% | 100% | 87.1% | 30% | 0.30 |
| ollama (qwen2.5vl:3b) | — | — | — | — | — | — | — | — | — | — |
| claude | — | — | — | — | — | — | — | — | — | — |

> Mock 수치는 **"일부러 25% 오류를 주입한 가짜 엔진"**의 결과다 — 모델 성능이 아니라
> **채점 도구가 오답을 제대로 잡아내는지 검증한 값**이다.
> 실제 AI 수치는 6단계(Ollama) 진행 후 채운다.

---

## 7. 진행 단계

| 단계 | 내용 | 파일 | 상태 |
|---|---|---|---|
| 1 | 표준 데이터 형식 + 값 자동 보정 | `schema.py` | ✅ |
| 2 | 교체 계층 + Mock 엔진 | `extractors/` | ✅ |
| 3 | 가짜 영수증 샘플 10건 + 정답 | `samples/make_samples.py` | ✅ |
| 4 | Streamlit 웹앱 (업로드→표 수정→CSV) | `app.py`, `export.py` | ✅ |
| 5 | 정확도 측정 + 엔진 비교 | `eval/` | ✅ |
| 6 | Ollama 비전 모델 연결 | `extractors/ollama_vlm.py` | 🔜 |
| 7 | Claude API 연결 | `extractors/claude_api.py` | 🔜 자리만 |

---

## 8. 한계와 개선 계획 / Limitations

| 한계 | 왜 생기나 | 개선 방향 |
|---|---|---|
| 손글씨·구겨진 영수증에 약함 | 비전 모델은 선명한 인쇄체에 최적화 | 전처리(기울기 보정·이진화) 추가 |
| 숫자를 지어낼 수 있음(환각) | 생성 모델의 근본 특성 | `total = 항목합 + 세액` **검산 규칙**을 넣어 불일치 시 경고 표시 |
| 샘플 10건은 통계적으로 적음 | 직접 만든 데이터라 양이 제한됨 | 공개 영수증 데이터셋(SROIE, CORD)으로 50~100건 확대 |
| 샘플이 "깨끗해서" 실제보다 쉬움 | 합성 이미지의 한계 | 노이즈·회전·그림자를 입힌 버전 추가 |
| 계정과목 분류는 회사마다 다름 | 12개 고정 목록 | 회사 계정과목표를 `.env`로 주입, 또는 과거 분류 내역을 few-shot 예시로 제공 |
| 로컬 모델은 느림 (CPU 기준 장당 수십 초) | AMD GPU라 가속 제한 | 이미지 축소·배치 처리, 또는 정확도가 중요한 건만 Claude로 라우팅 |

**다음에 붙이고 싶은 것**: 중복 영수증 탐지, 월별 집계 대시보드,
회계 프로그램(더존·SAP) 양식으로 바로 내보내기.

---

## 9. 폴더 구조

```
receipt-extractor/
├── app.py                     # Streamlit 화면 (엔진 이름을 모른다)
├── schema.py                  # 표준 데이터 형식 + 값 자동 보정
├── fileio.py                  # 이미지/PDF → 페이지 이미지
├── export.py                  # 결과 → 표 → CSV (엑셀 한글깨짐 방지)
├── extractors/
│   ├── __init__.py            # get_extractor() — .env 한 줄로 엔진 교체
│   ├── base.py                # 공통 약속(인터페이스) + JSON 복구
│   ├── mock.py                # AI 없이 예시 결과
│   ├── ollama_vlm.py          # 로컬 비전 AI
│   └── claude_api.py          # Claude API (자리)
├── samples/
│   ├── make_samples.py        # 가짜 영수증 생성기
│   ├── ground_truth.json      # 정답 (정확도 측정의 기준)
│   └── receipt_*.png / invoice_*.pdf
├── eval/
│   ├── eval_extract.py        # 필드별 정확도 측정
│   └── compare.py             # 엔진 비교표 (README용 markdown 출력)
├── .env.example               # 설정 견본 (GitHub에 올라감)
└── .env                       # 실제 설정 (.gitignore로 차단)
```

---

## 10. 라이선스

MIT. 샘플 영수증은 전부 이 저장소에서 생성한 가상의 데이터이며 실제 거래와 무관하다.
