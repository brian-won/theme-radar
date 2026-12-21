# AGENTS.md — 최상위 런타임 지형도 (Layer 0)

> 이 파일은 모든 세션·모든 프롬프트에서 항상 로드됩니다. **60~80줄을 넘기지 마세요.** 세부 내용은 5장 "하위 문서 지형도"를 통해 필요할 때만 탐색하세요. 새 규칙을 추가하기 전에, 실제로 에이전트가 그 실수를 저질렀는지 먼저 확인하세요(추측성 규칙 선추가 금지).

## 1. 행동 규범 (모든 작업에 예외 없이 적용)
- 기억이나 추측으로 답하지 말 것. 코드/설정/최신 정보는 반드시 직접 탐색(파일 열람, grep, 웹 검색)해서 검증 후 답할 것.
- 기존 코드 구조·변수명·API 스키마를 임의로 추측해 작성하지 말 것. 항상 실제 코드를 확인 후 작성할 것.
- 모든 답변과 작업 보고는 한국어로, 간결하고 명확하게 작성할 것.
- 답변 마지막에 열람한 파일을 명시할 것. 예: `열람파일: guides/architecture.md 외 1개`
- 반복되는 전문 작업(포맷 변환, 특정 워크플로우 등)이 필요하면 `skills/` 폴더에 관련 스킬이 있는지 확인할 것(작성법은 `skills/skill-creator/SKILL.md` 참고). 단순 질문에는 생략 가능. **코덱스는 스킬 자동 탐색 기능이 없으므로 이 지시가 유일한 근거다 — 명시적으로 확인할 것.**

## 2. 프로젝트 개요
- **프로젝트명**: 주식 분석 에이전트 (1단계: 한국 주식 → 2단계: 미국 주식 확대, 사용자 선언 시 전환)
- **코어 스택**: Python(pykrx, Notion API) + Claude Code(뉴스 리서치·테마 분류·요약) + Notion(리포트 저장) → 이후 텔레그램/카카오톡 알림, 클라우드 스케줄러 추가 예정
- **아키텍처 원칙**: 결정적 데이터 수집(스크립트)과 LLM 판단(테마/재료 요약)을 분리. 알림은 최후 단계.

## 3. Commands
```bash
python scripts/market_screen.py [YYYYMMDD]   # 시황+종목 스크리닝 원본 JSON 출력 (테마/재료는 후속 LLM 단계에서 채움)
python scripts/thesis_targets.py [YYYY-MM-DD]   # 종목 분석 대상(그날 큰 틀 1~3위 테마별, 25거래일 등장 일수 1~3위, 최대 9종목) → data/thesis_targets.json (**일일 스크리닝 때 매번 실행**, daily_detail 기록 뒤, --backfill로 전체 이력)
python scripts/tech_check.py [YYYY-MM-DD]       # 종목 분석 대상(최대 9종목)만 기술적 지표 계산(KIS 통합 일봉 약 1년·투자자 수급) → data/tech_checks.json (**일일 스크리닝 때 매번 실행**, thesis_targets.py 뒤, 약 30초)
python scripts/fetch_recent_prices.py --today   # 그날 큰 틀 1~4위 그룹의 그날 종목만 5일 시세를 recent_prices.json에 합침(**일일 스크리닝 때 매번 실행**, 빌드 전, 약 30초, 2026-11-23 사용자 지시)
python scripts/fetch_recent_prices.py        # 관심종목 탭 전 종목 최근 5거래일 시세(KIS KRX+NXT 통합)·코스피/코스닥 구분 → data/recent_prices.json (**사용자가 요청할 때만 실행**, 2026-11-13 사용자 지시, 약 5분)
python scripts/fetch_us_prices.py            # 관심종목(해외) 탭용 미국 종목 최근 5거래일 시세(KIS 해외주식) → data/us_recent_prices.json (빌드 전 실행, 약 2분)
python scripts/fetch_investor_flows.py [YYYYMMDD]   # 시황 탭 거래주체별 순매수(코스피·코스닥=KRX+NXT 따로, 화면 기본 통합 / 코스피200 선물·콜·풋=KIS) → data/investor_flows.json (빠진 날+해당일, 빌드 전·**NXT 애프터마켓 20:00 뒤** 실행, NXT 약 8분, `--no-nxt`로 생략)
python scripts/futures_position.py            # 선물 포지션 분석(근월물·베이시스·프로그램 차익/비차익·미결제약정 + 날짜별 자동 분석) → data/futures_position.json (**일일 스크리닝 때 매번, fetch_investor_flows.py 뒤·장 마감 후**, 그날 해석은 data/futures_notes.json, 약 10초)
python scripts/backfill_market_history.py 20260102 20260903   # 시황 탭 과거 지수만(스크리닝 없는 날) → data/market_history.json (리포트·통계 탭 영향 없음, --check로 daily_reports 값과 대조, --fill-reports로 daily_reports에 빠진 120일선 등 채움)
python scripts/fetch_bt_raw.py 20231101 YYYYMMDD   # 분석 탭 백테스트 원본 시세(KRX 일봉·수급·지수) → data/backtest/raw (**사용자가 요청할 때만 실행**, 이어받기)
python scripts/build_bt_data.py              # 원본 → 분석 탭 시세 조각 docs/bt/*.js (+ dashboard/bt 로컬 복사본, git 제외)
node scripts/bt_run.js --defaults            # 20개 기법 기본값 결과 → data/bt_defaults.json (조각을 새로 만든 뒤, 빌드 전에 실행)
node --test tests/bt                         # 백테스트 엔진 테스트(dashboard/bt/engine.js·strategies.js 를 고치면 반드시 실행)
python -m unittest discover -s tests/py      # 파이썬 테스트: 종목 분석 대상·기술적 분석·선물 포지션·캘린더(한국 시간·별점)·문서 변환(scripts/thesis_targets.py·tech_check.py·build_dashboard.py를 고치면 반드시 실행)
python scripts/build_dashboard.py            # data/*.json → docs/index.html(GitHub Pages 배포용, git 추적) + dashboard/index.html(로컬 미리보기, 내용 동일·git 제외). 백테스트 엔진·기본값 결과도 내장)
python scripts/export_starter_kit.py         # 다른 사람용 설치 키트(개인정보 제거·자리표시자, 백테스트 원본 포함) → ../theme-radar-starter-kit(.zip). 안내 원본은 starter-kit/ (**사용자가 요청할 때만**)
git add -A && git commit -m "..." && git push    # docs/index.html 갱신을 실제 배포(https://brian-won.github.io/theme-radar/)에 반영하려면 푸시까지 해야 함
# 필요 환경변수: KRX_ID, KRX_PW (data.krx.co.kr 회원) / KIS_APP_KEY, KIS_APP_SECRET (KIS 모의투자, 애프터마켓+NXT 통합 보정·관심종목 5일 시세에 사용)
```
전체 검증은 `bash scripts/verify-task.sh` 한 번(약 10초): ①비밀값 유출 ②data JSON·빌드 결과 일치 ③파이썬·JS 문법(ruff 설치 시 린트 포함) ④테스트(`node --test tests/bt`, `python -m unittest discover -s tests/py`). 타입체크는 쓰지 않음.

## 4. 핵심 절대 규칙 (Boundaries & Invariants)
어떠한 경우에도 무시·우회할 수 없는 규칙입니다.
- **사용자에게 하는 모든 답변(중간 안내·최종 보고 포함)은 무조건 한국어로 쓴다.** 도구 결과·참고 자료가 영어여도, 긴 대화·요약 뒤 이어서 할 때도 예외 없음(고유명사·코드·파일명만 원문).
- `KRX_ID`/`KRX_PW`, 증권사 API 키, Telegram/Kakao 토큰 등은 환경 변수로만 관리하고 절대 코드/문서에 하드코딩하지 않는다.
- `.env`, 시크릿·인증 토큰은 코드에 하드코딩하지 않는다.
- `rm -rf`, `DROP TABLE` 등 파괴적 명령어는 실행 전 사용자에게 반드시 고지한다.
- 작업 완료 선언 전 `bash scripts/verify-task.sh`가 전부 통과(Zero-Error)해야 한다.

## 5. 하위 문서 지형도 (필요할 때만 탐색)
```text
guides/                    # 설계 문서(docs/는 GitHub Pages 공개 폴더라 index.html·bt/만 둔다)
  ├── architecture.md        # 데이터 흐름, 탭별 원본 파일, 폴더 경계, 외부 호출 원칙
  ├── coding-convention.md   # 이름·언어·스크립트 공통 형태·커밋 메시지 규칙
  ├── product-spec.md        # 탭별 기능, 매일 순서, 사용자 스토리, 완료 정의(DoD)
  └── security.md            # 비밀값 보관, 공개 범위, Supabase 한계, 스타터 키트
skills/                    # 재사용 가능한 작업 절차 (SKILL.md 표준)
  ├── skill-creator/         # 새 스킬 생성/수정 방법
  ├── daily-market-report/   # 일일 시황 스크리닝→Notion 기록→대시보드 갱신 전체 절차 (3-3 선물 포지션 분석 포함, 상승 이유 출처·인포스탁 소급 검증·추정 종목 규칙 포함 — 스크리닝 전 반드시 읽을 것. 상승 이유는 2026-11-24부터 시황 문구 없이 재료만 2~3문장 한 문단. 삼성전기 테마 분류 규칙(기본 반도체 기판, MLCC 소형주 동반 급등 시 MLCC) 포함)
  ├── us-kr-sector-mapping/  # 미국 섹터 종목 ↔ 한국 연관 종목 매핑 조회·수정 → 대시보드 관심종목(해외) 탭 반영
  ├── catalyst-calendar/     # 캘린더 탭(data/catalysts.json): 1~3위 테마 일정·지난 이벤트 결과값(매일), 다음 달 매크로 일정(매달 말)
  ├── theme-thesis/          # 종목 분석(매일): 그날 1~3위 테마별 25거래일 등장 1~3위(최대 9종목) → data/theses/<종목>.md
  └── futures-flow/          # 선물 포지션 분석(매일): 기준 문서 guides/선물_수급_정리.docx + 보완 방법(평단·z·쌍끌이·옵션 합성·롤오버) → data/futures_notes.json
```

## 6. 에이전트 오답 노트 (실제로 발생한 실수만 기록)
- [x] [Error-001] 과거 날짜 리포트를 새로 만들 때, 세션 초반 엑셀 원본으로 벌크 임포트해둔 "테마별 종목 로그" 행을 안 지우고 그 위에 새로 추가해 중복 발생 → 새 날짜 작업 전 항상 해당 날짜 기존 행 존재 여부부터 확인할 것.
- [x] [Error-002] Notion `query_data_sources`(SQL 쿼리)는 워크스페이스 사용량 한도가 있어 세션 중 막힐 수 있음 → 막히면 `notion-fetch`/`notion-create-pages` 등 비-SQL 도구로 대체하고, 집계는 페이지 본문에서 직접 값을 읽어 계산할 것.
- [x] [Error-003] 2026-11-09 거래주체 시안 작업 중 최종 보고를 영어로 씀 → 4장 한국어 절대 규칙. 보내기 전에 답변 언어가 한국어인지 확인할 것. (2026-11-24 논리 문서 구성 설명에서 재발 — 긴 설명·선택지 답변도 예외 없음)

## 7. 자동검증 연동
- `scripts/verify-task.sh`는 git pre-commit hook과 연동 대상입니다(연동 방법은 스크립트 상단 주석 참고).
- 검증 실패 시 에러 로그를 먼저 읽고 원인을 분석한 뒤 스스로 교정할 것(Self-Correction Loop). 짐작으로 진단하지 말 것.
