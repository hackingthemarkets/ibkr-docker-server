"""Draw a price line as an SVG, with a labeled line for each price that matters."""

from __future__ import annotations

from datetime import datetime
from html import escape

from session import runs

WIDTH, HEIGHT, MARGIN = 900, 300, 50
LABEL_GAP = 14  # pixels between price labels, so close prices stay readable
COLORS = {"level": "#2f6fdb", "entry": "#1a7f37", "paper": "#8a93a3", "stop": "#cf2b20", "exit": "#8a5cf6"}


def chart(points: list[tuple[datetime, float]], lines: dict[str, float], clock: str = "%H:%M:%S") -> str:
    if len(points) < 2:
        return '<p class="quiet">Not enough prices to draw.</p>'
    times = [t.timestamp() for t, _ in points]
    prices = [p for _, p in points] + list(lines.values())
    low, high = min(prices), max(prices)
    pad = (high - low) * 0.05 or 0.01
    low, high = low - pad, high + pad

    def x(stamp: float) -> float:
        return MARGIN + (stamp - times[0]) / ((times[-1] - times[0]) or 1) * (WIDTH - 2 * MARGIN)

    def y(price: float) -> float:
        return HEIGHT - MARGIN - (price - low) / (high - low) * (HEIGHT - 2 * MARGIN)

    path = " ".join(f"{x(t):.1f},{y(p):.1f}" for t, (_, p) in zip(times, points))
    parts = [
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" width="100%" role="img">',
        f'<polyline points="{path}" fill="none" stroke="#1b2230" stroke-width="1.2"/>',
    ]
    label_y = -LABEL_GAP
    for label, price in sorted(lines.items(), key=lambda item: -item[1]):
        color = COLORS.get(label.split()[0], "#5a6475")
        label_y = max(y(price) + 4, label_y + LABEL_GAP)
        parts.append(
            f'<line x1="{MARGIN}" x2="{WIDTH - MARGIN}" y1="{y(price):.1f}" y2="{y(price):.1f}" '
            f'stroke="{color}" stroke-dasharray="6 4"/>'
            f'<text x="{WIDTH - MARGIN - 4}" y="{label_y:.1f}" font-size="12" text-anchor="end" '
            f'fill="{color}">{escape(label)} {price:.2f}</text>'
        )
    for stamp, moment in ((times[0], points[0][0]), (times[-1], points[-1][0])):
        parts.append(
            f'<text x="{x(stamp):.1f}" y="{HEIGHT - 20}" font-size="12" text-anchor="middle" '
            f'fill="#5a6475">{moment.astimezone(runs.NEW_YORK):{clock}}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)
