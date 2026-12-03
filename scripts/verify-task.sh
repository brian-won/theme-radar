#!/usr/bin/env bash
# verify-task.sh — 커밋/작업 완료 전 자동 검증 스크립트 (2026-12-03 1~3단계 채움)
#
# 실행: bash scripts/verify-task.sh   (실패하면 0이 아닌 코드로 끝나고 이유를 출력)
#   1. 비밀값 유출 검사   2. 데이터·빌드 정합성   3. 문법 검사(+ruff 있으면 린트)   4. 테스트
#
# git pre-commit hook으로 연동하는 방법(연결하면 검사 실패 시 커밋이 막힘):
#   cp scripts/verify-task.sh .git/hooks/pre-commit
# (Husky 등 별도 hook 관리 도구를 쓴다면 해당 도구 설정에서 이 스크립트를 호출하세요.)

set -e
cd "$(git rev-parse --show-toplevel 2>/dev/null || dirname "$0"/..)"
export PYTHONIOENCODING=utf-8
PY=$(command -v python || command -v python3 || true)

echo "🔍 [Harness Verification] Starting automated checks..."

# 1. 비밀값 유출 검사 — 토큰·.env 파일이 git에 올라가거나, 코드에 실제 키 값이 박혔는지
echo "🔐 [1/4] Checking for leaked secrets..."
TRACKED_OR_STAGED=$( { git ls-files; git diff --cached --name-only; } 2>/dev/null | sort -u )
BAD_FILES=$(echo "$TRACKED_OR_STAGED" | grep -E '(^|/)(\.env|kis_token[^/]*)$' || true)
if [ -n "$BAD_FILES" ]; then
    echo "❌ [FAIL] 비밀 파일이 git 추적/커밋 대상에 있습니다 (.gitignore 확인 후 git rm --cached):"
    echo "$BAD_FILES"
    exit 1
fi
# 영문·숫자 8자 이상 실제 값이 대입된 경우만 잡는다(문서의 "여기에_앱키" 같은 자리표시자는 통과)
HARDCODED=$(git grep -nE "(KRX_ID|KRX_PW|KIS_APP_KEY|KIS_APP_SECRET)[\"']?[[:space:]]*[:=][[:space:]]*[\"'][A-Za-z0-9+/_-]{8,}[\"']" -- . ':!*.example' 2>/dev/null || true)
if [ -n "$HARDCODED" ]; then
    echo "❌ [FAIL] 코드/문서에 키 값이 직접 적혀 있습니다 (환경변수로 옮기고 키를 재발급하세요):"
    echo "$HARDCODED"
    exit 1
fi
echo "   통과"

# 2. 데이터·빌드 정합성 — 정식 data JSON이 깨지지 않았는지, 두 빌드 결과가 같은지
echo "🧩 [2/4] Checking data files & build output..."
if [ -n "$PY" ]; then
    "$PY" - <<'PYEOF' || { echo "❌ [FAIL] 깨진 JSON 파일이 있습니다."; exit 1; }
import json, subprocess, sys
files = [f for f in subprocess.run(["git", "ls-files", "data/*.json"], capture_output=True, text=True,
                                   encoding="utf-8").stdout.splitlines() if f]
bad = []
for f in files:
    try:
        with open(f, encoding="utf-8") as fh:
            json.load(fh)
    except FileNotFoundError:
        pass  # 삭제 예정 파일
    except Exception as e:
        bad.append(f"{f}: {e}")
for b in bad:
    print("   " + b)
print(f"   JSON {len(files)}개 확인")
sys.exit(1 if bad else 0)
PYEOF
else
    echo "⚠️  [SKIP] python 이 없어 JSON 검사를 건너뜁니다."
fi
if [ -f dashboard/index.html ] && [ -f docs/index.html ]; then
    cmp -s dashboard/index.html docs/index.html || { echo "❌ [FAIL] dashboard/index.html 과 docs/index.html 이 다릅니다 — python scripts/build_dashboard.py 로 다시 빌드하세요."; exit 1; }
    if [ dashboard/template.html -nt docs/index.html ]; then
        echo "⚠️  [WARN] template.html 이 빌드 결과보다 최근에 수정됐습니다 — 빌드를 잊지 않았는지 확인하세요."
    fi
fi
echo "   통과"

# 3. 문법 검사(린트) — 실행하지 않고 코드만 읽어 문법 오류를 찾는다. ruff가 설치돼 있으면 심각한 오류(정의 안 된 이름 등)도 검사
echo "🧹 [3/4] Running syntax check & lint..."
if [ -n "$PY" ]; then
    "$PY" - <<'PYEOF' || { echo "❌ [FAIL] 파이썬 문법 오류가 있습니다."; exit 1; }
import glob, sys
bad = 0
for f in sorted(glob.glob("scripts/*.py") + glob.glob("tests/py/*.py")):
    try:
        with open(f, encoding="utf-8") as fh:
            compile(fh.read(), f, "exec")
    except SyntaxError as e:
        print(f"   {f}:{e.lineno}: {e.msg}")
        bad += 1
sys.exit(1 if bad else 0)
PYEOF
fi
if command -v node >/dev/null 2>&1; then
    for f in dashboard/bt/engine.js dashboard/bt/strategies.js scripts/*.js tests/bt/*.js; do
        [ -f "$f" ] || continue
        node --check "$f" || { echo "❌ [FAIL] 자바스크립트 문법 오류: $f"; exit 1; }
    done
fi
if command -v ruff >/dev/null 2>&1; then
    ruff check --select E9,F63,F7,F82 scripts tests/py || { echo "❌ [FAIL] ruff 린트 오류가 있습니다."; exit 1; }
else
    echo "   (ruff 미설치 — 문법 검사만 수행)"
fi
echo "   통과"

# 4. 테스트 실행 — 백테스트 엔진(JS) + 파이썬(종목 분석 대상·기술적 분석·선물 포지션·캘린더·문서 변환)
echo "🧪 [4/4] Running test suite..."
if command -v node >/dev/null 2>&1; then
    node --test tests/bt || { echo "❌ [FAIL] 백테스트 엔진 테스트가 실패했습니다 (node --test tests/bt)."; exit 1; }
else
    echo "⚠️  [SKIP] node 가 없어 백테스트 엔진 테스트를 건너뜁니다."
fi
if [ -n "$PY" ]; then
    "$PY" -m unittest discover -s tests/py || { echo "❌ [FAIL] 파이썬 테스트가 실패했습니다 (python -m unittest discover -s tests/py)."; exit 1; }
else
    echo "⚠️  [SKIP] python 이 없어 파이썬 테스트를 건너뜁니다."
fi

echo "✅ [DONE] 검증 완료 (비밀값·데이터·문법·테스트 4단계)."
exit 0
