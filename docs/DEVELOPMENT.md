# 저장소 구조와 개발 절차

브라우저가 읽는 파일은 모두 `pwa/`에 있습니다. 화면만 수정할 때는 이 디렉터리를 정적 서버로 열면 됩니다. 학습 항목을 수정할 때는 해당 원천 또는 한국어 번역을 수정한 뒤 청크와 검색 색인을 함께 생성합니다. 배포 파일 목록과 실제 수록 건수는 [카탈로그](../pwa/data/catalog.json)의 `chunks`, `word_chunks`, `totals`에 기록됩니다.

## 수정할 파일 찾기

- **화면과 필기** — [app.js](../pwa/js/app.js)가 탭과 검색, 화면 이동을 연결합니다. 한자 상세와 어휘 카드는 각각 [hanzi_view.js](../pwa/js/hanzi_view.js)와 [words_view.js](../pwa/js/words_view.js)가 그립니다. 펜 입력과 획순 판정은 [board.js](../pwa/js/board.js)와 [grading.js](../pwa/js/grading.js)를 확인합니다.
- **로딩과 오프라인 재생** — [data.js](../pwa/js/data.js)가 카탈로그를 읽고 선택한 청크를 요청합니다. 검색 색인은 검색할 때 읽습니다. [서비스 워커](../pwa/sw.js)는 앱 셸과 1급 데이터를 미리 저장하고, 사용한 음원의 전체 응답을 캐시해 오프라인에서도 바이트 범위 요청에 응답합니다.
- **학습 자료** — [한자 ETL](../scripts/etl_pipeline.py)은 한자별 급수·필기 여부·훈음·획순 데이터를 결합하고, [어휘 빌더](../scripts/build_words.py)는 급수 목록에 병음·품사·번역을 결합합니다. 공통 파서, 간체·번체 대응 규칙과 청크 크기 기준은 [scripts/lib](../scripts/lib)에 있습니다. 급수·필기 지정의 원천은 `HSK-3.0/New HSK (2025)/`입니다.
- **형식과 검증** — [schemas](../schemas)는 청크·카탈로그·색인·번역 배치의 JSON Schema를 담습니다. [tests](../tests)의 Python 테스트는 소형 원천 자료로 변환과 검증을 재현하고, [JS 테스트](../tests/js)는 검색·라우팅·필기 판정·캐시 동작을 검사합니다.
- **다른 출력 형식** — [PDF 빌더](../scripts/build_pdf.py)는 같은 한자 데이터를 인쇄용 학습지로 변환합니다. [android_capacitor](../android_capacitor)는 웹 앱을 Android 프로젝트에 복사하는 패키징 도구입니다. [archive/v1](../archive/v1)에는 이전 스키마와 출력 예시가 있습니다.

## 데이터 흐름

1. [원천 다운로드 스크립트](../scripts/fetch_sources.py)가 `raw_data/`를 준비합니다. 고정 커밋과 파일 해시는 [sources.lock.json](../scripts/sources.lock.json)에서 확인합니다.
2. 한자 빌더가 `dist/master_all.json`을 생성합니다. 원본 획의 Y 좌표에 `900 - y`를 적용합니다. 화면과 PDF는 이 변환을 마친 좌표를 공유합니다.
3. 번역 입력은 `batches/<set>/in_NNN.json`, 출력은 같은 디렉터리의 `loc_NNN.json`입니다. 한자는 글자, 어휘는 원천의 `entry`로 연결합니다. 예를 들어 `花1`과 `花2`는 표기는 같지만 각각 ‘쓰다’와 ‘꽃’으로 구분합니다.
4. 빌더의 `split` 명령이 한자를 `pwa/data/`, 어휘를 `pwa/words/`에 나눠 저장합니다. [build_catalog.py](../scripts/build_catalog.py)가 각 파일의 상대 경로와 해시, 글자·병음·뜻 검색에 쓰는 색인을 생성합니다.
5. [음원 빌더](../scripts/generate_missing_audio.py)는 글자와 어휘가 같은 발음 파일을 참조할 수 있도록 `audio_key`를 사용합니다. 한자 9,574자와 서로 다른 어휘 표기 10,896개 중 1,503개가 겹칩니다. 여기에 조사 발음용 `地__de5`와 `得__de5`를 더한 18,969개가 전체 음원 수입니다. 파일별 출처는 [음원 색인](../pwa/audio/index.json)의 `items`에 기록됩니다.

`raw_data/`, `dist/`, `batches/`, `.venv/`는 로컬 작업용입니다. 번역을 인계할 때는 병합 결과를 반영한 배포 청크를 버전 관리합니다. 아직 청크에 반영하지 않은 배치는 작업 디렉터리에만 남습니다.

## 환경 준비 및 검증

CI와 같은 Python 3.12 및 Node.js 22 환경에서 저장소 루트를 기준으로 실행합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
node --test tests/js/*.test.mjs
```

배포 후보의 전체 한자 9,574자와 어휘 10,940건, 음원 및 정적 파일을 검사하려면 다음 세 명령을 실행합니다. 원천까지 내려받은 환경에서는 처음 두 명령에 `--data-dir raw_data`를 추가해 급수 목록과 대조할 수 있습니다.

```bash
.venv/bin/python scripts/verify_master.py --catalog pwa/data/catalog.json --expect-complete
.venv/bin/python scripts/verify_words.py --catalog pwa/data/catalog.json --expect-complete
.venv/bin/python scripts/verify_pwa.py pwa --expect-complete
```

전체 재빌드는 [run_all.sh](../run_all.sh)를 실행합니다. 현재 카탈로그에서 배포된 번역을 복원하고, `dist/ko_loc_*.json`과 `dist/words_ko_loc.json`이 있으면 해당 번역을 우선 적용합니다. 누락된 음원의 TTS 합성까지 실행할 때는 `./run_all.sh --with-audio`를 사용합니다. CI는 [배포 워크플로](../.github/workflows/deploy-pwa.yml)에서 테스트와 완전성 검사를 통과한 `main`의 `pwa/`를 GitHub Pages에 배포합니다.

## 중단된 번역 재개

아래는 확장 간체자 배치의 예입니다. 첫 명령이 표시하는 `done`은 검사를 통과한 배치 번호입니다. 남은 임시 파일은 대응하는 입력과 대조해 검증한 뒤 정식 파일명으로 변경합니다. 전체 묶음을 인계할 때는 `--strict`로 병합합니다.

```bash
.venv/bin/python scripts/merge_ko_batches.py --set ext_simp --status --json
.venv/bin/python scripts/merge_ko_batches.py --set ext_simp --validate-only batches/ext_simp/loc_013.json.tmp
.venv/bin/python scripts/merge_ko_batches.py --set ext_simp --strict
```

다른 묶음에는 `level7_9`, `trad_only`, `words`를 지정합니다. 번체 전용자 배치는 대응 간체자의 병음·뜻·예문을 검토할 수 있도록 현지화된 마스터에서 내보냅니다. [현지화 가이드](LOCALIZATION_GUIDE.md)
