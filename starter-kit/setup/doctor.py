# -*- coding: utf-8 -*-
"""
설치 상태 점검 (키트 맨 위 폴더에서):  python setup/doctor.py
프로그램·패키지·환경변수(있는지만, 값은 절대 출력하지 않음)·키트 파일·자리표시자를 확인한다.
pykrx는 import만 해도 KRX 로그인을 시도하므로 여기서는 설치 여부만 본다.
"""
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ok_all = True


def line(ok, label, detail="", required=True):
    global ok_all
    mark = "OK " if ok else ("XX " if required else "-- ")
    if not ok and required:
        ok_all = False
    print(f"  [{mark}] {label}" + (f" — {detail}" if detail else ""))


def version_of(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


print("1) 프로그램")
py = sys.version_info
line(py >= (3, 10), f"Python {platform.python_version()}", "3.10 이상 필요(원 제작자 3.12)")
node = version_of(["node", "--version"]) if shutil.which("node") else ""
m = re.match(r"v(\d+)", node)
line(bool(m) and int(m.group(1)) >= 20, f"Node.js {node or '없음'}", "20 이상 필요(node --test 사용, 원 제작자 v24)")
line(bool(shutil.which("git")), "Git", version_of(["git", "--version"]) or "없음")
line(bool(shutil.which("gh")), "GitHub CLI(gh)", "선택 — 없으면 웹에서 저장소를 만들면 됨", required=False)

print("2) 파이썬 패키지")
for mod in ("pykrx", "pandas", "numpy", "requests"):
    line(importlib.util.find_spec(mod) is not None, mod, "python -m pip install -r requirements.txt")
try:
    from zoneinfo import ZoneInfo
    ZoneInfo("America/New_York")
    line(True, "시간대 데이터(zoneinfo)")
except Exception:
    line(False, "시간대 데이터(zoneinfo)", "pip install tzdata")

print("3) 환경변수 (값은 출력하지 않음)")
for name, why in (("KRX_ID", "pykrx KRX 로그인"), ("KRX_PW", "pykrx KRX 로그인"),
                  ("KIS_APP_KEY", "한국투자증권 모의투자 Open API"), ("KIS_APP_SECRET", "한국투자증권 모의투자 Open API")):
    line(bool(os.environ.get(name)), name, "설정됨" if os.environ.get(name) else f"없음 — {why}. SETUP_GUIDE.md 4단계")

print("4) 키트 파일")
sq = ROOT / "data" / "backtest" / "raw" / "bt_raw.sqlite"
line(sq.exists() and sq.stat().st_size > 100e6, "백테스트 원본 data/backtest/raw/bt_raw.sqlite",
     f"{sq.stat().st_size / 1e6:.0f} MB" if sq.exists() else "없음 — 키트 zip을 다시 풀 것")
meta = ROOT / "docs" / "bt" / "meta.js"
line(meta.exists(), "분석 탭 시세 조각 docs/bt/", f"{len(list((ROOT / 'docs' / 'bt').glob('*.js')))}개 파일" if meta.exists() else "없음")
for rel in ("data/daily_reports.json", "data/daily_detail_with_reasons.json", "data/theme_taxonomy.json",
            "dashboard/template.html", "dashboard/vendor/d3.v7.9.0.min.js", "dashboard/bt/engine.js"):
    line((ROOT / rel).exists(), rel)
line((ROOT / "dashboard" / "index.html").exists(), "dashboard/index.html (빌드 결과)",
     "있음" if (ROOT / "dashboard" / "index.html").exists() else "아직 없음 — python scripts/build_dashboard.py", required=False)

print("5) 개인 설정")
left = []
for p in ROOT.rglob("*"):
    if p.is_file() and p.suffix in (".md", ".html", ".json", ".py", ".yml") and p.name != "SETUP_GUIDE.md" \
            and not any(x in p.parts for x in ("setup", "bt", "backtest", "node_modules", ".git")):
        if re.search(r"\{\{(APP_NAME|GITHUB_USER|REPO_NAME)\}\}", p.read_text(encoding="utf-8", errors="ignore")):
            left.append(p.relative_to(ROOT).as_posix())
line(not left, "자리표시자 모두 적용", f"남은 파일 {left} — python setup/apply_profile.py" if left else "")
cfg = json.loads((ROOT / "data" / "supabase_config.json").read_text(encoding="utf-8"))
line(bool(cfg.get("url")), "Supabase 동기화", "켜짐" if cfg.get("url") else "꺼짐(선택 — 관심종목 수정이 기기 간 공유 안 됨)", required=False)
line((ROOT / ".git").exists(), "git 저장소", "있음" if (ROOT / ".git").exists() else "아직 없음 — SETUP_GUIDE.md 6단계", required=False)

print("\n결과:", "필수 항목 모두 통과" if ok_all else "XX 항목을 해결하세요")
sys.exit(0 if ok_all else 1)
