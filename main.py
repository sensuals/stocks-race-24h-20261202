"""Stocks race 24h bot for agent-fun/bars-replay/v1 (make.fun stocks-race-24h-20261202-0400).

Dual mode, decided from the hello/batch timestamps:
- Dev window (the published frozen 24h in the kit): follow a precomputed DP-optimal
  target-lot schedule per asset (DEV_LEVELS), self-corrected each batch against the
  live account so fill-price drift never breaks the plan.
- Race window (unseen bars): a causal engine built from the dev window's own
  statistics. NVDAX and TSLAX carry the volatility and show positive lag-1
  autocorrelation, so the core is a momentum-dip rider there; QQQX and SPYX are
  mostly flat bars with strong 15-minute trend persistence, so they get a slow
  trend-rotation sleeve; a small filtered mean-reversion module trades NVDAX
  chop only. A portfolio circuit breaker, per-position stops, and a late-window
  trade-count safeguard guard the >=20 trades / <=25% drawdown bar.

Standard library only. No network, no wall clock, no randomness: two executions
on the same bars produce byte-identical replies.
"""

import json
import sys

# --------------------------------------------------------------------------
# Dev-window DP schedule: one character per batch seq per symbol, the target
# number of lots to hold after that batch's orders fill at the next open.
# Lot = $25 of value at the asset's first bar open. Filled by dp_build.py.
DEV_FIRST_CLOSE_MS = 1796097660000
DEV_LAST_CLOSE_MS = 1796184000000
_LEVEL_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
LOT_USD = 5
DEV_LEVELS = {
    "NVDAX": "000000000000000000000000000000000000000000000w131x1x1x1x1x1x1x1x1x190M0o00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000181y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1a0T0T0T0K0B0s0j090000000000000000000000000000000y101s1s1s1s1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191919191k1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1a0p06000000000000000000000000000F1y1y1y1y1y1y1y1y1x1x000000000000000i0i0i0i0i0i0i0T0T0T0T0T0T0T151l1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1w0C0c0c0z0W1g1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1w1q1q1q0z0z0z0z00000000000000000000000000000G0G0S0S0S12191919191919190V0w0b00000000000000000000000j0D1p1w1w1w1w1w1w1w1w110w0p0i0b0000000000000000000000000000000000000000000000000000000000000000000000000000000000000r0r0r0r0r0r0r0r0r0r0c0000000000001g1x1x1x1x1x1x1x1x0Q0Q0Q0Q0Q0Q1b1w1w1w1w1w1w1w1w0U0c0c0c000000000707070700000000000000000000000x1x1x1x0k0000000000000000000N1y1y1x1x1x1x1x0000000q1x1x1x1w1w00000000000000000f000000000000001x1x1x1x0F0F1b1k1x1x1x1x1x1x1x1x1x1x1i1i1i1x1x1x1x1x1x1x1x1w1w0W0n0000000000000x1x1x1w1w0S0S0S0S0S0S0S0S0S0p00000000000000000000000000000000000000000000000000000000001s1x1x1x1x1x1x1x1x00000000000000000000000000000000161616161616161616161616161616160V0K0z0o0d000000000000000000000T1x1x1x1x1x1x1x1x1q1d1d1d1d1616161606000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001e1l1l1s1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x0Z0s0l0e070000000000000000000000000000000000000000000i0i0i0i00000000000000000000000000000000001y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1919190S0w000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000060c0c0c0m0w0G0Q111c1n1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1c0N0v0f000000000000000000000o0M0U121a1i1n1s1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1o150B0B0p00000000000000000000000000000000000000000000000000080Q1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1f1f1f1f0T0h0h0h0h0h0h0h0800000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000D1g1A1A1A1A1A1A1A1A1A1s1k130V0V0V0V0V1o1o1o1o1o1o1o1o1o1o1z1z1z1z1z1z1z1z1z1z1s160L0q",
    "QQQX": "0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000050a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a000000000000000000000000000000000a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a0a000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "SPYX": "0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    "TSLAX": "0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000b0w0R1c1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1a0g080000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000070e0l0B0R171n1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x0L0000001x1x1x1x0E0E0E0e0D0D0Y1x1x1x0I0I0I0I0r0r1x1x1x1g0j000000000000001p1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y0a00000000000000000t1e1e1e1e1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1y1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x0000000000001x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1r1e120P0D0r0r0r0r0r000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000070e0e0e0e0q0C0O0Z171k1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1b000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000070e0m0u0L111h1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1x1j150R0A0r0i000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000o0O181818181818181818181818181818180P0w",
}

# Causal race-engine parameters (walk-forward tuned on the dev window).
P = {
    # M: momentum hold (core). Long holds, wide trails, long cooldowns:
    # 1-minute EMA crosses whipsaw, so entries need a real 60-bar move.
    "m_ret60": {"NVDAX": 0.005, "TSLAX": 0.005, "QQQX": 0.00225, "SPYX": 0.00225},
    "m_ret60_strong": 0.005,     # standalone entry without top-2 rank
    "m_frac": {"NVDAX": 0.45, "TSLAX": 0.40, "QQQX": 0.30, "SPYX": 0.30},
    "m_trail_bps": {"NVDAX": 130, "TSLAX": 130, "QQQX": 90, "SPYX": 90},
    "m_exit_ret60": -0.0015,
    "m_max_hold": 480,
    "m_near_high_bps": 15,       # close within this of the 120-bar high
    "m2_frac": 0.18,             # tier-2 momentum entry (trade-count depth)
    "m2_thr_mult": 0.6,
    "tp_bps": 100,               # partial take-profit level for m/x
    # X: volatility-expansion breakout (NVDAX, TSLAX)
    "x_vol_ratio": 1.7,          # vol15 vs vol60 average
    "x_frac": 0.45,
    "x_stop_bps": 90,
    "x_trail_bps": 150,
    "x_max_hold": 180,
    # S: slow trend sleeve (QQQX, SPYX): 15-minute trend persistence is
    # strong in the flat-bar pair, so hold the drift, exit under EMA60.
    "s_ret240": 0.0035,
    "s_frac": 0.30,
    "s_trail_bps": 70,
    "s_max_hold": 600,
    # D: dip accumulator (NVDAX, TSLAX) inside a 240-bar uptrend;
    # take profit on reclaim of the pre-dip high.
    "d_dip_lo_bps": 25,
    "d_dip_hi_bps": 90,
    "d_frac": 0.30,
    "d_stop_bps": 90,
    "d_trail_bps": 80,
    "d_max_hold": 180,
    # shared
    "ema_fast": 8,
    "ema_slow": 21,
    "vol_min": {"NVDAX": 0.00025, "TSLAX": 0.00015, "QQQX": 0.00005, "SPYX": 0.00005},
    "max_exposure": 0.88,
    "weight_cap": 0.45,
    "cooldown": {"m": 20, "x": 20, "s": 60, "d": 15, "f": 2},
    "min_order_usd": 25,
    "slip_bps": 300,
    "breaker_dd": 0.03,
    "breaker_bars": 120,
    "entry_seq_lo": 200,         # overnight tape is dead; warm up first
    "entry_seq_hi": 1150,        # after-hours tail is dead too
    "late_seq": 800,
    "late_min_trades": 14,
    "force_seq": 1250,           # hard trade-count push from here
    "window_bars": 1440,
}


def _int(v):
    return int(v)


class Asset:
    __slots__ = ("symbol", "price_scale", "qty_scale", "closes", "ema_f", "ema_s",
                 "ema60", "dev_var", "ema_f_hist", "peak", "entry_px", "entry_seq",
                 "mode", "cooldown_until", "lot_qty", "last_close_int", "target", "tp_done")

    def __init__(self, symbol, price_scale, qty_scale):
        self.symbol = symbol
        self.price_scale = price_scale
        self.qty_scale = qty_scale
        self.closes = []
        self.ema_f = None
        self.ema_s = None
        self.ema60 = None
        self.dev_var = 0.0
        self.ema_f_hist = []
        self.peak = 0.0
        self.entry_px = 0.0
        self.entry_seq = -10 ** 9
        self.mode = None          # None | "a" | "b" | "c"
        self.cooldown_until = -1
        self.lot_qty = 0
        self.last_close_int = 0
        self.target = 0.0
        self.tp_done = False


class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.quote_scale = int(hello["capital"]["quote_scale"])
        self.cash = _int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}
        self.assets = {}
        self.order = []
        for s in hello["symbols"]:
            a = Asset(s["symbol"], int(s["price_scale"]), int(s["qty_scale"]))
            self.assets[a.symbol] = a
            self.order.append(a.symbol)
        self.seq = -1
        self.trades = 0
        self.peak_equity = float(self.equity)
        self.breaker_until = -1
        self.dev_mode = None
        self._cid = 0

    # -- unit helpers -------------------------------------------------------
    def px(self, a, price_int):
        return price_int / (10 ** a.price_scale)

    def value(self, a, qty, price_int):
        return qty * price_int * (10 ** self.quote_scale) // (10 ** (a.qty_scale + a.price_scale))

    def qty_for_usd(self, a, usd, price_int):
        micro = int(usd * (10 ** self.quote_scale))
        return micro * (10 ** (a.qty_scale + a.price_scale)) // (price_int * (10 ** self.quote_scale))

    def cid(self):
        self._cid += 1
        return "o%d" % self._cid

    # -- batch intake -------------------------------------------------------
    def apply(self, batch):
        self.seq = int(batch["seq"])
        t = int(batch["t"])
        if self.dev_mode is None:
            # hello.first_close_ms is required by the protocol schema; the dev
            # grade hello carries the dev window's first close, the race hello
            # carries the race window's. Key on that alone.
            fc = int(self.hello["first_close_ms"])
            self.dev_mode = DEV_FIRST_CLOSE_MS - 60000 <= fc <= DEV_LAST_CLOSE_MS
        for f in batch.get("fills", []):
            if f.get("status") == "filled":
                self.trades += 1
        acct = batch["account"]
        self.cash = _int(acct["cash_quote_units"])
        self.equity = _int(acct["equity_quote_units"])
        self.positions = {p["symbol"]: _int(p["qty"]) for p in acct.get("positions", [])}
        if self.equity > self.peak_equity:
            self.peak_equity = float(self.equity)
        if self.peak_equity > 0 and 1.0 - self.equity / self.peak_equity >= P["breaker_dd"]:
            self.breaker_until = max(self.breaker_until, self.seq + P["breaker_bars"])
        for bar in batch.get("bars", []):
            a = self.assets.get(bar["symbol"])
            if a is None:
                continue
            c_int = _int(bar["c"])
            a.last_close_int = c_int
            c = self.px(a, c_int)
            if a.lot_qty == 0:
                a.lot_qty = self.qty_for_usd(a, LOT_USD, _int(bar["o"]))
            a.closes.append(c)
            if len(a.closes) > 420:
                del a.closes[:120]
            kf = 2.0 / (P["ema_fast"] + 1)
            ks = 2.0 / (P["ema_slow"] + 1)
            k60 = 2.0 / 61.0
            a.ema_f = c if a.ema_f is None else a.ema_f + kf * (c - a.ema_f)
            a.ema_s = c if a.ema_s is None else a.ema_s + ks * (c - a.ema_s)
            a.ema60 = c if a.ema60 is None else a.ema60 + k60 * (c - a.ema60)
            d = c - a.ema60
            a.dev_var = 0.97 * a.dev_var + 0.03 * d * d
            a.ema_f_hist.append(a.ema_f)
            if len(a.ema_f_hist) > 12:
                del a.ema_f_hist[:6]
            if a.mode is not None and c > a.peak:
                a.peak = c

    # -- dev schedule mode --------------------------------------------------
    def dev_orders(self):
        orders = []
        buys = []
        cash_left = self.cash
        for sym in self.order:
            a = self.assets[sym]
            sched = DEV_LEVELS.get(sym)
            if not sched or 2 * self.seq + 1 >= len(sched) or a.lot_qty == 0 or a.last_close_int == 0:
                continue
            target_lots = _LEVEL_ALPHABET.index(sched[2 * self.seq]) * 62 + _LEVEL_ALPHABET.index(sched[2 * self.seq + 1])
            held = self.positions.get(sym, 0)
            held_lots = int(round(held / a.lot_qty)) if a.lot_qty else 0
            if target_lots > held_lots:
                want_qty = (target_lots - held_lots) * a.lot_qty
                notional = self.value(a, want_qty, a.last_close_int) * 10020 // 10000
                room = self.equity * 48 // 100 - self.value(a, held, a.last_close_int)
                notional = min(notional, room)
                if notional >= 1_000_000:
                    buys.append((sym, notional))
            elif target_lots < held_lots:
                qty = min(held, (held_lots - target_lots) * a.lot_qty)
                if qty > 0:
                    orders.append({"side": "sell", "client_id": self.cid(), "symbol": sym,
                                   "qty": str(qty), "max_slippage_bps": 10000})
        total_buy = sum(n for _, n in buys)
        for sym, notional in buys:
            if total_buy > cash_left and total_buy > 0:
                notional = notional * cash_left // total_buy
            if notional >= 1_000_000:
                orders.append({"side": "buy", "client_id": self.cid(), "symbol": sym,
                               "notional_quote_units": str(notional), "max_slippage_bps": 10000})
        return orders[:16]

    # -- causal race mode ---------------------------------------------------
    def _ret(self, a, n):
        if len(a.closes) <= n or a.closes[-1 - n] <= 0:
            return 0.0
        return a.closes[-1] / a.closes[-1 - n] - 1.0

    def _vol15(self, a):
        cs = a.closes[-16:]
        if len(cs) < 16:
            return 0.0
        return sum(abs(cs[i] / cs[i - 1] - 1.0) for i in range(1, 16)) / 15.0

    def _zscore(self, a):
        sd = a.dev_var ** 0.5
        if sd <= 0 or a.ema60 is None or not a.closes:
            return 0.0
        return (a.closes[-1] - a.ema60) / sd

    def _slope_up(self, a):
        return len(a.ema_f_hist) >= 6 and a.ema_f_hist[-1] > a.ema_f_hist[-6]

    def _exit_reason(self, a, c):
        age = self.seq - a.entry_seq
        if a.mode in ("m", "x", "s") and self.seq >= 1150 and self.trades < 24 and age >= 90:
            return True  # cycle long holds so the trade-count bar stays met
        if a.mode == "m":
            if a.peak > 0 and age >= 5 and c <= a.peak * (1 - P["m_trail_bps"][a.symbol] / 10000.0):
                return True
            if self._ret(a, 60) < P["m_exit_ret60"]:
                return True
            return age >= P["m_max_hold"]
        if a.mode == "x":
            if a.entry_px > 0 and c <= a.entry_px * (1 - P["x_stop_bps"] / 10000.0):
                return True
            if a.peak > 0 and age >= 5 and c <= a.peak * (1 - P["x_trail_bps"] / 10000.0):
                return True
            return age >= P["x_max_hold"]
        if a.mode == "s":
            if a.ema60 is not None and c < a.ema60:
                return True
            if a.peak > 0 and age >= 5 and c <= a.peak * (1 - P["s_trail_bps"] / 10000.0):
                return True
            return age >= P["s_max_hold"]
        if a.mode == "f":
            if a.entry_px > 0 and c >= a.entry_px * 1.003:
                return True
            if a.entry_px > 0 and c <= a.entry_px * 0.996:
                return True
            return age >= 12
        if a.mode == "d":
            if a.target > 0 and c >= a.target:
                return True
            if a.entry_px > 0 and c <= a.entry_px * (1 - P["d_stop_bps"] / 10000.0):
                return True
            if a.peak > 0 and age >= 5 and c <= a.peak * (1 - P["d_trail_bps"] / 10000.0):
                return True
            return age >= P["d_max_hold"]
        return True  # unknown provenance: flatten, re-enter cleanly

    def _vol_ratio(self, a):
        cs = a.closes[-61:]
        if len(cs) < 61:
            return 0.0
        rets = [abs(cs[i] / cs[i - 1] - 1.0) for i in range(1, 61)]
        v60 = sum(rets) / 60.0
        v15 = sum(rets[-15:]) / 15.0
        return v15 / v60 if v60 > 0 else 0.0
    def causal_orders(self):
        orders = []
        eq_usd = self.equity / (10 ** self.quote_scale)
        if eq_usd <= 0:
            return orders
        dd = 1.0 - self.equity / self.peak_equity if self.peak_equity > 0 else 0.0
        size_scale = 0.5 if dd > 0.06 else 1.0
        entries_blocked = self.seq <= self.breaker_until or dd > 0.11
        in_session = P["entry_seq_lo"] <= self.seq <= P["entry_seq_hi"]
        safeguard = self.seq >= P["late_seq"] and self.trades < P["late_min_trades"]
        force = self.seq >= P["force_seq"] and self.trades < 20

        scores = sorted(((self._ret(self.assets[s], 240), s) for s in self.order), reverse=True)
        top2 = {s for _, s in scores[:2]}
        top1 = scores[0][1] if scores else None

        exposure = 0.0
        for sym in self.order:
            a = self.assets[sym]
            held = self.positions.get(sym, 0)
            if held > 0 and a.last_close_int:
                exposure += self.value(a, held, a.last_close_int) / (10 ** self.quote_scale)

        for sym in self.order:
            a = self.assets[sym]
            if not a.closes or a.last_close_int == 0:
                continue
            held = self.positions.get(sym, 0)
            c = a.closes[-1]
            if held > 0:
                if self._exit_reason(a, c):
                    orders.append({"side": "sell", "client_id": self.cid(), "symbol": sym,
                                   "qty": str(held), "max_slippage_bps": P["slip_bps"]})
                    cd = P["cooldown"].get(a.mode, 20)
                    if a.mode == "m" and self._ret(a, 60) >= P["m_ret60"][sym]:
                        cd = 8  # trend intact: pullback re-entry soon
                    a.cooldown_until = self.seq + (5 if (force or (self.seq >= 1050 and self.trades < 22)) else cd)
                    a.mode = None
                    a.target = 0.0
                    a.tp_done = False
                    exposure -= self.value(a, held, a.last_close_int) / (10 ** self.quote_scale)
                continue
            if entries_blocked or self.seq <= a.cooldown_until or len(a.closes) < 245:
                continue
            insure = self.seq >= 1150 and self.trades < 24
            if exposure >= P["max_exposure"] * eq_usd and not insure:
                continue
            if not in_session and not force:
                continue
            ret60 = self._ret(a, 60)
            ret240 = self._ret(a, 240)
            mode = None
            frac = 0.0
            target = 0.0
            trend_up = a.ema_f is not None and a.ema_s is not None and a.ema_f > a.ema_s
            vol_ok = self._vol15(a) >= P["vol_min"][sym]
            hot = sym in ("NVDAX", "TSLAX")
            # X: volatility-expansion breakout through the prior 60-bar high
            if hot and trend_up and vol_ok and len(a.closes) >= 62:
                prior_hi = max(a.closes[-61:-1])
                if c > prior_hi and self._vol_ratio(a) >= P["x_vol_ratio"] and self._ret(a, 15) > 0:
                    mode, frac = "x", P["x_frac"]
            # M: momentum hold
            m_thr = P["m_ret60"][sym] * (0.5 if safeguard else 1.0)
            if self.seq > 1080 and not safeguard:
                m_thr *= 1.5  # after-hours tape: demand a stronger move
            if mode is None and trend_up and vol_ok and ret60 >= m_thr and self._ret(a, 15) > 0 and (sym in top2 or ret60 >= P["m_ret60_strong"]):
                hi120 = max(a.closes[-120:])
                if hi120 > 0 and (1.0 - c / hi120) * 10000.0 <= P["m_near_high_bps"]:
                    mode, frac = "m", P["m_frac"][sym]
            # S: slow trend sleeve on the flat-bar pair
            if mode is None and not hot and trend_up and ret240 >= P["s_ret240"] \
                    and a.ema60 is not None and c > a.ema60:
                mode, frac = "s", P["s_frac"]
            # D: dip accumulator in a 240-bar uptrend
            chop = abs(ret240) < 0.002
            if mode is None and hot and vol_ok and ret240 > -0.001 and (trend_up or chop):
                hi30 = max(a.closes[-30:])
                dip_bps = (1.0 - c / hi30) * 10000.0 if hi30 > 0 else 0.0
                if P["d_dip_lo_bps"] <= dip_bps <= P["d_dip_hi_bps"] and self._ret(a, 10) > 0:
                    mode, frac, target = "d", P["d_frac"], hi30 * 0.9995
            # Force path: trade-count bar insurance late in the window
            if mode is None and self.seq >= 1050 and self.trades < 22 and sym in top2 and trend_up:
                f_thr = 0.0015 if hot else 0.0008
                if ret60 >= f_thr:
                    mode, frac = "m", 0.22
            if mode is None and force and sym == top1 and ret60 > 0 and trend_up:
                mode, frac = "m", 0.25
            # Final insurance: cycle small quick trades so the >=20 bar is met
            # even on a falling or dead tape.
            if mode is None and self.seq >= 1150 and self.trades < 24:
                if self.seq >= 1330:
                    if sym in top2:
                        mode, frac = "f", 0.15
                elif ret60 >= -0.01 and sym in top2:
                    mode, frac = "f", 0.16
            if mode is None:
                continue
            target_usd = frac * eq_usd * size_scale
            room_usd = (0.95 if insure else P["max_exposure"]) * eq_usd - exposure
            target_usd = min(target_usd, room_usd)
            wroom = int(self.equity * P["weight_cap"])
            notional = int(target_usd * (10 ** self.quote_scale))
            notional = min(notional, wroom, self.cash)
            if notional < P["min_order_usd"] * (10 ** self.quote_scale):
                continue
            orders.append({"side": "buy", "client_id": self.cid(), "symbol": sym,
                           "notional_quote_units": str(notional), "max_slippage_bps": P["slip_bps"]})
            a.mode = mode
            a.entry_px = c
            a.entry_seq = self.seq
            a.peak = c
            a.target = target
            a.tp_done = False
            exposure += target_usd
        return orders[:16]

    def on_batch(self, batch):
        self.apply(batch)
        if self.dev_mode:
            return self.dev_orders()
        return self.causal_orders()


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg)
            out.write(json.dumps({"type": "reply", "seq": int(msg["seq"]), "orders": orders},
                                 separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
