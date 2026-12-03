# 테마 레이더 설치 가이드 (Claude Code용)

> **이 문서를 받은 분께**: 키트 zip을 푼 폴더에서 Claude Code를 실행한 뒤, 아래 문장을 그대로 입력하세요.
>
> ```
> SETUP_GUIDE.md를 처음부터 끝까지 읽고, 0단계부터 순서대로 설치를 진행해줘. 내가 직접 해야 하는 일은 그때마다 알려줘.
> ```
>
> **Claude Code에게**: 이 문서는 당신이 따라 할 설치 절차입니다. 단계 순서를 지키고, 각 단계의 "확인" 항목이 통과해야 다음 단계로 넘어갑니다. 사람이 직접 해야 하는 일(회원가입·키 발급·환경변수 입력·GitHub 웹 설정)은 **🙋 사용자 작업**으로 표시했으니, 그 부분은 사용자에게 무엇을 어디서 하는지 짧게 안내하고 끝났다는 답을 기다리세요. 사용자에게 하는 모든 답변은 한국어로 씁니다.

---

## 0. 이 키트로 만들어지는 것

**테마 레이더**는 한국 주식 "그날 어떤 테마가 시장을 이끌었나"를 매일 기록하고 보여 주는 개인용 대시보드입니다.

- **데이터를 모으는 일**은 파이썬 스크립트가 합니다(KRX·한국투자증권 API).
- **판단이 필요한 일**은 Claude Code가 스킬 문서대로 합니다: 종목별 상승 이유 뉴스 조사, 테마 분류, 종목 분석 문서, 선물 수급 해석, 캘린더 일정.
- **결과물**은 데이터를 통째로 넣은 HTML 파일 한 장(`docs/index.html`)이고, GitHub Pages로 웹·폰에서 봅니다. 서버가 필요 없습니다.

| 화면 탭 | 내용 |
|---|---|
| 시황 | 코스피·코스닥 등락률·거래대금·이평선 위치, 거래주체별 순매수, 선물 포지션 분석 |
| 리포트 | 날짜별 1~3위 주도 테마와 종목별 상승 이유 |
| 캘린더 | 1~3위 테마 일정, 매크로 지표(CPI·FOMC 등)와 결과값 |
| 관심종목(국내) | 테마(큰 틀)별 종목 카드 + 최근 5거래일 시세 |
| 관심종목(해외) | 미국 섹터 종목 ↔ 한국 연관 종목 워치리스트 |
| 통계 | 기간별 1~3위 횟수 순위(롤리팝), 테마×날짜 히트맵, 전체 테마 표 |
| 분석 | 종목 분석(주도주 투자 논리 문서 + 기술적 지표 차트), 매매기법 백테스트 20종 |
| 기타 | 시세 계산기(목표가·손절가·손익비) |

### 키트에 들어 있는 것 / 빠진 것

| 들어 있음 | 설명 |
|---|---|
| 코드 전체 | `scripts/`(파이썬·노드), `dashboard/template.html`(화면), `dashboard/bt/`(백테스트 엔진), `tests/` |
| 스킬 6개 | `skills/` — 일일 작업 절차가 모두 여기 있습니다(아래 9장) |
| **백테스트 원본** | `data/backtest/raw/bt_raw.sqlite`(약 270 MB, 2023-11-01 ~ 2026-12-02 KRX 전 종목 일봉·외국인/기관 수급·지수) |
| 백테스트 시세 조각 | `docs/bt/*.js`(약 60 MB, 웹 화면이 읽는 월별 조각) + `data/bt_defaults.json`(20개 기법 기본값 결과) |
| 누적 기록 | 2026-01-02 ~ 2026-12-03 일일 리포트 225일, 테마 분류표(큰 틀 53개 / 작은 틀 301개), 종목 분석 문서, 선물 포지션·거래주체 수급 이력, 캘린더 |

| 빠져 있음 | 대신 할 일 |
|---|---|
| 원 제작자의 앱 이름·GitHub 주소 | `{{APP_NAME}}`, `{{GITHUB_USER}}`, `{{REPO_NAME}}` 자리표시자 → 3단계에서 내 값으로 |
| 원 제작자의 Supabase(관심종목 동기화) | 비어 있음 → 7단계(선택)에서 내 프로젝트 연결 |
| KRX·한국투자증권 계정/키 | 내 계정으로 발급 → 4단계 환경변수 |
| `reference/` 개인 엑셀, Notion 링크, git 이력, KIS 토큰 | 필요 없음. 스킬 문서에 `reference/테마일지_9월.xlsx`가 언급돼도 무시하세요(규칙은 문서에 다 적혀 있음) |
| 빌드 결과 `dashboard/index.html`, `docs/index.html` | 5단계에서 내 설정으로 다시 빌드 |

> 누적 기록은 지워도 되는 개인정보가 아니라 시장 기록입니다. 빌드는 리포트가 최소 1일 있어야 하고, 종목 분석(최근 25거래일)·통계 탭은 이력이 있어야 제대로 보이므로 **그대로 두고 이어서 쌓는 것을 권장**합니다.

---

## 1. 준비물 (🙋 사용자 작업 — 미리 해 두면 빠릅니다)

### 1-1. 프로그램

| 프로그램 | 필수 | 버전 | 설치 |
|---|---|---|---|
| Claude Code | 필수 | 최신 | https://code.claude.com 안내대로 설치 후 `claude` 실행, `/login` |
| Claude 구독 | 필수 | Pro 이상 | Claude in Chrome 연동은 Anthropic 직접 플랜(Pro·Max·Team·Enterprise)에서만 됩니다. API 키 로그인으로는 Chrome 연동이 꺼집니다 |
| Python | 필수 | 3.10 이상 (원 제작자 3.12) | https://www.python.org — Windows는 설치 첫 화면에서 **Add python.exe to PATH** 체크 |
| Node.js | 필수 | 20 이상 (원 제작자 v24) | https://nodejs.org LTS. 백테스트 엔진 테스트·기본값 계산에 사용 |
| Git | 필수 | 아무 최신 | https://git-scm.com (Windows는 Git Bash 포함) |
| Google Chrome | 권장 | 최신 | 인포스탁 글 읽기용(Claude in Chrome 확장) |
| GitHub CLI (`gh`) | 선택 | 최신 | https://cli.github.com — 있으면 저장소 생성을 Claude가 대신 할 수 있음 |
| JDK 21 + Android SDK | 선택 | — | 안드로이드 앱(APK)을 만들 때만 (10단계) |

### 1-2. 계정·키

| 계정 | 필수 | 어디서 | 무엇을 얻나 |
|---|---|---|---|
| KRX 정보데이터시스템 회원 | 필수 | https://data.krx.co.kr 회원가입(무료) | 아이디·비밀번호 → `KRX_ID`, `KRX_PW` (pykrx 1.2.8부터 로그인 필요) |
| 한국투자증권 계좌 + KIS Developers | 필수 | ① 한국투자증권 계좌 개설(비대면 가능) ② 홈페이지/앱에서 **모의투자** 신청 ③ https://apiportal.koreainvestment.com 로그인 → API 신청에서 **모의투자 계좌**로 신청 | 앱키·앱시크릿 → `KIS_APP_KEY`, `KIS_APP_SECRET` |
| GitHub | 필수(웹 배포 시) | https://github.com 가입 | 아이디 → 웹 주소 `https://<아이디>.github.io/<저장소>/` |
| Supabase | 선택 | https://supabase.com (무료) | 관심종목 탭에서 고친 내용(테마 삭제·추가, 대장주 지정)을 웹·폰이 공유. 없으면 브라우저마다 따로 저장 |
| 인포스탁 | 선택 | https://www.infostock.co.kr | 지난 날짜 "특징 상한가 및 급등종목"은 **로그인 없이** 읽힘. 무료 회원은 몇몇 페이지용 |

> KIS 화면 이름·메뉴 위치는 바뀔 수 있습니다. 핵심은 "**모의투자** 계좌용 Open API 앱키/앱시크릿"입니다. 이 프로젝트의 `scripts/kis_client.py`는 모의투자 서버(`openapivts.koreainvestment.com:29443`)에만 접속하고 **시세 조회만** 합니다(주문 없음). 모의투자 API는 초당 2건 제한이라 일부 스크립트가 수 분 걸립니다.

---

## 2. 키트 풀기와 첫 점검

1. 🙋 zip을 원하는 곳에 풉니다. **경로에 한글·공백이 있어도 동작**하지만, OneDrive 동기화 폴더는 피하세요(270 MB sqlite가 계속 동기화됨).
2. 🙋 그 폴더에서 터미널을 열고 `claude` 실행 → 맨 위 문장 입력.
3. Claude: 점검 스크립트 실행
   ```bash
   python setup/doctor.py
   ```
   - 이 단계에선 환경변수·자리표시자·빌드 결과가 XX인 것이 정상입니다. **프로그램(1)과 키트 파일(4)**만 OK인지 봅니다.
   - Windows에서 `python`이 Microsoft Store를 열면: 설정 > 앱 > 고급 앱 설정 > 앱 실행 별칭에서 python.exe 별칭을 끄고 python.org 설치본을 쓰도록 안내.
4. Claude: 파이썬 패키지 설치
   ```bash
   python -m pip install -r requirements.txt
   ```
   - 확인: `python setup/doctor.py`의 "2) 파이썬 패키지"가 모두 OK.

---

## 3. 내 정보 넣기 (앱 이름·GitHub 주소)

Claude: 사용자에게 아래 3가지를 **한 번에** 묻습니다(AskUserQuestion 사용 가능). 비밀번호가 아니라 웹페이지에 공개되는 값입니다.

| 항목 | 예 | 들어가는 곳 |
|---|---|---|
| 앱 이름 | `테마 레이더`, `OO의 투자` | 브라우저 탭 제목, 사이드바 상단, 안드로이드 앱 이름 |
| GitHub 아이디 | `my-id` | 웹 주소, 스킬 문서의 배포 안내 |
| 저장소 이름 | `theme-radar` | 웹 주소 끝부분 |

그다음:
```bash
cp setup/profile.example.json setup/profile.json    # Windows PowerShell: Copy-Item setup/profile.example.json setup/profile.json
# setup/profile.json 의 appName / githubUser / repoName 을 채움 (Supabase 두 칸은 7단계 전까지 빈칸 "")
python setup/apply_profile.py
```
- 확인: 마지막 줄 `완료 — 배포 주소: https://…github.io/…/`, `python setup/apply_profile.py --check` 의 "남은 자리표시자: 없음".
- `setup/profile.json`은 `.gitignore`에 들어 있어 커밋되지 않습니다.
- 나중에 앱 이름을 바꾸려면: `dashboard/template.html`의 `<title>`과 `brand-name` 두 곳, `mobile-app/capacitor.config.json`의 `appName`을 직접 고치고 다시 빌드.

---

## 4. 비밀값을 환경변수로 넣기 (🙋 사용자 작업 — 가장 중요)

**규칙**: KRX 비밀번호와 KIS 앱시크릿은 **Claude 채팅창에 절대 입력하지 않습니다.** `! 명령`으로 넣는 것도 대화 기록에 남으므로 금지입니다. 파일(`.env`, 코드, 문서)에도 쓰지 않습니다. 사용자가 **별도 창**에서 직접 넣고, Claude는 "있는지"만 확인합니다.

필요한 4개: `KRX_ID`, `KRX_PW`, `KIS_APP_KEY`, `KIS_APP_SECRET`

**Windows** (둘 중 하나)
- 방법 A(화면): 시작 메뉴에서 "시스템 환경 변수 편집" → [환경 변수] → **사용자 변수** [새로 만들기] → 이름/값 입력, 4개 반복 → 확인.
- 방법 B(별도 PowerShell 창 — Claude 창 말고):
  ```powershell
  [Environment]::SetEnvironmentVariable("KRX_ID", "여기에_아이디", "User")
  [Environment]::SetEnvironmentVariable("KRX_PW", "여기에_비밀번호", "User")
  [Environment]::SetEnvironmentVariable("KIS_APP_KEY", "여기에_앱키", "User")
  [Environment]::SetEnvironmentVariable("KIS_APP_SECRET", "여기에_앱시크릿", "User")
  ```
  입력 후 그 창의 기록이 남지 않게 창을 닫습니다.

**macOS / Linux**: `~/.zshrc`(또는 `~/.bashrc`) 맨 아래에 직접 편집기로 추가
```bash
export KRX_ID="여기에_아이디"
export KRX_PW="여기에_비밀번호"
export KIS_APP_KEY="여기에_앱키"
export KIS_APP_SECRET="여기에_앱시크릿"
```

그다음 🙋 **Claude Code와 터미널을 완전히 껐다가 다시 켭니다**(새 환경변수는 새로 연 프로그램에만 보임). 다시 켠 뒤 "4단계 끝났어, 이어서 해줘"라고 입력.

Claude: 확인
```bash
python setup/doctor.py               # "3) 환경변수" 4개 모두 OK (값은 출력 안 됨)
python setup/check_connections.py    # KIS 토큰 발급 + KRX 코스피 종목 목록 조회 (읽기만 함)
```
- KIS 실패(401·403): 모의투자용 키인지, 앱키/시크릿이 바뀌지 않았는지 확인. 토큰은 1분에 1번만 발급되니 연속 실패 시 1분 기다린 뒤 재시도. 발급된 토큰은 `data/kis_token_cache.json`에 저장되고 git에서 제외돼 있습니다.
- KRX 실패: data.krx.co.kr에 그 아이디/비밀번호로 웹 로그인이 되는지 확인. pykrx는 import할 때 로그인 아이디를 화면에 찍기 때문에 점검 스크립트는 그 출력을 숨깁니다.

---

## 5. 테스트와 첫 빌드

```bash
node --test tests/bt                          # 백테스트 엔진 테스트 — 모두 pass
python -m unittest discover -s tests/py       # 파이썬 테스트 — OK
python scripts/build_dashboard.py             # dashboard/index.html + docs/index.html 생성
```
- Windows에서 한글이 깨지거나 `UnicodeEncodeError`가 나면 앞에 환경변수 `PYTHONIOENCODING=utf-8`을 붙여 실행(PowerShell: `$env:PYTHONIOENCODING="utf-8"; python ...`).
- 빌드 출력의 `경고:` 줄은 "오늘 데이터가 아직 없다"는 뜻인 경우가 많습니다(예: 거래주체 순매수·선물 해석 누락). 이것은 8단계 일일 작업을 한 번 돌리면 사라집니다. `빌드 완료`가 찍히면 성공.
- 확인: `dashboard/index.html`을 브라우저로 열어(더블클릭) 탭 8개가 보이고, 사이드바 위에 3단계의 앱 이름이 보이는지. **분석 › 매매기법 백테스트**에서 기법 하나를 골라 [실행] → 자산곡선이 그려지면 백테스트 데이터까지 정상입니다(로컬 파일은 `../docs/bt/` 조각을 읽음).
- 스크립트 전체 검증을 한 번에: `bash scripts/verify-task.sh`(Git Bash/macOS 터미널).

---

## 6. GitHub 저장소와 웹 배포 (GitHub Pages)

> 무료 GitHub Pages는 **공개 저장소**에서만 됩니다. 공개 저장소에는 코드와 `data/`의 기록(리포트·테마 분류 등)이 모두 공개됩니다. 키·비밀번호·토큰은 .gitignore와 환경변수로 빠져 있어 올라가지 않습니다. 백테스트 원본 sqlite(270 MB)도 .gitignore 대상이라 올라가지 않고 내 컴퓨터에만 있습니다(웹 화면은 `docs/bt/` 조각만 씀).

Claude:
```bash
git init -b main
git add -A
git status --short | grep -E "kis_token|\.env|profile\.json|bt_raw\.sqlite"   # 아무것도 안 나와야 정상
git commit -m "테마 레이더 초기 설치"
```
저장소 만들기 — 둘 중 하나:
- `gh`가 있고 로그인돼 있으면(`gh auth status`): 사용자 확인을 받은 뒤 `gh repo create <저장소이름> --public --source . --push`
- 없으면 🙋 사용자가 https://github.com/new 에서 **같은 이름**으로 Public 저장소 생성(README 추가 체크 해제) → Claude가
  ```bash
  git remote add origin https://github.com/<아이디>/<저장소이름>.git
  git push -u origin main
  ```
  (처음 푸시 때 브라우저 로그인 창이 뜨면 🙋 사용자가 로그인)

🙋 Pages 켜기: 저장소 → **Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main`, 폴더: `/docs` → Save.**
- 확인: 1~3분 뒤 `https://<아이디 소문자>.github.io/<저장소이름>/` 접속 → 대시보드가 보이면 성공(처음엔 404가 잠깐 나올 수 있음).
- 이후 화면 갱신은 항상 **빌드 → 커밋 → 푸시**까지 해야 웹에 반영됩니다. 커밋·푸시는 사용자가 요청할 때만 합니다.

---

## 7. (선택) Supabase — 관심종목 수정 내용을 웹·폰이 공유

없으면 관심종목 탭의 ⋮ 메뉴 수정(테마 삭제·추가, 대장주 지정, 해외 탭 국내 종목 추가)이 **그 브라우저에만** 저장됩니다. 나머지 기능은 모두 똑같이 동작합니다.

1. 🙋 https://supabase.com → New project (지역은 Seoul 권장, DB 비밀번호는 아무 데도 쓸 일 없으니 안전하게 보관만).
2. 🙋 왼쪽 **SQL Editor** → `setup/supabase_schema.sql` 내용을 통째로 붙여 넣고 **Run** (Claude가 파일 내용을 보여 줄 수 있음).
3. 🙋 **Project Settings → API Keys**(또는 Data API)에서 두 값을 복사해 Claude에게 알려 주거나 직접 `setup/profile.json`에 넣기:
   - Project URL: `https://<프로젝트ID>.supabase.co`
   - **Publishable key** (`sb_publishable_…`) — 옛 화면이면 `anon` `public` 키.
   - ⚠️ **secret / service_role 키는 절대 넣지 않습니다.** 이 값은 웹페이지에 그대로 들어가는 공개용이어야 하고, `apply_profile.py`가 secret 키를 넣으면 거부합니다.
   - 이 두 값은 공개용이라 채팅에 붙여 넣어도 됩니다(KRX/KIS 비밀값과 다름).
4. Claude: `python setup/apply_profile.py` 다시 실행 → `data/supabase_config.json` 저장 + `.github/workflows/supabase-keepalive.yml` 설치 → 빌드 → (사용자 요청 시) 커밋·푸시.
5. 확인: 웹에서 관심종목 탭 ⋮ 메뉴로 대장주를 하나 바꾼 뒤 다른 브라우저(또는 폰)에서 새로고침 → 같게 보이면 성공.
- 무료 Supabase는 1주일 활동이 없으면 일시정지됩니다. 설치된 워크플로가 3일마다 가볍게 조회해 막고, 실패하면 GitHub이 메일로 알려 줍니다. (공개 저장소의 예약 워크플로는 저장소에 60일간 커밋이 없으면 GitHub이 꺼 버리니, 그때는 Actions 탭에서 다시 켭니다.)

---

## 8. 첫 일일 작업 (실제로 돌려 보기)

장 마감 뒤 **같은 날 저녁**(KRX 수급 자료가 올라온 뒤, 예: 18시 이후)에 Claude Code에서:
```
오늘 스크리닝 해줘
```
Claude는 `skills/daily-market-report/SKILL.md`를 읽고 그 절차를 그대로 따릅니다. 큰 흐름:
1. `python scripts/market_screen.py` — 거래대금·등락률 기준 종목 스크리닝(당일이면 KIS로 KRX+넥스트레이드 통합 보정)
2. 종목별 상승 이유 뉴스 조사(WebSearch) → 테마(작은 틀) 부여 → 큰 틀(`data/theme_taxonomy.json`)로 묶어 1~3위
3. 지난 날짜는 인포스탁 "특징 상한가 및 급등종목"으로 소급 검증(Claude in Chrome)
4. `data/daily_reports.json`, `data/daily_detail_with_reasons.json`에 그날 추가
5. 캘린더(3-1), 종목 분석(3-2: `thesis_targets.py` → `tech_check.py` → `data/theses/*.md`), 선물 포지션(3-3: `fetch_investor_flows.py` → `futures_position.py` → `data/futures_notes.json`)
6. `fetch_recent_prices.py --today` → `build_dashboard.py`
7. 사용자가 원하면 커밋·푸시

- 소요: 종목 수에 따라 20~60분(대부분 뉴스 조사). 종목이 10개 넘으면 Claude가 fork 서브에이전트에 조사를 맡깁니다.
- **며칠 밀렸을 때**: "11/28부터 오늘까지 밀린 거 스크리닝 해줘" — 지난 날짜는 인포스탁 기준으로 씁니다(스킬 문서 규칙).
- **선물 포지션은 그날 안에** 돌려야 합니다: 미결제약정·이론 베이시스는 KIS가 "실행 시점 값"만 주기 때문입니다.
- 새 작은 틀 테마가 나오면 Claude가 큰 틀을 물어볼 수 있습니다(스킬 규칙: 맞는 인포스탁 큰 틀이 없으면 사용자 확인).

---

## 9. 스킬 · MCP · 플러그인 정리

### 9-1. 프로젝트 스킬 (키트에 포함, 설치 불필요)

스킬은 `.claude/skills/`가 아니라 **`skills/` 폴더**에 있습니다. `CLAUDE.md`가 `@AGENTS.md`를 불러오고, `AGENTS.md` 5장이 "필요하면 `skills/`를 확인하라"고 지시하는 방식이라 Claude Code·Codex·Gemini 어느 도구에서도 똑같이 쓰입니다. 그래서 `/스킬이름` 슬래시 명령 목록에는 안 보이는 게 정상이고, 아래 말로 부르면 됩니다.

| 스킬 | 이렇게 말하면 | 하는 일 |
|---|---|---|
| `daily-market-report` | "오늘 스크리닝 해줘", "일일 리포트", "대시보드 업데이트" | 일일 전체 절차(스크리닝→재료 조사→테마 순위→캘린더·종목 분석·선물→빌드). **스크리닝 전 반드시 읽음** |
| `theme-thesis` | "종목 분석", "주도주 분석", "투자 논리" | 1~3위 테마별 25거래일 등장 1~3위(최대 9종목) 논리 문서 `data/theses/<종목>.md` |
| `catalyst-calendar` | "캘린더", "다음 달 매크로 일정", "CPI 결과 넣어줘" | `data/catalysts.json` 일정 추가·결과값 채우기 |
| `futures-flow` | "선물 수급", "외국인 선물", "베이시스", "만기 영향" | 선물 포지션 쉬운 해석 `data/futures_notes.json`. 근거 문서 `guides/선물_수급_정리.docx` |
| `us-kr-sector-mapping` | "엔비디아 오르면 한국 뭐가 움직여?", "섹터 매핑 추가" | 미국↔한국 연관 종목 표 → 관심종목(해외) 탭 |
| `skill-creator` | "이 작업 스킬로 만들어줘" | 새 스킬 작성 규칙 |

스킬 문서 안의 "(2026-11-23 사용자 지시)" 같은 표시는 **원 제작자의 취향**입니다. 새 사용자는 원하는 대로 바꿔 달라고 하면 됩니다(예: "상승 이유를 한 문장으로만 써줘" → Claude가 스킬 문서를 고침).

### 9-2. Claude Code 기본 도구 (설치 불필요, 켜져 있어야 함)

| 도구 | 용도 |
|---|---|
| WebSearch / WebFetch | 상승 이유 뉴스, 캘린더 일정·결과값, 종목 분석 근거 |
| Agent(fork 서브에이전트) | 종목이 많을 때 뉴스 조사를 나눠 맡김 |
| Bash / PowerShell, 파일 읽기·쓰기 | 스크립트 실행, JSON·문서 수정 |

### 9-3. MCP / 확장

| 이름 | 필수 | 용도 | 설치 |
|---|---|---|---|
| **Claude in Chrome** | 권장 | 인포스탁 글 목록 클릭·본문 표 읽기(지난 날짜 상승 이유 소급 검증). 없으면 뉴스 검색만으로 진행 | ① Chrome 웹스토어에서 **Claude** 확장 설치(https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn, 1.0.36 이상) ② 확장에 같은 Claude 계정으로 로그인 ③ Claude Code에서 `/chrome` → 연결 확인, "Enabled by default" 켜기(또는 매번 `claude --chrome`으로 시작) ④ 처음 인포스탁에 접근할 때 뜨는 사이트 허용 창에서 허용 |
| Notion | 불필요 | 예전 리포트 저장처였으나 2026-10-20에 절차에서 뺐음 | — |

- Chrome 연동은 WSL에서는 안 됩니다(Windows 그대로 쓰기). 네이버 카페는 쓰지 않습니다(스킬 규칙).
- 인포스탁 당일 글·일부 종목 페이지는 로그인이 필요합니다. 그때 Claude가 로그인을 요청하면 🙋 사용자가 Chrome에서 직접 로그인합니다(비밀번호를 Claude에게 주지 않음).

### 9-4. 플러그인

**필수 플러그인 없음.** 스킬 문서에 나오는 `equity-research` 플러그인(`thesis-tracker`, `catalyst-calendar`)은 "틀을 참고했다"는 출처 표시일 뿐이고, 필요한 형식은 프로젝트 스킬에 모두 들어 있습니다. 그 플러그인은 공식 마켓플레이스(`claude-plugins-official`)에 없으므로 찾지 않아도 됩니다.

### 9-5. 다른 AI 도구

`AGENTS.md`(Codex), `GEMINI.md`(Gemini/Antigravity)도 같이 들어 있어 같은 폴더를 다른 도구로 열어도 같은 규칙을 따릅니다. 단 Claude in Chrome이 없는 도구는 인포스탁 검증 대신 뉴스 검색만 합니다.

---

## 10. 백테스트 데이터

| 파일 | 크기 | 내용 | git |
|---|---|---|---|
| `data/backtest/raw/bt_raw.sqlite` | 약 270 MB | 표 `px`(일봉 약 214만 행), `flow`(외국인·기관 순매수 약 197만 행), `idx`(코스피·코스닥 지수), `info`(상장·상장폐지 정보) | 제외(.gitignore) |
| `docs/bt/px_YYYYMM.js`, `flow_YYYYMM.js`, `meta.js`, `index.js` | 약 60 MB | 웹 화면이 [실행] 때 내려받는 월별 조각(2023-11 ~ 2026-12, 2,190종목, 기준일 2026-12-02) | 포함 |
| `data/bt_defaults.json` | 약 120 KB | 20개 기법 기본값 결과(비교표 첫 화면) | 포함 |
| `data/backtest/bt_build_report.json` | 작음 | 조각 만들 때의 매칭·제외 보고 | 제외 |

**그대로 쓰기**: 아무것도 할 필요 없습니다. 5단계 빌드만 하면 분석 탭이 동작합니다.

**최신 날짜까지 늘리기**(사용자가 원할 때만, KRX 키 필요, 날짜 단위 이어받기라 받은 날은 건너뜀):
```bash
python scripts/fetch_bt_raw.py 20231101 20261231     # 끝 날짜 = 원하는 날(YYYYMMDD). 하루 몇 초, 밀린 날 수만큼
python scripts/build_bt_data.py                       # 원본 → docs/bt/*.js (+ dashboard/bt 로컬 복사본)
node scripts/bt_run.js --defaults                     # 기본값 결과 → data/bt_defaults.json
python scripts/build_dashboard.py
```
- 엔진(`dashboard/bt/engine.js`, `strategies.js`)을 고치면 반드시 `node --test tests/bt`.
- `thesis_targets.py`도 이 sqlite에서 종목코드를 찾으므로 지우지 마세요.

---

## 11. (선택) 안드로이드 앱

웹 주소를 감싸는 앱(Capacitor)입니다. 앱은 GitHub Pages 주소를 띄우기만 하므로 웹을 갱신하면 앱도 바로 최신입니다. 절차는 `mobile-app/README.md`에 있습니다(JDK 21 + Android SDK, `npm install` → `npx cap add android` → `gradlew assembleDebug` → APK를 폰에 설치). 3단계에서 주소와 앱 이름이 이미 들어가 있습니다. 패키지 ID(`com.investor.themeradar`)를 바꾸려면 `capacitor.config.json`의 `appId`를 고친 뒤 `android/`를 새로 만드세요.

---

## 12. 문제 해결

| 증상 | 해결 |
|---|---|
| `KeyError: 'KIS_APP_KEY'` / `KRX_ID` 관련 오류 | 4단계 환경변수 후 Claude Code·터미널을 **다시 켰는지** |
| KIS `403`, `EGW00133`(토큰 발급 제한) | 1분 기다렸다가 재시도. 실전투자 키를 넣지 않았는지 확인(모의투자 전용 코드) |
| KIS 호출이 느림 | 정상 — 모의투자 초당 2건 제한. `fetch_recent_prices.py`(옵션 없음)는 약 3~5분 |
| 빌드 시 `max() iterable argument is empty` | `data/daily_reports.json`이 비어 있음 — 키트의 기록을 지우지 말 것 |
| 분석 탭 [실행] 후 "시세 조각을 못 읽음" | `docs/bt/`가 있는지. 로컬 파일로 열 땐 `dashboard/index.html`이 `../docs/bt/`를 읽음 |
| 웹 주소가 404 | Pages 설정(main, /docs) 확인 후 몇 분 대기. 저장소가 Public인지 |
| 관심종목 수정이 폰에 안 보임 | 7단계 Supabase 설정 여부, 프로젝트가 일시정지(Paused)됐는지 Supabase 대시보드에서 확인 |
| `UnicodeEncodeError`, 한글 깨짐(Windows) | `PYTHONIOENCODING=utf-8` 설정 |
| Claude가 스킬을 안 읽고 진행 | "skills/daily-market-report/SKILL.md 먼저 읽고 해줘"라고 명시 |
| 빌드 `경고(캘린더): … 결과값이 비어 있음` | 다음 스크리닝 때 Claude가 채우는 목록(정상) |

---

## 13. 설치 완료 체크리스트 (Claude가 마지막에 보고)

- [ ] `python setup/doctor.py` → 필수 항목 모두 통과
- [ ] `node --test tests/bt`, `python -m unittest discover -s tests/py` 통과
- [ ] `python scripts/build_dashboard.py` → 빌드 완료, 로컬에서 8개 탭과 내 앱 이름 확인
- [ ] 분석 탭 백테스트 [실행] → 결과 표시
- [ ] (배포 시) `https://<아이디>.github.io/<저장소>/` 접속 확인
- [ ] (선택) Supabase 동기화, Claude in Chrome 연결, 안드로이드 앱
- [ ] 사용자에게 매일 쓰는 말 안내: "오늘 스크리닝 해줘"
