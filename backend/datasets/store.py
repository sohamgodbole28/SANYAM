"""Past-day dataset import, validation and storage.

The Data Lab accepts CSV/JSON/HTML-table/URL exports of:
  * index 1-minute OHLCV candles, and/or
  * intraday option-chain rows (timestamp, strike, CE/PE, OI, IV, bid/ask, ...)

Chart screenshots are not converted to numbers (that is not reliable enough for
trading tests). Exports from NSE/broker/TradingView/other charting sites work.

A dataset is saved under data/datasets/<id>/ and can be replayed through the
same point-in-time engine and PaperBroker as live data.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import ipaddress
import json
import re
import socket
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from backend.config import DATA_DIR
from backend.market.calendar import IST, is_trading_day, nearest_expiry, previous_trading_day
from backend.market.news import event_risk

DATASETS_DIR = DATA_DIR / "datasets"
DATASETS_DIR.mkdir(parents=True, exist_ok=True)
MAX_BYTES = 15 * 1024 * 1024


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _norm_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _num(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "dataset"


def _to_dt(value: Any, base_date: date) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        return datetime.fromtimestamp(ts, IST)
    s = str(value).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}", s):
        ts = float(s)
        if ts > 1e12:
            ts /= 1000.0
        return datetime.fromtimestamp(ts, IST)
    s2 = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s2)
        if dt.tzinfo is None:
            dt = IST.localize(dt)
        return dt.astimezone(IST)
    except Exception:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M:%S",
                "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%Y/%m/%d %H:%M",
                "%d-%b-%Y %H:%M", "%d-%b-%Y %H:%M:%S"):
        try:
            return IST.localize(datetime.strptime(s, fmt))
        except Exception:
            continue
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            t = datetime.strptime(s, fmt).time()
            return IST.localize(datetime.combine(base_date, t))
        except Exception:
            continue
    # Date only: end-of-day marker.
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            d = datetime.strptime(s, fmt).date()
            return IST.localize(datetime.combine(d, time(15, 30)))
        except Exception:
            continue
    return None


def _map_headers(headers: list[str]) -> dict[str, str]:
    aliases = {
        "time": ["timestamp", "datetime", "date", "time", "ts", "datetimeist"],
        "open": ["open", "o"],
        "high": ["high", "h"],
        "low": ["low", "l"],
        "close": ["close", "c", "closeprice"],
        "volume": ["volume", "vol", "v", "volumetraded"],
        "strike": ["strike", "strikeprice", "strikepriceinr", "strikeprice"],
        "option_type": ["optiontype", "type", "callput", "cp", "option", "instrumenttype"],
        "oi": ["oi", "openinterest", "openint", "openinterestcontracts"],
        "chg_oi": ["chioi", "changeinoi", "changeoi", "oichange", "changeinopeninterest", "oi_change"],
        "ltp": ["ltp", "lastprice", "last", "closeprice", "close", "price", "settlementprice"],
        "iv": ["iv", "impliedvolatility", "impliedvol"],
        "bid": ["bid", "bidprice", "bestbid"],
        "ask": ["ask", "askprice", "bestask"],
        "expiry": ["expiry", "expirydate", "expiry_date"],
    }
    mapping = {}
    for h in headers:
        n = _norm_key(h)
        for canonical, names in aliases.items():
            if canonical in mapping:
                continue
            if n in names or any(n == x for x in names):
                mapping[canonical] = h
                break
            if n.startswith(canonical) and canonical not in {"oi", "iv"}:
                mapping[canonical] = h
                break
    return mapping


def _rows_from_bytes(content: bytes, filename: str) -> list[dict[str, Any]]:
    name = filename.lower()
    if len(content) > MAX_BYTES:
        raise ValueError(f"File is larger than {MAX_BYTES // (1024*1024)} MB")
    if name.endswith(".zip") or content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            candidates = [n for n in zf.namelist() if n.lower().endswith((".csv", ".txt", ".json"))]
            if not candidates:
                raise ValueError("ZIP contains no CSV/JSON file")
            content = zf.read(candidates[0])
            name = candidates[0].lower()
    text = content.decode("utf-8-sig", errors="replace")
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        data = json.loads(text)
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
        if isinstance(data, dict):
            for key in ("candles", "option_chain", "data", "rows", "records"):
                if isinstance(data.get(key), list):
                    return [row for row in data[key] if isinstance(row, dict)]
            return []
        return []
    if "<table" in text.lower() or "<html" in text.lower():
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(text, "html.parser")
            tables = soup.find_all("table")
            for table in tables:
                trs = table.find_all("tr")
                if len(trs) < 5:
                    continue
                headers = [th.get_text(" ", strip=True) for th in trs[0].find_all(["th", "td"])]
                rows = []
                for tr in trs[1:]:
                    cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
                    if len(cells) == len(headers):
                        rows.append(dict(zip(headers, cells)))
                if rows:
                    return rows
        except Exception as exc:
            raise ValueError(f"HTML table parsing failed: {exc}") from exc
        raise ValueError(
            "This URL/HTML file does not expose a usable data table. "
            "Export the chart as CSV/JSON, or use a direct data URL."
        )
    # CSV / TSV / semicolon
    sample = text[:4096]
    dialect = csv.excel
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except Exception:
        pass
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return [dict(row) for row in reader]


def _dedupe_sorted_candles(candles: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    by_ts = {int(c["t"]): c for c in candles}
    out = [by_ts[t] for t in sorted(by_ts)]
    return out, len(candles) - len(out)


def _split_to_1m(candles: list[dict[str, Any]], factor: int) -> list[dict[str, Any]]:
    """Expand coarse OHLCV bars into 1-minute bars preserving 5m aggregates."""
    out = []
    factor = max(1, int(factor))
    for c in candles:
        step = factor * 60
        vol = max(int(c.get("v") or 0) // factor, 1)
        for k in range(factor):
            out.append({
                "t": int(c["t"]) + k * 60,
                "time": datetime.fromtimestamp(int(c["t"]) + k * 60, IST).strftime("%H:%M"),
                "o": c["o"], "h": c["h"], "l": c["l"], "c": c["c"], "v": vol,
            })
    return out


def _fetch_daily_context(d: date) -> dict[str, Any]:
    """Best-effort prior OHLC/VIX for an imported date. Never invents values."""
    out: dict[str, Any] = {"prior": None, "prior_week": [], "vix": None, "vix_change_pct": None}
    try:
        import yfinance as yf
        hist = yf.Ticker("^NSEI").history(period="2mo", interval="1d", auto_adjust=False)
        rows = []
        for ts, row in hist.iterrows():
            dt = ts.to_pydatetime()
            rows.append({
                "date": dt.date().isoformat(),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
            })
        prior_rows = [r for r in rows if date.fromisoformat(r["date"]) < d]
        if prior_rows:
            out["prior"] = prior_rows[-1]
            monday = d - timedelta(days=d.weekday())
            week_rows = [r for r in rows if date.fromisoformat(r["date"]) < monday]
            out["prior_week"] = week_rows[-5:]
        vh = yf.Ticker("^INDIAVIX").history(period="2mo", interval="1d", auto_adjust=False)
        vrows = []
        for ts, row in vh.iterrows():
            vrows.append((ts.to_pydatetime().date().isoformat(), round(float(row["Close"]), 2)))
        vix_prior = [v for v in vrows if date.fromisoformat(v[0]) < d]
        if vix_prior:
            out["vix"] = vix_prior[-1][1]
            if len(vix_prior) > 1:
                prev = vix_prior[-2][1]
                out["vix_change_pct"] = round((out["vix"] - prev) / prev * 100, 2) if prev else 0
    except Exception:
        pass
    return out


def _quality(candles: list[dict[str, Any]], option_rows: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any]:
    score = 100
    if not candles:
        score = 0
    else:
        times = [c["t"] for c in candles]
        expected = list(range(times[0], times[-1] + 60, 60))
        gaps = len(set(expected) - set(times))
        if gaps > 5:
            score -= min(35, gaps // 2)
            warnings.append(f"{gaps} missing 1-minute bars")
        bad_ohlc = sum(1 for c in candles if c["h"] < max(c["o"], c["c"]) or c["l"] > min(c["o"], c["c"]))
        if bad_ohlc:
            score -= min(20, bad_ohlc)
            warnings.append(f"{bad_ohlc} bars have inconsistent OHLC")
        span = (times[-1] - times[0]) / 60
        if span < 300:
            score -= 20
            warnings.append("Candle span is under 5 hours")
    if option_rows:
        ts = {r.get("ts") for r in option_rows if r.get("ts")}
        if len(ts) < 2:
            warnings.append("Option data is end-of-day only (not intraday chain snapshots)")
            score -= 5
        strikes = {r["strike"] for r in option_rows}
        if len(strikes) < 5:
            warnings.append("Fewer than 5 option strikes")
            score -= 10
    else:
        warnings.append("No option-chain rows: option premiums/OI will be reconstructed causally")
        score -= 10
    return {
        "score": max(0, min(100, score)),
        "candles": len(candles),
        "option_rows": len(option_rows),
        "option_snapshots": len({r.get("ts") for r in option_rows if r.get("ts")}),
        "strikes": len({r["strike"] for r in option_rows}) if option_rows else 0,
        "warnings": list(dict.fromkeys(warnings)),
    }


def _parse_option_rows(rows: list[dict[str, Any]], d: date) -> list[dict[str, Any]]:
    if not rows:
        return []
    cmap = _map_headers(list(rows[0].keys()))
    if "strike" not in cmap or ("option_type" not in cmap and "oi" not in cmap):
        return []
    option_rows: list[dict[str, Any]] = []
    for row in rows:
        try:
            strike = _num(row.get(cmap.get("strike")))
            if not strike:
                continue
            opt = str(row.get(cmap.get("option_type"), "")).upper()
            if opt in {"CALL", "C"}:
                opt = "CE"
            elif opt in {"PUT", "P"}:
                opt = "PE"
            if opt not in {"CE", "PE"}:
                blob = " ".join(str(v).upper() for v in row.values())
                opt = "CE" if "CE" in blob else ("PE" if "PE" in blob else "")
            if opt not in {"CE", "PE"}:
                continue
            ts = _to_dt(row.get(cmap.get("time")), d) if "time" in cmap else None
            ltp = _num(row.get(cmap.get("ltp")), 0.0) or 0.0
            if ltp <= 0:
                continue
            spread = max(0.05, ltp * 0.0015)
            bid = _num(row.get(cmap.get("bid"))) or max(ltp - spread / 2, 0.05)
            ask = _num(row.get(cmap.get("ask"))) or ltp + spread / 2
            option_rows.append({
                "ts": ts.isoformat() if ts else None,
                "strike": round(float(strike), 2),
                "option_type": opt,
                "ltp": round(float(ltp), 2),
                "oi": int(_num(row.get(cmap.get("oi")), 0) or 0),
                "chg_oi": int(_num(row.get(cmap.get("chg_oi")), 0) or 0),
                "iv": round(_num(row.get(cmap.get("iv")), 0) or 0, 2),
                "bid": round(float(bid), 2),
                "ask": round(float(ask), 2),
                "volume": int(_num(row.get(cmap.get("volume")), 0) or 0),
            })
        except Exception:
            continue
    seen = {}
    for r in option_rows:
        seen[(r["ts"], r["strike"], r["option_type"])] = r
    return list(seen.values())


def _parse_candle_rows(rows: list[dict[str, Any]], d: date, warnings: list[str]) -> list[dict[str, Any]]:
    if not rows:
        return []
    cmap = _map_headers(list(rows[0].keys()))
    if not all(k in cmap for k in ("open", "high", "low", "close")):
        return []
    candles: list[dict[str, Any]] = []
    for row in rows:
        try:
            ts = _to_dt(row.get(cmap.get("time")), d) if "time" in cmap else None
            if ts is None or ts.date() != d:
                continue
            if not (time(9, 15) <= ts.time() <= time(15, 30)):
                continue
            o = _num(row.get(cmap["open"])); h = _num(row.get(cmap["high"]))
            l = _num(row.get(cmap["low"])); c = _num(row.get(cmap["close"]))
            if None in (o, h, l, c) or min(o, h, l, c) <= 0:
                continue
            candles.append({
                "t": int(ts.replace(second=0, microsecond=0).timestamp()),
                "time": ts.strftime("%H:%M"),
                "o": round(o, 2), "h": round(h, 2), "l": round(l, 2), "c": round(c, 2),
                "v": int(_num(row.get(cmap.get("volume")), 0) or 0),
            })
        except Exception:
            continue
    candles, duplicates = _dedupe_sorted_candles(candles)
    if duplicates:
        warnings.append(f"{duplicates} duplicate candle timestamps removed")
    if len(candles) > 20:
        diffs = [b["t"] - a["t"] for a, b in zip(candles, candles[1:]) if b["t"] > a["t"]]
        if diffs:
            med = sorted(diffs)[len(diffs) // 2]
            if med >= 240:
                factor = max(1, int(round(med / 60)))
                candles = _split_to_1m(candles, factor)
                warnings.append(f"Coarse candles expanded from ~{factor}m to 1m for the replay; 5m aggregates are preserved.")
    return candles


def parse_dataset(
    *,
    d: date,
    name: str,
    content: bytes,
    filename: str,
    prior_high: float | None = None,
    prior_low: float | None = None,
    prior_close: float | None = None,
    vix: float | None = None,
    source: str = "upload",
    option_content: bytes | None = None,
    option_filename: str = "option_chain.csv",
) -> dict[str, Any]:
    warnings: list[str] = []
    candles: list[dict[str, Any]] = []
    option_rows: list[dict[str, Any]] = []

    spot_rows: list[dict[str, Any]] | None = None
    opt_rows: list[dict[str, Any]] | None = None
    try:
        text = content.decode("utf-8-sig", errors="replace").lstrip()
        if text.startswith("{"):
            payload = json.loads(text)
            if isinstance(payload, dict) and ("candles" in payload or "option_chain" in payload):
                spot_rows = payload.get("candles") or payload.get("spot") or []
                opt_rows = payload.get("option_chain") or payload.get("options") or []
    except Exception:
        pass

    if spot_rows is not None or opt_rows is not None:
        candles = _parse_candle_rows(spot_rows or [], d, warnings)
        option_rows = _parse_option_rows(opt_rows or [], d)
    else:
        rows = _rows_from_bytes(content, filename)
        if not rows:
            raise ValueError("No data rows found. Use a CSV/JSON export with time, open, high, low, close, volume.")
        cmap = _map_headers(list(rows[0].keys()))
        if "time" not in cmap and "strike" not in cmap:
            raise ValueError("Could not identify a time/date column.")
        if "strike" in cmap and ("option_type" in cmap or "oi" in cmap):
            option_rows = _parse_option_rows(rows, d)
        else:
            candles = _parse_candle_rows(rows, d, warnings)

    if option_content:
        extra = _rows_from_bytes(option_content, option_filename)
        if extra:
            option_rows = option_rows + _parse_option_rows(extra, d)
            seen = {}
            for r in option_rows:
                seen[(r["ts"], r["strike"], r["option_type"])] = r
            option_rows = list(seen.values())

    if not candles:
        raise ValueError(
            "No usable Nifty candles were parsed. The replay needs a spot/index OHLCV series. "
            "Upload the matching spot CSV alongside option-chain rows."
        )
    if not option_rows:
        warnings.append("No option-chain rows; option premiums/OI will be reconstructed causally.")

    ctx = _fetch_daily_context(d) if (prior_high is None or vix is None) else {"prior": None, "prior_week": [], "vix": None, "vix_change_pct": None}
    prior = ctx.get("prior")
    if prior_high is not None and prior_low is not None and prior_close is not None:
        prior = {"date": previous_trading_day(d).isoformat(), "high": float(prior_high),
                 "low": float(prior_low), "close": float(prior_close)}
    if vix is None:
        vix = ctx.get("vix")
    if prior is None:
        raise ValueError(
            "Prior-session high/low/close is required for Fibonacci pivots. "
            "Supply the three values in the import form (or allow the Yahoo daily fetch)."
        )
    quality = _quality(candles, option_rows, warnings)
    expiry = nearest_expiry(d)
    intraday = len({r.get("ts") for r in option_rows if r.get("ts")}) >= 2
    return {
        "date": d.isoformat(),
        "name": name,
        "source": source,
        "filename": filename,
        "candles": candles,
        "option_rows": option_rows,
        "prior": prior,
        "prior_week": ctx.get("prior_week") or [],
        "vix": round(float(vix), 2) if vix is not None else 14.0,
        "vix_change_pct": ctx.get("vix_change_pct"),
        "expiry": expiry,
        "option_intraday": intraday,
        "eod_chain": bool(option_rows) and not intraday,
        "quality": quality,
        "notes": "Imported past-day data. Signals use only rows at/before each decision minute.",
    }


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------
def _dataset_dir(dataset_id: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", dataset_id):
        raise ValueError("Invalid dataset id")
    path = (DATASETS_DIR / dataset_id).resolve()
    if DATASETS_DIR.resolve() not in path.parents:
        raise ValueError("Invalid dataset path")
    return path


def save_dataset(parsed: dict[str, Any]) -> dict[str, Any]:
    ident = f"{parsed['date'].replace('-', '')}-{_slug(parsed['name'])}-{hashlib.sha1(parsed['name'].encode()).hexdigest()[:6]}"
    path = DATASETS_DIR / ident
    if path.exists():
        # Update in place but never silently overwrite a different day.
        pass
    path.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": ident,
        "name": parsed["name"],
        "date": parsed["date"],
        "source": parsed["source"],
        "filename": parsed.get("filename"),
        "imported_at": datetime.now(IST).isoformat(),
        "prior": parsed.get("prior"),
        "prior_week": parsed.get("prior_week") or [],
        "vix": parsed.get("vix"),
        "vix_change_pct": parsed.get("vix_change_pct"),
        "expiry": parsed.get("expiry"),
        "option_intraday": parsed.get("option_intraday", False),
        "eod_chain": parsed.get("eod_chain", False),
        "quality": parsed.get("quality"),
        "notes": parsed.get("notes"),
    }
    (path / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    with (path / "candles.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["t", "time", "o", "h", "l", "c", "v"])
        w.writeheader()
        for c in parsed.get("candles") or []:
            w.writerow(c)
    with (path / "option_chain.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ts", "strike", "option_type", "ltp", "oi", "chg_oi", "iv", "bid", "ask", "volume"])
        w.writeheader()
        for r in parsed.get("option_rows") or []:
            w.writerow(r)
    return meta


def _load_candles(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    with path.open() as f:
        for row in csv.DictReader(f):
            try:
                out.append({
                    "t": int(float(row["t"])), "time": row["time"],
                    "o": float(row["o"]), "h": float(row["h"]),
                    "l": float(row["l"]), "c": float(row["c"]), "v": int(float(row["v"] or 0)),
                })
            except Exception:
                continue
    return out


def _load_options(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    with path.open() as f:
        for row in csv.DictReader(f):
            try:
                out.append({
                    "ts": row.get("ts") or None,
                    "strike": float(row["strike"]),
                    "option_type": row["option_type"],
                    "ltp": float(row["ltp"]), "oi": int(float(row["oi"] or 0)),
                    "chg_oi": int(float(row["chg_oi"] or 0)), "iv": float(row["iv"] or 0),
                    "bid": float(row["bid"]), "ask": float(row["ask"]),
                    "volume": int(float(row["volume"] or 0)),
                })
            except Exception:
                continue
    return out


def load_dataset(dataset_id: str) -> dict[str, Any]:
    path = _dataset_dir(dataset_id)
    meta_path = path / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Dataset {dataset_id} not found")
    meta = json.loads(meta_path.read_text())
    meta["candles"] = _load_candles(path / "candles.csv")
    meta["option_rows"] = _load_options(path / "option_chain.csv")
    return meta


def list_datasets() -> list[dict[str, Any]]:
    out = []
    for p in DATASETS_DIR.iterdir():
        if not p.is_dir():
            continue
        try:
            meta = json.loads((p / "meta.json").read_text())
            meta["candles_count"] = len(_load_candles(p / "candles.csv"))
            meta["option_rows_count"] = len(_load_options(p / "option_chain.csv"))
            out.append(meta)
        except Exception:
            continue
    return sorted(out, key=lambda m: (m.get("date") or "", m.get("imported_at") or ""), reverse=True)


def delete_dataset(dataset_id: str) -> bool:
    path = _dataset_dir(dataset_id)
    if not path.exists():
        return False
    import shutil
    shutil.rmtree(path)
    return True


# ---------------------------------------------------------------------------
# online sources
# ---------------------------------------------------------------------------
def _safe_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only http/https URLs are allowed")
    if parsed.username or parsed.password:
        raise ValueError("Credentials in URLs are not allowed")
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                raise ValueError("Refusing to fetch a private/local URL")
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve host: {exc}") from exc
    return url


def fetch_url_content(url: str) -> tuple[bytes, str]:
    _safe_url(url)
    headers = {"User-Agent": "Mozilla/5.0 NiftySignal-DataLab/1.0"}
    with httpx.Client(timeout=20, follow_redirects=False, headers=headers) as client:
        for _ in range(4):
            resp = client.get(url)
            if resp.status_code in {301, 302, 303, 307, 308}:
                loc = resp.headers.get("location")
                if not loc:
                    break
                url = httpx.URL(url).join(loc)
                _safe_url(str(url))
                continue
            resp.raise_for_status()
            content = resp.content
            if len(content) > MAX_BYTES:
                raise ValueError("Remote file exceeds 15 MB")
            filename = Path(urlparse(str(url)).path).name or "download.csv"
            return content, filename
    raise ValueError("Too many redirects")


def fetch_upstox_dataset(d: date, name: str | None = None) -> dict[str, Any]:
    from backend.market.upstox import historical_snapshot
    data = historical_snapshot(d)
    candles = data["candles"]
    parsed = {
        "date": d.isoformat(),
        "name": name or f"Nifty real Upstox {d.isoformat()}",
        "source": "upstox_1m",
        "filename": "upstox_1m",
        "candles": candles,
        "option_rows": [],
        "prior": data.get("prior"),
        "prior_week": data.get("prior_week") or [],
        "vix": data.get("vix") or 14.0,
        "vix_change_pct": data.get("vix_change_pct"),
        "expiry": nearest_expiry(d),
        "option_intraday": False,
        "eod_chain": False,
        "quality": _quality(candles, [], ["Real Nifty 1m spot imported from Upstox. No intraday option chain; options are reconstructed causally."]),
        "notes": "Real 1m spot from Upstox, reconstructed options.",
    }
    return save_dataset(parsed)


def fetch_yahoo_dataset(d: date, name: str | None = None) -> dict[str, Any]:
    from backend.replay.session import load_session_data
    data = load_session_data(d.isoformat(), "real")
    if data.get("source") != "yfinance":
        raise ValueError("Yahoo 1-minute data is unavailable for this date (usually only the last ~7 sessions).")
    candles = data["candles"]
    parsed = {
        "date": d.isoformat(),
        "name": name or f"Nifty real Yahoo {d.isoformat()}",
        "source": "yahoo_1m",
        "filename": "yahoo_1m",
        "candles": candles,
        "option_rows": [],
        "prior": data.get("prior"),
        "prior_week": data.get("prior_week") or [],
        "vix": data.get("vix") or 14.0,
        "vix_change_pct": data.get("vix_change_pct"),
        "expiry": data.get("expiry") or nearest_expiry(d),
        "option_intraday": False,
        "eod_chain": False,
        "quality": _quality(candles, [], ["Real Nifty 1m spot imported from Yahoo. No intraday option chain; options are reconstructed causally."]),
        "notes": "Real 1m spot, reconstructed options.",
    }
    return save_dataset(parsed)
