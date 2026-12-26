# 🎯 S&P 500 선물 타점 — Streamlit 실시간 웹앱

S&P 500 지수·선물의 **지금 결론(100점 만점 방향 판정)**과 **실시간 TradingView 차트(3분봉 + 15분봉)**, 거시 방어 프레임, 추세 필터, ATR 1:2 OCO 4칸, 시드 2% 포지션 계산기를 한 화면에 모은 Streamlit 웹앱입니다.

- 실시간 차트: TradingView 위젯(tv.js) — **MA(20) · 볼린저 밴드(20,2) · RSI(14)**, 다크 그린(`#071410`) 배경, 한국식 캔들색(상승 빨강 `#ff5a5f` · 하락 파랑 `#4ea8ff`)
- 자동 갱신: 맨 위 결론과 아래 지표 카드만 15초마다 조용히 다시 그림 (`@st.fragment(run_every=15)`) — **차트는 리로드되지 않음**
- 데이터: Yahoo Finance (표준 라이브러리 `urllib`로 chart API 조회 → 실패 시 `yfinance` 폴백)

## 화면 구성 (위에서 아래로)

| 블록 | 내용 |
| --- | --- |
| **헤더** | 종목·데이터 기준 시각·시장 상태 배지·15초 자동 갱신 시각, `⟳ 새로고침` 버튼 |
| **히어로(지금 결론)** | 100점 만점 방향 판정(0~100점, 5구간 색 막대 게이지 + 항목별 점수 칩), 1h 20선 대비 방향, ⚠ 물타기 금지 · 1계약 고정 경고, 현재가 · 20선 손절가 · 1:2 OCO 익절가 3단 숫자 |
| **실시간 TradingView 차트** | 3분봉(`3`) + 15분봉(`15`) 2개를 나란히(좁은 화면은 상하 2단). 심볼 전환 `OANDA:SPX500USD`(기본, 24시간 지수) ↔ `CME_MINI:MES1!`(선물, 무료 위젯 10분 지연 안내). 봉 전환 `3m·15m` / `1h` / `일봉` |
| **거시 방어 프레임** | VIX · SKEW · MOVE · DXY · 미 10년물 현재값 + 지난 1년 백분위(%) 게이지 바 + 점수 |
| **S&P500 추세 필터** | 주봉 20주선 · 일봉 50일선 · 일봉 200일선 · 1시간 20선(±5p) 위치와 점수, 정배열/역배열 |
| **가격 안전장치 · 1:2 OCO** | 15m ATR(14)(10~14p 제한) 기반 진입 기준가 · 손절가 · 1차 익절(1:1) · 2차 익절(1:2) |
| **시드·포지션 계산기** | 시드(잔고)·영구 중단선을 화면에서 수정 → 1회 2% · 일 3% · 월 −10% 한도, 중단선 여유, 1계약 리스크, 1계약 고정 경고 |
| **판정 기준 · 데이터** | 100점 채점 규칙, 데이터 출처, RSI(14) 현재값(3m/15m/1h/1d) |

## 100점 만점 판정 규칙

- 기본 50점
- 추세 4항목 각 ±10점: 주봉 20주선 · 일봉 50일선 · 일봉 200일선 · 1시간 20선(±5p 안이면 0점)
- 거시 방어 5항목: VIX 1년 백분위 ≤20%p +5 · 60~80%p −5 · ≥80%p −10, SKEW·MOVE ≥80%p 각 −2.5, DXY·미 10년물 ≥80%p 각 −5
- 0~100점으로 클램프
- 구간: **80↑ 무조건 롱 · 60~79 롱 위주 · 41~59 관망 · 21~40 숏 위주 · 20↓ 무조건 숏**

## 실행

```bash
pip install -r requirements.txt
streamlit run app.py
```

- Python 3.10 이상 · Streamlit 1.37 이상 (`st.fragment(run_every=...)`, `st.iframe` 사용)
- `yfinance`는 선택입니다 — 없어도 표준 라이브러리(yahoo-http)만으로 동작하고, 설치돼 있으면 Yahoo 조회가 막힐 때 폴백으로 씁니다.

### Streamlit Community Cloud

이 앱은 `mplitl03/stock-card-app` 저장소의 **`sp500-entry-app/` 하위 폴더**로 배포되어 있습니다.

1. `share.streamlit.io` → **Create app** → GitHub 저장소 선택
2. Repository: `mplitl03/stock-card-app` · Branch: `main` · Main file path: `sp500-entry-app/app.py`
3. Deploy (별도 시크릿·환경변수 없음)

## 파일 구성

| 파일 | 역할 |
| --- | --- |
| `app.py` | Streamlit 화면 — CSS, 카드 HTML 렌더러, TradingView iframe, 15초 자동 갱신 fragment |
| `sp500_data.py` | 시세 조회(Yahoo chart API → yfinance 폴백) · 3분봉 리샘플 · RSI/ATR · 100점 판정 · OCO · 시드 계산 |
| `sp500_html_util.py` | `st.markdown(unsafe_allow_html=True)`용 HTML 들여쓰기 정리 |
| `.streamlit/config.toml` | 다크 테마(배경 `#071410`, 강조 `#8FE9C2`) |
| `requirements.txt` | `streamlit`, (선택) `yfinance` |

## 알아둘 점

- **공개 저장소**입니다. 시드 계산기 기본값은 일반 예시값(시드 6,000,000원 · 영구 중단선 2,000,000원)이고 화면에서 자유롭게 수정할 수 있습니다. 개인 계좌·잔고·일정 등은 담지 않았습니다.
- Yahoo Finance 시세는 비공식 경로라 지연·누락이 있을 수 있습니다. 거시 5종·일봉/주봉은 5분 캐시, 15m·1h·1분봉→3분봉·환율은 15초 캐시입니다.
- TradingView **무료 위젯** 정책상 `CME_MINI:MES1!` 선물 심볼은 10분 지연이고, 브라우저·지역에 따라 "This symbol isn't available here"로 표시되지 않을 수 있습니다. 그때는 기본값 `OANDA:SPX500USD`를 쓰세요.
- 3분봉은 Yahoo 1분봉을 정확히 3분 단위 OHLC로 리샘플합니다(3m 인터벌을 직접 주지 않음).
- 본 화면은 참고용이며 투자 판단과 책임은 본인에게 있습니다.
