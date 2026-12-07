"""Pure pandas logic for the City Air Quality Report Generator.

Everything numeric (averages, counts, worst/best day, categories) is computed here.
No Streamlit and no LLM code lives in this module, so it can be unit-tested offline.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ["date", "city", "pm25", "pm10", "no2", "aqi"]
POLLUTANTS = ["pm25", "pm10", "no2"]
CATEGORIES = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]

# Official CPCB (India) AQI ranges on whole numbers:
# Good 0-50 | Satisfactory 51-100 | Moderate 101-200 | Poor 201-300 | Very Poor 301-400 | Severe 401-500
AQI_BINS = [-np.inf, 50, 100, 200, 300, 400, np.inf]
AQI_RANGES = {"Good": "0–50", "Satisfactory": "51–100", "Moderate": "101–200",
              "Poor": "201–300", "Very Poor": "301–400", "Severe": "401–500"}
AQI_COLOURS = {"Good": "#009865", "Satisfactory": "#98CC3A", "Moderate": "#F7D40B",
               "Poor": "#F28C1E", "Very Poor": "#E4312B", "Severe": "#8B1A1A"}
SCALE_LIMIT = 500


class DataError(ValueError):
    """Raised for a wrong, empty or unusable CSV file (message is shown in the UI)."""


# ----------------------------------------------------------------------------- categories
def round_half_up(x):
    """Round to whole numbers the way AQI is reported (0.5 rounds up)."""
    return np.floor(np.asarray(x, dtype=float) + 0.5)


def categorise(aqi) -> pd.Series:
    """Map AQI values to category names using pd.cut on the official ranges."""
    return pd.cut(pd.Series(aqi), bins=AQI_BINS, labels=CATEGORIES, right=True).astype("object")


def category_of(value: float) -> str:
    """Category for a single AQI number (values above 500 count as Severe)."""
    return str(categorise([round_half_up(value)]).iloc[0])


# ----------------------------------------------------------------------------- loading
def read_csv_bytes(data: bytes) -> pd.DataFrame:
    """Read uploaded bytes into a DataFrame, with clear errors for empty/unreadable files."""
    if not data or not data.strip():
        raise DataError("The uploaded file is empty. Please upload a CSV with the columns: "
                        + ", ".join(REQUIRED_COLUMNS) + ".")
    try:
        return pd.read_csv(io.BytesIO(data))
    except pd.errors.EmptyDataError as exc:
        raise DataError("The uploaded file has no columns or data.") from exc
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise DataError("The file could not be read as a CSV. Please check that it is a "
                        "comma-separated text file.") from exc


def clean_air_quality(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate and clean the raw table. Returns (clean_df, notes_for_the_user)."""
    notes: list[str] = []
    df = raw.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DataError(f"Missing required column(s): {', '.join(missing)}. "
                        f"Columns found: {', '.join(df.columns) or 'none'}. "
                        f"Required: {', '.join(REQUIRED_COLUMNS)}.")
    if df.empty:
        raise DataError("The file has the right columns but contains no data rows.")

    df = df[REQUIRED_COLUMNS].copy()
    total = len(df)
    df["date"] = pd.to_datetime(df["date"].astype(str).str.strip(), format="%Y-%m-%d",
                                errors="coerce")
    df["city"] = df["city"].fillna("").astype(str).str.strip()
    for col in POLLUTANTS + ["aqi"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in POLLUTANTS:                       # negative concentrations are impossible
        df.loc[df[col] < 0, col] = np.nan

    if df["date"].notna().sum() == 0:
        raise DataError("No valid dates found. Dates must be in YYYY-MM-DD format.")
    valid = df["date"].notna() & (df["city"] != "") & df["aqi"].notna() & (df["aqi"] >= 0)
    dropped = int((~valid).sum())
    df = df[valid].copy()
    if df.empty:
        raise DataError("No usable rows: every row has an invalid date, city or AQI value.")
    if dropped:
        notes.append(f"{dropped} of {total} row(s) were ignored (invalid date, missing city, "
                     "or missing/negative AQI).")

    dup = int(df.duplicated(["city", "date"]).sum())
    if dup:
        notes.append(f"{dup} duplicate city/date row(s) were merged by averaging.")
        df = df.groupby(["city", "date"], as_index=False)[POLLUTANTS + ["aqi"]].mean()

    df["aqi"] = round_half_up(df["aqi"]).astype(int)
    df["category"] = categorise(df["aqi"])
    df["week_start"] = df["date"] - pd.to_timedelta(df["date"].dt.weekday, unit="D")  # Monday
    return df.sort_values(["city", "date"]).reset_index(drop=True), notes


# ----------------------------------------------------------------------------- weekly stats
def fmt_date(ts: pd.Timestamp, weekday: bool = False) -> str:
    text = f"{ts.day} {ts.strftime('%B %Y')}"
    return f"{ts.strftime('%A')} {text}" if weekday else text


def week_label(week_start) -> str:
    start = pd.Timestamp(week_start)
    end = start + pd.Timedelta(days=6)
    return f"{start.day} {start.strftime('%b')} – {end.day} {end.strftime('%b %Y')}"


def available_weeks(df: pd.DataFrame, city: str) -> list[pd.Timestamp]:
    return [pd.Timestamp(w) for w in sorted(df.loc[df["city"] == city, "week_start"].unique())]


def dataset_range(df: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp]:
    return df["date"].min(), df["date"].max()


@dataclass
class WeekSummary:
    city: str
    week_start: pd.Timestamp
    week_end: pd.Timestamp
    days_with_data: int
    missing_dates: list
    avg_aqi: int
    category: str
    avg_pm25: float | None
    avg_pm10: float | None
    avg_no2: float | None
    worst_day: dict
    best_day: dict
    beyond_scale: bool
    daily: pd.DataFrame

    def _base_facts(self) -> dict:
        return {
            "city": self.city,
            "week": f"{fmt_date(self.week_start, True)} to {fmt_date(self.week_end, True)}",
            "days_with_data": self.days_with_data,
            "days_missing": [fmt_date(d, True) for d in self.missing_dates],
            "weekly_average_aqi": self.avg_aqi,
            "weekly_aqi_category": self.category,
            "average_pm25_ugm3": self.avg_pm25,
            "average_pm10_ugm3": self.avg_pm10,
            "average_no2_ugm3": self.avg_no2,
            "aqi_above_scale_limit_500": self.beyond_scale,
        }

    def to_prompt_facts(self) -> dict:
        """The ONLY data sent to the LLM for the weekly report (a handful of numbers)."""
        facts = self._base_facts()
        for key, day in (("worst_day", self.worst_day), ("best_day", self.best_day)):
            facts[key] = {"date": fmt_date(day["date"], True), "aqi": day["aqi"],
                          "category": day["category"]}
        return facts

    def to_compare_facts(self) -> dict:
        """Weekly-level facts only (no per-day categories) for the two-city comparison."""
        facts = self._base_facts()
        facts.pop("week")
        return facts


def weekly_summary(df: pd.DataFrame, city: str, week_start) -> WeekSummary | None:
    """Weekly averages, worst day and best day for one city and one Monday-start week."""
    week_start = pd.Timestamp(week_start).normalize()
    week_end = week_start + pd.Timedelta(days=6)
    w = df[(df["city"] == city) & (df["week_start"] == week_start)].sort_values("date")
    if w.empty:
        return None

    missing = list(pd.date_range(week_start, week_end).difference(pd.DatetimeIndex(w["date"])))
    avg_aqi = int(round_half_up(w["aqi"].mean()))

    def mean_or_none(col):
        m = w[col].mean()
        return None if pd.isna(m) else round(float(m), 1)

    def day(row):
        return {"date": row["date"], "aqi": int(row["aqi"]), "category": row["category"]}

    return WeekSummary(
        city=city, week_start=week_start, week_end=week_end,
        days_with_data=int(len(w)), missing_dates=missing,
        avg_aqi=avg_aqi, category=category_of(avg_aqi),
        avg_pm25=mean_or_none("pm25"), avg_pm10=mean_or_none("pm10"), avg_no2=mean_or_none("no2"),
        worst_day=day(w.loc[w["aqi"].idxmax()]), best_day=day(w.loc[w["aqi"].idxmin()]),
        beyond_scale=bool((w["aqi"] > SCALE_LIMIT).any()),
        daily=w[["date", "aqi", "category"]].reset_index(drop=True),
    )


# ----------------------------------------------------------------------------- download text
def build_report_text(summary: WeekSummary, source_label: str, date_range, *,
                      report: str | None = None, precautions: list[str] | None = None,
                      comparison: str | None = None, compare_summary: WeekSummary | None = None,
                      model: str | None = None) -> str:
    """Plain-text report for the download button (statistics are from pandas)."""
    lo, hi = date_range
    n = lambda v: "n/a" if v is None else f"{v}"  # noqa: E731
    lines = [
        f"WEEKLY AIR QUALITY REPORT – {summary.city.upper()}",
        f"Week: {week_label(summary.week_start)}",
        "",
        "KEY FIGURES (computed with pandas)",
        f"- Weekly average AQI: {summary.avg_aqi} ({summary.category})",
        f"- Worst day: {fmt_date(summary.worst_day['date'])} – AQI {summary.worst_day['aqi']} "
        f"({summary.worst_day['category']})",
        f"- Best day: {fmt_date(summary.best_day['date'])} – AQI {summary.best_day['aqi']} "
        f"({summary.best_day['category']})",
        f"- Average PM2.5 / PM10 / NO2 (µg/m³): {n(summary.avg_pm25)} / {n(summary.avg_pm10)} / "
        f"{n(summary.avg_no2)}",
        f"- Days with data: {summary.days_with_data} of 7",
    ]
    if summary.missing_dates:
        lines.append("- Missing days: " + ", ".join(fmt_date(d) for d in summary.missing_dates))
    if summary.beyond_scale:
        lines.append("- Note: at least one reading was above 500, beyond the official AQI scale.")
    if report:
        lines += ["", "WEEKLY REPORT FOR THE PUBLIC", report]
    if precautions:
        lines += ["", f"3 GENERAL PRECAUTIONS ({summary.category} air quality)"]
        lines += [f"{i}. {p}" for i, p in enumerate(precautions, 1)]
    if comparison and compare_summary:
        lines += ["", f"CITY COMPARISON: {summary.city} vs {compare_summary.city}", comparison]
    lines += [
        "", "-" * 60,
        f"Data source: {source_label}",
        f"Data date range: {fmt_date(lo)} to {fmt_date(hi)}",
        "AQI categories follow the official CPCB ranges (Good 0–50 … Severe 401–500).",
        "Text written by AI" + (f" ({model} via Groq)" if model else "") + "; all numbers are "
        "computed with pandas. Precautions are general guidance, not medical advice.",
    ]
    return "\n".join(lines) + "\n"
