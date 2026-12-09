"""Backfill historical FDCP participant OI and NIFTY OHLC for evaluation.

NSE keeps daily participant-OI archives; Yahoo keeps ^NSEI history. This
merges them into docs/FDCP_Data.csv and docs/ohlc_data.json, then rebuilds
the embedded CSV in data.js.

    python3 -m nse_toolkit.backfill --start 2024-01-01 --end 2026-11-30
"""

import argparse
import io
import json
import os
import time
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

from nse_toolkit.evaluate import extract_embedded_csv
from nse_toolkit.fetcher import FDCP_COLUMNS, _fetch_fdcp_single_date, update_embedded_csv
from nse_toolkit.config import FDCP_FILE, OHLC_FILE


def _base_fdcp() -> pd.DataFrame:
    if os.path.exists(FDCP_FILE):
        df = pd.read_csv(FDCP_FILE)
    else:
        df = pd.read_csv(io.StringIO(extract_embedded_csv()))
    df.columns = df.columns.str.strip()
    df = df.loc[:, ~df.columns.duplicated()]
    return df.reindex(columns=FDCP_COLUMNS)


def backfill_fdcp(start: str, end: str) -> int:
    df = _base_fdcp()
    have = set(df["Date"].dropna().astype(str))
    frames = [df]
    days = pd.bdate_range(start, end)
    print(f"[BACKFILL] FDCP base rows={len(df)} dates={df['Date'].nunique()} fetching {len(days)} business days")

    for i, day in enumerate(days, 1):
        stamp = day.strftime("%d%m%Y")
        label = day.strftime("%d-%m-%Y")
        if label in have:
            continue
        result = _fetch_fdcp_single_date(stamp)
        if result is not None:
            frames.append(result)
            have.add(label)
        if i % 25 == 0:
            print(f"  {i}/{len(days)} days, {len(have)} dates cached")
        time.sleep(0.2)

    combined = pd.concat(frames, ignore_index=True)
    combined.columns = combined.columns.str.strip()
    combined = combined.loc[:, ~combined.columns.duplicated()]
    combined = combined.reindex(columns=FDCP_COLUMNS)
    combined["_dt"] = pd.to_datetime(combined["Date"], format="%d-%m-%Y", errors="coerce")
    combined = (combined.dropna(subset=["_dt"])
                .drop_duplicates(subset=["Client Type", "Date"], keep="last")
                .sort_values(["_dt", "Client Type"])
                .drop(columns="_dt")
                .reset_index(drop=True))
    os.makedirs(os.path.dirname(FDCP_FILE), exist_ok=True)
    combined.to_csv(FDCP_FILE, index=False)
    print(f"[BACKFILL] FDCP saved {len(combined)} rows, {combined['Date'].nunique()} dates")
    update_embedded_csv()
    return len(combined)


def backfill_ohlc(start: str, end: str) -> int:
    existing = []
    if os.path.exists(OHLC_FILE):
        existing = json.load(open(OHLC_FILE)).get("nifty", [])
    by_date = {r["date"]: r for r in existing}

    df = yf.Ticker("^NSEI").history(start=start, end=end)
    for idx, row in df.iterrows():
        d = idx.date().isoformat() if hasattr(idx, "date") else str(idx)[:10]
        by_date[d] = {
            "date": d,
            "open": round(float(row["Open"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "close": round(float(row["Close"]), 2),
            "volume": int(row["Volume"]) if pd.notna(row["Volume"]) else 0,
        }

    merged = [by_date[d] for d in sorted(by_date)]
    os.makedirs(os.path.dirname(OHLC_FILE), exist_ok=True)
    json.dump({"nifty": merged, "fetched_at": datetime.now().strftime("%Y-%m-%d")}, open(OHLC_FILE, "w"), indent=2)
    print(f"[BACKFILL] OHLC saved {len(merged)} rows ({merged[0]['date']} -> {merged[-1]['date']})")
    return len(merged)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2024-01-01")
    parser.add_argument("--end", default=None)
    args = parser.parse_args()
    end = args.end or datetime.now().strftime("%Y-%m-%d")
    backfill_fdcp(args.start, end)
    backfill_ohlc(args.start, end)