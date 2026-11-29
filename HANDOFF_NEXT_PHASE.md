# HSK 3.0 (2025) 중국어 학습 PWA 확장 작업 인수인계서 (Handoff Guide)

> **기준 저장소:** `git@github.com:FortyTwoJaeclee/Chinese-language-app.git`  
> **기준 브랜치 / 커밋:** `main` @ `26fcbd5`  
> **목적:** 다른 컴퓨터에서 현재 GitHub 저장소를 clone하여 **전체 9,574자(획순 SVG 100%) + HSK 3.0 공식 어휘 10,940개 + 19,042개 100% MP3 음성 + 전량 한국어 현지화**까지 중단 없이 이어서 완료하기 위한 작업 명세 및 실행 프롬프트.

---

## 1. 현재 GitHub 저장소 작업 현황 (`26fcbd5` 기준)

### 완료되어 GitHub에 반영된 항목
1. **HSK 1~6급 단일 한자 1,940자 한국어 현지화 및 검증 완료 (`verify_master.py` 0 errors)**
   - `pwa/data/hsk_level_1.json` (246자, 0.90 MB, `is_handwritten=95`)
   - `pwa/data/hsk_level_2.json` (125자, 0.52 MB, `is_handwritten=5`)
   - `pwa/data/hsk_level_3.json` (284자, 1.18 MB, `is_handwritten=150`)
   - `pwa/data/hsk_level_4.json` (441자, 1.87 MB, `is_handwritten=150`)
   - `pwa/data/hsk_level_5.json` (431자, 1.91 MB, `is_handwritten=150`)
   - `pwa/data/hsk_level_6.json` (413자, 1.88 MB, `is_handwritten=150`)
   - `svg_missing=0`, `has_1_to_n_traditional=280`, `is_polyphone=271`, `TODO` 0건.
2. **HSK 1~6급 1,940자 100% 표준 중국어 MP3 탑재 완료**
   - `pwa/audio/cmn-{한자}.mp3` (1,940개, 12.31 MB: 원어민 1,178개 + `edge-tts` `zh-CN-XiaoxiaoNeural` 762개)
   - `pwa/audio/index.json` (1,940자 인덱스)
3. **PWA 핵심 기능 및 자동 배포 파이프라인 (`verify_pwa.py` 0 errors)**
   - `pwa/index.html`: 급수별 JSON 지연 로딩, 1순위 원어민/TTS MP3 재생, 2순위 `zh-CN`/`zh` 음성 명시 선택(`ko-KR` 폴백 차단), 런타임 `scale(1, -1)` 0건.
   - `pwa/sw.js`: `CACHE_NAME = 'hsk30-hanzi-pwa-v5'`
   - `.github/workflows/deploy-pwa.yml`: `main` 푸시 시 `verify_pwa.py` 검증 후 GitHub Pages 자동 배포.
4. **파이프라인 스크립트 정비 완료**
   - `scripts/fetch_sources.py`: 4대 원천 오픈소스 다운로드
   - `scripts/etl_pipeline.py`: `New HSK (2025)` SSOT 로더, 좌표 사전 정규화(`y_norm = 900 - y_raw`), `--levels`, `--minify`, `--export-batches`, `--ko-loc`
   - `scripts/merge_ko_batches.py`: 50자 배치 병합기
   - `scripts/generate_missing_audio.py`: 누락 MP3 자동 생성 (`edge-tts`) + `pwa/audio/index.json` 재생성
   - `scripts/build_pdf.py`: Playwright 또는 시스템 `chromium-browser` 자동 폴백 PDF 생성
   - `scripts/verify_master.py`, `scripts/verify_pwa.py`
   - `.gitignore`: `raw_data/`, `dist/`, `batches/`, `.venv/`, `__pycache__/`, `*.pyc`, `inspect.txt` 차단.

### Git에 포함되지 않아 새 컴퓨터에서 복구해야 하는 항목
- `raw_data/`: `.gitignore` 제외 대상 → 새 컴퓨터에서 `python3 scripts/fetch_sources.py` 1회 실행으로 100% 복원.
- `dist/`, `batches/`: `.gitignore` 제외 대상 → 이미 완료된 HSK 1~6급 한국어 번역 데이터는 Git에 추적 중인 `pwa/data/hsk_level_{1..6}.json`에서 그대로 역추출해 재사용(절대 재번역 금지).

---

## 2. 확정된 요구사항 및 절대 위반 금지 원칙 (Guardrails)

1. **SSOT 고정:** HSK 급수(1~9급) 및 필기 지정(`is_handwritten`) 판별은 반드시 `raw_data/HSK-3.0/New HSK (2025)/`만 사용 (`New HSK (2021)` 및 `drkameleon` `level` 태그 금지).
2. **좌표 사전 정규화 유지:** `Make Me a Hanzi`의 `strokes`·`medians`는 Python ETL 시점에 `y_norm = 900 - y_raw`(top-left `0..1024`)로 변환해 저장. 렌더러(`pwa/index.html`, `scripts/build_pdf.py`)에 런타임 `scale(1, -1)` 절대 금지.
3. **한국어 번역 원칙 (사용자 확정):**
   - **현대 중국어(보통화) 실제 의미 기준**으로 한국어 뜻풀이(`modern_meanings_ko`, `meaning_ko`)를 작성.
   - 한국 한자 훈음(`hun_eum_ko`)은 보조 정보로 병기(기존 HSK 1~6급과 동일).
   - **간소화 금지 — 전량 한국어화:** HSK 7~9급(1,148자), 비HSK 확장 간체(4,384자), 번체 전용(2,102자), HSK 공식 어휘(10,940개) 모두 `TODO`나 영문 원문 잔존 없이 100% 한국어화.
   - **번체 전용 2,102자:** 별도 탭/카테고리로 분리하며, 대응 간체자의 현대 중국어 뜻·병음을 계승하되 **각 번체자 고유의 `Unihan kHangul` 훈음 및 1:N 구분 설명을 유지**.
4. **1:N 번체자 및 다음자 보존:** `Unihan_Variants.txt` + `Unihan_Readings.txt` 조인 유지.
5. **Git 오염 방지:** `raw_data/`, `dist/`, `batches/`, `.venv/`, `__pycache__/`, `inspect.txt`는 절대 `git add` 금지.

---

## 3. 추가 작업 전체 규모 (정확한 원천 집계)

| 구분 | 대상 항목 수 | 현재 상태 | 추가 작업량 | 비고 |
| --- | ---: | --- | ---: | --- |
| HSK 1~6급 단일 한자 | 1,940자 | **완료** | 0자 | `pwa/data/hsk_level_{1..6}.json` 재사용 |
| HSK 7~9급 단일 한자 | 1,148자 | 미착수 | **1,148자** | `HSK_Level_7-9_hanzi.txt`, `is_handwritten=500`, 50자×23배치 |
| 비HSK 확장 간체/공용자 | 4,384자 | 미착수 | **4,384자** | `Make Me a Hanzi` 중 HSK 외 간체/공용자, 50자×88배치 |
| 번체 전용자 (별도 탭) | 2,102자 | 미착수 | **2,102자** | `Make Me a Hanzi` 중 `kSimplifiedVariant != self`, 50자×43배치 |
| **단일 한자 소계 (SVG 100%)** | **9,574자** | 1,940자 완료 | **7,634자** | `svg_missing=0` 보장 |
| HSK 1~9급 공식 어휘 | 10,940개 | 미착수 | **10,940개** | 단음절 1,472 + 복합어 9,468 (`HSK_Level_*_words.txt`) |
| **총 학습 항목 (합집합)** | **19,042개** | 1,940개 완료 | **17,102개** | 단일 9,574 + 복합어 9,468 |
| **MP3 음원 (100% 통일)** | **19,042개** | 1,940개 탑재 | **17,102개 확보** | 원어민 MP3 복사 **9,707개** + `edge-tts` 신규 생성 **7,395개** |

- **예상 최종 `pwa/` 용량:** JSON 약 48~55 MB + MP3 약 140~150 MB = **총 약 190~205 MB** (GitHub Pages 한도 1 GB, 단일 파일 100 MB 이내).

---

## 4. 단계별 작업 처리 시퀀스 (Phase 0 ~ Phase 7)

### Phase 0: 새 컴퓨터 환경 세팅
```bash
git clone git@github.com:FortyTwoJaeclee/Chinese-language-app.git
cd Chinese-language-app
python3 scripts/fetch_sources.py
pip3 install --user edge-tts
```
- `raw_data/` 4종(`HSK-3.0`, `drkameleon`, `makemeahanzi`, `unihan`) 존재 확인.
- `pwa/data/hsk_level_{1..6}.json`에서 기존 1,940자 한국어 현지화 딕셔너리를 `dist/ko_loc_level1..6.json`으로 역추출하는 보조 유틸 실행(재번역 방지 및 번체 전용자 뜻 계승용).

### Phase 1: 스키마·ETL·청크 분할 설계 및 원천 추출
1. **단일 한자 JSON 분할 구조 (`pwa/data/`, 파일당 2~3 MB 이하 유지):**
   - `hsk_level_1.json` ~ `hsk_level_6.json` (기존 유지, 총 1,940자)
   - `hsk_level_7_9_part1.json` ~ `part3.json` (1,148자, 약 400자씩 분할)
   - `ext_simp_part01.json` ~ `part09.json` (비HSK 확장 간체 4,384자, 500자씩 분할)
   - `trad_only_part01.json` ~ `part05.json` (번체 전용 2,102자, 500자씩 분할, `category: "traditional_only"`, `simplified_ref: ["..."]` 필드 포함)
   - `pwa/data/catalog.json`: 모든 한자 청크 파일 경로, 카테고리, 글자 수, 필기 건수 메타 인덱스.
2. **HSK 공식 어휘 JSON 분할 구조 (`pwa/words/`):**
   - `words_level_1.json` ~ `words_level_6.json`, `words_level_7_9.json` (총 10,940개 고유 어휘)
   - 각 어휘 레코드: `id`, `word`, `trad_word`, `pinyin`, `pinyin_numeric`, `hsk_level`, `pos`, `meanings_ko`, `usage_note_ko`, `chars`(구성 단일 한자 배열 — 클릭 시 해당 한자 획순 연습 화면으로 점프 연동), `audio`(MP3 존재 여부).
   - 원천 메타데이터 조인: `raw_data/HSK-3.0/New HSK (2025)/Anki xiehanzi/HSK_Level_*.txt` + `raw_data/HSK-3.0/Scripts and data/all_cedict.json` + `raw_data/drkameleon/complete.json`.
3. `scripts/etl_pipeline.py` 및 `scripts/verify_master.py` 확장 (카테고리 필드, 번체 전용자 `simplified_ref`, 어휘 검증 스크립트 `scripts/verify_words.py` 추가).

### Phase 2: HSK 7~9급 단일 한자 (1,148자) 한국어 현지화
- `batches/level7_9/`에 50자 단위 23개 배치 생성.
- `run_workflow` 병렬 배치 에이전트로 100% 한국어 현지화 (`readings`, `traditional_variants`, `examples`, `has_meaning_divergence_ko_zh`) → `dist/ko_loc_level7_9.json` 병합 → `pwa/data/hsk_level_7_9_part*.json` 생성 → `verify_master.py` **0 errors** 확인.

### Phase 3: 비HSK 확장 간체/공용자 (4,384자) 한국어 현지화
- `batches/ext_simp/`에 50자 단위 88개 배치 생성 (참고 힌트: `makemeahanzi/dictionary.txt`, `Unihan_Readings.txt` `kHangul`·`kDefinition`, `all_cedict.json`, `drkameleon`).
- `run_workflow` 병렬 배치 에이전트(단계별 10~15배치 청크 단위 phase 구성, 이미 완료된 valid `loc_*.json`은 자동 스킵하여 재개 가능하도록 구현)로 전량 한국어 현지화 → `dist/ko_loc_ext_simp.json` 병합 → `pwa/data/ext_simp_part*.json` 생성 → `verify_master.py` **0 errors** 확인.
- **희귀자 예문 보강 규칙:** `drkameleon`에 2자 이상 복합어가 없는 희귀자도 `all_cedict.json`에서 해당 글자가 포함된 실제 숙어/지명/어휘를 우선 추출하고, 여전히 없으면 실제 중국어 용례(고어·성어·인명/지명 용례)를 한국어 뜻과 함께 작성해 스키마(`examples` 1~4건, `TODO` 0건)를 충족.

### Phase 4: 번체 전용자 (2,102자) 한국어 현지화
- `Unihan_Variants.txt`의 `kSimplifiedVariant`로 대응 간체자(HSK 1~9급 + 확장 간체 7,472자에서 이미 현지화된 데이터)를 자동 매핑해 배치 입력 힌트에 첨부.
- `batches/trad_only/`에 50자 단위 43개 배치 생성.
- 각 번체자마다:
  - 대응 간체자의 현대 중국어 뜻·병음을 계승하되 해당 번체자에 특화된 용법/병음만 정제(1:N 분기 예: `發`→`fā` 발생/발송 vs `髮`→`fà` 머리카락).
  - 해당 번체자 고유의 `Unihan kHangul` 훈음(`hun_eum_ko`)과 `distinction_note_ko`(대응 간체자와의 관계 및 1:N 구분 설명) 작성.
- `dist/ko_loc_trad_only.json` 병합 → `pwa/data/trad_only_part*.json` 생성 → `verify_master.py` **0 errors** 확인.

### Phase 5: HSK 1~9급 공식 어휘 (10,940개) 한국어 현지화
- `batches/words/`에 100단어 단위 110개 배치 생성 (원천 힌트: Anki 2025 품사·병음·영문 뜻 + CC-CEDICT + `drkameleon`).
- `run_workflow`로 100% 현대 중국어 기준 한국어 뜻풀이(`meanings_ko`) 및 간결한 용법 메모 작성 (재개 가능 설계).
- `pwa/words/words_level_{1..6,7_9}.json` 생성 및 `scripts/verify_words.py` **0 errors** 확인 (중복 0, `TODO` 0, 빈 뜻 0).

### Phase 6: 19,042개 전체 표준 중국어 MP3 음원 구축
1. `raw_data/HSK-3.0/New HSK (2025)/Audio/cmn-*.mp3`에서 19,042개 합집합에 매칭되는 원어민 MP3 중 `pwa/audio/`에 없는 파일(~9,707개)을 일괄 복사.
2. `scripts/generate_missing_audio.py`를 확장해 `pwa/data/*.json` + `pwa/words/*.json` 전체 19,042개 항목 기준으로 누락된 **7,395개** MP3를 `edge-tts`(`zh-CN-XiaoxiaoNeural`, `rate="-10%"`, 동시성 8, 재시도 + 기존 완료 파일 자동 스킵)로 생성.
3. `pwa/audio/index.json` 재생성 후 커버리지 **19,042 / 19,042 (100%, 500 bytes 미만 손상 파일 0건)** 검증.

### Phase 7: PWA UI 확장, 전체 검증 및 GitHub 푸시
1. **`pwa/index.html` 확장 (런타임 `scale(1, -1)` 0건 유지):**
   - 상단/사이드바 카테고리 탭 추가:
     1. **HSK 한자 (1~9급, 3,088자)** — 급수별 드롭다운 (`1급`~`6급`, `7-9급`)
     2. **확장 간체자 (4,384자)** — 파트별 청크 선택 + 한자/병음/뜻 검색 필터
     3. **번체 전용 (2,102자)** — 별도 탭 분리, 대응 간체자 링크 및 고유 훈음/구분 설명 표시
     4. **HSK 공식 어휘 (1~9급, 10,940개)** — 어휘 카드(간체·번체·병음·품사·한국어 뜻·원어민 MP3 재생) + 구성 한자 클릭 시 획순 쓰기 보드로 즉시 이동
   - 지연 로딩(Lazy fetch): 초기 진입은 여전히 `hsk_level_1.json`(0.90 MB)만 즉시 로드하고, 선택한 탭/급수/청크만 온디맨드 fetch + 메모리/SW 캐싱.
2. **`pwa/sw.js`:** `CACHE_NAME = 'hsk30-hanzi-pwa-v6'`, `ASSETS`에는 코어 파일 + `catalog.json` + `hsk_level_1.json` + `audio/index.json`만 사전 캐시(나머지 청크와 MP3는 `fetch` 핸들러가 사용 시 자동 캐싱).
3. **`scripts/verify_pwa.py` 갱신 및 실행:** 모든 청크 JSON, 어휘 JSON, `catalog.json`, `audio/index.json`, `sw.js`, `index.html` 검증 **0 errors**.
4. **Git 커밋 및 푸시 전략 (약 1.7만 개 파일 업로드 안정화):**
   - 단일 커밋에 17,000개 바이너리를 몰아넣으면 SSH/HTTPS 타임아웃이 날 수 있으므로 논리적 단위(예: ① 데이터/스크립트/UI 커밋 → ② 오디오 배치별 2~3회 분할 커밋)로 나눠 `git push origin main` 수행.
   - 필요 시 `git config http.postBuffer 524288000` 설정.

---

## 5. 다른 컴퓨터에서 에이전트에게 바로 붙여넣을 실행 프롬프트

아래 블록 전체를 새 컴퓨터의 Antigravity(가급적 `/goal` 커맨드와 함께)에 그대로 붙여넣어 실행하세요.

```text
현재 워크스페이스는 GitHub 저장소 `FortyTwoJaeclee/Chinese-language-app` (`main` @ `26fcbd5` 이후)을 clone한 HSK 3.0 (2025) 중국어 간체자 학습 PWA 프로젝트다.
먼저 프로젝트 루트의 `HANDOFF_NEXT_PHASE.md`를 읽고, 거기에 정리된 현재 현황·가드레일·Phase 0~7 시퀀스를 정확히 따라 전체 확장 작업을 완료하고 GitHub `origin/main`에 푸시하라.

## 핵심 목표 요약
1. **환경 복구 (Phase 0):**
   - `raw_data/`가 없으면 `python3 scripts/fetch_sources.py`로 4대 원천 데이터(`HSK-3.0`, `drkameleon`, `makemeahanzi`, `unihan`)를 내려받아라.
   - `edge-tts` 설치 여부를 확인하고 없으면 설치하라.
   - 이미 완료·검증된 `pwa/data/hsk_level_{1..6}.json` (1,940자)은 재번역하지 말고 재사용하라.

2. **단일 한자 9,574자(획순 SVG 100%) + HSK 1~9급 공식 어휘 10,940개 전량 한국어화 (Phase 1~5):**
   - 추가 대상 단일 한자: HSK 7~9급 **1,148자** + 비HSK 확장 간체/공용 **4,384자** + 번체 전용 **2,102자** (총 9,574자, `svg_missing=0`).
   - 추가 대상 어휘: HSK 1~9급 공식 어휘 고유 **10,940개** (`New HSK (2025)/HSK Words/`).
   - **번역 원칙:**
     - 한국 한자어가 아닌 **현대 중국어(보통화) 실제 의미 기준**으로 한국어 뜻풀이를 작성하고, 한국 한자 훈음(`hun_eum_ko`)은 보조 정보로 병기(기존 1~6급 방식 유지).
     - **간소화 없이 전량 한국어화** (`TODO` 0건, 영문 원문 방치 금지).
     - **번체 전용 2,102자**는 별도 카테고리(`traditional_only`)로 분리하되, 대응 간체자의 현대 중국어 뜻·병음을 계승하면서 각 번체자 고유의 `Unihan kHangul` 훈음과 1:N 구분 설명(`distinction_note_ko`)을 정확히 유지.
   - 대규모 배치 작업은 `run_workflow`로 병렬 처리하되, 이미 완료된 유효 `loc_*.json`은 자동 스킵되도록 재개 가능(resumable)하게 구현하라.
   - 모든 한자 청크 JSON은 파일당 2~3 MB 이하로 분할하고 `verify_master.py` **0 errors**, 모든 어휘 JSON은 `verify_words.py` **0 errors**를 통과시켜라.

3. **전체 19,042개 학습 항목 100% 표준 중국어 MP3 통일 (Phase 6):**
   - `raw_data/HSK-3.0/New HSK (2025)/Audio/`의 원어민 MP3 중 미복사분(~9,707개)을 `pwa/audio/`로 복사.
   - 나머지 누락 항목(**7,395개**)은 `scripts/generate_missing_audio.py`를 확장해 `edge-tts`(`zh-CN-XiaoxiaoNeural`, `rate="-10%"`)로 생성.
   - `pwa/audio/index.json`을 갱신하고 **19,042 / 19,042 (100%, 손상 파일 0건)** 커버리지를 검증하라.

4. **PWA UI 확장, 자동 검증 및 GitHub 푸시 (Phase 7):**
   - `pwa/index.html`에 4개 카테고리 탭(`HSK 한자 1~9급`, `확장 간체자`, `번체 전용`, `HSK 공식 어휘`)과 한자/병음/뜻 검색, 어휘→구성 한자 획순 보드 점프 연동, 지연 로딩을 구현하라. (런타임 `scale(1, -1)` 절대 금지, 1순위 MP3 + 2순위 `zh-CN` 명시 TTS 유지)
   - `pwa/sw.js`의 `CACHE_NAME`을 `hsk30-hanzi-pwa-v6`로 상향하고 `ASSETS`를 실제 코어 파일과 1:1 일치시켜라.
   - `scripts/verify_pwa.py`를 새 구조에 맞게 갱신해 **0 errors**를 확인하라.
   - `.gitignore`로 `raw_data/`, `dist/`, `batches/`, `.venv/`, `__pycache__/`가 제외된 상태를 유지하고, 대용량 MP3 업로드 안정성을 위해 논리 단위(코드/JSON 1회 + MP3 분할 커밋)로 나눠 `origin/main`에 커밋 및 푸시하라.

## 완료 후 보고 항목
1. 카테고리별 최종 한자/어휘 수, `svg_missing`, JSON 분할 파일 수 및 총 용량
2. MP3 최종 커버리지 (`19,042 / 19,042`) 및 `pwa/audio/` 총 용량
3. `verify_master.py`, `verify_words.py`, `verify_pwa.py` 실행 결과 (모두 0 errors)
4. 푸시된 커밋 해시 목록 및 GitHub Pages 배포 반영 확인 사항
```
