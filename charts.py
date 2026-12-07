"""AQI trend chart with coloured category bands (matplotlib)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from aqi_core import AQI_COLOURS, CATEGORIES, WeekSummary, week_label  # noqa: E402

_LOWS = [0, 50, 100, 200, 300, 400]
_HIGHS = [50, 100, 200, 300, 400, None]           # Severe has no fixed top
_LINE_COLOURS = ["#111827", "#2563eb"]


def trend_chart(summaries: list[WeekSummary]):
    """Daily AQI line for 1-2 cities over the selected Mon-Sun week, on category colour bands.

    Missing days are left as gaps and marked with a dotted vertical line.
    """
    first = summaries[0]
    days = pd.date_range(first.week_start, periods=7)
    series = [s.daily.set_index("date")["aqi"].reindex(days) for s in summaries]
    ymax = max(150.0, max(float(s.max()) for s in series) * 1.15)

    fig, ax = plt.subplots(figsize=(9, 4.3))
    for name, lo, hi in zip(CATEGORIES, _LOWS, _HIGHS):
        if lo >= ymax:
            break
        top = ymax if hi is None else min(hi, ymax)
        ax.axhspan(lo, top, color=AQI_COLOURS[name], alpha=0.28, lw=0)
        ax.text(1.01, (lo + top) / 2, name, transform=ax.get_yaxis_transform(),
                va="center", fontsize=8, color="#333333")

    for i, (s, vals) in enumerate(zip(summaries, series)):
        ax.plot(range(7), vals.values, marker="o", lw=2, color=_LINE_COLOURS[i % 2], label=s.city)

    shown = False
    for s in summaries:
        for d in s.missing_dates:
            ax.axvline((d - first.week_start).days, ls=":", color="grey", lw=1.2,
                       label=None if shown else "No data (missing day)")
            shown = True

    ax.set_xticks(range(7))
    ax.set_xticklabels([d.strftime("%a\n%d %b") for d in days])
    ax.set_xlim(-0.3, 6.3)
    ax.set_ylim(0, ymax)
    ax.set_ylabel("AQI")
    ax.set_title(f"Daily AQI – {week_label(first.week_start)}", fontsize=11)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=8, frameon=False)
    fig.tight_layout()
    return fig
