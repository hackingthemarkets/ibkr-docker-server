"""A read-only dashboard over the run folders.

    python -m dashboard.app

It listens on the server's localhost only. From your own computer:

    ssh -N -L 8050:127.0.0.1:8050 trader@YOUR_SERVER

and open http://localhost:8050
"""

from __future__ import annotations

from datetime import date

from flask import Flask, abort, redirect, render_template, request

from session import runs
from session.weekly_report import week as weekly_summary

from . import data

app = Flask(__name__)


@app.context_processor
def gateway_status():
    """Every page shows both Gateways' health at the top."""

    return {"gateways": data.gateways()}


def root_or_404(account: str):
    if account not in runs.ACCOUNTS:
        abort(404)
    return runs.ACCOUNTS[account]


def session_or_404(root, value: str) -> date:
    try:
        session = date.fromisoformat(value)
    except ValueError:
        abort(404)
    if session not in data.days(root):
        abort(404)
    return session


@app.get("/")
def home():
    return redirect("/paper/")


@app.get("/<account>/")
def index(account: str):
    root = root_or_404(account)
    days = [data.funnel(root, d) for d in data.days(root)[:30]]
    return render_template("index.html", account=account, days=days)


@app.get("/<account>/day/<session>")
def day(account: str, session: str):
    root = root_or_404(account)
    return render_template("day.html", account=account, **data.day(root, session_or_404(root, session)))


@app.get("/<account>/day/<session>/<symbol>")
def replay(account: str, session: str, symbol: str):
    root = root_or_404(account)
    result = data.replay(account, session_or_404(root, session), symbol)
    if result is None:
        abort(404)
    return render_template("replay.html", **result)


@app.get("/<account>/week")
def week(account: str):
    root = root_or_404(account)
    end = request.args.get("end", type=date.fromisoformat) or runs.today()
    return render_template("week.html", account=account, **weekly_summary(end, root=root))


@app.get("/compare/<session>")
def compare(session: str):
    paper = runs.ACCOUNTS["paper"]
    return render_template("compare.html", account="paper", **data.compare(session_or_404(paper, session)))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8050)
