"""Central configuration for NiftySignal.

All monetary constants are Indian F&O values effective for the 2026 contract
cycle. They are deliberately configurable in one place so the sizing math can
be audited and updated when SEBI/NSE revise the schedule.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Load optional local secrets/settings from .env (the UI writes to SQLite; this
# is for the CLI/setup path and for users who prefer environment variables).
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:
    pass

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "niftysignal.db"

IST_TZ = "Asia/Kolkata"

# ---------------------------------------------------------------------------
# Contract / market constants
# ---------------------------------------------------------------------------
NIFTY_LOT_SIZE = 65          # NSE Nifty 50 lot size (revised from 75 in 2025)
STRIKE_STEP = 50             # near-ATM strike interval
DEFAULT_CAPITAL = 100_000.0
DEFAULT_MAX_LOSS_TRADE = 3_000.0
DEFAULT_DAILY_MAX_LOSS = 8_000.0
DEFAULT_TARGET_PCT = 20.0
DEFAULT_SL_PCT = 12.0
DEFAULT_PROXIMITY_POINTS = 20.0
DEFAULT_MIN_PREMIUM = 60.0
DEFAULT_MAX_SPREAD_PCT = 1.5
DEFAULT_MIN_CONFIDENCE = 60.0
DEFAULT_SCAN_CONFIDENCE = 62.0
DEFAULT_HORIZON_MINUTES = 45      # expected holding window for target realism
STALE_OPTION_SECONDS = 15
STALE_SPOT_SECONDS = 5

# ---------------------------------------------------------------------------
# Indian F&O statutory + brokerage charges (round-trip model)
# ---------------------------------------------------------------------------
CHARGES = {
    "brokerage_per_order": 20.0,      # flat discount-broker model
    "orders_per_round_trip": 2,
    "exchange_txn_rate": 0.00035,     # NSE options: 0.035% of premium turnover
    "sebi_turnover_rate": 0.000001,   # ₹10 per crore
    "stt_sell_rate": 0.001,           # 0.1% of sell premium (options, post Oct-2024)
    "stamp_buy_rate": 0.00003,        # 0.003% on buy premium
    "ipft_rate": 0.000005,            # NSE IPFT 0.0005% of premium turnover
    "gst_rate": 0.18,                 # GST on brokerage + exchange + SEBI + IPFT
}

# Minimum premium so round-trip friction does not exceed ~1.5% of deployed
# capital. Recomputed dynamically too; this is only the hard floor.
MIN_PREMIUM_FLOOR = 45.0
MAX_CHARGE_PCT_OF_NOTIONAL = 1.5

# ---------------------------------------------------------------------------
# Runtime
# ---------------------------------------------------------------------------
ENV = os.getenv("NIFTY_ENV", "development")
SIM_FORCE = os.getenv("NIFTY_SIM", "").lower() in {"1", "true", "yes"}
SIM_SCENARIO = os.getenv("NIFTY_SIM_SCENARIO", "auto")  # auto|trend|range|rejection
NSE_HTTP_TIMEOUT = float(os.getenv("NIFTY_NSE_TIMEOUT", "6"))
YF_HTTP_TIMEOUT = float(os.getenv("NIFTY_YF_TIMEOUT", "6"))
SCAN_RATE_LIMIT_SECONDS = 2.0

# Time-of-day windows (IST)
OPENING_OR_CHAOS_END = (9, 30)
MIDDAY_CHOP_START = (11, 30)
MIDDAY_CHOP_END = (13, 30)
EXPIRY_THETA_WARNING = (13, 30)
MARKET_CLOSE = (15, 30)
