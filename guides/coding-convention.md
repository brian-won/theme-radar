# Coding Conventions — 이 프로젝트만의 규칙

> `AGENTS.md` 5장에서 연결됩니다. 언어 기본 관례와 **다른 점**만 적습니다(일반 상식은 적지 않음).

## 1. 이름 규칙
- 파이썬 스크립트: `scripts/동사_대상.py` 형태 snake_case (`fetch_recent_prices.py`, `build_dashboard.py`).
- 데이터 파일: `data/snake_case.json`. 종목 분석 문서만 예외로 `data/theses/<종목명>.md`(한글 종목명 그대로, 예: `LS ELECTRIC.md`).
- 스킬: `skills/<kebab-case>/SKILL.md`, 참고 자료는 그 아래 `references/`.

## 2. 언어
- 코드 주석·docstring·화면 문구·print 메시지·커밋 메시지는 **한국어**. 식별자(변수·함수명)는 영어.
- 날짜·사용자 지시로 생긴 규칙은 주석에 날짜를 남긴다(예: `# 2026-11-24 추가`) — 나중에 왜 생겼는지 추적용.

## 3. 파이썬 스크립트 공통 형태
- 경로는 항상 `ROOT = Path(__file__).parent.parent` 기준(작업 폴더가 어디든 동작).
- 파일 읽기·쓰기는 `encoding="utf-8"`, JSON 저장은 `ensure_ascii=False`(한글 그대로).
- 맨 위 docstring에 **목적·사용법·입력·출력 파일**을 적는다(`build_dashboard.py` 머리말이 기준 예).
- KIS 호출은 반드시 `scripts/kis_client.py`의 `KisClient`를 거친다(속도 제한·재시도·토큰 캐시가 여기 있음). 새로 requests로 직접 부르지 않는다.
- 비밀값은 `os.environ[...]`으로만 읽는다.

## 4. 화면(대시보드)
- 고치는 파일은 `dashboard/template.html` 하나. 빌드 결과(`dashboard/index.html`, `docs/index.html`)는 직접 수정 금지.
- 브라우저 저장값 키는 `themeRadar.<이름>` 형태(localStorage).
- 백테스트 계산 로직은 `dashboard/bt/engine.js`·`strategies.js`에만 둔다(화면 코드에 계산 복제 금지).

## 5. 테스트
- `dashboard/bt/*.js` 수정 → `node --test tests/bt`
- `thesis_targets.py`·`tech_check.py`·`build_dashboard.py`·`futures_position.py` 수정 → `python -m unittest discover -s tests/py`
- 둘 다 `bash scripts/verify-task.sh`가 한 번에 돌린다.

## 6. 커밋 메시지
- 일일 작업: `MM/DD 일일 스크리닝(뉴스 기준) + MM/DD 인포스탁 소급 검증 + 종목 분석 N종목 + 선물 포지션`
- 기능 변경: `무엇을 + 어떻게` 한 줄 한국어 요약 (예: `시황 탭 기간 선택(빠른 기간 버튼) + 모바일 가로 스크롤`)
- 커밋·푸시는 사용자가 요청할 때만.
