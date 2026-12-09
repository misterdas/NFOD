"""Measure whether the institutional score predicts the next NIFTY session.

Uses only data available on each score date: the FDCP pair (today/prev) and the
next NIFTY close from docs/ohlc_data.json. No future FDCP rows are used.

    python3 -m nse_toolkit.evaluate
"""

import json
import re
from datetime import datetime
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd

from nse_toolkit.config import OHLC_FILE, sort_dates_chronologically
from nse_toolkit.engine import _score_date_pair

DATA_JS = "data.js"


def extract_embedded_csv(path: str = DATA_JS) -> str:
    """Pull the FDCP CSV embedded in data.js (the fetcher rewrites this file)."""
    text = Path(path).read_text()
    match = re.search(r'_EMBEDDED_CSV="(.*?)";\s*let rawCSVData', text, re.S)
    if not match:
        raise ValueError(f"No embedded FDCP CSV found in {path}")
    return (match.group(1)
            .replace('\\n', "\n")
            .replace('\\r', "")
            .replace('\\"', '"')
            .replace("\\\\", "\\"))


def load_ohlc(path: str = OHLC_FILE) -> dict[str, float]:
    data = json.loads(Path(path).read_text())
    return {row["date"]: float(row["close"]) for row in data["nifty"]}


def _score_rows(df: pd.DataFrame, ohlc: dict[str, float]) -> list[dict]:
    dates = sort_dates_chronologically(list(df["Date"].unique()))
    out: list[dict] = []

    def row(participant: str, day: str | None) -> dict:
        if not day:
            return {}
        sub = df[(df["Client Type"] == participant) & (df["Date"] == day)]
        return sub.iloc[0].to_dict() if not sub.empty else {}

    for i in range(1, len(dates)):
        today, prev = dates[i], dates[i - 1]
        try:
            today_iso = datetime.strptime(today, "%d-%m-%Y").strftime("%Y-%m-%d")
        except ValueError:
            continue
        if today_iso not in ohlc:
            continue
        later = [d for d in ohlc if d > today_iso]
        if not later:
            continue
        next_date = later[0]
        summary = _score_date_pair(
            row("FII", today), row("FII", prev),
            row("Pro", today), row("Pro", prev),
            row("DII", today), row("DII", prev),
            row("Client", today), row("Client", prev),
            today, prev, iv_modifier=0,
        )
        fwd = ohlc[next_date] - ohlc[today_iso]
        out.append({
            "date": today,
            "score": float(summary["smart_money_score"]),
            "next_date": next_date,
            "fwd_return": fwd,
            "direction": 1 if fwd > 0 else (-1 if fwd < 0 else 0),
        })
    return out


def auc(scores: list[float], directions: list[int]) -> float | None:
    pos = [s for s, d in zip(scores, directions) if d > 0]
    neg = [s for s, d in zip(scores, directions) if d < 0]
    if not pos or not neg:
        return None
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(pos) * len(neg))


def metrics(rows: list[dict]) -> dict:
    directional = [r for r in rows if r["direction"] != 0]
    calls = [r for r in rows if r["score"] >= 15 or r["score"] <= -15]
    correct_calls = sum(
        1 for r in calls
        if (r["score"] >= 15 and r["direction"] > 0) or (r["score"] <= -15 and r["direction"] < 0)
    )
    up = sum(1 for r in directional if r["direction"] > 0)
    down = sum(1 for r in directional if r["direction"] < 0)
    auc_value = auc([r["score"] for r in directional], [r["direction"] for r in directional]) if directional else None
    return {
        "sessions": len(rows),
        "up_days": up,
        "down_days": down,
        "flat_days": len(rows) - len(directional),
        "calls": len(calls),
        "correct_calls": correct_calls,
        "call_accuracy": round(correct_calls / len(calls), 4) if calls else None,
        "auc": round(auc_value, 4) if auc_value is not None else None,
        "always_up": round(up / len(directional), 4) if directional else None,
        "always_down": round(down / len(directional), 4) if directional else None,
    }


def run_evaluation(csv_path: str = DATA_JS, ohlc_path: str = OHLC_FILE, json_path: str | None = None) -> dict:
    df = pd.read_csv(StringIO(extract_embedded_csv(csv_path)))
    df.columns = df.columns.str.strip()
    rows = _score_rows(df, load_ohlc(ohlc_path))
    result = {"metrics": metrics(rows), "rows": rows}
    print(
        f"Sessions: {result['metrics']['sessions']}  "
        f"Up/Down/Flat: {result['metrics']['up_days']}/{result['metrics']['down_days']}/{result['metrics']['flat_days']}  "
        f"Calls: {result['metrics']['calls']}  "
        f"Call accuracy: {result['metrics']['call_accuracy']}  "
        f"AUC: {result['metrics']['auc']}  "
        f"Always-up/down: {result['metrics']['always_up']}/{result['metrics']['always_down']}"
    )
    if json_path:
        Path(json_path).write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    run_evaluation(json_path="docs/eval_score.json")