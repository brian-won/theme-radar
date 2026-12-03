# Architecture — 데이터가 어디서 와서 어디로 가나

> `AGENTS.md` 5장에서 연결되는 구조 문서입니다. 폴더·데이터 흐름·탭별 원본 파일을 바꾸는 작업에서만 읽으세요.
> 2026-12-03 실제 코드 기준으로 작성. 구조가 바뀌면 이 문서도 같이 고칩니다.

## 1. 전체 흐름
```text
[외부 원천]  KRX(pykrx·data.krx.co.kr) · KIS Open API(모의투자, KRX+NXT 통합) · 뉴스/인포스탁 · 미국 시세(KIS 해외)
     │  (결정적 수집 — 같은 입력이면 같은 결과)
     ▼
[scripts/*.py]  market_screen · thesis_targets · tech_check · fetch_* · futures_position · backfill_market_history
     │
     ▼
[data/*.json]  원본 데이터(git 추적 대상은 .gitignore의 ! 목록만)
     │  (LLM 판단 — 테마·재료·종목 분석·선물 해석·캘린더)
     ├── skills/ 절차대로 Claude가 data/*.json, data/theses/*.md 에 직접 기록
     ▼
[scripts/build_dashboard.py]  data → dashboard/template.html 의 /*__SNAPSHOT__*/ 자리에 통째로 끼워넣기
     │
     ├── dashboard/index.html   로컬 미리보기(더블클릭, git 제외)
     └── docs/index.html        배포본(내용 동일) ── GitHub Pages ── 웹 / 안드로이드 앱(mobile-app: Pages 주소를 띄우는 껍데기)
```
- 원칙: **수집(스크립트)과 판단(LLM)을 분리**한다. 스크립트는 테마를 추정하지 않고, LLM은 수치를 만들어내지 않는다.
- 결과물은 서버 없는 **정적 HTML 한 장**. 실행 중 외부 통신은 두 가지뿐: 분석 탭 [실행] 때 `docs/bt/*.js` 조각 읽기, 관심종목 수정 동기화(Supabase `watch_state`).

## 2. 탭별 원본 파일
| 탭 | 읽는 데이터 | 만드는 곳 |
|---|---|---|
| 시황 | `daily_reports.json`, `market_history.json`, `investor_flows.json`, `futures_position.json`, `futures_notes.json` | market_screen.py·backfill_market_history.py·fetch_investor_flows.py·futures_position.py / futures-flow 스킬 |
| 리포트 | `daily_reports.json`, `daily_detail_with_reasons.json`, `theme_taxonomy.json`(큰 틀 묶기) | daily-market-report 스킬 |
| 캘린더 | `catalysts.json` | catalyst-calendar 스킬 |
| 관심종목(국내) | `recent_prices.json` + 브라우저 localStorage + Supabase `watch_state` | fetch_recent_prices.py |
| 관심종목(해외) | `us_recent_prices.json`, `skills/us-kr-sector-mapping/references/us_kr_sector_mapping.md` | fetch_us_prices.py / us-kr-sector-mapping 스킬 |
| 통계 | `daily_reports.json`, `daily_detail_with_reasons.json` (화면에서 계산) | — |
| 분석 › 종목 분석 | `thesis_targets.json`, `tech_checks.json`, `data/theses/*.md` | thesis_targets.py·tech_check.py / theme-thesis 스킬 |
| 분석 › 백테스트 | `dashboard/bt/engine.js·strategies.js`(내장), `docs/bt/*.js`(실행 때 읽음), `bt_defaults.json` | fetch_bt_raw.py → build_bt_data.py → bt_run.js |
| 기타(시세 계산기) | 브라우저 localStorage만 | — |

## 3. 지켜야 할 경계
- `dashboard/index.html`, `docs/index.html`은 **빌드 결과물** — 손으로 고치지 않는다. 화면을 바꾸려면 `dashboard/template.html`을 고치고 다시 빌드.
- 백테스트 계산 엔진의 원본은 `dashboard/bt/engine.js`·`strategies.js` 하나뿐. 화면과 Node 테스트(`tests/bt`)가 같은 파일을 쓴다.
- 백테스트 시세 조각은 `docs/bt/`가 원본(배포용). `dashboard/bt/`의 조각은 로컬 복사본이라 git에서 제외.
- **`docs/` 폴더는 통째로 인터넷에 공개**된다. 배포에 필요한 것(`index.html`, `bt/`) 외에는 두지 않는다. 설계 문서는 `guides/`.
- `data/` 는 기본이 git 제외(`data/*`)이고, 추적할 정식 파일만 `.gitignore`에 `!`로 연다. 새 정식 데이터 파일을 만들면 `.gitignore`에도 추가. 임시·찌꺼기 파일은 `data/_archive/`.
- 큰 원본(`data/backtest/`, 약 380MB)은 git에 올리지 않는다.

## 4. 외부 호출 원칙 (실제 구현)
- KIS: `scripts/kis_client.py` 하나로만 호출. 요청 간 최소 0.8초(모의투자 초당 2건 제한), 실패 시 최대 3회 재시도(점점 길게 대기), 요청 타임아웃 10초.
- KIS 토큰은 1분에 1회만 발급되므로 `data/kis_token_cache.json`에 캐시해 재사용(만료 10분 전까지).
- 백테스트 원본 수집(`fetch_bt_raw.py`)은 끊겨도 이어받기 가능하게 SQLite(`data/backtest/raw/bt_raw.sqlite`)에 날짜 단위로 저장.
