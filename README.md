# HSK 3.0 중국어 학습 앱

한국어 뜻풀이와 중국어 발음을 확인하고, 화면에 직접 한자를 쓰며 획순을 연습하는 정적 웹 앱입니다. HSK 급수와 필기 지정은 2025년 시험 대강을 따릅니다.

저장소 루트에서 다음 명령을 실행한 뒤 브라우저에서 `http://localhost:8000`을 엽니다. 앱 실행에는 Python 표준 라이브러리만 있으면 됩니다.

```bash
python3 -m http.server 8000 --bind 127.0.0.1 --directory pwa
```

- 코드와 데이터의 위치, 빌드 및 배포 절차는 [개발 안내서](docs/DEVELOPMENT.md)에 정리했습니다.
- 한국어 뜻풀이와 간체·번체 예문 작성 기준은 [현지화 가이드](docs/LOCALIZATION_GUIDE.md)에서 확인합니다.
- 앱에 포함된 원천 자료와 고지문은 [데이터 출처](pwa/notices/index.html)에서 확인합니다.
