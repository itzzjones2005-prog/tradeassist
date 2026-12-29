"""The signal flow for one market and structure timeframe (Phase 3): setups (steps 3-4) -> trade plans
(step 5) -> filters (step 6). The scanner (step 7) runs this over chosen dates."""
from __future__ import annotations

import pandas as pd

from . import crt_model as cm
from . import filters as fl
from . import plan as pl
from . import zone_model as zm
from .signal import EngineSettings, Signal


def signals(store, symbol: str, stf: str, start: pd.Timestamp, end: pd.Timestamp,
            settings: EngineSettings = EngineSettings(), events: pd.DataFrame | None = None,
            inp: cm.Inputs | None = None) -> list[Signal]:
    """Every planned setup between start and end, filtered, sorted by signal time. Signals that fail a
    rule are kept as alerts with the reason."""
    inp = inp or cm.Inputs.load(store, symbol, stf, start, end)
    P = pl.PlanContext.build(inp)
    step = inp.df.index[1] - inp.df.index[0]
    if step < pd.Timedelta(hours=1):
        out, _ = cm.amd_setups(inp, start, end, settings, plan=P)
    else:
        a, _ = cm.crt_setups(inp, start, end, settings, plan=P)
        parts = zm._load_ltf_partners(store, inp, start, end) if store is not None else {}
        b, _ = zm.zone_setups(inp, start, end, parts, settings, plan=P)
        out = a + b
    out = [s for s in out if s.entry is not None]
    fl.apply(out, fl.FilterContext.build(inp, P, events, settings))
    return sorted(out, key=lambda s: s.known_at)
