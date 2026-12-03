# -*- coding: utf-8 -*-
"""
설치 키트의 자리표시자({{APP_NAME}}, {{GITHUB_USER}}, {{REPO_NAME}})를 내 값으로 바꾸고,
Supabase를 쓰면 data/supabase_config.json 과 유지용 GitHub Actions 워크플로를 설치한다.

사용법 (키트 맨 위 폴더에서):
  1) setup/profile.example.json 을 setup/profile.json 으로 복사해 값 채우기
  2) python setup/apply_profile.py           # 적용
     python setup/apply_profile.py --check   # 남은 자리표시자·설정 상태만 확인

여기 넣는 값은 비밀번호가 아니다(공개 웹페이지에 그대로 보이는 값).
KRX/KIS 비밀값은 절대 이 파일에 넣지 말고 환경변수로만 설정한다(SETUP_GUIDE.md 4단계).
"""
import argparse
import base64
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "setup" / "profile.json"
SKIP_DIRS = {".git", "node_modules", "bt", "backtest", "android", "__pycache__", "setup"}
SKIP_FILES = {"SETUP_GUIDE.md"}
TEXT_EXT = {".md", ".py", ".js", ".json", ".html", ".txt", ".yml", ".yaml", ".sh"}
PLACEHOLDER = re.compile(r"\{\{(APP_NAME|GITHUB_USER|REPO_NAME)\}\}")


def text_files():
    for p in ROOT.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in TEXT_EXT or p.name in SKIP_FILES:
            continue
        if any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts[:-1]):
            continue
        yield p


def remaining_placeholders():
    out = {}
    for p in text_files():
        found = PLACEHOLDER.findall(p.read_text(encoding="utf-8", errors="ignore"))
        if found:
            out[p.relative_to(ROOT).as_posix()] = sorted(set(found))
    return out


def jwt_role(key: str):
    try:
        payload = key.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("role")
    except Exception:
        return None


def validate(profile: dict) -> list:
    errs = []
    app = profile.get("appName", "")
    if not app or len(app) > 30 or re.search(r"[<>&\"\\\n]", app):
        errs.append("appName: 1~30자, < > & \" \\ 줄바꿈은 쓸 수 없음")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", profile.get("githubUser", "")) or profile.get("githubUser") == "your-github-id":
        errs.append("githubUser: 실제 GitHub 아이디(영문·숫자·하이픈)")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", profile.get("repoName", "")):
        errs.append("repoName: 영문·숫자·. _ - 만")
    url, key = profile.get("supabaseUrl", "").strip(), profile.get("supabaseAnonKey", "").strip()
    if url or key:
        if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", url.rstrip("/")):
            errs.append("supabaseUrl: https://<프로젝트ID>.supabase.co 형식")
        if key.startswith("sb_secret_") or jwt_role(key) == "service_role":
            errs.append("supabaseAnonKey: secret/service_role 키를 넣었습니다! 공개용 publishable(anon) 키만 넣으세요 — 이 값은 웹페이지에 그대로 노출됩니다")
        elif not (key.startswith("sb_publishable_") or jwt_role(key) == "anon"):
            errs.append("supabaseAnonKey: sb_publishable_ 로 시작하는 키(또는 role=anon 인 옛 anon 키)")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="바꾸지 않고 상태만 보기")
    args = ap.parse_args()

    if args.check:
        left = remaining_placeholders()
        cfg = json.loads((ROOT / "data" / "supabase_config.json").read_text(encoding="utf-8"))
        print("남은 자리표시자:", "없음" if not left else "")
        for f, names in left.items():
            print(f"  {f}: {names}")
        print("Supabase 동기화:", "켜짐 " + cfg["url"] if cfg.get("url") else "꺼짐(브라우저 저장만)")
        print("keepalive 워크플로:", "설치됨" if (ROOT / ".github/workflows/supabase-keepalive.yml").exists() else "없음")
        sys.exit(1 if left else 0)

    if not PROFILE.exists():
        sys.exit("setup/profile.json 이 없습니다 — setup/profile.example.json 을 복사해 값을 채우세요.")
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    errs = validate(profile)
    if errs:
        print("profile.json 오류:", *errs, sep="\n  ")
        sys.exit(1)

    values = {"APP_NAME": profile["appName"], "GITHUB_USER": profile["githubUser"], "REPO_NAME": profile["repoName"]}
    changed = 0
    for p in text_files():
        text = p.read_text(encoding="utf-8")
        new = text.replace("{{GITHUB_USER}}.github.io", values["GITHUB_USER"].lower() + ".github.io")  # Pages 주소는 소문자
        new = PLACEHOLDER.sub(lambda m: values[m.group(1)], new)
        if new != text:
            p.write_text(new, encoding="utf-8", newline="")
            changed += 1
            print(f"  바꿈: {p.relative_to(ROOT).as_posix()}")
    print(f"자리표시자 적용: 파일 {changed}개")

    url = profile.get("supabaseUrl", "").strip().rstrip("/")
    key = profile.get("supabaseAnonKey", "").strip()
    cfg_path = ROOT / "data" / "supabase_config.json"
    cfg_path.write_text(json.dumps({"url": url, "anonKey": key}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    wf_src = ROOT / "setup" / "optional" / "supabase-keepalive.yml"
    wf_dst = ROOT / ".github" / "workflows" / "supabase-keepalive.yml"
    if url:
        wf_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wf_src, wf_dst)
        print("Supabase 동기화: 켜짐 (data/supabase_config.json 저장, .github/workflows/supabase-keepalive.yml 설치)")
    else:
        if wf_dst.exists():
            wf_dst.unlink()
        print("Supabase 동기화: 꺼짐 (관심종목 수정은 각 브라우저에만 저장됨)")

    left = remaining_placeholders()
    if left:
        print("경고: 아직 남은 자리표시자:", left)
        sys.exit(1)
    print(f"완료 — 배포 주소(푸시·Pages 설정 후): https://{values['GITHUB_USER'].lower()}.github.io/{values['REPO_NAME']}/")


if __name__ == "__main__":
    main()
