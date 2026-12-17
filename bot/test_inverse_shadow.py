#!/usr/bin/env python3
"""Offline checks for inverse_shadow.py:  python3 bot/test_inverse_shadow.py"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inverse_shadow as S

up = [(100, 101.1, 99.9, 101), (101, 103.2, 100.9, 103)]
assert S.score(up, "long", 100, 1, 3, False) == ("target", 3)
assert S.score(up, "short", 100, 1, 3, False) == ("stop", -1)
assert S.score([(100, 101.5, 98.5, 100)], "long", 100, 1, 1, False) == ("stop", -1)
assert S.score([(98, 98.5, 97, 98)], "long", 100, 1, 1, False) == ("stop", -2)
be = [(100, 101.2, 99.9, 101), (101, 101, 99.8, 100)]
assert S.score(be, "long", 100, 1, 3, True) == ("breakeven", 0)
k, p = S.score([(100, 100.5, 99.5, 100.4)], "short", 100, 1, 3, False)
assert k == "time" and abs(p + 0.4) < 1e-9

tmp = tempfile.mkdtemp()
S.LOCAL, S.MERGED, S.BOARD = (os.path.join(tmp, n) for n in ("l.csv", "m.csv", "b.md"))
now = datetime.now(timezone.utc) - timedelta(hours=5)
for h in (0, 4.9):      # one finished, one still inside its hold window
    S.record_fill({"symbol": "SPY", "window": "Pre-market 8-9a", "side": "BUY",
                   "qty": 100, "risk": 1.0, "target_r": 3.0, "breakeven": False,
                   "max_hold": 24}, 100.0, now + timedelta(hours=h))


class FakeIB:           # has no order methods: any attempt to trade would crash
    def qualifyContracts(self, c): pass

    def reqHistoricalData(self, c, endDateTime, **kw):
        t = now.replace(second=0, microsecond=0)
        # the fill minute itself would stop the long out; it must be ignored
        return [NS(date=t + timedelta(minutes=i), open=100, close=100 + i,
                   low=90 if i == 0 else 99.9 + i - 1, high=100.1 + i)
                for i in range(6)]


msgs = []
S.resolve(FakeIB(), lambda s: s, msgs.append)
S.resolve(FakeIB(), lambda s: s, msgs.append)       # must not score twice
rows = list(S.load().values())
done = [r for r in rows if r["status"] == "closed"]
assert len(rows) == 2 and len(done) == 1 and len(msgs) == 1, msgs
assert float(done[0]["straight_r"]) == 2.98 and float(done[0]["inverse_r"]) == -1.02
os.rename(S.LOCAL, S.MERGED)
S.scoreboard()
assert "Scored: 1 | waiting: 1" in open(S.BOARD).read()
print("inverse log: all checks passed")
