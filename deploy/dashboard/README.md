# Trading dashboard

A read-only Flask dashboard over the Stocks in Play run folders: every day, one
day in detail, the week, live P&L while the session trades, paper against live,
and a tick-by-tick replay of any trade. It never connects to IBKR and never
changes a file.

This is the finished version from the end of the series. It's a reward for
building the trading system from the tutorials, so it expects the code you
wrote along the way next to it in `deploy/`:

| It imports | Built in |
|---|---|
| `session/runs.py` | The paper orders and automated day videos (two accounts from the paper and live video) |
| `session/weekly_report.py` | The dashboard video |
| `session/tick_study.py`, `session/download_ticks.py` | The tick data video |

If you're partway through the series, use the version in that video's post.

## Run it

Add Flask to `requirements.txt` (`flask==3.1.2`) and install it. Then, on the
server, from `deploy/`:

```bash
python -m dashboard.app
```

It listens on the server's localhost only. From your own computer, open a
tunnel and go to <http://localhost:8050>:

```bash
ssh -N -L 8050:127.0.0.1:8050 trader@YOUR_SERVER
```

`python -m dashboard.data` prints the same days as text, and
`python -m dashboard.data --day 2026-12-11` one day's stocks in play.
