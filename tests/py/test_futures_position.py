# -*- coding: utf-8 -*-
"""scripts/futures_position.py — 선물 포지션 자동 분석 테스트 (python -m unittest discover -s tests/py)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import futures_position as fp  # noqa: E402


def flows_of(rows):
    """rows = {날짜: (선물 6칸, 코스피 6칸)} → investor_flows days 모양."""
    return {d: {"fut": list(f), "kospi": list(s)} for d, (f, s) in rows.items()}


class TestContract(unittest.TestCase):
    def test_second_thursday(self):
        self.assertEqual(fp.second_thursday(2026, 12), date(2026, 12, 10))
        self.assertEqual(fp.second_thursday(2026, 9), date(2026, 9, 10))
        self.assertEqual(fp.second_thursday(2026, 6), date(2026, 6, 11))
        self.assertEqual(fp.second_thursday(2026, 3), date(2026, 3, 12))

    def test_near_contract_switches_after_expiry_day(self):
        y, m, exp, prev = fp.near_contract(date(2026, 9, 10))  # 만기일 당일은 9월물
        self.assertEqual((y, m, exp, prev), (2026, 9, date(2026, 9, 10), date(2026, 6, 11)))
        y, m, exp, prev = fp.near_contract(date(2026, 9, 11))  # 다음 날부터 12월물
        self.assertEqual((y, m, exp, prev), (2026, 12, date(2026, 12, 10), date(2026, 9, 10)))

    def test_near_contract_year_rollover(self):
        y, m, exp, prev = fp.near_contract(date(2026, 12, 11))
        self.assertEqual((y, m), (2027, 3))
        self.assertEqual(prev, date(2026, 12, 10))
        y, m, exp, prev = fp.near_contract(date(2026, 1, 5))
        self.assertEqual(prev, date(2025, 12, 11))

    def test_contract_code(self):
        self.assertEqual(fp.contract_code(2026, 12), "A01612")
        self.assertEqual(fp.contract_code(2027, 3), "A01703")


class TestAnalyze(unittest.TestCase):
    def setUp(self):
        # 9/10 = 9월물 만기(누적 제외), 9/11~ 12월물
        self.flows = flows_of({
            "2026-09-10": ([0, 9000, 0, 0, 0, 0], [0, 100, 0, 0, 0, 0]),
            "2026-09-11": ([0, 2000, -2000, 1500, 0, 0], [0, 500, 0, -800, 0, 0]),
            "2026-12-03": ([0, -6000, 6000, 3000, 0, 0], [0, 20000, 0, -10000, 0, 0]),
        })
        self.dates = sorted(self.flows)
        self.market = {
            "2026-09-11": {"code": "A01612", "fut": 800.0, "k200": 801.0, "basis": -1.0},
            "2026-12-03": {"code": "A01612", "fut": 810.0, "k200": 811.0, "basis": -1.0, "theoBasis": 0.5,
                           "oi": 160000, "oiChg": -3000, "progArb": -1000, "progNonArb": 20000},
        }

    def texts(self, a):
        return " / ".join(l["s"] for l in a["lines"])

    def test_cumulative_starts_after_previous_expiry(self):
        a = fp.analyze("2026-12-03", self.dates, self.flows, self.market)
        self.assertEqual(a["cum"][1], -4000)  # 9/10(9월물) 9000은 빠지고 2000 − 6000
        self.assertEqual(a["cumFrom"], "2026-09-11")
        self.assertEqual(a["contract"], "2026년 12월물")
        self.assertEqual(a["dte"], 7)

    def test_opposite_spot_and_futures_means_hedge_or_arbitrage(self):
        a = fp.analyze("2026-12-03", self.dates, self.flows, self.market)
        t = self.texts(a)
        self.assertIn("방향이 반대", t)
        self.assertIn("매도차익거래와 같은 모양", t)  # 금투 선물 매수 + 현물 매도
        self.assertIn("외국인이 판 선물을 금투가 받아 준", t)
        self.assertIn("저평가", t)  # 시장 −1.0 vs 이론 +0.5
        self.assertIn("매도 포지션 청산(숏 커버)", t)  # 가격 +10, 미결제 −3000
        self.assertIn("비차익", t)
        self.assertIn("네 마녀의 날", t)  # 만기 7일 전
        self.assertEqual(a["notional"], round(-6000 * 810 * 250000 / 1e8))

    def test_same_direction_is_directional(self):
        a = fp.analyze("2026-09-11", self.dates, self.flows, self.market)
        t = self.texts(a)
        self.assertIn("같은 방향이라 방향성 매매", t)
        self.assertIn("고평가·저평가는 판단하지 않음", t)  # 이론 베이시스 없음
        self.assertIsNone(a["chg"])  # 전날 시세 없음
        self.assertNotIn("만기", t.split("기간(")[0])  # 만기 90일 전이라 만기 문장 없음

    def test_small_futures_and_missing_market(self):
        flows = flows_of({"2026-11-02": ([0, 300, 0, 0, 0, 0], [0, -500, 0, 0, 0, 0])})
        a = fp.analyze("2026-11-02", ["2026-11-02"], flows, {})
        self.assertIn("규모가 작아", self.texts(a))
        self.assertIsNone(a["price"])
        self.assertIsNone(a["notional"])

    def test_expiry_day(self):
        a = fp.analyze("2026-09-10", self.dates, self.flows, {})
        self.assertEqual(a["dte"], 0)
        self.assertIn("오늘이 9월물 만기일", self.texts(a))


class TestSupplement(unittest.TestCase):
    def test_avg_cost_same_direction_weighted(self):
        self.assertEqual(fp.avg_cost([(100, 800), (100, 820)]), (200, 810.0))

    def test_avg_cost_reduce_keeps_price_and_flip_restarts(self):
        self.assertEqual(fp.avg_cost([(100, 800), (-50, 900)]), (50, 800.0))   # 줄이면 단가 유지
        self.assertEqual(fp.avg_cost([(100, 800), (-150, 900)]), (-50, 900.0))  # 뒤집히면 그날 가격
        self.assertEqual(fp.avg_cost([(100, 800), (-100, 900)]), (0, None))
        self.assertEqual(fp.avg_cost([(100, None), (0, 800)]), (0, None))      # 가격 없는 날은 건너뜀

    def test_zscore(self):
        self.assertIsNone(fp.zscore([1, 2, 3], 5))            # 표본 부족
        self.assertIsNone(fp.zscore([5] * 12, 9))              # 표준편차 0
        self.assertEqual(fp.zscore([-1, 1] * 10, 2), 2.0)      # 평균 0, 표준편차 1

    def test_streak(self):
        self.assertEqual(fp.streak([5, -1, -2, -3]), -3)
        self.assertEqual(fp.streak([-1, 2, 3]), 2)
        self.assertEqual(fp.streak([1, 0]), 0)
        self.assertEqual(fp.streak([]), 0)

    def test_option_view(self):
        self.assertIsNone(fp.option_view(0, 10, -10, 30))
        self.assertIn("상승 쪽(합성 선물 매수", fp.option_view(0, 50, -50, 30))
        self.assertIn("스트래들", fp.option_view(0, 50, 50, 30))
        self.assertIn("합성 콜 매수", fp.option_view(5000, 0, 80, 30))   # 선물 매수 + 풋 매수
        self.assertIn("합성 풋 매수", fp.option_view(-5000, 80, 0, 30))  # 선물 매도 + 콜 매수

    def test_analyze_has_supplement_fields(self):
        flows = flows_of({f"2026-10-{i:02d}": ([0, 2000 if i < 20 else -9000, 0, 0, 0, 0], [0, 100, 0, 0, 0, 0]) for i in range(1, 22)})
        for v in flows.values():
            v["call"], v["put"] = [0, 60, 0, 0, 0, 0], [0, -60, 0, 0, 0, 0]
        dates = sorted(flows)
        market = {d: {"code": "A01612", "fut": 800.0 + k, "k200": 800.0 + k, "basis": -0.5} for k, d in enumerate(dates)}
        a = fp.analyze("2026-10-21", dates, flows, market)
        self.assertEqual(a["streak"], -2)
        self.assertLess(a["z"], -2)
        self.assertEqual(a["backDays"], 21)
        self.assertEqual(a["pos"], 2000 * 19 - 9000 * 2)
        t = " / ".join(l["s"] for l in a["lines"])
        self.assertIn("이례적으로 큰 물량", t)
        self.assertIn("추정 평균단가", t)
        self.assertIn("콜 매수·풋 매도", t)
        self.assertIn("백워데이션(음수) 21일째", t)


class TestOutlook(unittest.TestCase):
    def test_score_and_label(self):
        self.assertEqual(fp.to_score(0), 5)
        self.assertEqual(fp.to_score(1), 10)
        self.assertEqual(fp.to_score(-0.4), 3)
        self.assertEqual([fp.label_of(x) for x in (6, 5, 4)], ["상방", "중립", "하방"])

    def test_backtest_counts_hits_against_future_index(self):
        dates = ["2026-10-01", "2026-10-02", "2026-10-05"]
        scores = {d: {"day": 8, "week": 5, "month": 5} for d in dates}
        k200 = {"2026-10-01": 100, "2026-10-02": 101, "2026-10-05": 100}
        st = fp.backtest(dates, scores, k200)["day"]
        self.assertEqual((st["upN"], st["upHit"], st["baseN"], st["baseUp"]), (2, 1, 2, 1))

    def test_outlook_text_says_when_signal_is_no_better_than_usual(self):
        st = {"upN": 50, "upHit": 28, "downN": 40, "downHit": 15, "baseN": 100, "baseUp": 57}
        o = fp.outlook_text("day", 7, st)
        self.assertEqual((o["label"], o["hit"], o["base"]), ("상방", 56, 57))
        self.assertIn("평소와 큰 차이가 없어", o["hist"])
        o = fp.outlook_text("day", 2, {**st, "downN": 10, "downHit": 8})
        self.assertIn("표본이 적어", o["hist"])
        self.assertIsNone(fp.outlook_text("day", 5, st)["hit"])

    def test_every_line_has_easy_text(self):
        flows = flows_of({"2026-12-03": ([0, -6000, 6000, 3000, 0, 0], [0, 20000, 0, -10000, 0, 0])})
        a = fp.analyze("2026-12-03", ["2026-12-03"], flows, {"2026-12-03": {"code": "A01612", "fut": 810.0, "k200": 811.0, "basis": -1.0}})
        self.assertTrue(all(l.get("e") for l in a["lines"]))


if __name__ == "__main__":
    unittest.main()
