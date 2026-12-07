"""Groq API calls + validation of the AI's output.

CRITICAL AI RULE: the AQI category in the AI text must equal the category computed by pandas.
Every AI answer goes through a validator; a wrong category means the output is REJECTED
(the model is asked to try again, and after MAX_ATTEMPTS the UI shows a clear error).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from aqi_core import AQI_RANGES, WeekSummary, fmt_date

PROMPT_DIR = Path(__file__).parent / "prompts"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
MAX_ATTEMPTS = 3
REPORT_WORDS = (120, 180)          # target is ~150 words
COMPARE_WORDS = (30, 150)

# Wording that would turn "general precautions" into medical treatment advice
MEDICAL_WORDS = re.compile(
    r"\b(prescri\w*|dosage|dose|doses|antibiotic\w*|steroid\w*|diagnos\w*|treatment|therapy|"
    r"medication\w*|medicine\w*|cure)\b", re.IGNORECASE)


class AIError(Exception):
    """The AI service could not be used (key, network, rate limit, ...)."""


class InvalidAIOutput(Exception):
    """The AI answered, but the answer broke our rules and was rejected."""


@dataclass
class GenResult:
    data: dict
    attempts: int
    warnings: list[str] = field(default_factory=list)
    model: str = DEFAULT_MODEL


# ----------------------------------------------------------------------------- config
def get_secret(name: str) -> str | None:
    """Read a secret from st.secrets, then from the environment / .env file. Never hardcoded."""
    try:
        import streamlit as st
        value = st.secrets.get(name)
        if value:
            return str(value)
    except Exception:  # no secrets file / not running under Streamlit
        pass
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    return os.getenv(name) or None


def get_api_key() -> str | None:
    return get_secret("GROQ_API_KEY")


def get_model() -> str:
    return get_secret("GROQ_MODEL") or DEFAULT_MODEL


def load_prompt(name: str) -> str:
    return (PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()


# ----------------------------------------------------------------------------- Groq call
def call_groq(messages: list[dict], api_key: str, model: str) -> str:
    """One chat completion in JSON mode. Translates API failures into readable AIError text."""
    try:
        import groq
    except ImportError as exc:
        raise AIError("The 'groq' package is not installed. Run: pip install -r requirements.txt") from exc
    client = groq.Groq(api_key=api_key, timeout=30.0, max_retries=1)
    try:
        resp = client.chat.completions.create(
            model=model, messages=messages, temperature=0.3, max_tokens=700,
            response_format={"type": "json_object"})
    except groq.AuthenticationError as exc:
        raise AIError("The Groq API key was rejected. Check GROQ_API_KEY in your secrets.") from exc
    except groq.RateLimitError as exc:
        raise AIError("Groq rate limit reached. Please wait a minute and try again.") from exc
    except groq.APIConnectionError as exc:      # includes timeouts
        raise AIError("Could not reach the Groq API (network problem or timeout). Try again.") from exc
    except groq.APIStatusError as exc:
        raise AIError(f"Groq returned an error (HTTP {exc.status_code}) for model '{model}'.") from exc
    content = (resp.choices[0].message.content or "").strip()
    if not content:
        raise AIError("The AI returned an empty answer.")
    return content


# ----------------------------------------------------------------------------- validation helpers
def parse_json(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InvalidAIOutput("the AI did not return valid JSON") from exc
    if not isinstance(data, dict):
        raise InvalidAIOutput("the AI did not return a JSON object")
    return data


def word_count(text: str) -> int:
    return len(text.split())


def categories_mentioned(text: str) -> set[str]:
    """Capitalised AQI category names found in the text ('Very Poor' is matched before 'Poor')."""
    found: set[str] = set()
    rest = re.sub(r"\bVery Poor\b", lambda m: found.add("Very Poor") or " ", text)
    for name in ("Good", "Satisfactory", "Moderate", "Poor", "Severe"):
        if re.search(rf"\b{name}\b", rest):
            found.add(name)
    return found


def ungrounded_numbers(text: str, facts: dict) -> list[str]:
    """Numbers in the text that do not appear in the facts we sent (possible invented figures)."""
    allowed = set(re.findall(r"\d+(?:\.\d+)?", json.dumps(facts))) | {"7", "24"}
    cleaned = re.sub(r"PM\s?2\.5|PM\s?10|NO\s?2|NO₂|PM₂\.₅|PM₁₀|µg/m3", " ", text, flags=re.I)
    return sorted({n for n in re.findall(r"\d+(?:\.\d+)?", cleaned) if n not in allowed})


def _check_category_field(data: dict, expected: str, problems: list[str]) -> None:
    stated = str(data.get("aqi_category", "")).strip()
    if stated.lower() != expected.lower():
        problems.append(f"aqi_category was '{stated}' but the correct category is '{expected}'")


# ----------------------------------------------------------------------------- validators
# Each returns (problems, warnings). Any problem => the output is rejected.
def validate_report(data: dict, summary: WeekSummary) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    warnings: list[str] = []
    expected = summary.category
    text = data.get("report")
    if not isinstance(text, str) or not text.strip():
        return ["the 'report' field is missing or empty"], warnings
    _check_category_field(data, expected, problems)

    allowed = {expected, summary.worst_day["category"], summary.best_day["category"]}
    found = categories_mentioned(text)
    if expected not in found:
        problems.append(f"the report never states the weekly category '{expected}'")
    wrong = sorted(found - allowed)
    if wrong:
        problems.append(f"the report names category(ies) {wrong}, which do not match the "
                        f"computed week category '{expected}' or the best/worst day")
    words = word_count(text)
    if not REPORT_WORDS[0] <= words <= REPORT_WORDS[1]:
        problems.append(f"the report has {words} words; it must be about 150 "
                        f"({REPORT_WORDS[0]}-{REPORT_WORDS[1]} accepted)")
    extra = ungrounded_numbers(text, summary.to_prompt_facts())
    if extra:
        warnings.append(f"The text contains number(s) not found in the computed statistics: "
                        f"{', '.join(extra)}. Please double-check before publishing.")
    return problems, warnings


def validate_precautions(data: dict, category: str) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    tips = data.get("precautions")
    if not isinstance(tips, list) or len(tips) != 3 or not all(
            isinstance(t, str) and t.strip() for t in tips):
        return ["'precautions' must be a list of exactly 3 non-empty sentences"], []
    _check_category_field(data, category, problems)
    joined = " ".join(tips)
    wrong = sorted(categories_mentioned(joined) - {category})
    if wrong:
        problems.append(f"the precautions name category(ies) {wrong} instead of '{category}'")
    if MEDICAL_WORDS.search(joined):
        problems.append("the precautions contain medical-treatment wording; keep them general")
    return problems, []


def validate_comparison(data: dict, a: WeekSummary, b: WeekSummary) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    text = data.get("comparison")
    if not isinstance(text, str) or not text.strip():
        return ["the 'comparison' field is missing or empty"], []
    text = text.strip()
    if "\n" in text:
        problems.append("the comparison must be ONE paragraph with no line breaks")
    for s in (a, b):
        if s.city.lower() not in text.lower():
            problems.append(f"the comparison does not mention {s.city}")
        if s.category not in categories_mentioned(text):
            problems.append(f"the comparison does not state {s.city}'s category '{s.category}'")
    wrong = sorted(categories_mentioned(text) - {a.category, b.category})
    if wrong:
        problems.append(f"the comparison names category(ies) {wrong} that match neither city's "
                        "computed weekly category")
    words = word_count(text)
    if not COMPARE_WORDS[0] <= words <= COMPARE_WORDS[1]:
        problems.append(f"the comparison has {words} words; expected {COMPARE_WORDS[0]}-"
                        f"{COMPARE_WORDS[1]}")
    warnings: list[str] = []
    facts = {"a": a.to_compare_facts(), "b": b.to_compare_facts()}
    extra = ungrounded_numbers(text, facts)
    if extra:
        warnings.append(f"The text contains number(s) not found in the computed statistics: "
                        f"{', '.join(extra)}. Please double-check before publishing.")
    return problems, warnings


# ----------------------------------------------------------------------------- generation loop
def _generate(system_prompt: str, facts: dict, validator: Callable[[dict], tuple[list, list]],
              api_key: str, model: str, call: Callable, max_attempts: int = MAX_ATTEMPTS) -> GenResult:
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": "FACTS:\n" + json.dumps(facts, indent=2)}]
    problems: list[str] = []
    for attempt in range(1, max_attempts + 1):
        raw = call(messages, api_key, model)
        try:
            data = parse_json(raw)
            problems, warnings = validator(data)
        except InvalidAIOutput as exc:
            problems, warnings = [str(exc)], []
        if not problems:
            return GenResult(data=data, attempts=attempt, warnings=warnings, model=model)
        messages += [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "Your answer was REJECTED: " + "; ".join(problems) +
             ". Follow the rules exactly and return ONLY the corrected JSON object."}]
    raise InvalidAIOutput(f"rejected after {max_attempts} attempt(s) ({'; '.join(problems)})")


def generate_weekly_report(summary: WeekSummary, api_key: str, model: str | None = None,
                           call: Callable = call_groq, max_attempts: int | None = None) -> GenResult:
    return _run(load_prompt("weekly_report"), summary.to_prompt_facts(),
                lambda d: validate_report(d, summary), api_key, model, call, max_attempts)


def generate_precautions(summary: WeekSummary, api_key: str, model: str | None = None,
                         call: Callable = call_groq, max_attempts: int | None = None) -> GenResult:
    facts = {"aqi_category": summary.category, "aqi_range": AQI_RANGES[summary.category],
             "aqi_above_scale_limit_500": summary.beyond_scale}
    return _run(load_prompt("precautions"), facts,
                lambda d: validate_precautions(d, summary.category), api_key, model, call,
                max_attempts)


def generate_comparison(a: WeekSummary, b: WeekSummary, api_key: str, model: str | None = None,
                        call: Callable = call_groq, max_attempts: int | None = None) -> GenResult:
    facts = {"week_starting": fmt_date(a.week_start, True),
             "cities": [a.to_compare_facts(), b.to_compare_facts()]}
    return _run(load_prompt("compare_cities"), facts,
                lambda d: validate_comparison(d, a, b), api_key, model, call, max_attempts)


def _run(prompt, facts, validator, api_key, model, call, max_attempts) -> GenResult:
    return _generate(prompt, facts, validator, api_key, model or get_model(), call,
                     max_attempts or MAX_ATTEMPTS)
