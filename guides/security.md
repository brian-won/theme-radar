# Security — 무엇이 비밀이고 어디에 두나

> `AGENTS.md` 5장에서 연결됩니다. 키·토큰·공개 범위·스타터 키트를 다루는 작업에서 읽으세요.

## 1. 비밀값 (절대 커밋·문서·노션 기록 금지)
| 값 | 보관 위치 | 쓰는 곳 |
|---|---|---|
| `KRX_ID`, `KRX_PW` (data.krx.co.kr 회원) | 환경변수 | pykrx 1.2.8+ 로그인 |
| `KIS_APP_KEY`, `KIS_APP_SECRET` (KIS 모의투자) | 환경변수 | `scripts/kis_client.py` |
| KIS 접근 토큰 | `data/kis_token_cache.json` (.gitignore) | 자동 생성·재사용 |
| `.env` (쓰는 경우) | .gitignore | — |

- 코드에서는 `os.environ[...]`으로만 읽는다. 값을 출력·로그·커밋 메시지에 남기지 않는다.

## 2. 공개돼도 되는 값
- `data/supabase_config.json`의 Supabase URL·anon(publishable) 키: 브라우저에 그대로 내려가야 동작하는 값이라 공개 전제. 빌드 때 HTML에 들어간다.
- **알아 둘 한계**: `watch_state` 테이블은 anon에게 읽기·추가·수정이 열려 있다(스타터 키트 `setup/supabase_schema.sql` 기준 RLS 정책 `using (true)`). 즉 사이트 주소와 키를 아는 사람은 관심종목 수정 내용을 바꿀 수 있다. 다루는 데이터가 관심종목 표시 설정뿐이라 감수하고 있음 — 민감한 데이터를 이 테이블에 넣지 않는다.
- `.github/workflows/supabase-keepalive.yml`은 이 공개 키로 3일마다 읽기만 한다.

## 3. 공개 범위
- GitHub Pages는 **`docs/` 폴더 전체**를 인터넷에 공개한다 → `index.html`, `bt/` 외 파일을 두지 않는다. 설계 문서·참고 자료는 `guides/`.
- 저장소가 공개면 git에 올라간 `data/` 기록(리포트·테마 분류·종목 분석)도 공개된다.
- `reference/`(원본 엑셀·PDF, 개인 자료)는 .gitignore 대상 — 올리지 않는다.
- 이미 git 기록에 들어간 파일은 옮기거나 지워도 과거 커밋에 남는다. 비밀값이 실수로 커밋됐다면 파일 삭제가 아니라 **키 재발급**이 우선.

## 4. 스타터 키트(다른 사람에게 주는 설치본)
- `scripts/export_starter_kit.py`가 개인 값(주소·앱 이름·Supabase 프로젝트 ID·이메일 등)을 자리표시자로 바꾸고, 남아 있으면 실패하도록 검사한다. 새 개인 값이 생기면 그 스크립트의 `REPLACEMENTS`/`FORBIDDEN`에 추가.
- 사용자가 요청할 때만 실행.

## 5. 의존성
- 새 외부 패키지(pip/npm) 설치는 사용자 확인 후. 현재 파이썬 의존성: pykrx, pandas, numpy, requests, tzdata (`starter-kit/requirements.txt`).
- 개발용 검사 도구: ruff (2026-12-03 설치, `scripts/verify-task.sh` 3단계에서 사용 — 없으면 문법 검사만 하고 넘어감).
