# 📈 종목 결론 카드 (Stock Conclusion Card)

종목명이나 티커를 넣으면 **다크 테마 결론 카드**(1080px PNG)를 만들어 주는 Streamlit 앱입니다.
아이폰 Safari에서 홈 화면에 추가하면 앱처럼 쓸 수 있습니다.

- 국내 주식: 네이버 금융 자동완성 + 일봉 차트 API (`fchart.stock.naver.com`)
- 해외 주식·지수: Yahoo Finance chart API (`query1.finance.yahoo.com`)
- 최근 주요 뉴스: Google News RSS · 네이버 금융 종목 뉴스(국내) · Yahoo Finance 검색 뉴스(해외)에서
  시세를 움직일 만한 기사를 골라(최대 5건) 결론 2문단과 카드 아래 목록에 반영
- 카드에 담는 것: 20일선·괴리율, RSI(14, Wilder), 20거래일 지지선·저항선, 하락/상승 빗각(추세선),
  최근 5거래일 표, 주간 등락률, 두 문단 결론(지표 요약 + 흐름·뉴스·판단)

## 폴더 구성

```
stock-card-app/
├─ app.py               # Streamlit UI (모바일 친화 다크 테마)
├─ data_fetcher.py      # 종목 검색·일봉 조회 (네이버 / Yahoo, 실패 시 교차 재시도)
├─ card_generator.py    # 지표 계산 + 결론 문장 + PNG 렌더링 (Matplotlib + Pillow)
├─ requirements.txt     # 파이썬 패키지
├─ packages.txt         # Streamlit Cloud용 시스템 패키지 (fonts-noto-cjk)
└─ .streamlit/config.toml
```

## 1. 로컬에서 실행

```bash
cd stock-card-app
python -m venv .venv && source .venv/bin/activate   # (윈도우: .venv\Scripts\activate)
pip install -r requirements.txt
streamlit run app.py
```

- 브라우저가 자동으로 열리면 `http://localhost:8501` 에서 사용합니다.
- 리눅스에서 한글이 깨지면 `sudo apt-get install fonts-noto-cjk` 후 다시 실행하세요.
  (앱은 아래 경로들을 자동으로 찾습니다: `/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf`,
  `/usr/share/fonts/opentype/noto/…`, `/usr/share/fonts/truetype/nanum/…`, `fonts/` 폴더 등)

카드만 CLI로 뽑고 싶을 때:

```bash
python card_generator.py 티와이홀딩스 PKC "^GSPC" AAPL
# -> 티와이홀딩스_결론카드_YYYYMMDD.png 등 생성
```

## 2. Streamlit Community Cloud에 무료 배포

1. 이 폴더(`stock-card-app/`)를 GitHub 저장소에 올립니다.
   - 민감한 정보는 없습니다. (API 키 불필요)
2. <https://share.streamlit.io> → **New app** → 저장소·브랜치 선택 → **Main file path**: `app.py`
   (저장소 루트에 두지 않았다면 `stock-card-app/app.py` 처럼 폴더 경로를 지정)
3. **Deploy**. 첫 배포 때 `packages.txt`의 `fonts-noto-cjk`가 자동 설치되어 한글이 정상 출력됩니다.
4. 배포가 끝나면 `https://<앱이름>.streamlit.app` 주소가 생깁니다.

> 참고: 무료 티어는 일정 시간 접속이 없으면 앱이 잠들고, 다시 열 때 30초 안팎 걸릴 수 있습니다.

## 3. 아이폰에서 앱처럼 쓰기 (홈 화면에 추가)

1. **Safari**로 배포 주소를 엽니다. (크롬이 아니라 Safari여야 합니다)
2. 하단 **공유 버튼**(□↑) → **홈 화면에 추가** → 이름을 `종목카드` 등으로 저장.
3. 홈 화면 아이콘으로 실행하면 주소창 없는 전체 화면 앱처럼 동작합니다.
4. 카드가 만들어지면 **PNG 다운로드** 버튼을 누르거나, 이미지를 길게 눌러 **사진에 저장**합니다.

## 4. 사용 팁

- 지수 별칭도 됩니다: `S&P 500`·`SPX`, `나스닥`, `다우`, `코스피`, `코스닥`, `VIX`, `니케이`.
- 6자리 코드(`005930`)나 티커(`AAPL`)도 그대로 인식합니다.
- 같은 종목은 10분 동안 캐시되어 다시 만들 때 빠릅니다.
- 조회에 실패하면 다른 경로(네이버 → Yahoo `.KS/.KQ`, 또는 Yahoo 직접)로 자동 재시도합니다.

## 5. 최근 주요 뉴스

카드를 만들 때마다 그 종목의 최근 기사를 최대 5건 조회해 결론 2문단에 1~2건을 인용하고,
카드 아래 **📰 참고한 최근 주요 뉴스**를 펼치면 제목·날짜·출처 링크를 바로 누를 수 있습니다.

- 수집: Google News RSS(한국판), 네이버 금융 종목 뉴스(국내 종목), Yahoo Finance 검색 뉴스(해외)
- 선별: 최근 30일 기사를 우선하고(부족하면 120일까지 넓힘), 실적·공시·수주·투자·인수·규제·금리·관세 같은
  시세 변동 키워드에 가점. "특징주 00% 급등" 같은 기계적 시세 중계와 부고·광고성 기사는 감점·제외합니다.
  같은 사안을 다룬 중복 기사는 한 건만 남깁니다.
- 인용문은 제목을 그대로 짧게 따옴(최대 44자) 방식이라 별도 LLM API 키가 필요 없습니다.
- 뉴스를 못 가져오거나 마땅한 기사가 없으면 카드는 지표만으로 정상 생성되고, 각주에
  "뉴스: 최근 주요 기사 없음"으로 표시됩니다.

## 6. 카드 지표 읽는 법

| 항목 | 의미 |
|---|---|
| 20일선(MA20) | 최근 20거래일 종가 평균. 종가가 위면 단기 상승 우위 |
| 괴리율 | 종가가 20일선에서 떨어진 정도(%) |
| RSI(14, Wilder) | 0~100 상대강도. 70 이상 과매수, 30 이하 과매도 |
| 지지·저항 | 최근 20거래일 장중 저점·고점 |
| 빗각 | 최근 20거래일 주요 두 고점(종가) 연결 추세선 |
| 주간 등락률 | 5거래일 전 종가 대비 |

## 주의

데이터는 지연되거나 휴장일 수 있고, 이 카드는 **투자 판단 참고용**입니다. 매수·매도 권유가 아닙니다.
