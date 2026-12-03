# -*- coding: utf-8 -*-
"""
KRX(pykrx 로그인)와 한국투자증권 모의투자 Open API 연결 확인 — 읽기만 하고 데이터 파일은 바꾸지 않는다.
사용법 (키트 맨 위 폴더에서):  python setup/check_connections.py
환경변수 값은 출력하지 않는다. pykrx는 import할 때 로그인 아이디를 화면에 찍으므로 그 출력을 숨긴다.
"""
import contextlib
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
ok = True

missing = [k for k in ("KRX_ID", "KRX_PW", "KIS_APP_KEY", "KIS_APP_SECRET") if not os.environ.get(k)]
if missing:
    print("환경변수 없음:", ", ".join(missing), "— SETUP_GUIDE.md 4단계 후 Claude Code·터미널을 다시 켜세요")
    sys.exit(1)

try:
    from kis_client import KisClient
    KisClient()  # 토큰 발급(또는 data/kis_token_cache.json 재사용)
    print("KIS 모의투자 API: 연결 OK (토큰 발급)")
except Exception as e:
    ok = False
    print(f"KIS 모의투자 API: 실패 — {type(e).__name__}: {str(e)[:200]}")

try:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        from pykrx import stock
        n = len(stock.get_market_ticker_list(market="KOSPI"))
    if n == 0:
        raise RuntimeError("코스피 종목 목록이 비어 있음(로그인 실패 가능성)")
    print(f"KRX(pykrx): 연결 OK — 코스피 {n}종목")
except Exception as e:
    ok = False
    print(f"KRX(pykrx): 실패 — {type(e).__name__}: {str(e)[:200]} (data.krx.co.kr 웹 로그인이 되는 계정인지 확인)")

sys.exit(0 if ok else 1)
