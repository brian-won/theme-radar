# -*- coding: utf-8 -*-
"""
시황 탭 '거래주체별 순매수' 블록용 데이터 수집.

KRX 투자자별 거래실적(pykrx get_market_trading_value_by_date, detail=True, 순매수)을
코스피·코스닥 각각 받아 data/investor_flows.json에 날짜별로 합친다(기존 날짜는 새 값으로 덮어씀).
2026-11-11 추가: 코스피200 선물·콜옵션·풋옵션 투자자별 순매수는 KIS 시장별 투자자매매동향(일별, FHPTJ04040000,
시장 K2I / 업종 F001·OC01·OP01)으로 받는다. 한 번 호출에 최근 300거래일이 와서, 실행할 때마다 KRX 날짜 전체에 덮어쓴다.
  fut  = 선물 순매수 계약 수(정수), call/put = 옵션 순매수 금액(억원, 소수 첫째 자리)
  KIS 키(KIS_APP_KEY/KIS_APP_SECRET)가 없거나 실패하면 경고만 하고 코스피·코스닥만 저장한다.

저장 값(단위 억원, 반올림 정수) — 순서는 파일의 "order"와 같다:
  개인, 외국인, 기관, 금융투자, 투신, 연기금
  * 기관 = 금융투자 + 보험 + 투신 + 사모 + 은행 + 기타금융 + 연기금 (KRX '기관합계'와 같음)
  * 기타법인·기타외국인은 저장하지 않는다.

2026-12-21 추가: 넥스트레이드(NXT) 현물 투자자별 순매수 → kospiNxt/kosdaqNxt (같은 6칸, 억원).
  KRX 통계(pykrx)는 KRX 체결만 집계하므로, 증권사 화면의 'KRX+NXT 통합' 값과 다르다(12/21 코스피 개인 −8,740 vs 통합 −13,048).
  - NXT 거래 종목: KIS 공개 종목 마스터 nxt_kospi_code / nxt_kosdaq_code(.mst.zip, 약 600종목). 받기 실패 시 data/nxt_tickers.json 캐시.
  - 종목마다 KIS 종목별 투자자매매동향(일별, FHPTJ04160001, 시장 NX) 한 번에 30거래일 → 시장별로 더한다(백만원 → 억원).
    KIS의 외국인은 기타외국인 포함, 기관 = 금융투자·보험·투신·사모·은행·기타금융·연기금(KRX 기관합계와 같음).
  - NXT 애프터마켓(~20:00)이 끝난 뒤 실행해야 그날 값이 완성된다. 실행할 때마다 최근 30거래일을 다시 받아 고친다.
  - 모의투자 초당 2건 제한으로 약 600종목 × 0.8초 ≈ 8분. 빠진 날이 30거래일보다 오래되면 그만큼 더 받는다(전체 이력 약 1시간).
  - 화면의 '통합' = KRX(kospi) + NXT(kospiNxt). 단, KRX 쪽 외국인은 기타외국인을 뺀 값이라 통합 외국인에는 NXT 기타외국인만 섞인다(하루 수억원 수준).
  - 지금 마스터 기준이라, 예전에 NXT에서 거래되다 빠진 종목은 과거 값에서 빠진다.

사용법:
  python scripts/fetch_investor_flows.py              # data/daily_reports.json 날짜 중 빠진 날 + 가장 최근 리포트 날짜를 받음(NXT는 빠진 날까지)
  python scripts/fetch_investor_flows.py 20261109     # 위와 같되 끝 날짜를 지정(그 날짜는 항상 다시 받음)
  python scripts/fetch_investor_flows.py 20260901 20261109   # 기간 전체를 다시 받음
  python scripts/fetch_investor_flows.py --no-nxt     # NXT 단계를 건너뜀(KRX·선물·옵션만, 수 초)
필요 환경변수: KRX_ID, KRX_PW (pykrx KRX 로그인), KIS_APP_KEY, KIS_APP_SECRET (선물·옵션·NXT)
"""
import io
import sys
import json
import zipfile
import contextlib
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "data" / "investor_flows.json"
NXT_CACHE = ROOT / "data" / "nxt_tickers.json"
NXT_MASTER = {"kospi": "nxt_kospi_code", "kosdaq": "nxt_kosdaq_code"}
NXT_URL = "https://new.real.download.dws.co.kr/common/master/{}.mst.zip"
NXT_PATH = "/uapi/domestic-stock/v1/quotations/investor-trade-by-stock-daily"
NXT_PAGE = 30  # FHPTJ04160001 한 번 호출에 오는 거래일 수
ORDER = ["개인", "외국인", "기관", "금융투자", "투신", "연기금"]
INSTITUTION = ["금융투자", "보험", "투신", "사모", "은행", "기타금융", "연기금"]
MARKETS = {"kospi": "KOSPI", "kosdaq": "KOSDAQ"}
DERIVATIVES = {"fut": ("F001", "qty"), "call": ("OC01", "amt"), "put": ("OP01", "amt")}
# KIS 필드 접두어: 개인 prsn, 외국인 frgn, 기관계 orgn, 증권(=금융투자) scrt, 투자신탁 ivtr, 기금(=연기금) fund
KIS_PREFIX = ["prsn", "frgn", "orgn", "scrt", "ivtr", "fund"]


def ymd(d: str) -> str:
    return d.replace("-", "")


def dash(d: str) -> str:
    d = ymd(d)
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def fetch_derivatives(end: str) -> dict:
    """KIS로 선물·콜·풋 투자자별 순매수(end 포함 최근 300거래일)를 받아 {날짜: {fut:[..], call:[..], put:[..]}}로 돌려준다."""
    sys.path.insert(0, str(Path(__file__).parent))
    from kis_client import KisClient
    client = KisClient()
    out = {}
    for key, (code, unit) in DERIVATIVES.items():
        params = {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": "0001", "FID_INPUT_DATE_1": ymd(end),
                  "FID_INPUT_ISCD_1": "K2I", "FID_INPUT_DATE_2": ymd(end), "FID_INPUT_ISCD_2": code}
        data = client._get("/uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", params, f"파생 투자자({key})")
        for row in data.get("output") or []:
            if unit == "qty":
                vals = [int(row[p + "_ntby_qty"]) for p in KIS_PREFIX]
            else:  # 백만원 -> 억원
                vals = [round(int(row[p + "_ntby_tr_pbmn"]) / 100, 1) for p in KIS_PREFIX]
            out.setdefault(dash(row["stck_bsop_date"]), {})[key] = vals
    return out


def parse_master(raw: bytes) -> list:
    """KIS 종목 마스터(.mst, 고정폭 cp949) 바이트 → 단축코드 목록(앞 9칸)."""
    out = []
    for line in raw.split(b"\n"):
        code = line[:9].decode("ascii", "ignore").strip()
        if code:
            out.append(code)
    return out


def nxt_tickers() -> dict:
    """NXT 거래 종목 {kospi: [...], kosdaq: [...]}. KIS 공개 마스터를 받고, 실패하면 캐시를 쓴다."""
    try:
        got = {}
        for key, name in NXT_MASTER.items():
            with urllib.request.urlopen(NXT_URL.format(name), timeout=30) as r:
                z = zipfile.ZipFile(io.BytesIO(r.read()))
            got[key] = parse_master(z.read(z.namelist()[0]))
        if not all(got.values()):
            raise ValueError("빈 종목 목록")
        NXT_CACHE.write_text(json.dumps({"_note": "KIS NXT 종목 마스터(nxt_kospi_code·nxt_kosdaq_code) 캐시 — scripts/fetch_investor_flows.py",
                                         "updated": date.today().isoformat(), **got}, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8", newline="\n")
        return got
    except Exception as e:
        if not NXT_CACHE.exists():
            raise
        cache = json.loads(NXT_CACHE.read_text(encoding="utf-8"))
        print(f"주의: NXT 종목 마스터 받기 실패({e}) — {cache.get('updated')} 캐시 사용")
        return {k: cache[k] for k in NXT_MASTER}


def add_nxt_rows(acc: dict, market: str, rows: list, start: str) -> str | None:
    """종목 하나의 FHPTJ04160001 output2 행들을 acc[날짜][market](6칸, 백만원)에 더한다. 가장 오래된 날짜(YYYYMMDD)를 돌려준다."""
    oldest = None
    for r in rows:
        d = (r.get("stck_bsop_date") or "").strip()
        if not d:
            continue
        oldest = d if oldest is None or d < oldest else oldest
        if d < ymd(start):
            continue
        cell = acc.setdefault(dash(d), {}).setdefault(market, [0] * len(KIS_PREFIX))
        for i, p in enumerate(KIS_PREFIX):
            cell[i] += int(r.get(p + "_ntby_tr_pbmn") or 0)
    return oldest


def fetch_nxt(start: str, end: str) -> dict:
    """start~end NXT 현물 투자자별 순매수 → {날짜: {kospiNxt: [6칸 억원], kosdaqNxt: [...]}}. 한 종목이라도 끝내 실패하면 예외."""
    sys.path.insert(0, str(Path(__file__).parent))
    from kis_client import KisClient
    client = KisClient()
    tickers = nxt_tickers()
    total = sum(len(v) for v in tickers.values())
    print(f"NXT 투자자별 순매수: {start} ~ {end}, {total}종목(약 {total * 0.8 / 60:.0f}분 이상)", file=sys.stderr)
    acc, done = {}, 0

    def one(market, code):
        d1 = ymd(end)
        while True:
            params = {"FID_COND_MRKT_DIV_CODE": "NX", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": d1, "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}
            rows = client._get(NXT_PATH, "FHPTJ04160001", params, f"NXT {code}").get("output2") or []
            part = {}
            oldest = add_nxt_rows(part, market, rows, start)
            for d, m in part.items():  # 한 페이지를 다 받은 뒤에만 합쳐, 중간 실패 시 반쯤 더해지지 않게
                cell = acc.setdefault(d, {}).setdefault(market, [0] * len(KIS_PREFIX))
                for i, v in enumerate(m[market]):
                    cell[i] += v
            if oldest is None or oldest <= ymd(start) or len([r for r in rows if r.get("stck_bsop_date")]) < NXT_PAGE:
                return
            d1 = (datetime.strptime(oldest, "%Y%m%d").date() - timedelta(days=1)).strftime("%Y%m%d")

    failed = []
    for market, codes in tickers.items():
        for code in codes:
            try:
                one(market, code)
            except Exception as e:
                failed.append((market, code, str(e)[:80]))
            done += 1
            if done % 100 == 0:
                print(f"  NXT {done}/{total}", file=sys.stderr)
    if failed:
        raise RuntimeError(f"NXT {len(failed)}종목 조회 실패(예: {failed[:3]}) — NXT 값을 저장하지 않음")
    return {d: {m + "Nxt": [round(v / 100) for v in vals] for m, vals in ms.items()} for d, ms in acc.items()}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    store = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    days = store.get("days", {})

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_nxt = "--no-nxt" in sys.argv[1:]
    if len(args) >= 2:
        start, end = dash(args[0]), dash(args[1])
    else:
        report_dates = sorted(r["date"] for r in json.loads((ROOT / "data" / "daily_reports.json").read_text(encoding="utf-8")))
        end = dash(args[0]) if args else report_dates[-1]
        missing = [d for d in report_dates if d <= end and d not in days]
        start = min(missing + [end])

    print(f"거래주체별 순매수 조회: {start} ~ {end}")
    fetched = {}
    # pykrx는 로그인 메시지를 stdout에 바로 찍으므로 stderr로 돌린다
    with contextlib.redirect_stdout(sys.stderr):
        from pykrx import stock
        for key, market in MARKETS.items():
            df = stock.get_market_trading_value_by_date(ymd(start), ymd(end), market, detail=True)
            for idx, row in df.iterrows():
                v = {k: float(x) / 1e8 for k, x in row.items()}
                if not any(v.values()):
                    continue  # 집계 전(장중 등) 빈 값
                vals = [v["개인"], v["외국인"], sum(v[k] for k in INSTITUTION), v["금융투자"], v["투신"], v["연기금"]]
                fetched.setdefault(idx.strftime("%Y-%m-%d"), {})[key] = [round(x) for x in vals]

    added = 0
    for d, m in fetched.items():
        if set(m) == set(MARKETS):
            added += d not in days
            days.setdefault(d, {}).update(m)  # 선물·옵션·NXT 값은 그대로 둔다
    deriv_n = 0
    try:
        with contextlib.redirect_stdout(sys.stderr):
            deriv = fetch_derivatives(max(days) if days else end)
        for d, m in deriv.items():
            if d in days and set(m) == set(DERIVATIVES):
                days[d].update(m)
                deriv_n += 1
    except Exception as e:  # KIS 키 없음·장애 시 현물만 저장
        print(f"주의: 선물·옵션(KIS) 조회 실패 — 코스피·코스닥만 저장합니다: {e}")
    nxt_n = 0
    if not no_nxt and days:
        # NXT: KRX 값이 있는 날 중 NXT가 빠진 가장 이른 날부터(최소 한 페이지 = 최근 30거래일을 다시 받아 고침)
        krx_days = [d for d in days if d <= end and "kospi" in days[d]]
        need = [d for d in krx_days if "kospiNxt" not in days[d]] + [min(end, max(krx_days))]
        try:
            nxt = fetch_nxt(min(need), max(krx_days))
            for d, m in nxt.items():
                if d in days and "kospi" in days[d] and set(m) == {"kospiNxt", "kosdaqNxt"}:
                    days[d].update(m)
                    nxt_n += 1
        except Exception as e:
            print(f"주의: NXT 조회 실패 — KRX 값만 저장합니다: {e}")
    store = {
        "_note": "kospi/kosdaq = KRX 투자자별 순매수(억원, KRX 체결만), 기관 = 금융투자·보험·투신·사모·은행·기타금융·연기금 합계. "
                 "kospiNxt/kosdaqNxt = 넥스트레이드 체결분(KIS 종목별 투자자매매동향 NX를 NXT 종목 전체로 합산, 외국인은 기타외국인 포함), 통합 = 두 값의 합. "
                 "fut = 코스피200 선물 순매수(계약), call/put = 코스피200 콜·풋옵션 순매수(억원) — KIS 시장별 투자자매매동향. scripts/fetch_investor_flows.py로 갱신",
        "order": ORDER,
        "days": {k: days[k] for k in sorted(days)},
    }
    OUT.write_text(json.dumps(store, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"저장: {OUT} — 이번 조회 {len(fetched)}일(신규 {added}일), 전체 {len(days)}일, 최근 {max(days) if days else '-'} · 선물·옵션 {deriv_n}일 · NXT {nxt_n}일"
          + (" (--no-nxt)" if no_nxt else ""))
    if end not in fetched:
        print(f"주의: {end} 값이 아직 없습니다(장 마감 전이거나 휴장일).")


if __name__ == "__main__":
    main()
