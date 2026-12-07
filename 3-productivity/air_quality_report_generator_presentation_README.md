# City Air Quality Report Generator — Presentation README

This README documents the presentation created from the supplied `air-quality-report-generator.zip` project. It describes the slide content, the source-code facts used, and the items intentionally left as pending because the repository marks them as incomplete.

## Files created

- `air_quality_report_generator_presentation.pptx` — an 8-slide, 16:9 PowerPoint presentation.
- `air_quality_report_generator_presentation_README.md` — this documentation file.

## Presentation overview

| Slide | Title | What it covers |
|---|---|---|
| 1 | City Air Quality Report Generator | Project title, purpose and technology stack |
| 2 | Purpose, users and workflow | Objective, intended user, input → analysis → output |
| 3 | System architecture and data flow | Streamlit UI, pandas core, compact facts JSON, Groq model, validation and outputs |
| 4 | CSV validation and AQI calculations | Required columns, cleaning rules, CPCB AQI ranges and weekly calculation |
| 5 | Explore weekly air quality | Streamlit controls, weekly metrics and Matplotlib trend chart |
| 6 | LLM-assisted writing — not LLM calculations | Three AI tasks, model settings, validation and retry rules |
| 7 | Privacy, secrets and failure handling | API-key handling, data minimization and error paths |
| 8 | Testing results, limitations and next steps | Offline test result, coverage, pending live tests and conclusion |

## Project summary (from the supplied repository)

The application turns daily city air-quality readings into a weekly public report. The user can upload a CSV or use the bundled synthetic sample, select a city and Monday–Sunday week, optionally choose a second city for comparison, inspect calculated statistics and view an AQI trend chart.

The central design rule is that **pandas computes all numeric statistics and AQI categories**. The Groq-hosted LLM is used only to write explanatory text. AI output that violates the validation rules is rejected rather than displayed.

### Technology stack identified in the repository

- **Streamlit** — interactive application interface.
- **pandas** — CSV processing, cleaning, grouping and weekly statistics.
- **NumPy** — numeric rounding and related calculations.
- **Matplotlib** — daily AQI trend visualization.
- **Groq API** — hosted LLM inference.
- **Llama 3.3 70B Versatile** — default model (`llama-3.3-70b-versatile`).
- **python-dotenv** — optional local `.env` configuration.

## Architecture and data flow

1. The user uploads a CSV or the app loads `data/air_quality.csv`.
2. The app checks for the required columns: `date`, `city`, `pm25`, `pm10`, `no2`, and `aqi`.
3. The data-processing module normalizes headers, parses dates and numeric values, filters unusable rows, merges duplicate city/date records by averaging, rounds AQI half-up and assigns a category.
4. The user selects a city and a week. An optional second city can be selected for comparison.
5. The core module calculates weekly average AQI, average pollutant values, days with data, missing dates, best day, worst day and whether any AQI reading exceeds 500.
6. Matplotlib renders the daily AQI trend with CPCB category colour bands. Missing dates remain gaps and are marked.
7. If a Groq API key is configured, the user can request a weekly report, three precautions and (when a comparison city is selected) a city comparison.
8. A compact facts object is sent to the LLM. The full CSV rows are not sent.
9. The AI output is parsed and validated. Invalid output is rejected and retried, up to three attempts. If validation or API use fails, the UI shows a clear error.
10. Accepted content is displayed and can be included in a downloadable `.txt` report.

## AQI category ranges used

The repository maps whole-number AQI values to these CPCB ranges:

| Category | AQI range |
|---|---:|
| Good | 0–50 |
| Satisfactory | 51–100 |
| Moderate | 101–200 |
| Poor | 201–300 |
| Very Poor | 301–400 |
| Severe | 401–500 |

Values above 500 are treated as **Severe** and flagged as beyond the top of the scale. Weeks run Monday through Sunday. Weekly average AQI is rounded half-up before categorization.

## AI tasks and validation

The project has three prompt files:

- `prompts/weekly_report.txt` — a citizen-friendly weekly report, with a target of about 150 words. The validator accepts 120–180 words.
- `prompts/precautions.txt` — exactly three general precautions, one sentence each, with no medical-treatment wording.
- `prompts/compare_cities.txt` — one paragraph comparing two cities and their computed weekly categories.

The configured default model is `llama-3.3-70b-versatile`, called through Groq in JSON mode with temperature `0.3`. The model can be overridden using `GROQ_MODEL`. AI generation is attempted up to three times when output fails validation.

Important guardrails include:

- The stated AQI category must match the category computed by pandas.
- The report must meet its word-count rule.
- Precautions must contain exactly three non-empty sentences and must not include medicine, dosage, diagnosis or treatment wording.
- A comparison must name both cities and their respective computed categories.
- Unexpected numbers in generated text trigger a warning.
- Invalid JSON, empty responses and API errors are handled as errors; unverified output is not shown.

## Privacy and configuration

- The bundled sample dataset is synthetic and contains no real or personal data.
- The full CSV is processed by the application and is not sent to the LLM; only a small summary facts object is sent.
- `GROQ_API_KEY` is read from Streamlit secrets or environment / `.env` configuration. It is not hard-coded in the application.
- `GROQ_MODEL` can be used to override the default model.
- Precautions are general lifestyle guidance and are explicitly not medical advice.

## Testing facts and limitations

The repository's `test-log.md` records **24 / 24 offline tests passed**. These tests use the real pandas logic and a simulated LLM. They cover category boundaries, AQI above 500, weekly statistics, missing days, malformed and empty files, invalid rows, duplicate records, AI validation and retry behavior, prompt data minimization, and Streamlit smoke tests.

The same test log explicitly says that the live Groq tests and the one-prompt-change before/after experiment have **not yet been run**. Therefore, this presentation does not claim that the real hosted model has passed those evaluations.

The README in the source repository describes the bundled data as 249 synthetic rows across four cities, dated 5 October to 6 December 2026. It also notes two intentional edge cases: missing Chennai readings from 4–6 November 2026 and a Delhi AQI value of 512 on 10 November 2026.

## How to run the project

From the project directory:

```bash
pip install -r requirements.txt
cp .env.example .env
# Add your GROQ_API_KEY to .env, or configure Streamlit secrets.
streamlit run app.py
```

Run offline tests:

```bash
python -m unittest discover -s tests -v
```

The repository README describes deployment through Streamlit Community Cloud. The live app URL is still marked as TODO in the supplied README and has therefore not been invented in this presentation.

## Notes for presenting

- Emphasize the separation between deterministic calculations and AI-generated wording.
- Explain that the LLM never calculates AQI averages or chooses the official category.
- Use the architecture slide to walk through the complete flow from CSV upload to downloadable report.
- Be transparent that the test result is for the offline suite with a simulated LLM; live Groq evaluation remains pending.
- Describe the sample data as synthetic, not as real-time or live pollution measurements.
