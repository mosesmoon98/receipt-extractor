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

**① 25개 파일을 한 번에 추출 → 표에서 직접 수정 → CSV 다운로드**
로컬 AI(`qwen2.5vl:7b`)로 25건 전부 성공, 장당 5.8초. 통화별로 합계가 나뉘고,
첫 칸의 **검산** 표시가 "항목 합계 = 총액"이 맞는지 알려준다.

![결과 표](docs/screenshot_table.png)

**② 검산이 걸리면 어느 숫자가 왜 안 맞는지 보여준다**
(아래는 일부러 오류를 주입한 Mock 엔진으로 실행한 화면)

![검산 경고](docs/screenshot_validation.png)

> 샘플 영수증은 `samples/` 폴더에 들어 있다 (직접 생성한 가짜 데이터 — 실제 회사 데이터 없음).
> 클론한 뒤 **‘샘플 25건으로 체험’** 버튼만 누르면 위 화면이 그대로 재현된다.

---

## 3. 기술 스택 / Stack

| 역할 | 선택 | 왜 이걸 골랐나 |
|---|---|---|
| 화면 | **Streamlit** | 파이썬만으로 업로드·표 수정·다운로드가 전부 됨. `st.data_editor`가 "사람이 고치는" 요구사항에 정확히 맞다 |
| 데이터 형식 | **Pydantic v2** | AI가 돌려준 JSON이 약속과 다르면 앱이 죽기 전에 걸러내고 자동 보정한다 |
| PDF → 이미지 | **PyMuPDF** | 많이 쓰는 `pdf2image`는 **poppler** 외부 프로그램을 따로 설치해야 한다. PyMuPDF는 `pip` 하나로 끝 → Windows에서 설치 장벽 없음 |
| 로컬 AI | **Ollama** + `qwen2.5vl:7b` | 무료, 완전 로컬. 영수증은 개인정보라 외부 전송 없이 처리할 수 있다는 점이 실무적으로 중요. 6단계 모델 비교에서 채택 |
| 클라우드 AI | **Claude API** (자리만) | 정확도 상한선을 보기 위한 비교군 |
| 검산 | **직접 구현** (`validators.py`) | AI의 숫자를 산수로 교차 검증. 모델을 키우지 않고 환각을 잡는 가장 싼 방법 |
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
.\.venv\Scripts\python.exe samples\make_samples.py   # 테스트용 샘플 25건 생성
.\.venv\Scripts\python.exe samples\make_hard.py      # 사진처럼 망가뜨린 버전 (평가용)
```

### 앱 실행

```powershell
.\.venv\Scripts\streamlit.exe run app.py
# 브라우저에서 http://localhost:8501
```

**‘샘플 25건으로 체험’** 버튼을 누르면 바로 동작을 볼 수 있다.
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
ollama pull qwen2.5vl:7b     # 채택 모델 (약 6GB)
ollama pull qwen2.5vl:3b     # 비교용 (선택, 약 3GB)

# 3) .env 수정
#    EXTRACTOR_MODE=ollama
#    OLLAMA_VISION_MODEL=qwen2.5vl:7b
```

---

## 6. 정확도 측정 / Evaluation

"잘 되는 것 같다"가 아니라 **숫자**로 말하기 위한 도구.
`samples/ground_truth.json`의 정답과 추출 결과를 **8개 필드별로** 비교하고,
검산 규칙이 그 오류를 몇 %나 잡아내는지도 함께 보고한다.

```powershell
# 기본(깨끗한) 샘플
.\.venv\Scripts\python.exe eval\eval_extract.py --mode ollama --model qwen2.5vl:7b --save

# 어려운(사진처럼 망가뜨린) 샘플 — 먼저 samples\make_hard.py 실행
.\.venv\Scripts\python.exe eval\eval_extract.py --mode ollama --model qwen2.5vl:3b --dir hard --save

.\.venv\Scripts\python.exe eval\eval_extract.py --mode ollama --repeat 3   # 재현성 확인
.\.venv\Scripts\python.exe eval\compare.py --markdown                      # 엔진 비교표
```

**채점 기준을 필드마다 다르게 둔 이유**

| 필드 | 기준 | 왜 |
|---|---|---|
| 날짜 | `YYYY-MM-DD` 정규화 후 완전일치 | `2025.3.14` / `14 Mar 2025` 는 같은 날이다 |
| 거래처 | 공백·`(주)`·`Inc.` 제거 후 비교 | `스타벅스 역삼점` vs `스타벅스역삼점`을 오답 처리하면 억울하다 |
| 총액·세액 | 오차 1 미만이면 정답 | 소수점 표기 차이를 흡수 |
| 통화·계정과목 | 완전일치 | 정해진 목록에서 고르는 값 |
| 항목 수 | 줄 수 일치 | 품목명 전체 비교는 과도한 기준 |
| 항목 금액 | 항목 금액 **합계**가 오차 1 미만 | 7개 필드만 볼 때 놓쳤던 오류를 잡기 위해 나중에 추가 |

### 왜 샘플을 두 벌 만들었나

처음 측정에서 `qwen2.5vl:7b`가 **10건 전부 정답(100%)** 을 받았다.
100%는 모델이 완벽하다는 뜻이 아니라 **시험이 너무 쉽다**는 뜻이다.
변별력이 없으면 모델을 비교할 수도, 실무 성능을 예측할 수도 없다.

그래서 `samples/make_hard.py` 로 **정답은 그대로 둔 채 이미지만** 실제 촬영 조건으로 망가뜨렸다 —
기울기, 원근 왜곡, 조명 그라데이션, 초점 흐림, 센서 노이즈, JPEG 압축, 해상도 저하.
정답이 같으므로 **easy와 hard의 점수 차이가 곧 모델의 견고함(robustness)** 이다.

| | 기본 샘플 (easy) | 어려운 샘플 (hard) |
|---|---|---|
| 형식 | PNG/PDF, 선명한 합성 이미지 | JPEG 품질 58, 폰으로 찍은 사진 느낌 |
| 예시 | `samples/receipt_01.png` | `samples/hard/receipt_01.jpg` |

샘플은 **25건**으로 늘렸다. 10건일 때는 한 건이 10%p를 움직여 숫자가 불안정했다.
수만 늘리면 같은 함정만 반복 측정되므로, **다양성을 의도적으로 설계**했다 —
통화 5종(KRW/USD/EUR/JPY/GBP), 세금 포함·별도·면세 혼재, 항목 1~5줄,
계정과목 12종 전부 1회 이상 등장, 거래처명에 지점/법인격/영문/일본어 혼용.

### 측정 결과

샘플 25건 × 2난이도. `temperature=0`, **3회 반복 시 모든 필드 편차 ±0%p**(완전히 재현 가능).

| 엔진 | 샘플 | 날짜 | 거래처 | 총액 | 세액 | 통화 | 계정과목 | 항목수 | 항목금액 | **전체** | 완벽일치 | 초/건 | 검산포착 | 오탐 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mock (오류 주입) | easy | 80% | 88% | 76% | 68% | 100% | 92% | 100% | 100% | 88.0% | 32% | 0.30 | 53% | 0 |
| `qwen2.5vl:3b` | easy | 100% | 96% | 100% | 88% | 100% | 64% | 92% | 84% | 90.5% | 48% | 5.62 | 54% | 1 |
| **`qwen2.5vl:7b`** | easy | 100% | 100% | 100% | 100% | 100% | 88% | 100% | 100% | **98.5%** | 88% | 7.13 | 0% | 0 |
| `qwen2.5vl:3b` | **hard** | 100% | 96% | 100% | 56% | 100% | 60% | 88% | 80% | 85.0% | 28% | 5.12 | 56% | 1 |
| **`qwen2.5vl:7b`** | **hard** | 100% | 100% | 100% | 100% | 100% | 84% | 100% | 96% | **97.5%** | 80% | 5.85 | 20% | 0 |

실행 환경: AMD RX 9070 XT(ROCm, gfx1201) + 16GB RAM.
처음엔 AMD라 GPU 가속이 안 될 줄 알았는데, Ollama가 ROCm으로 VRAM 15.8GB를 전부 썼다.
덕분에 3b만 쓰려던 계획을 바꿔 7b까지 비교할 수 있었다.

### 결론 — `qwen2.5vl:7b` 채택

| | 3b | 7b |
|---|---|---|
| 선명한 영수증 | 90.5% | **98.5%** |
| 흐린 영수증 | 85.0% | **97.5%** |
| 완벽일치율 (hard) | 28% | **80%** |
| 세액 (hard) | 56% | **100%** |
| 속도 | 5.12초 | 5.85초 |
| 모델 크기 | 3.2GB | 6.0GB |

**흐린 영수증에서 3b는 세액의 절반을 틀렸다.** 속도 차이는 0.7초.
영수증 처리는 실시간 작업이 아니고, 틀린 값 하나를 사람이 찾아 고치는 비용이 0.7초보다 크다.

---

## 7. 검산 규칙 — AI의 숫자를 산수로 다시 확인

측정에서 **가장 위험한 오류 유형**이 드러났다. 3b가 영수증에 2,400원이라고
**적혀 있는** 세액을 읽지 않고 `총액 ÷ 1.1 = 2,181원`을 **계산해서 만들어냈다.**
숫자가 그럴듯해서 사람이 눈으로 검수해도 못 알아챈다.

그래서 `validators.py`가 추출 결과를 **산수로 교차 검증**한다.
모델을 키우지 않고, 비용 0원, 결과는 항상 같다.

### 설계에서 가장 신경 쓴 것 — 오탐을 만들지 않기

영수증의 세금 표기는 **두 가지**다. 한 쪽만 검사하면 멀쩡한 영수증의 절반에 경고가 뜬다.
경고가 너무 많으면 사람이 전부 무시하게 된다(경고 피로).

```
A) 세금 별도 : 항목 합계 + 세액 = 총액    (24,000 + 2,400 = 26,400)
B) 세금 포함 : 항목 합계     = 총액       (택시비 23,700, 그 안에 부가세 포함)
→ 둘 중 하나라도 맞으면 정상으로 본다
```

실제로 샘플 25건 중 세금 별도가 21건, 세금 포함이 4건이었다.
**정답 25건 전부에 대해 오탐 0건**을 확인하고 규칙을 확정했다.

### 검산 항목

| 검사 | 심각도 | 잡는 것 |
|---|---|---|
| 항목 합계 vs 총액 (두 패턴 허용) | 🔴 error | 지어낸 세액, 금액 칸 오독, 항목 누락 |
| 수량 × 단가 = 금액 | 🟠 warn | 단가/금액 칸 혼동 |
| 세액이 통상 부가세(총액의 1/11)와 다름 | 🔵 info | 세액 오독 (면세는 제외) |
| 총액·날짜·거래처·통화 누락 | 🔴/🟠 | 못 찾은 필드 |
| 미래 날짜 / 10년 초과 | 🟠 warn | 날짜 오독 |
| AI 확신도 < 0.6 | 🔵 info | 검수 우선순위 |

### 검산이 실제로 얼마나 잡았나

| 엔진 | 틀린 건수 | 검산이 잡은 수 | 포착률 | **오탐** |
|---|---|---|---|---|
| `3b` hard | 18 | 10 | 56% | 1 |
| `3b` easy | 13 | 7 | 54% | 1 |
| `7b` hard | 5 | 1 | 20% | 0 |
| `7b` easy | 3 | 0 | 0% | 0 |

**포착률이 낮을수록 나쁜 게 아니다.** 7b가 남긴 오류는 거의 전부 계정과목 분류였고,
분류는 산수로 검증할 수 없다. 반대로 3b처럼 숫자를 틀리는 모델에서는 절반 이상을 잡아낸다.

> 즉 검산은 **"숫자 오류 전용 안전망"** 이다. 무엇을 못 잡는지 아는 것이 무엇을 잡는지 아는 것만큼 중요하다.

---

## 8. 계정과목 — 점수에 내 정답표의 모호함이 섞여 있다

유일하게 100%가 아닌 필드다(7b 84~88%). 그런데 틀린 건들을 열어보니
**모델 실력 문제와 과업 정의 문제가 섞여 있었다.**

| 정답(내가 붙인 라벨) | 7b 추출 | 영수증만 보고 판단 가능한가 |
|---|---|---|
| 접대비 | 식비 | ❌ **불가능** — 거래처 접대인지 직원 회식인지 영수증에 안 적혀 있다 |
| 기타 (명절 과일 선물세트) | 식비 | ❌ 불가능 — 내 라벨 자체가 자의적이다 |
| 소모품비 (청소용품·종량제봉투) | 사무용품비 | △ 경계가 모호 — 회사마다 다르다 |
| 지급수수료 (법인 등기 수수료) | 소프트웨어/구독 | ✅ 가능 — **이건 진짜 모델 오류** |

**네 건 중 명확한 모델 오류는 한 건이다.** 나머지는 영수증 이미지만으로는
사람도 정할 수 없거나, 회사 내부 규칙에 달린 문제다.

그래서 계정과목은 **정확도를 올리는 게 아니라 과업을 다시 정의해야 하는 항목**이다:

1. 회사의 **과거 분류 내역을 예시로 함께 전달**(few-shot) → 그 회사 기준을 따라가게 한다
2. 정답표를 **"영수증만으로 판단 가능"/"불가능"** 으로 나눠 따로 집계한다
3. 판단 불가 항목은 **빈칸 + 사람 선택**이 틀린 값을 채우는 것보다 낫다

---

## 9. 진행 단계

| 단계 | 내용 | 파일 | 상태 |
|---|---|---|---|
| 1 | 표준 데이터 형식 + 값 자동 보정 | `schema.py` | ✅ |
| 2 | 교체 계층 + Mock 엔진 | `extractors/` | ✅ |
| 3 | 가짜 영수증 샘플 10건 + 정답 | `samples/make_samples.py` | ✅ |
| 4 | Streamlit 웹앱 (업로드→표 수정→CSV) | `app.py`, `export.py` | ✅ |
| 5 | 정확도 측정 + 엔진 비교 | `eval/` | ✅ |
| 6 | Ollama 비전 모델 연결 + 모델 비교 후 `qwen2.5vl:7b` 채택 | `extractors/ollama_vlm.py` | ✅ |
| 6+ | 어려운 샘플 생성 — 100%가 나오자 시험 난이도를 올림 | `samples/make_hard.py`, `--dir hard` | ✅ |
| 7 | **검산 규칙** — 항목합+세액=총액 교차 검증 | `validators.py` | ✅ |
| 8 | 프롬프트 개선 (발행처/수신처, 단가/금액 구분) | `extractors/ollama_vlm.py` | ✅ |
| 9 | 샘플 10 → **25건** 확대 (통화 5종·계정과목 12종) | `samples/make_samples.py` | ✅ |
| 10 | Claude API 연결 (`pip install anthropic` + 키만 있으면 동작) | `extractors/claude_api.py` | ✅ |

---

## 10. 한계와 개선 계획 / Limitations

솔직하게 적는다. 아직 검증하지 못한 것과, 알면서 남겨둔 것.

| 한계 | 왜 생기나 | 개선 방향 |
|---|---|---|
| **hard 샘플도 결국 합성 이미지** | 원본이 코드로 그린 그림이다 | 실제로 촬영한 영수증으로 재측정해야 한다. 지금 숫자의 가장 큰 불확실성 |
| 손글씨 영수증 미검증 | 샘플이 전부 인쇄체 | 손글씨 샘플 추가 후 재측정 |
| 25건도 통계적으로 넉넉하지 않다 | 한 건이 4%p를 움직인다 | 공개 데이터셋(SROIE, CORD)으로 100건 이상 |
| 계정과목에 정답표 모호함이 섞여 있다 | 영수증만으로 판단 불가한 항목이 있다 (8장 참고) | 판단 가능/불가를 나눠 집계 + 회사 과거 내역 few-shot |
| 검산은 분류 오류를 못 잡는다 | 산수로 검증할 수 없는 영역 | 확신도 임계값으로 사람 검수를 유도 |
| 장당 5.8초 — 200장이면 20분 | 7b 모델 + 순차 처리 | 야간 일괄 처리, 또는 확신도 낮은 건만 Claude로 라우팅 |
| Claude 모드 실제 호출 미검증 | API 키가 없다 | 키 발급 후 같은 평가 도구로 측정하면 표에 한 줄이 추가된다 |
| 여러 쪽 PDF는 쪽마다 별건 처리 | 한 거래가 여러 쪽에 걸친 경우를 모름 | 같은 파일의 쪽을 묶어 한 건으로 합치는 규칙 |

**다음에 붙이고 싶은 것**: 중복 영수증 탐지, 월별·계정과목별 집계 대시보드,
회계 프로그램(더존·SAP) 양식으로 바로 내보내기.

---

## 11. 폴더 구조

```
receipt-extractor/
├── app.py                     # Streamlit 화면 (엔진 이름을 모른다)
├── schema.py                  # 표준 데이터 형식 + 값 자동 보정
├── fileio.py                  # 이미지/PDF → 페이지 이미지
├── export.py                  # 결과 → 표 → CSV (엑셀 한글깨짐 방지)
├── validators.py              # 산수로 교차 검증 (환각 잡기)
├── extractors/
│   ├── __init__.py            # get_extractor() — .env 한 줄로 엔진 교체
│   ├── base.py                # 공통 약속(인터페이스) + JSON 복구
│   ├── mock.py                # AI 없이 예시 결과
│   ├── ollama_vlm.py          # 로컬 비전 AI
│   └── claude_api.py          # Claude API (자리)
├── samples/
│   ├── make_samples.py        # 가짜 영수증 생성기
│   ├── make_hard.py           # 사진처럼 망가뜨린 버전 생성
│   ├── ground_truth.json      # 정답 (정확도 측정의 기준)
│   ├── receipt_*.png / invoice_*.pdf
│   └── hard/                  # 기울기·흐림·노이즈·JPEG 압축 버전
├── eval/
│   ├── eval_extract.py        # 8개 필드 정확도 + 검산 포착률 (--dir hard)
│   └── compare.py             # 엔진 비교표 (README용 markdown 출력)
├── .env.example               # 설정 견본 (GitHub에 올라감)
└── .env                       # 실제 설정 (.gitignore로 차단)
```

---

## 12. 라이선스

MIT. 샘플 영수증은 전부 이 저장소에서 생성한 가상의 데이터이며 실제 거래와 무관하다.
