# -*- coding: utf-8 -*-
"""scripts/fetch_investor_flows.py NXT 합산 + futures_position.combine_spot 테스트 (python -m unittest discover -s tests/py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import fetch_investor_flows as fif  # noqa: E402
import futures_position as fp  # noqa: E402


def row(d, prsn, frgn, orgn, scrt=0, ivtr=0, fund=0):
    """FHPTJ04160001 output2 한 행(백만원)."""
    return {"stck_bsop_date": d, "prsn_ntby_tr_pbmn": str(prsn), "frgn_ntby_tr_pbmn": str(frgn), "orgn_ntby_tr_pbmn": str(orgn),
            "scrt_ntby_tr_pbmn": str(scrt), "ivtr_ntby_tr_pbmn": str(ivtr), "fund_ntby_tr_pbmn": str(fund)}


class TestNxt(unittest.TestCase):
    def test_parse_master_reads_short_codes(self):
        raw = "000070   KR7000070003삼양홀딩스      ST3002\r\n0008Z0   KR70008Z0005에스엔시스  ST21\r\n\r\n".encode("cp949")
        self.assertEqual(fif.parse_master(raw), ["000070", "0008Z0"])

    def test_add_rows_sums_by_date_and_skips_before_start(self):
        acc = {}
        oldest = fif.add_nxt_rows(acc, "kospi", [row("20261221", -100, 50, 40, 30), row("20261218", -10, 5, 4), {"stck_bsop_date": ""}], "2026-12-21")
        fif.add_nxt_rows(acc, "kospi", [row("20261221", -200, 150, 60, 0, 7, -1)], "2026-12-21")
        self.assertEqual(oldest, "20261218")
        self.assertEqual(acc, {"2026-12-21": {"kospi": [-300, 200, 100, 30, 7, -1]}})  # 12/18은 시작일 전이라 빠짐

    def test_combine_spot_adds_nxt_only_when_present(self):
        flows = {"2026-12-18": {"fut": [0] * 6, "kospi": [1, 2, 3, 4, 5, 6]},
                 "2026-12-21": {"fut": [0] * 6, "kospi": [-8740, -4680, 13015, 8881, 1472, -199],
                                "kospiNxt": [-4308, 2878, 1472, 0, 0, 0]}}
        fp.combine_spot(flows)
        self.assertEqual(flows["2026-12-21"]["kospi"], [-13048, -1802, 14487, 8881, 1472, -199])
        self.assertEqual(flows["2026-12-21"]["spotSrc"], "all")
        self.assertEqual(flows["2026-12-18"]["kospi"], [1, 2, 3, 4, 5, 6])
        self.assertNotIn("spotSrc", flows["2026-12-18"])


if __name__ == "__main__":
    unittest.main()
