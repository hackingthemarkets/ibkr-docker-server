"""Read the run folders. The dashboard only ever reads; it never changes a file.

Every function takes the account's run folder, runs/ for paper or runs-live/
for live, so the same pages work for both.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import fmean

from session import runs, tick_study
from session.download_ticks import all_fills

from .charts import chart


# Each Gateway's watchdog keeps its latest check here.
GATEWAYS = {
    "paper": Path("/var/lib/ibkr-gateway-watchdog/state.json"),
    "live": Path("/var/lib/ibkr-live-watch/state.json"),
}


def gateways() -> dict[str, dict]:
    """What each Gateway's watchdog last saw, or None if it isn't running here."""

    found = {}
    for name, path in GATEWAYS.items():
        try:
            state = json.loads(path.read_text())
        except (OSError, ValueError):
            found[name] = None
            continue
        found[name] = {"status": state.get("status", "UNKNOWN"), "last_healthy_at": state.get("last_healthy_at")}
    return found


def days(root: Path) -> list[date]:
    """Every trading day with a run folder, newest first."""

    found = []
    for folder in root.glob("????-??-??"):
        try:
            found.append(date.fromisoformat(folder.name))
        except ValueError:
            continue
    return sorted(found, reverse=True)


def read(root: Path, session: date, name: str, default=None):
    path = root / session.isoformat() / name
    if not path.exists():
        return default
    if path.suffix == ".csv":
        with path.open(newline="") as handle:
            return list(csv.DictReader(handle))
    return json.loads(path.read_text())


def funnel(root: Path, session: date) -> dict:
    """How many stocks survived each step, and how the day ended."""

    scanner = read(root, session, "scanner.json", {"candidates": []})
    ranked = read(root, session, "stocks_in_play.json", {"selected": []})
    orders = read(root, session, "orders.json", {"orders": [], "submitted": False})
    trades = read(root, session, "trades.csv", [])
    run = read(root, session, "run.json", {})
    return {
        "session": session,
        "status": run.get("status", "UNKNOWN"),
        "scanned": len(scanner["candidates"]),
        "eligible": sum(c["status"] == "ELIGIBLE" for c in scanner["candidates"]),
        "selected": len(ranked["selected"]),
        "orders": len(orders["orders"]) if orders.get("submitted") else 0,
        "trades": len(trades),
        "net_pnl": round(sum(float(t["net_pnl"]) for t in trades), 2) if trades else None,
    }


def live(root: Path, session: date) -> dict | None:
    """The session's latest P&L, until the recorded trades replace it."""

    document = read(root, session, "live.json")
    if document is None or read(root, session, "trades.csv"):
        return None
    at = datetime.fromisoformat(document["at"])
    return {
        **document,
        "time": at.astimezone(runs.NEW_YORK).strftime("%H:%M:%S"),
        "stale": (datetime.now(UTC) - at).total_seconds() > 30,
    }


def day(root: Path, session: date) -> dict:
    """Everything one day's page shows, joined by symbol."""

    ranked = read(root, session, "stocks_in_play.json", {"selected": [], "candidates": []})
    orders = {o["symbol"]: o for o in read(root, session, "orders.json", {"orders": []})["orders"]}
    trades = {t["symbol"]: t for t in read(root, session, "trades.csv", [])}
    stocks = [
        {
            **stock,
            "order": orders.get(stock["symbol"]),
            "trade": trades.get(stock["symbol"]),
        }
        for stock in ranked["selected"]
    ]
    rejected = [c for c in ranked.get("candidates", []) if c.get("reasons")]
    return {
        "funnel": funnel(root, session),
        "run": read(root, session, "run.json", {}),
        "live": live(root, session),
        "stocks": stocks,
        "rejected": rejected,
        "close": read(root, session, "close.json"),
    }


def compare(session: date) -> dict:
    """The same stocks on paper and live: what each filled at, and the gap.

    A positive gap means live did worse: it paid more to enter, or got less
    to exit, than the paper account did on the same signal.
    """

    paper_root, live_root = runs.ACCOUNTS["paper"], runs.ACCOUNTS["live"]
    selected = read(paper_root, session, "stocks_in_play.json", {"selected": []})["selected"]
    orders = {o["symbol"]: o for o in read(paper_root, session, "orders.json", {"orders": []})["orders"]}
    paper = {t["symbol"]: t for t in read(paper_root, session, "trades.csv", [])}
    live = {t["symbol"]: t for t in read(live_root, session, "trades.csv", [])}

    rows = []
    for stock in selected:
        symbol = stock["symbol"]
        row = {"symbol": symbol, "direction": stock["direction"], "paper": paper.get(symbol), "live": live.get(symbol)}
        if row["paper"] and row["live"] and symbol in orders:
            side = 1 if stock["direction"] == "LONG" else -1
            entry_gap = side * (float(row["live"]["entry"]) - float(row["paper"]["entry"]))
            exit_gap = side * (float(row["paper"]["exit"]) - float(row["live"]["exit"]))
            row["entry_gap"] = round(entry_gap, 4)
            row["exit_gap"] = round(exit_gap, 4)
        rows.append(row)

    both = [r for r in rows if "entry_gap" in r]
    return {
        "session": session,
        "rows": rows,
        "both": len(both),
        "paper_only": sum(1 for r in rows if r["paper"] and not r["live"]),
        "live_only": sum(1 for r in rows if r["live"] and not r["paper"]),
        "average_entry_gap": round(fmean(r["entry_gap"] for r in both), 4) if both else None,
        "average_exit_gap": round(fmean(r["exit_gap"] for r in both), 4) if both else None,
    }


def replay(account: str, session: date, symbol: str) -> dict | None:
    """One stock's day on one account: the breakout and the stop-out, tick by tick."""

    root = runs.ACCOUNTS[account]
    view = day(root, session)
    stock = next((s for s in view["stocks"] if s["symbol"] == symbol), None)
    if stock is None or stock["order"] is None:
        return None
    order = stock["order"]
    ticks = tick_study.load_ticks(session, symbol)
    minutes = tick_study.load_minutes(session, symbol)
    fills = all_fills(session)[symbol]
    mine = [f for f in fills if f["account"] == account]
    entries = [f for f in mine if f["role"] == "entry"]
    exits = [f for f in mine if f["role"] != "entry"]

    lines = {"level": order["entry_stop"]}
    if entries:
        lines["entry fill"] = tick_study.average(entries)
        lines["stop"] = order["protective_stop"]
    if exits:
        lines["exit"] = tick_study.average(exits)
    if account == "live":
        paper_entries = [f for f in fills if f["account"] == "paper" and f["role"] == "entry"]
        if paper_entries:
            lines["paper entry"] = tick_study.average(paper_entries)

    def around(start, end):
        return [(t, p) for t, p, _ in ticks if start <= t <= end]

    charts = []
    rows = [r for r in tick_study.study_rows(session) if r["account"] == account and r["symbol"] == symbol]
    row = rows[0] if rows else {}
    if row.get("crossed_at"):
        start = row["crossed_at"] - timedelta(seconds=30)
        end = (row.get("entry_time") or row["crossed_at"]) + timedelta(minutes=2)
        charts.append(("The breakout", chart(around(start, end), lines)))
    stops = [f for f in exits if f["role"] == "stop"]
    if stops:
        moment = stops[0]["time"]
        charts.append(("The stop-out", chart(around(moment - timedelta(minutes=2), moment + timedelta(minutes=2)), lines)))
    charts.append(("The whole day, one-minute closes", chart([(m["time"], m["close"]) for m in minutes], lines, "%H:%M")))
    return {"account": account, "session": session, "stock": stock, "study": row, "charts": charts, "ticks": len(ticks)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--account", choices=list(runs.ACCOUNTS), default="paper")
    parser.add_argument("--day", type=date.fromisoformat, default=None)
    return parser.parse_args()


def main() -> None:
    """Print what the pages show: the last 30 days, or one day's stocks in play."""

    args = parse_args()
    root = runs.ACCOUNTS[args.account]
    if args.day is None:
        for row in (funnel(root, session) for session in days(root)[:30]):
            net = "-" if row["net_pnl"] is None else f"{row['net_pnl']:+.2f}"
            print(
                f"{row['session']}  {row['status']:<8}  {row['scanned']:>3} scanned  "
                f"{row['selected']:>2} selected  {row['trades']:>2} trades  {net:>8}"
            )
        return
    view = day(root, args.day)
    for stock in view["stocks"]:
        trade = stock["trade"]
        result = f"{float(trade['net_pnl']):+8.2f}" if trade else "no trade"
        print(f"{stock['symbol']:<6} {stock['direction']:<5} {result}")
    print(f"{len(view['rejected'])} not selected")


if __name__ == "__main__":
    main()
