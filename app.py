"""City Air Quality Report Generator – Streamlit UI (T.I.M.E. Generative AI mini-project AI-16).

pandas computes every number and category; the Groq LLM only writes the wording, and any
AI text whose AQI category differs from the pandas category is rejected (see ai_tools.py).
"""
from __future__ import annotations

import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

import ai_tools
import aqi_core as core
import charts

SAMPLE_PATH = Path(__file__).parent / "data" / "air_quality.csv"
SAMPLE_LABEL = "Synthetic sample dataset (data/air_quality.csv)"

st.set_page_config(page_title="City Air Quality Report Generator", page_icon="🌫️", layout="wide")


@st.cache_data(show_spinner=False)
def load_dataset(data: bytes):
    """Read + validate + clean the CSV bytes (raises core.DataError with a clear message)."""
    return core.clean_air_quality(core.read_csv_bytes(data))


def category_badge(category: str) -> str:
    colour = core.AQI_COLOURS[category]
    text = "#000000" if category in ("Moderate", "Satisfactory") else "#FFFFFF"
    return (f"<span style='background:{colour};color:{text};padding:3px 12px;border-radius:12px;"
            f"font-weight:600'>{category}</span>")


def show_summary(s: core.WeekSummary) -> None:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Weekly average AQI", s.avg_aqi)
    c1.markdown(category_badge(s.category), unsafe_allow_html=True)
    c2.metric("Days with data", f"{s.days_with_data} of 7")
    c3.metric("Worst day", f"AQI {s.worst_day['aqi']}")
    c3.caption(f"{core.fmt_date(s.worst_day['date'], True)} · {s.worst_day['category']}")
    c4.metric("Best day", f"AQI {s.best_day['aqi']}")
    c4.caption(f"{core.fmt_date(s.best_day['date'], True)} · {s.best_day['category']}")
    p1, p2, p3 = st.columns(3)
    fmt = lambda v: "n/a" if v is None else f"{v} µg/m³"  # noqa: E731
    p1.metric("Average PM2.5", fmt(s.avg_pm25))
    p2.metric("Average PM10", fmt(s.avg_pm10))
    p3.metric("Average NO₂", fmt(s.avg_no2))
    if s.missing_dates:
        st.warning(f"Only {s.days_with_data} of 7 days have readings for {s.city}. Missing: "
                   + ", ".join(core.fmt_date(d, True) for d in s.missing_dates)
                   + ". Averages use the available days only.")
    if s.beyond_scale:
        st.warning("At least one AQI reading this week is above 500, beyond the top of the official "
                   "scale. It is counted as Severe.")


def run_ai(summary: core.WeekSummary, compare: core.WeekSummary | None, api_key: str, model: str):
    """Run the three AI jobs independently so one failure does not block the others."""
    jobs = {"report": lambda: ai_tools.generate_weekly_report(summary, api_key, model),
            "precautions": lambda: ai_tools.generate_precautions(summary, api_key, model)}
    if compare is not None:
        jobs["comparison"] = lambda: ai_tools.generate_comparison(summary, compare, api_key, model)
    out: dict = {"results": {}, "errors": {}}
    for name, job in jobs.items():
        try:
            out["results"][name] = job()
        except ai_tools.AIError as exc:
            out["errors"][name] = f"AI service problem: {exc}"
        except ai_tools.InvalidAIOutput as exc:
            out["errors"][name] = (f"The AI's answer was rejected because it broke the rules — {exc}. "
                                   "Nothing unverified is shown. Please try again.")
    return out


def show_ai(ai: dict, summary: core.WeekSummary, compare: core.WeekSummary | None) -> None:
    res, errs = ai["results"], ai["errors"]
    titles = {"report": "Weekly report for the public", "precautions": "3 general precautions",
              "comparison": "City comparison"}
    for name in ("report", "precautions", "comparison"):
        if name not in res and name not in errs:
            continue
        st.subheader(titles[name] if name != "precautions" else
                     f"3 general precautions ({summary.category} air quality)")
        if name in errs:
            st.error(errs[name])
            continue
        r = res[name]
        if name == "report":
            st.write(r.data["report"])
            st.caption(f"{ai_tools.word_count(r.data['report'])} words · category check passed "
                       f"({summary.category}) · attempt {r.attempts}")
        elif name == "precautions":
            for i, tip in enumerate(r.data["precautions"], 1):
                st.markdown(f"{i}. {tip}")
            st.caption("General guidance only — not medical advice. If you feel unwell, speak to "
                       "a doctor.")
        else:
            st.write(r.data["comparison"])
            st.caption(f"Category check passed ({summary.city}: {summary.category}, "
                       f"{compare.city}: {compare.category}) · attempt {r.attempts}")
        for w in r.warnings:
            st.warning(w)


def main() -> None:
    st.title("🌫️ City Air Quality Report Generator")
    st.caption("pandas computes every number and AQI category · the AI (Groq) only writes the "
               "wording · AI text with a different category is rejected")

    with st.sidebar:
        st.header("1 · Data")
        uploaded = st.file_uploader("Upload air_quality.csv", type=["csv"])
        st.caption("Required columns: " + ", ".join(core.REQUIRED_COLUMNS))
        with st.expander("AQI categories (CPCB ranges)"):
            st.table(pd.DataFrame({"Category": core.CATEGORIES,
                                   "AQI": [core.AQI_RANGES[c] for c in core.CATEGORIES]}))

    if uploaded is not None:
        source_label, raw_bytes = f"Uploaded file: {uploaded.name}", uploaded.getvalue()
    elif SAMPLE_PATH.exists():
        source_label, raw_bytes = SAMPLE_LABEL, SAMPLE_PATH.read_bytes()
        st.info("No file uploaded — using the bundled synthetic sample dataset. Upload your own "
                "CSV in the sidebar to replace it.")
    else:
        st.error("No file uploaded and the sample dataset (data/air_quality.csv) was not found.")
        st.stop()

    try:
        df, notes = load_dataset(raw_bytes)
    except core.DataError as exc:
        st.error(f"❌ {exc}")
        st.stop()
    for note in notes:
        st.warning(note)

    lo, hi = core.dataset_range(df)
    st.subheader("Data preview")
    st.caption(f"{len(df)} rows · {df['city'].nunique()} cities · {core.fmt_date(lo)} to "
               f"{core.fmt_date(hi)} · source: {source_label}")
    preview = df.drop(columns=["week_start"]).assign(date=df["date"].dt.strftime("%Y-%m-%d"))
    st.dataframe(preview, height=240)

    st.header("2 · Choose city and week")
    cities = sorted(df["city"].unique())
    c1, c2, c3 = st.columns(3)
    city = c1.selectbox("City", cities)
    weeks = core.available_weeks(df, city)
    week = c2.selectbox("Week (Monday–Sunday)", weeks, index=len(weeks) - 1,
                        format_func=core.week_label)
    other = c3.selectbox("Compare with (optional)", ["— none —"] + [c for c in cities if c != city])

    summary = core.weekly_summary(df, city, week)
    compare = None
    if other != "— none —":
        compare = core.weekly_summary(df, other, week)
        if compare is None:
            st.warning(f"{other} has no readings for this week, so the comparison is skipped.")

    show_summary(summary)
    st.subheader("AQI trend")
    fig = charts.trend_chart([summary] + ([compare] if compare is not None else []))
    st.pyplot(fig)
    plt.close(fig)

    st.header("3 · AI report")
    api_key, model = ai_tools.get_api_key(), ai_tools.get_model()
    if not api_key:
        st.warning("GROQ_API_KEY not found. Add it to Streamlit secrets (.streamlit/secrets.toml) "
                   "or to a local .env file. Statistics and chart above still work without it.")
    key = (source_label, city, str(week.date()), compare.city if compare else None)
    if st.button("✨ Generate report, precautions" + (" and comparison" if compare else ""),
                 type="primary", disabled=not api_key):
        with st.spinner("The AI is writing and the category check is running…"):
            st.session_state["ai"] = {"key": key, **run_ai(summary, compare, api_key, model)}

    ai = st.session_state.get("ai")
    if ai and ai["key"] == key:
        show_ai(ai, summary, compare)
        res = ai["results"]
        if res:
            text = core.build_report_text(
                summary, source_label, (lo, hi),
                report=res["report"].data["report"] if "report" in res else None,
                precautions=res["precautions"].data["precautions"] if "precautions" in res else None,
                comparison=res["comparison"].data["comparison"] if "comparison" in res else None,
                compare_summary=compare, model=model)
            fname = re.sub(r"[^A-Za-z0-9]+", "_", f"air_quality_report_{city}_{week.date()}") + ".txt"
            st.download_button("⬇️ Download report (.txt)", data=text, file_name=fname,
                               mime="text/plain")
    elif api_key:
        st.caption("Press the button to generate the AI text for the selected city and week.")

    st.divider()
    st.caption(f"Model: {model} via Groq · Precautions are general guidance, not medical advice · "
               "Sample data is synthetic.")


main()
