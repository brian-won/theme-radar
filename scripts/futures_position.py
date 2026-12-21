# -*- coding: utf-8 -*-
"""
시황 탭 '거래주체별 순매수' 블록의 '선물 포지션 분석'용 데이터 (2026-12-01 추가, 근거 문서 guides/선물_수급_정리.docx).

두 단계로 나뉜다.
1) 시장 값 수집(KIS) → data/futures_position.json 의 "market"
   - 코스피200 근월물 선물 일별 종가(월물 코드 A01 + 연도 끝자리 + 결제월, 예: 2026년 12월물 A01612)
   - 코스피200 지수 일별 종가 → 시장 베이시스 = 선물 종가 − 지수 종가
   - 프로그램 매매(코스피) 일별 차익·비차익 순매수(억원)
   - 실행 시점의 근월물 현재가 화면 값: 미결제약정·증감, 이론가, 이론 베이시스, 괴리율 → KIS 최신 거래일에만 저장
     (과거 날짜의 미결제약정은 KIS에서 받을 수 없어서, 매일 스크리닝 뒤 실행해 쌓는다)
2) 날짜별 자동 분석(결정적 규칙) → "days"
   - data/investor_flows.json 의 선물(계약)·코스피 현물(억원) 투자자별 순매수와 1)의 값을 합쳐 계산
     코스피 현물은 KRX+넥스트레이드 통합(kospi + kospiNxt, 2026-12-21~). NXT 값이 없는 날만 KRX 값(결과의 spotSrc로 구분)
   - 외국인 현·선물 방향, 금투 차익 모양, 프로그램 차익/비차익, 베이시스, 가격·미결제약정, 월물 누적, 만기 문장을 만든다
   보완 지표(2026-12-01, skills/futures-flow/references/methods.md): 월물 추정 평균단가·평가손익, 강도 z-score(20일),
   연속 순매수/순매도·현·선물 동반 연속일, 외국인 옵션(콜·풋) 합성 해석, 베이시스 5일 평균·백워데이션 연속일
   그날의 해석(LLM 판단)은 이 스크립트가 아니라 data/futures_notes.json 에 따로 적는다(skills/daily-market-report 3-3).

사용법:
  python scripts/futures_position.py              # investor_flows.json 의 선물 날짜 전체를 다시 계산(KIS 조회 약 10초)
  python scripts/futures_position.py --no-fetch   # KIS 조회 없이 저장된 시장 값으로 분석만 다시 계산
필요 환경변수: KIS_APP_KEY, KIS_APP_SECRET (없거나 실패하면 저장된 시장 값으로 분석만 한다)
"""
import sys
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
FLOWS = ROOT / "data" / "investor_flows.json"
OUT = ROOT / "data" / "futures_position.json"
MULT = 250_000          # 코스피200 선물 거래승수(원/포인트)
QMONTHS = (3, 6, 9, 12)
SMALL_FUT = 1000        # 외국인 선물 순매매가 이보다 작으면 '규모 작음'으로 본다(계약)
Z_WINDOW = 20           # 외국인 선물 순매수 강도 z-score 기준 기간(직전 거래일 수)
Z_BIG = 2.0             # |z|가 이 이상이면 '이례적 대량'
OPT_MIN = 30            # 외국인 콜·풋 순매수(억원)가 이보다 작으면 '미미'로 본다(2026년 하루 중간값 40~54억)
NEAR_EXPIRY_DAYS = 7    # 만기까지 남은 날(달력 기준)이 이 이하면 만기 문장을 붙인다
# investor_flows.json "order" = 개인, 외국인, 기관, 금융투자, 투신, 연기금
IND, FRGN, INS, FI = 0, 1, 2, 3


# ---------- 월물·만기 ----------
def second_thursday(y: int, m: int) -> date:
    d = date(y, m, 1)
    first_thu = d + timedelta(days=(3 - d.weekday()) % 7)
    return first_thu + timedelta(days=7)


def near_contract(d: date) -> tuple:
    """d에 거래되는 근월물 (결제연, 결제월, 만기일, 직전 월물 만기일). 만기일 당일까지는 그 월물이 근월물."""
    for y in (d.year, d.year + 1):
        for m in QMONTHS:
            exp = second_thursday(y, m)
            if exp >= d:
                py, pm = (y, m - 3) if m > 3 else (y - 1, 12)
                return y, m, exp, second_thursday(py, pm)
    raise ValueError(d)


def contract_code(y: int, m: int) -> str:
    return f"A01{y % 10}{m:02d}"


# ---------- 표기 ----------
def signed(v, unit="", digits=0) -> str:
    if v is None:
        return "—"
    s = f"{abs(v):,.{digits}f}"
    return ("+" if v > 0 else "−" if v < 0 else "") + s + unit


def md(d: str) -> str:
    return f"{int(d[5:7])}/{int(d[8:])}"


def sign(v) -> int:
    return (v > 0) - (v < 0) if v else 0


# ---------- 보완 지표(2026-12-01, skills/futures-flow/references/methods.md) ----------
def avg_cost(seq: list) -> tuple:
    """[(순매수 계약, 그날 종가), ...] 순서대로 쌓아 (순포지션, 추정 평균단가)를 돌려준다.
    같은 방향으로 늘리면 가중평균, 줄이면 단가 유지, 방향이 뒤집히면 그날 종가에서 새로 시작, 0이 되면 None.
    종가로 체결됐다고 보는 근사이며 출발 시점 보유량은 0으로 가정한다."""
    pos, avg = 0, None
    for q, px in seq:
        if not q or px is None:
            continue
        if pos == 0 or sign(pos) == sign(q):
            avg = px if pos == 0 else (avg * abs(pos) + px * abs(q)) / (abs(pos) + abs(q))
            pos += q
        else:
            new = pos + q
            if new == 0:
                avg = None
            elif sign(new) != sign(pos):
                avg = px
            pos = new
    return pos, (round(avg, 2) if avg is not None else None)


def zscore(history: list, x: float, min_n: int = 10):
    """history(직전 값들) 평균·표준편차 기준 x의 z-score. 표본이 min_n보다 적거나 표준편차 0이면 None."""
    if len(history) < min_n:
        return None
    mean = sum(history) / len(history)
    sd = (sum((v - mean) ** 2 for v in history) / len(history)) ** 0.5
    return round((x - mean) / sd, 2) if sd else None


def streak(vals: list) -> int:
    """끝에서부터 같은 부호가 몇 번 이어졌는지. 양수 = 연속 순매수, 음수 = 연속 순매도, 마지막이 0이면 0."""
    if not vals or not vals[-1]:
        return 0
    s, n = sign(vals[-1]), 0
    for v in reversed(vals):
        if sign(v) != s:
            break
        n += 1
    return n * s


def option_view(fut: int, call: float, put: float, min_amt: float) -> str | None:
    """외국인 옵션 순매수(프리미엄 억원)로 본 방향·변동성 해석. 둘 다 min_amt 미만이면 None."""
    c = sign(call) if abs(call) >= min_amt else 0
    p = sign(put) if abs(put) >= min_amt else 0
    if not c and not p:
        return None
    base = {(1, -1): "콜 매수·풋 매도 → 상승 쪽(합성 선물 매수와 같은 방향)",
            (-1, 1): "콜 매도·풋 매수 → 하락 쪽 베팅 또는 하락 대비",
            (1, 1): "콜·풋 동반 매수 → 방향보다 변동성 확대에 베팅(스트래들 매수 성격)",
            (-1, -1): "콜·풋 동반 매도 → 변동성 축소(박스권) 쪽",
            (1, 0): "콜 매수 위주 → 상승 쪽", (-1, 0): "콜 매도 위주 → 상단 제한 쪽",
            (0, 1): "풋 매수 위주 → 하락 대비(헤지) 또는 하락 베팅", (0, -1): "풋 매도 위주 → 하단 지지 쪽"}[(c, p)]
    if abs(fut) >= SMALL_FUT and fut > 0 and p > 0:
        base += ". 선물 매수에 풋 매수를 더한 모양 = 하락 대비를 붙인 상승 베팅(합성 콜 매수 성격)"
    elif abs(fut) >= SMALL_FUT and fut < 0 and c > 0:
        base += ". 선물 매도에 콜 매수를 더한 모양 = 상승 대비를 붙인 하락 베팅(합성 풋 매수 성격)"
    return base


# ---------- 분석(순수 함수, tests/py/test_futures_position.py) ----------
def analyze(d: str, flow_dates: list, flows: dict, market: dict) -> dict:
    """한 날짜의 선물 포지션 자동 분석. flow_dates = 선물 값이 있는 날짜(오름차순), flows = investor_flows days, market = 시장 값."""
    dd = date.fromisoformat(d)
    y, m, exp, prev_exp = near_contract(dd)
    f, s = flows[d]["fut"], flows[d].get("kospi")
    mk = market.get(d, {})
    i = flow_dates.index(d)
    prev = market.get(flow_dates[i - 1], {}) if i > 0 else {}

    # 같은 월물 기간(직전 만기 다음 날 ~ d) 누적, 최근 5·20거래일 합계
    since = [x for x in flow_dates[: i + 1] if x > prev_exp.isoformat()]
    cum = [sum(flows[x]["fut"][k] for x in since) for k in range(6)]
    sum5 = sum(flows[x]["fut"][FRGN] for x in flow_dates[max(0, i - 4): i + 1])
    sum20 = sum(flows[x]["fut"][FRGN] for x in flow_dates[max(0, i - 19): i + 1])

    price = mk.get("fut")
    notional = round(f[FRGN] * price * MULT / 1e8) if price else None  # 억원
    chg = round(price - prev["fut"], 2) if price and prev.get("fut") and prev.get("code") == mk.get("code") else None
    dte = (exp - dd).days

    # 보완 지표: 월물 추정 평균단가·평가손익(종가 근사), 강도 z, 연속일수, 현·선물 동반 연속일수, 베이시스 추세
    code = contract_code(y, m)
    same = lambda x: market.get(x, {}).get("code") == code  # noqa: E731
    pos, avg = avg_cost([(flows[x]["fut"][FRGN], market[x]["fut"] if same(x) else None) for x in since])
    pnl = round((price - avg) * pos * MULT / 1e8) if price and avg and same(d) else None  # 억원
    z = zscore([flows[x]["fut"][FRGN] for x in flow_dates[max(0, i - Z_WINDOW): i]], f[FRGN])
    stk = streak([flows[x]["fut"][FRGN] for x in flow_dates[: i + 1]])
    dual = streak([sign(flows[x]["fut"][FRGN]) if flows[x].get("kospi") and sign(flows[x]["fut"][FRGN]) == sign(flows[x]["kospi"][FRGN]) else 0
                   for x in flow_dates[: i + 1]])
    bas = [market[x]["basis"] for x in flow_dates[max(0, i - 4): i + 1] if same(x) and market[x].get("basis") is not None]
    basis5 = round(sum(bas) / len(bas), 2) if bas else None
    back_days = -streak([market[x]["basis"] if same(x) and market[x].get("basis") is not None else 0 for x in flow_dates[: i + 1]])
    back_days = max(back_days, 0)  # 시장 베이시스 음수(백워데이션) 연속일
    oc_, op_ = (flows[d]["call"][FRGN], flows[d]["put"][FRGN]) if flows[d].get("call") and flows[d].get("put") else (None, None)

    lines = []
    # 각 줄: t = [사실]/[추론], s = 전문 용어 문장, e = 초보자용 쉬운 말(2026-12-01)
    # 1) 외국인 현물·선물 방향 — 문서 7장: 같은 방향이면 방향성, 반대면 차익·헤지 성격
    fx, sx = f[FRGN], (s[FRGN] if s else None)
    head = f"외국인 선물 {signed(fx, '계약')}" + (f"(약 {signed(notional, '억원')})" if notional is not None else "")
    if sx is None:
        lines.append({"t": "사실", "s": head + " 순매매. 코스피 현물 값이 없어 방향 비교는 생략.",
                      "e": "외국인이 선물을 " + ("샀어요." if fx > 0 else "팔았어요." if fx < 0 else "거의 거래하지 않았어요.")})
    elif abs(fx) < SMALL_FUT:
        lines.append({"t": "추론", "s": head + f", 현물 {signed(sx, '억원')}. 선물 순매매 규모가 작아(±{SMALL_FUT:,}계약 미만) 선물 쪽 압력은 크지 않은 날.",
                      "e": "외국인의 선물 거래가 평소보다 작아서, 오늘은 선물이 시장을 움직인 날로 보기 어려워요."})
    elif sign(fx) == sign(sx):
        word = "매수" if fx > 0 else "매도"
        lines.append({"t": "추론", "s": head + f", 현물 {signed(sx, '억원')}. 현·선물 모두 {word}로 같은 방향이라 방향성 매매에 가까운 흐름.",
                      "e": ("외국인이 주식도 사고 선물도 샀어요. 지수가 오를 거라고 보는 쪽에 양쪽으로 돈을 건 모습이에요." if fx > 0 else
                            "외국인이 주식도 팔고 선물도 팔았어요. 지수가 내릴 거라고 보는 쪽에 무게를 둔 모습이에요.")})
    else:
        lines.append({"t": "추론", "s": head + f", 현물 {signed(sx, '억원')}. 현·선물 방향이 반대라 보유 현물 헤지나 차익거래 성격이 섞였을 가능성.",
                      "e": ("외국인이 주식은 샀지만 선물은 팔았어요. 산 주식이 떨어질 때를 대비해 '보험'을 든 것일 수 있어서, 주식을 많이 샀다고 무조건 오를 쪽으로 본다고 하긴 어려워요." if fx < 0 else
                            "외국인이 주식은 팔았지만 선물은 샀어요. 주식을 판 만큼 선물로 되사서 지수 노출을 유지했거나, 가격 차이를 노린 거래일 수 있어요.")})

    # 1-2) 강도·연속(보완): 직전 20일 대비 z-score, 연속 순매수/순매도, 현·선물 동반(쌍끌이) 연속
    if fx:
        word = "매수" if stk > 0 else "매도"
        txt = f"외국인 선물 {abs(stk)}일 연속 순{word}"
        if z is not None:
            txt += f", 강도 z {signed(z, '', 2)}(직전 {Z_WINDOW}거래일 평균·표준편차 기준)"
            txt += " → 평소보다 이례적으로 큰 물량." if abs(z) >= Z_BIG else "."
        else:
            txt += "."
        if abs(dual) >= 1:
            txt += f" 현·선물 동반 순{'매수' if dual > 0 else '매도'}(쌍끌이) {abs(dual)}일째."
        size = ("최근 한 달 중 손꼽힐 만큼 큰 거래였어요" if z is not None and abs(z) >= Z_BIG else
                "평소보다 큰 편이었어요" if z is not None and abs(z) >= 1 else "평소 수준의 거래였어요")
        e = f"외국인이 선물을 {abs(stk)}일째 {'사고' if stk > 0 else '팔고'} 있고, 오늘 규모는 {size}."
        if abs(dual) >= 2:
            e += f" 주식과 선물을 {abs(dual)}일째 같은 방향으로 {'사고' if dual > 0 else '팔고'} 있어 방향이 비교적 뚜렷해요."
        lines.append({"t": "사실", "s": txt, "e": e})

    # 2) 금융투자 — 문서 5·6장: 선물 매수+현물 매도 = 매도차익 모양, 선물 매도+현물 매수 = 매수차익 모양
    ff, fs = f[FI], (s[FI] if s else None)
    if fs is not None and ff and fs:
        base = f"금융투자 선물 {signed(ff, '계약')}, 현물 {signed(fs, '억원')}"
        if ff > 0 > fs:
            txt = base + " → 선물 매수 + 현물 매도, 매도차익거래와 같은 모양(선물 저평가 구간에서 나오는 조합)."
            e = "증권사(금투)가 싼 선물은 사고 비싼 주식은 판 모양이에요. 가격 차이만 챙기는 기계적인 거래라, 증권사가 시장을 나쁘게 본다는 뜻은 아니에요."
        elif ff < 0 < fs:
            txt = base + " → 선물 매도 + 현물 매수, 매수차익거래와 같은 모양(선물 고평가 구간에서 나오는 조합)."
            e = "증권사(금투)가 비싼 선물은 팔고 싼 주식은 산 모양이에요. 가격 차이만 챙기는 기계적인 거래라, 시장을 좋게 본다는 뜻은 아니에요."
        else:
            txt = base + " → 같은 방향이라 차익 구조로는 설명되지 않음(ETF LP 헤지·자기매매 등 다른 물량)."
            e = "증권사 물량이 선물·주식 같은 방향이라 가격 차이 거래로는 설명이 안 돼요. ETF 관련 물량 등 다른 이유일 가능성이 커요."
        if fx and sign(ff) == -sign(fx) and abs(fx) >= SMALL_FUT:
            txt += " 외국인이 " + ("판" if fx < 0 else "산") + " 선물을 금투가 받아 준 흐름."
            e += " 외국인이 " + ("판" if fx < 0 else "산") + " 선물의 반대편에 증권사가 선 셈이에요."
        lines.append({"t": "추론", "s": txt, "e": e})

    # 3) 프로그램 차익·비차익 — 문서 8장
    pa, pn = mk.get("progArb"), mk.get("progNonArb")
    if pa is not None and pn is not None:
        big = "비차익(선물과 무관한 바스켓·ETF)" if abs(pn) > abs(pa) else "차익(현·선물 가격 차이)"
        e = ("컴퓨터로 여러 종목을 한꺼번에 사고판 물량 중, 선물과 상관없이 바구니째 " + ("산" if pn > 0 else "판") +
             " 돈이 컸어요(예: ETF로 돈이 " + ("들어옴" if pn > 0 else "빠짐") + ")." if abs(pn) > abs(pa) else
             "컴퓨터로 여러 종목을 한꺼번에 사고판 물량 중, 선물과 주식의 가격 차이를 노린 거래가 컸어요. 선물 쪽 움직임이 주식에 옮겨 온 날이에요.")
        lines.append({"t": "사실", "s": f"코스피 프로그램 차익 {signed(pa, '억원')}, 비차익 {signed(pn, '억원')} → {big} 쪽 물량이 더 컸음.", "e": e})

    # 3-2) 외국인 옵션(보완): 콜·풋 순매수 조합 → 방향·변동성, 선물과 합친 합성 포지션
    if oc_ is not None:
        view = option_view(fx, oc_, op_, OPT_MIN)
        head2 = f"외국인 옵션 콜 {signed(oc_, '억원', 1)}, 풋 {signed(op_, '억원', 1)}"
        intro = "옵션은 '지수가 오르면 이득 보는 권리(콜)'와 '내리면 이득 보는 권리(풋)'예요. "
        if view:
            c_ = sign(oc_) if abs(oc_) >= OPT_MIN else 0
            p_ = sign(op_) if abs(op_) >= OPT_MIN else 0
            if c_ > 0 and fx < 0 and abs(fx) >= SMALL_FUT:
                e = intro + "외국인이 선물은 팔면서 콜은 샀어요. 내릴 쪽에 걸면서도 '혹시 오르면' 손해를 줄이려고 대비해 둔 모습이에요."
            elif p_ > 0 and fx > 0 and abs(fx) >= SMALL_FUT:
                e = intro + "외국인이 선물은 사면서 풋도 샀어요. 오를 쪽에 걸면서 '혹시 내리면'을 대비한 모습이에요."
            elif c_ > 0 and p_ > 0:
                e = intro + "콜과 풋을 둘 다 샀어요. 방향보다 '크게 움직일 것'에 건 모습이에요."
            elif c_ < 0 and p_ < 0:
                e = intro + "콜과 풋을 둘 다 팔았어요. 지수가 크게 움직이지 않을 거라고 본 모습이에요."
            elif c_ > 0 or p_ < 0:
                e = intro + "오를 쪽 옵션을 사거나 내릴 쪽 옵션을 팔았어요. 상승 쪽에 가까운 신호예요."
            else:
                e = intro + "내릴 쪽 옵션을 사거나 오를 쪽 옵션을 팔았어요. 하락 대비 또는 하락 쪽 신호예요."
            e += " 다만 옵션 금액은 선물보다 훨씬 작아 보조 신호로만 봐요."
            lines.append({"t": "추론", "s": head2 + f": {view}. 금액은 프리미엄 기준이라 계약 수·델타와는 다름.", "e": e})
        else:
            lines.append({"t": "사실", "s": head2 + f". 둘 다 ±{OPT_MIN}억원 미만이라 옵션 쪽 신호는 미미.",
                          "e": intro + "오늘 외국인의 옵션 거래는 작아서 따로 볼 만한 신호가 없어요."})

    # 4) 베이시스 — 문서 3·4장
    basis = mk.get("basis")
    if basis is not None:
        txt = f"시장 베이시스(선물 {price:,.2f} − 코스피200 {mk['k200']:,.2f}) {signed(basis, 'p', 2)}"
        th = mk.get("theoBasis")
        if basis < 0:
            e = "선물 가격이 실제 지수보다 낮게 끝났어요. 선물을 파는 쪽이 더 많았다는 뜻이고, 이 차이를 노린 거래가 주식을 파는 쪽으로 이어질 수 있어요."
        else:
            e = "선물 가격이 실제 지수보다 높게 끝났어요. 보통은 이자만큼 선물이 조금 비싼 게 정상이에요."
        if th is not None:
            gap = round(basis - th, 2)
            state = "저평가" if gap < -0.1 else "고평가" if gap > 0.1 else "이론가 근처"
            txt += f", 이론 베이시스 {signed(th, 'p', 2)} 대비 {signed(gap, 'p', 2)} → 선물 {state}"
            txt += "(매도차익 유인)." if state == "저평가" else "(매수차익 유인)." if state == "고평가" else "."
            e += {"저평가": " 계산상 적정가보다 싸서 '싼 선물 사고 주식 파는' 거래가 나오기 쉬운 상태예요.",
                  "고평가": " 계산상 적정가보다 비싸서 '비싼 선물 팔고 주식 사는' 거래가 나오기 쉬운 상태예요.",
                  "이론가 근처": " 계산상 적정가와 비슷해 특별한 신호는 없어요."}[state]
        else:
            txt += ". 이론 베이시스 값이 없는 날이라 고평가·저평가는 판단하지 않음"
            txt += "(선물이 현물보다 낮게 마감)." if basis < 0 else "."
        if basis5 is not None and len(bas) >= 3:
            txt += f" 최근 5일 평균 {signed(basis5, 'p', 2)}" + (f", 백워데이션(음수) {back_days}일째." if back_days >= 2 else ".")
            if back_days >= 2:
                e += f" 이런 상태가 {back_days}일째 이어지고 있어요."
        lines.append({"t": "사실", "s": txt, "e": e})

    # 5) 가격·미결제약정 — 문서 10-2
    oc = mk.get("oiChg")
    if chg is not None and oc is not None and chg and oc:
        key = (sign(chg), sign(oc))
        kind = {(1, 1): "신규 매수 주도", (1, -1): "매도 포지션 청산(숏 커버)", (-1, 1): "신규 매도 주도", (-1, -1): "매수 포지션 청산"}[key]
        e = {(1, 1): "선물 가격이 오르면서 새 계약이 늘었어요. 오를 쪽에 새로 돈을 거는 사람이 많아진 거예요.",
             (1, -1): "선물 가격이 올랐지만 계약 수는 줄었어요. 내릴 쪽에 걸었던 사람들이 손해를 줄이려고 되사서 오른 거예요(숏 커버).",
             (-1, 1): "선물 가격이 내리면서 새 계약이 늘었어요. 내릴 쪽에 새로 돈을 거는 사람이 많아진 거예요.",
             (-1, -1): "선물 가격이 내렸지만 계약 수는 줄었어요. 오를 쪽에 걸었던 사람들이 정리하고 나간 거예요."}[key]
        lines.append({"t": "추론", "s": f"선물 {signed(chg, 'p', 2)}, 미결제약정 {mk['oi']:,}계약({signed(oc, '계약')}) → {kind}. 누가 그랬는지는 외국인 순매수와 겹쳐 볼 것.", "e": e})

    # 6) 월물 누적 — 문서 10-1(계약 수, 보유량이 아니라 변화량)
    trend = ("최근 5일도 같은 방향이라 계속 쌓는 중이에요." if sign(sum5) == sign(cum[FRGN]) and sum5 else
             "다만 최근 5일은 반대로 움직여 쌓아 둔 것을 일부 정리하는 중으로 보여요." if sum5 else "")
    lines.append({"t": "사실", "s": f"{m}월물 기간({md(since[0]) if since else '—'}~) 외국인 누적 {signed(cum[FRGN], '계약')}"
                  f"(최근 5일 {signed(sum5, '계약')}, 20일 {signed(sum20, '계약')}). 기간 중 순포지션 변화량이며 실제 보유량은 아님.",
                  "e": f"이번 {m}월물 선물이 시작된 뒤({md(since[0]) if since else '—'}~) 외국인은 모두 합쳐 {abs(cum[FRGN]):,}계약을 "
                       f"{'더 샀어요(오를 쪽).' if cum[FRGN] > 0 else '더 팔았어요(내릴 쪽).' if cum[FRGN] < 0 else '사고판 양이 같아요.'} {trend}"})

    # 6-2) 추정 평균단가·평가손익(보완): 월물 기간 누적분을 종가로 체결됐다고 본 근사. 평단 부근 = 외국인 손익분기 레벨
    if avg is not None and pnl is not None and abs(pos) >= SMALL_FUT:
        side = "매수" if pos > 0 else "매도"
        state = "이익" if pnl > 0 else "손실" if pnl < 0 else "본전"
        e = (f"외국인이 이번 달물로 {'산' if pos > 0 else '판'} 선물의 평균 가격을 대략 계산하면 {avg:,.2f}이고, 지금은 {price:,.2f}라 약 {abs(pnl):,}억 원 "
             f"{'이익' if pnl > 0 else '손해'}인 상태예요. "
             + ("이익이 크면 팔아서 이익을 챙기려는 물량이 나올 수 있어요." if pnl > 0 else
                "손해가 커지면 손절하거나 포지션을 뒤집는 물량이 나올 수 있어요.")
             + f" 지수가 {avg:,.0f} 근처로 오면 외국인 손익이 갈리는 기준선이에요.")
        lines.append({"t": "추론", "s": f"{m}월물 누적 순{side} {abs(pos):,}계약의 추정 평균단가 {avg:,.2f}(종가 근사) → 종가 {price:,.2f} 기준 평가{state} 약 {signed(pnl, '억원')}. "
                      f"평단 부근은 외국인 손익분기 레벨로 참고(출발 보유량·장중 체결가를 모르는 근사).", "e": e})

    # 7) 만기 — 문서 9장
    if dte == 0:
        lines.append({"t": "사실", "s": f"오늘이 {m}월물 만기일. 차익잔고 청산이 장 마감 동시호가(15:20~15:30)에 몰릴 수 있음.",
                      "e": "오늘은 선물·옵션 만기일이에요. 장 마감 직전(15:20~15:30)에 큰 거래가 몰려 지수가 출렁일 수 있어요."})
    elif dte <= NEAR_EXPIRY_DAYS:
        quad = " 분기 만기라 지수·개별주식 선물·옵션이 함께 끝나는 날(네 마녀의 날)." if m in QMONTHS else ""
        lines.append({"t": "추론", "s": f"{m}월물 만기 {exp.month}/{exp.day}(목)까지 {dte}일.{quad} 롤오버·차익잔고 청산으로 만기일 동시호가 변동성이 커질 수 있음.",
                      "e": f"{exp.month}/{exp.day}(목)은 선물·옵션 만기일이에요(남은 {dte}일). 이날 장 마감 직전 큰 거래가 몰려 지수가 출렁일 수 있어요."})

    return {
        "contract": f"{y}년 {m}월물", "code": contract_code(y, m), "expiry": exp.isoformat(), "dte": dte,
        "fut": f, "spot": s, "spotSrc": flows[d].get("spotSrc", "krx") if s else None, "notional": notional,
        "cum": cum, "cumFrom": since[0] if since else None, "sum5": sum5, "sum20": sum20,
        "price": price, "chg": chg, "k200": mk.get("k200"), "basis": basis, "theoBasis": mk.get("theoBasis"),
        "oi": mk.get("oi"), "oiChg": oc, "progArb": pa, "progNonArb": pn,
        "avgCost": avg, "pos": pos, "pnl": pnl, "z": z, "streak": stk, "dual": dual,
        "basis5": basis5, "backDays": back_days, "optCall": oc_, "optPut": op_,
        "lines": lines,
    }


# ---------- 쉽게 보기: 기간별 외국인 방향 점수와 과거 적중률(2026-12-01, 초보자용) ----------
# 점수 = 외국인 수급 신호가 '오를 쪽'으로 얼마나 기울었는지(0~10, 5 = 중립). 지수가 오를 확률이 아니다.
# 과거 적중률 = 같은 쪽 점수가 나온 날 실제로 코스피200이 그 방향으로 간 비율(표본·평소 비율과 함께 본다).
HORIZONS = [("day", "다음날", 1), ("week", "이번 주(5거래일)", 5), ("month", "이번 달(20거래일)", 20)]
UP_CUT, DOWN_CUT = 6, 4  # 점수 6 이상 = 상방, 4 이하 = 하방, 그 사이 = 중립


def clip1(x: float) -> float:
    return max(-1.0, min(1.0, x))


def outlook_raw(i: int, flow_dates: list, flows: dict, cum_frgn: int) -> dict:
    """i번째 날짜의 기간별 방향 값(−1~+1). 외국인 선물·현물·옵션을 '평소 하루 거래 규모'로 나눠 비교한다."""
    d = flow_dates[i]
    prev = flow_dates[max(0, i - Z_WINDOW): i] or [d]
    ma_f = sum(abs(flows[x]["fut"][FRGN]) for x in prev) / len(prev) or 1
    spots = [abs(flows[x]["kospi"][FRGN]) for x in prev if flows[x].get("kospi")]
    ma_s = (sum(spots) / len(spots)) if spots else 1
    last5 = flow_dates[max(0, i - 4): i + 1]
    fx = flows[d]["fut"][FRGN]
    sx = flows[d]["kospi"][FRGN] if flows[d].get("kospi") else 0
    f5 = sum(flows[x]["fut"][FRGN] for x in last5)
    s5 = sum(flows[x]["kospi"][FRGN] for x in last5 if flows[x].get("kospi"))
    opt = (flows[d]["call"][FRGN] - flows[d]["put"][FRGN]) if flows[d].get("call") and flows[d].get("put") else 0
    a, b, c = clip1(fx / (2 * ma_f)), clip1(sx / (2 * ma_s or 1)), clip1(opt / 100)
    w5, ws5, mo = clip1(f5 / (5 * ma_f)), clip1(s5 / (5 * ma_s or 1)), clip1(cum_frgn / (20 * ma_f))
    return {"day": 0.5 * a + 0.25 * b + 0.25 * c,
            "week": 0.5 * w5 + 0.3 * ws5 + 0.2 * a,
            "month": 0.6 * mo + 0.4 * w5}


def to_score(x: float) -> int:
    return int(round(5 + 5 * x))


def label_of(score: int) -> str:
    return "상방" if score >= UP_CUT else "하방" if score <= DOWN_CUT else "중립"


def backtest(flow_dates: list, scores: dict, k200: dict) -> dict:
    """기간별로 '상방' 점수 날 이후 실제 상승 비율, '하방' 점수 날 이후 실제 하락 비율, 평소 상승 비율."""
    out = {}
    for key, _, n in HORIZONS:
        up = dn = up_hit = dn_hit = base_n = base_up = 0
        for i, d in enumerate(flow_dates):
            if i + n >= len(flow_dates) or d not in scores or k200.get(d) is None or k200.get(flow_dates[i + n]) is None:
                continue
            ret = k200[flow_dates[i + n]] / k200[d] - 1
            base_n += 1
            base_up += ret > 0
            lab = label_of(scores[d][key])
            if lab == "상방":
                up += 1
                up_hit += ret > 0
            elif lab == "하방":
                dn += 1
                dn_hit += ret < 0
        out[key] = {"upN": up, "upHit": up_hit, "downN": dn, "downHit": dn_hit, "baseN": base_n, "baseUp": base_up,
                    "from": flow_dates[0], "to": flow_dates[-1]}
    return out


def outlook_text(key: str, score: int, st: dict) -> dict:
    """초보자용 한 줄: 방향 + 과거 적중률(표본이 적거나 평소 비율과 차이가 작으면 그렇다고 말한다)."""
    lab = label_of(score)
    lean = {"상방": "오를 쪽에 더 무게를 둔", "하방": "내릴 쪽에 더 무게를 둔", "중립": "어느 한쪽으로 뚜렷하게 기울지 않은"}[lab]
    base = round(st["baseUp"] / st["baseN"] * 100) if st["baseN"] else None
    if lab == "중립":
        hist = f"평소(올해 {st['baseN']}번) 지수가 오른 비율은 {base}%였어요." if base is not None else ""
        return {"label": lab, "score": score, "text": f"외국인이 {lean} 상태예요.", "hist": hist, "hit": None, "n": None, "base": base}
    n, hit = (st["upN"], st["upHit"]) if lab == "상방" else (st["downN"], st["downHit"])
    rate = round(hit / n * 100) if n else None
    base_dir = base if lab == "상방" else (100 - base if base is not None else None)
    word = "올랐어요" if lab == "상방" else "내렸어요"
    if not n:
        hist = "과거에 같은 점수가 나온 적이 없어 비교할 수 없어요."
    else:
        hist = f"올해 같은 쪽 점수였던 {n}번 중 {hit}번({rate}%) 실제로 {word}. 평소 {word[:-2]}던 비율은 {base_dir}%"
        if n < 15:
            hist += " — 표본이 적어 참고만 하세요."
        elif rate - base_dir >= 8:
            hist += " — 평소보다 맞은 편이에요."
        elif rate - base_dir <= -8:
            hist += " — 평소보다 오히려 덜 맞았어요(거꾸로 간 경우가 많음)."
        else:
            hist += " — 평소와 큰 차이가 없어 이 신호만으로 판단하긴 어려워요."
    return {"label": lab, "score": score, "text": f"외국인이 {lean} 상태예요.", "hist": hist, "hit": rate, "n": n, "base": base_dir}


# ---------- KIS 조회 ----------
def fetch_market(start: str, end: str, market: dict) -> int:
    """start~end 기간 근월물 선물 종가·코스피200·프로그램 매매와 최신 거래일 현재가 화면 값을 market에 합친다. 반환: 갱신한 날짜 수."""
    sys.path.insert(0, str(Path(__file__).parent))
    from kis_client import KisClient
    c = KisClient()
    ymd = lambda x: x.replace("-", "")  # noqa: E731
    dash = lambda x: f"{x[:4]}-{x[4:6]}-{x[6:]}"  # noqa: E731

    # 월물 구간 나누기: 각 구간 = (직전 만기 다음 날, 만기) ∩ (start, end)
    windows, d = [], date.fromisoformat(start)
    while d <= date.fromisoformat(end):
        y, m, exp, _ = near_contract(d)
        windows.append((y, m, d.isoformat(), min(exp, date.fromisoformat(end)).isoformat()))
        d = exp + timedelta(days=1)

    touched = set()
    for y, m, a, b in windows:
        code = contract_code(y, m)
        fut = c._get("/uapi/domestic-futureoption/v1/quotations/inquire-daily-fuopchartprice", "FHKIF03020100",
                     {"FID_COND_MRKT_DIV_CODE": "F", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": ymd(a),
                      "FID_INPUT_DATE_2": ymd(b), "FID_PERIOD_DIV_CODE": "D"}, f"선물 일별({code})")
        # 지수 일별은 한 번에 최근 50행 정도만 와서 40일씩 나눠 받는다
        kmap, ka = {}, date.fromisoformat(a)
        while ka <= date.fromisoformat(b):
            kb = min(ka + timedelta(days=39), date.fromisoformat(b))
            k2 = c._get("/uapi/domestic-stock/v1/quotations/inquire-daily-indexchartprice", "FHKUP03500100",
                        {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": "2001", "FID_INPUT_DATE_1": ymd(ka.isoformat()),
                         "FID_INPUT_DATE_2": ymd(kb.isoformat()), "FID_PERIOD_DIV_CODE": "D"}, "코스피200 일별")
            kmap.update({dash(r["stck_bsop_date"]): float(r["bstp_nmix_prpr"]) for r in k2.get("output2") or [] if r.get("stck_bsop_date")})
            ka = kb + timedelta(days=1)
        for r in fut.get("output2") or []:
            if not r.get("stck_bsop_date"):
                continue
            dt = dash(r["stck_bsop_date"])
            if not (a <= dt <= b):
                continue
            row = market.setdefault(dt, {})
            row.update({"code": code, "fut": float(r["futs_prpr"])})
            if dt in kmap:
                row["k200"] = kmap[dt]
                row["basis"] = round(row["fut"] - kmap[dt], 2)
            touched.add(dt)

    prog = c._get("/uapi/domestic-stock/v1/quotations/comp-program-trade-daily", "FHPPG04600001",
                  {"FID_COND_MRKT_DIV_CODE": "J", "FID_MRKT_CLS_CODE": "K", "FID_INPUT_DATE_1": ymd(start), "FID_INPUT_DATE_2": ymd(end)}, "프로그램 매매 일별")
    for r in prog.get("output") or []:
        dt = dash(r["stck_bsop_date"])
        if dt in market:  # 백만원 → 억원
            market[dt]["progArb"] = round(int(r["arbt_smtn_ntby_tr_pbmn"]) / 100)
            market[dt]["progNonArb"] = round(int(r["nabt_smtn_ntby_tr_pbmn"]) / 100)

    # 현재가 화면(미결제약정·이론가)은 KIS 최신 거래일 값 — 그날 근월물로 조회
    last = max(touched) if touched else None
    if last:
        y, m, _, _ = near_contract(date.fromisoformat(last))
        code = contract_code(y, m)
        o = c._get("/uapi/domestic-futureoption/v1/quotations/inquire-price", "FHMIF10000000",
                   {"FID_COND_MRKT_DIV_CODE": "F", "FID_INPUT_ISCD": code}, f"선물 현재가({code})").get("output1") or {}
        if o and abs(float(o["futs_prpr"]) - market[last]["fut"]) < 1e-6:  # 일별 최신 종가와 같은 시점일 때만 저장
            oi, oc = int(o["hts_otst_stpl_qty"]), int(o["otst_stpl_qty_icdc"])
            market[last].update({"oi": oi, "oiChg": oc, "theo": float(o["hts_thpr"]), "theoBasis": float(o["basis"]), "dprt": float(o["dprt"])})
            prev = [x for x in sorted(market) if x < last]
            if prev and market[prev[-1]].get("code") == code and "oi" not in market[prev[-1]]:
                market[prev[-1]]["oi"] = oi - oc  # 전날 미결제약정 = 오늘 − 증감(전날 증감은 모름)
    return len(touched)


def combine_spot(flows: dict) -> dict:
    """코스피 현물을 KRX+넥스트레이드 통합으로 바꾼다(2026-12-21 사용자 지시: 대시보드 기본 = 통합).
    kospiNxt가 있는 날만 kospi = KRX + NXT, spotSrc = "all". 없는 날은 KRX 그대로(spotSrc 없음 → "krx")."""
    for v in flows.values():
        if v.get("kospi") and v.get("kospiNxt"):
            v["kospi"] = [a + b for a, b in zip(v["kospi"], v["kospiNxt"])]
            v["spotSrc"] = "all"
    return flows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    flows = combine_spot(json.loads(FLOWS.read_text(encoding="utf-8"))["days"])
    flow_dates = sorted(d for d in flows if flows[d].get("fut"))
    if not flow_dates:
        print("선물 순매수가 있는 날짜가 없습니다 — python scripts/fetch_investor_flows.py 먼저 실행")
        return
    store = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    market = store.get("market", {})

    if "--no-fetch" not in sys.argv:
        # 조회 시작일: 저장된 값이 있으면 최근 40일만(월물 누적은 flows로 계산하므로 시세는 최근만 있으면 됨), 없으면 전체
        start = flow_dates[0] if not market else (date.fromisoformat(flow_dates[-1]) - timedelta(days=40)).isoformat()
        end = date.today().isoformat()
        try:
            n = fetch_market(max(start, flow_dates[0]), end, market)
            print(f"KIS 시장 값 {n}일 갱신 ({max(start, flow_dates[0])} ~ {max(market) if market else '-'})")
        except Exception as e:  # 키 없음·장애 → 저장된 값으로 분석만
            print(f"주의: KIS 조회 실패 — 저장된 시장 값으로 분석만 다시 계산합니다: {e}")

    days = {d: analyze(d, flow_dates, flows, market) for d in flow_dates}
    # 쉽게 보기: 기간별 점수 → 올해 과거 적중률 → 날짜마다 문장
    scores = {d: {k: to_score(v) for k, v in outlook_raw(i, flow_dates, flows, days[d]["cum"][FRGN]).items()} for i, d in enumerate(flow_dates)}
    stats = backtest(flow_dates, scores, {d: market.get(d, {}).get("k200") for d in flow_dates})
    for d in flow_dates:
        days[d]["outlook"] = [dict(key=k, name=nm, **outlook_text(k, scores[d][k], stats[k])) for k, nm, _ in HORIZONS]
    out = {
        "_note": "선물 포지션 분석(시황 탭 거래주체별 순매수). market = KIS 근월물 선물 종가·코스피200·베이시스·프로그램 차익/비차익(억원)·"
                 "미결제약정(실행한 날만), days = investor_flows.json과 합친 날짜별 자동 분석. scripts/futures_position.py로 갱신. "
                 "그날 해석은 data/futures_notes.json",
        "market": {k: market[k] for k in sorted(market)},
        "stats": stats,
        "days": days,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    last = flow_dates[-1]
    print(f"저장: {OUT} — 분석 {len(days)}일, 최신 {last}")
    for ln in days[last]["lines"]:
        print(f"  [{ln['t']}] {ln['s']}")
    missing = [d for d in flow_dates[-5:] if "fut" not in market.get(d, {})]
    if missing:
        print(f"주의: 선물 시세가 없는 최근 날짜 {missing}")


if __name__ == "__main__":
    main()
