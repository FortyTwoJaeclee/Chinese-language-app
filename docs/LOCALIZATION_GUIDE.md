# 한국어 현지화 작성 및 검증 가이드

본 문서는 HSK 3.0 (2025) 중국어 학습 PWA의 단일 한자 7,634자(HSK 7~9급 1,148자, 비HSK 확장 간체자 4,384자, 번체 전용자 2,102자)와 공식 어휘 10,940개의 한국어 현지화 규칙과 자동 검증 기준을 정의합니다. 모든 배치 입력 파일(`batches/<set>/in_NNN.json`)의 `instructions_ref` 필드가 본 문서를 참조합니다.

## 1. 핵심 번역 원칙

- **현대 중국어(보통화) 실제 의미 기준**: 모든 뜻풀이(`modern_meanings_ko`, `meaning_ko`, `meanings_ko`)는 한국 한자어의 어감이 아니라 현대 중국어(보통화)에서 실제로 사용하는 의미를 기준으로 작성합니다. 한국 한자어와 의미가 어긋나는 경우(예: 走 `걷다`, 便宜 `싸다`) `has_meaning_divergence_ko_zh`를 `true`로 설정합니다.
- **한국 한자 훈음 병기**: 한국 한자 훈음(`hun_eum_ko`)은 현대 중국어 뜻풀이의 대체가 아니라 보조 정보로 별도 필드에 기록합니다.
- **전량 한국어화**: 모든 대상 항목에 `TODO` 문자열이나 번역되지 않은 영문 원문을 남기지 않습니다.
- **기존 1~6급 보존**: Git 커밋 `93b7d07` 기준 HSK 1~6급 1,940자의 한국어 번역 데이터는 재번역하지 않고 `scripts/extract_existing_ko.py`로 역추출하여 그대로 재사용합니다.

## 2. 자동 검증 규칙 (`ko_rules`)

`scripts/lib/ko_rules.py`와 `scripts/lib/loc_validate.py`는 아래 기준 중 하나라도 위반하면 오류(ERROR)로 처리하여 병합을 차단합니다.

### 뜻풀이 (`GLOSS`: `modern_meanings_ko[]`, `meaning_ko`, `meanings_ko[]`)

- 빈 문자열을 허용하지 않으며 길이는 **60자 이하**로 제한합니다.
- `TODO` 문자열을 포함할 수 없습니다.
- 괄호 주석 `\([^)]*\)`, `（[^）]*）` 및 대문자 약어 `\b[A-Z]{2,6}\b`(예: `SNS`, `IT`)를 제거한 뒤에도 3글자 이상의 영문 문자열 `[A-Za-z]{3,}`이 남아 있으면 오류로 판정합니다.
- 반드시 한글 음절을 1자 이상 포함해야 합니다. 단, 순수 숫자·기호 표기 `^[0-9０-９.,~%·\-\s()]+$`(예: `8`, `100`)는 예외로 허용합니다.

### 용법·구분 메모 (`NOTE`: `usage_note_ko`, `distinction_note_ko`)

- 허용 값은 `null` 또는 **200자 이하**의 한글 포함 문자열입니다.
- `TODO` 문자열을 포함할 수 없습니다.
- 번체 전용(`traditional_only`) 항목의 `distinction_note_ko`는 `null`을 허용하지 않습니다.

### 훈음 (`HUN`: `hun_eum_ko`)

- 한글 음절을 1자 이상 포함해야 하며 길이는 **60자 이하**로 제한합니다.
- `TODO` 문자열을 포함할 수 없습니다.
- 기본 표기 형식은 `뜻 음`(예: `사랑 애`, `터럭 발`)으로 작성합니다.
- `unihan_khangul`이 비어 있지 않은데 해당 독음이 `hun_eum_ko`에 전혀 나타나지 않으면 경고(WARN)를 출력합니다.

### 품사 열거형 (`POS`)

허용되는 품사 코드는 다음 16종으로 고정합니다.

- `n`(명사), `v`(동사), `adj`(형용사), `adv`(부사), `mw`(양사), `num`(수사), `pron`(대명사), `prep`(개사), `conj`(접속사), `part`(조사), `aux`(조동사), `intj`(감탄사), `onom`(의성어), `pref`(접두사), `suf`(접미사), `phr`(구)

## 3. 카테고리별 세부 작성 규칙

### HSK 7~9급 및 비HSK 확장 간체자 (`level7_9`, `ext_simp`)

- `readings`: 1개 이상 6개 이하로 작성합니다. 각 항목은 `pinyin`(성조 부호 포함), `pinyin_numeric`(정규식 `^[a-z]+[1-5]$`, `ü`는 `v`로 치환), `modern_meanings_ko`(1~8개 `GLOSS`), `pos`(허용 `POS` 배열), `usage_note_ko`(`NOTE` 또는 `null`)를 포함합니다.
- `traditional_variants`: 입력 파일의 `traditional_candidates` 집합과 키가 정확히 일치해야 합니다. 각 키의 값은 `{ "hun_eum_ko": HUN, "distinction_note_ko": NOTE|null }` 형식입니다.
- `examples`: 1개 이상 4개 이하로 작성합니다. 모든 예문의 `word` 필드에는 표제 한자(`char`)가 포함되어야 하며, `word` 안에 번체 전용자(`traditional_only`)가 들어가면 아래 공용 표기 규칙에 따라 실제 어휘와 번체 표기 쌍을 대조합니다.
- **희귀자 예문 보강**: `examples_hint`의 우선순위는 `drkameleon` → `CC-CEDICT`입니다. 힌트가 비어 있는 희귀자(`examples_source: "none"`)라도 고어·성어·지명·인명 등 실제 중국어 용례를 1건 이상 작성하여 빈 배열을 방지합니다.
- **부수 전용 기호 9자**: `⺀`, `⺈`, `⺊`, `⺌`, `⺍`, `⺗`, `⺮`, `⺳`, `⺼`는 `radical_equivalent` 힌트(예: `⺀` → `冫`, `⺼` → `肉`)를 기준으로 병음·뜻·용례를 작성합니다.

### 번체 전용자 (`trad_only`, 2,102자)

- 작업 선행 조건: `level7_9`와 `ext_simp` 병합이 완료된 뒤 `inherited` 힌트가 주입된 입력 배치로 작업합니다.
- **의미 계승 및 축소**: `inherited`에 포함된 대응 간체자의 현대 중국어 뜻풀이·병음을 계승하되, 해당 번체자에 해당하는 용법과 독음만 남기고 나머지는 제거합니다. 예를 들어 간체자 `发`에서 분기된 `髮`은 `fà`(머리카락) 뜻만 유지하고 `fā`(발생·발송) 뜻은 제외합니다.
- **독음 대조** — 작성자는 `readings`를 대응 간체자 독음, `Unihan kMandarin`, CC-CEDICT 및 Make Me a Hanzi 후보와 비교합니다. 병음 문자열이 스키마 검사를 통과해도 해당 뜻의 독음까지 일치하는지 확인합니다.
- **필수 고유 필드**: `traditional_variants`는 반드시 빈 객체 `{}`로 두고, 최상위에 `hun_eum_ko`(해당 번체자 고유 `kHangul` 기반 훈음)와 `distinction_note_ko`(대응 간체자와의 관계 및 1:N 분기 설명, `null` 불가)를 작성합니다.
- **예문 규칙** — 번체 표기에는 표제자가 들어가야 합니다. 간체 표기에는 실제 간체 어휘를 씁니다. 예를 들어 髮에는 头发 / 頭髮을 씁니다. 瑙처럼 간체 어휘에서도 같은 자형을 쓰는 경우에는 고정된 CC-CEDICT에 실린 정확한 표기 쌍(玛瑙 / 瑪瑙)을 허용합니다. 부수명 幺, 수레 부품 车軎, 샘을 가리키는 瀵泉도 출처에서 확인한 표기만 허용합니다. [공용 표기 목록](../scripts/lib/cedict_shared_spellings.json) · [대만 교육부 부수표](https://dict.mini.moe.edu.tw/SearchIndex/RadicalsTable) · [고궁박물원 수레 부품](https://www.dpm.org.cn/collection/bronze/233246.html) · [산시성 지방지](https://dfz.shaanxi.gov.cn/zslm/fzzlk/xbsxsxz/xbsxz/wns_16202/201405/P020240923620886329413.pdf)

### HSK 공식 어휘 (`words`, 10,940개)

- 입력 파일의 `entry`(예: `点1`, `没（有）`)를 정확히 키로 사용합니다.
- 출력 형식은 `{ "<entry>": { "meanings_ko": [1~8 GLOSS], "usage_note_ko": NOTE|null } }`입니다.
- `sibling_senses`가 존재하는 다의어·동형어 항목(예: `点1` vs `点2`)은 `pos_zh`와 `meanings_en` 차이를 반영하여 뜻풀이가 겹치지 않도록 명확히 구분합니다.

## 4. 배치 입출력 규약 및 재개(Resume) 절차

- 출력 파일 경로는 `batches/<set>/loc_NNN.json`이며, 파일 손상을 막기 위해 반드시 임시 파일 `loc_NNN.json.tmp`에 먼저 기록한 뒤 원자적으로 이름을 변경합니다.
- 출력 파일은 마크다운 코드 울타리나 설명 문구 없이 순수 UTF-8 JSON 객체만 담아야 합니다.
- 호환 한자 영역(`U+F900`~`U+FAFF`) 코드포인트는 허용하지 않습니다.
- 각 배치 작성 직후 아래 명령으로 자체 검증을 실행하여 종료 코드 `0`을 확인합니다.

```bash
.venv/bin/python scripts/merge_ko_batches.py --set <set> --validate-only batches/<set>/loc_NNN.json
```

- 전체 배치 진행 현황(완료·오류·대기 목록)은 파일 존재 여부가 아니라 매 실행 시 스키마·규칙 재검증으로 산출합니다.

```bash
.venv/bin/python scripts/merge_ko_batches.py --set <set> --status --json
```
