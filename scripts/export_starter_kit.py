# -*- coding: utf-8 -*-
"""
다른 사람이 이 웹앱(테마 레이더 대시보드 + 일일 스크리닝 작업 환경)을 똑같이 만들 수 있도록
'설치 키트' 폴더와 zip 파일을 만든다. 개인정보는 빼거나 자리표시자({{...}})로 바꾸고,
백테스트 원본 데이터는 그대로 넣는다.

사용법:
  python scripts/export_starter_kit.py                # → ../theme-radar-starter-kit/ + ../theme-radar-starter-kit.zip
  python scripts/export_starter_kit.py --out D:/kit   # 출력 위치 지정 (폴더 이름은 그대로)
  python scripts/export_starter_kit.py --no-zip       # 폴더만 만들기

넣는 것:
  - git이 추적하는 파일 + 아직 커밋 안 한 새 파일(.gitignore 대상 제외) — 현재 작업 폴더 내용 그대로
  - 백테스트 원본 data/backtest/raw/bt_raw.sqlite, data/backtest/bt_build_report.json
  - starter-kit/ 안의 설치 안내(SETUP_GUIDE.md, setup/, requirements.txt)
빼는 것:
  - 빌드 결과(dashboard/index.html, docs/index.html — 개인 설정이 박혀 있어 받는 사람이 다시 빌드)
  - reference/(개인 엑셀), .claude/, .git/, KIS 토큰 캐시, 스크래치 파일
  - Supabase 주소·키, GitHub 주소, 대시보드 이름, Notion·Artifact 링크(→ 자리표시자 또는 삭제)
마지막에 개인정보 패턴이 남았는지 전체 검사해서 하나라도 있으면 실패로 끝낸다.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT_SRC = ROOT / "starter-kit"
KIT_NAME = "theme-radar-starter-kit"

# 키트에 넣지 않는 경로(앞부분 일치)
EXCLUDE_PREFIXES = (
    "dashboard/index.html",
    "docs/index.html",
    "starter-kit/",                 # 키트 원본은 아래에서 따로 펼쳐 넣는다
    "scripts/export_starter_kit.py",
    ".github/workflows/supabase-keepalive.yml",  # Supabase를 쓰는 사람만 setup/apply_profile.py가 설치
    ".claude/",
    "reference/",
)
# git 밖(.gitignore 대상)이지만 꼭 넣을 백테스트 원본
EXTRA_FILES = (
    "data/backtest/raw/bt_raw.sqlite",
    "data/backtest/bt_build_report.json",
)
TEXT_EXT = {".md", ".py", ".js", ".json", ".html", ".txt", ".yml", ".yaml", ".sh", ".sql", ".css", ".gitignore"}

# 자리표시자로 바꾸는 개인 값 (순서 중요: 긴 것부터)
REPLACEMENTS = [
    ("https://brian-won.github.io/theme-radar/", "https://{{GITHUB_USER}}.github.io/{{REPO_NAME}}/"),
    ("https://github.com/brian-won/theme-radar", "https://github.com/{{GITHUB_USER}}/{{REPO_NAME}}"),
    ("brian-won/theme-radar", "{{GITHUB_USER}}/{{REPO_NAME}}"),
    ("Won's 투자", "{{APP_NAME}}"),
]
# 이 패턴이 키트 어디에든 남아 있으면 실패 (개인 식별 정보)
FORBIDDEN = [
    r"brian-won", r"Won's", r"wonje", r"wonsf", r"gmail\.com",
    r"qhbkjxkxhuqbgepqmiff", r"sb_(publishable|secret)_[A-Za-z0-9_-]{10,}", r"NneM8HegJxE8z1AyTpiNrr",
    r"notion\.(so|com|site)/", r"Users[\\/]+www\b", r"/c/Users/www",
]


def git_files() -> list:
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, check=True).stdout
    files = sorted({p for p in out.decode("utf-8").split("\0") if p})
    return [p for p in files if (ROOT / p).is_file() and not p.startswith(EXCLUDE_PREFIXES)]


def scrub_text(rel: str, text: str) -> str:
    for old, new in REPLACEMENTS:
        text = text.replace(old, new)
    # Notion 링크(옛 기록 방식, 원 제작자 워크스페이스)는 통째로 지운다
    text = re.sub(r"\s*\(https?://(?:app\.|www\.)?notion\.(?:so|com|site)/[^\s)]*\)", "", text)
    text = re.sub(r"https?://(?:app\.|www\.)?notion\.(?:so|com|site)/[^\s\"')]*", "", text)
    if rel == "AGENTS.md":
        # 원본 저장소 전용 명령(키트 만들기)은 받는 쪽에 필요 없다
        text = "".join(ln for ln in text.splitlines(keepends=True) if "export_starter_kit.py" not in ln)
    if rel == "skills/daily-market-report/SKILL.md":
        # 4-B(원 제작자 개인 Claude Artifact 레거시 버전)는 통째로 뺀다
        text = re.sub(r"\*\*4-B\. Claude Artifact 버전.*?(?=^## 참고 파일)", "", text, flags=re.S | re.M)
        text = text.replace("두 가지 버전이 공존한다. 데이터 원본은 동일(`data/daily_reports.json` + `data/daily_detail_with_reasons.json`)하므로, 새 날짜 추가 시 두 버전 다 갱신할 것.",
                            "데이터 원본은 `data/daily_reports.json` + `data/daily_detail_with_reasons.json`이다.")
        text = text.replace("- `reference/테마일지_9월.xlsx` — 재료 문체·순위 규칙의 원본 예시",
                            "- (원 제작자 개인 엑셀 `reference/테마일지_9월.xlsx`는 키트에 없음 — 규칙은 이 문서에 모두 적혀 있음)")
    if rel == "mobile-app/capacitor.config.json":
        text = text.replace('"appName": "테마 레이더"', '"appName": "{{APP_NAME}}"')
    return text


def scrub_json(rel: str, text: str) -> str:
    if rel == "data/supabase_config.json":
        return json.dumps({"url": "", "anonKey": ""}, ensure_ascii=False, indent=2) + "\n"
    if rel == "data/daily_reports.json":
        rows = json.loads(text)
        for r in rows:
            r.pop("notionUrl", None)  # 원 제작자 Notion 페이지 링크
        return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    return scrub_text(rel, text)


def copy_file(rel: str, dest_root: Path, src_root: Path = ROOT, dest_rel: str | None = None):
    src, dst = src_root / rel, dest_root / (dest_rel or rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    is_text = src.suffix.lower() in TEXT_EXT or src.name == ".gitignore"
    if is_text and not rel.startswith("docs/bt/"):  # docs/bt는 시세 숫자뿐이라 그대로 복사(크기 큼)
        text = src.read_bytes().decode("utf-8")  # 줄바꿈(CRLF/LF)을 원본 그대로 유지
        new = scrub_json(rel, text) if src.suffix == ".json" else scrub_text(rel, text)
        if new == text:
            shutil.copy2(src, dst)
        else:
            dst.write_bytes(new.encode("utf-8"))
    else:
        shutil.copy2(src, dst)


def scan_forbidden(kit: Path) -> list:
    pats = [re.compile(p, re.I) for p in FORBIDDEN]
    hits = []
    for p in kit.rglob("*"):
        if not p.is_file() or p.suffix in (".sqlite",):
            continue
        if p.suffix == ".docx":
            with zipfile.ZipFile(p) as z:
                text = " ".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        elif p.suffix.lower() in TEXT_EXT or p.name == ".gitignore":
            text = p.read_text(encoding="utf-8", errors="ignore")
        else:
            continue
        for pat in pats:
            m = pat.search(text)
            if m:
                hits.append(f"{p.relative_to(kit)}: '{m.group(0)}'")
    return hits


def main():
    ap = argparse.ArgumentParser(description="다른 사람용 설치 키트 만들기")
    ap.add_argument("--out", default=str(ROOT.parent), help="키트 폴더·zip을 만들 위치 (기본: 프로젝트 상위 폴더)")
    ap.add_argument("--no-zip", action="store_true", help="zip 없이 폴더만")
    args = ap.parse_args()

    if not KIT_SRC.exists():
        sys.exit("starter-kit/ 폴더가 없습니다 (SETUP_GUIDE.md·setup/ 원본).")
    out_dir = Path(args.out).resolve()
    kit = out_dir / KIT_NAME
    if kit.exists():
        if not (kit / "SETUP_GUIDE.md").exists():
            sys.exit(f"{kit} 가 이미 있는데 키트 폴더가 아닙니다 — 지우지 않고 멈춥니다.")
        shutil.rmtree(kit)  # 예전에 이 스크립트가 만든 키트만 지운다
    kit.mkdir(parents=True)

    files = git_files()
    for rel in files:
        copy_file(rel, kit)
    for rel in EXTRA_FILES:
        if (ROOT / rel).exists():
            copy_file(rel, kit)
        else:
            print(f"경고: {rel} 가 없어 빠졌습니다 (백테스트 원본)")
    # 설치 안내: starter-kit/의 내용물을 키트 맨 위로
    kit_src_files = [p for p in KIT_SRC.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    for p in kit_src_files:
        rel = p.relative_to(KIT_SRC).as_posix()
        copy_file(rel, kit, src_root=KIT_SRC)
    # Supabase 유지용 워크플로는 선택 설치본으로
    wf = ROOT / ".github" / "workflows" / "supabase-keepalive.yml"
    if wf.exists():
        copy_file(".github/workflows/supabase-keepalive.yml", kit, dest_rel="setup/optional/supabase-keepalive.yml")
    # 받는 사람이 채울 개인 설정 파일은 git에 올리지 않도록
    gi = kit / ".gitignore"
    gi.write_text(gi.read_text(encoding="utf-8").rstrip("\n") + "\n\n# 설치 키트: 개인 설정(앱 이름·GitHub 아이디·Supabase 주소)\nsetup/profile.json\n", encoding="utf-8")

    hits = scan_forbidden(kit)
    if hits:
        print("실패: 키트에 개인정보 패턴이 남아 있습니다 —", *hits, sep="\n  ")
        sys.exit(1)

    total = sum(p.stat().st_size for p in kit.rglob("*") if p.is_file())
    n_files = sum(1 for p in kit.rglob("*") if p.is_file())
    print(f"키트 폴더: {kit}  ({n_files}개 파일, {total / 1e6:.0f} MB)")
    print("개인정보 패턴 검사: 통과")

    if not args.no_zip:
        zip_path = out_dir / f"{KIT_NAME}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in sorted(kit.rglob("*")):
                if p.is_file():
                    z.write(p, Path(KIT_NAME) / p.relative_to(kit))
        print(f"zip: {zip_path}  ({zip_path.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
