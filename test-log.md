# Test Log – City Air Quality Report Generator (AI-16)

> **Honesty note.** Part A was run and the results below are real. Part A uses pandas on real
> data but a **simulated LLM** (`tests/fakes.py`), so it proves the category mapping, statistics,
> validation and "reject wrong category" guard work – it does **not** measure how well the real
> Groq model behaves. Part B and Part C need your `GROQ_API_KEY` and have **not been run yet**.

## Part A – Automated tests (offline) – run `python tests/run_tests.py`

| # | Test | What it checks | Result |
|---|------|----------------|--------|
| 1 | `test_01_category_boundaries` | AQI 0/50/51/100/101/200/201/300/301/400/401/500 map to the official categories. | **PASS** |
| 2 | `test_02_aqi_above_500` | Edge case: AQI 512 and 750 are Severe, flagged as beyond the 0-500 scale. | **PASS** |
| 3 | `test_03_weekly_average_and_rounding` | Weekly average is rounded half-up before categorising (100.5 -> 101 -> Moderate). | **PASS** |
| 4 | `test_04_stats_match_hand_calculation` | Averages, worst day and best day equal hand-computed values. | **PASS** |
| 5 | `test_05_week_with_missing_days` | Edge case: a week with missing days reports days_with_data and the missing dates. | **PASS** |
| 6 | `test_06_missing_columns_error` | A wrong file (missing columns) raises a clear error naming the missing columns. | **PASS** |
| 7 | `test_07_empty_file_errors` | Empty bytes, header-only file and whitespace-only file all give clear errors. | **PASS** |
| 8 | `test_08_invalid_rows_ignored` | Bad dates, missing AQI and negative AQI rows are dropped with a note. | **PASS** |
| 9 | `test_09_duplicates_and_header_case` | Duplicate city/date rows are averaged; header case/spacing is tolerated. | **PASS** |
| 10 | `test_10_sample_csv_is_valid` | The bundled sample has >=180 rows, all 6 columns and the two edge-case weeks. | **PASS** |
| 11 | `test_11_report_text_has_source_and_dates` | Download text states data source and date range and the pandas figures. | **PASS** |
| 12 | `test_12_good_report_accepted` | A correct report (right category, ~150 words) passes on the first attempt. | **PASS** |
| 13 | `test_13_wrong_category_rejected_then_retried` | CRITICAL RULE: a wrong category is rejected; the retry is accepted. | **PASS** |
| 14 | `test_14_always_wrong_category_never_shown` | If the AI keeps writing the wrong category, nothing is returned (error instead). | **PASS** |
| 15 | `test_15_category_in_text_must_match_even_if_field_is_right` | The category field says Very Poor but the text says Good -> rejected. | **PASS** |
| 16 | `test_16_report_word_limit` | A report far from 150 words is rejected. | **PASS** |
| 17 | `test_17_invalid_json_handled` | Non-JSON AI output is rejected with a message, not a crash. | **PASS** |
| 18 | `test_18_precautions_exactly_three_and_category` | Precautions: exactly 3 tips; wrong category rejected. | **PASS** |
| 19 | `test_19_precautions_reject_medical_wording` | Responsible AI: precautions with doses/medicine/treatment wording are rejected. | **PASS** |
| 20 | `test_20_comparison_one_paragraph_both_categories` | Comparison: one paragraph naming both cities and both computed categories. | **PASS** |
| 21 | `test_21_invented_number_triggers_warning` | A number that is not in the computed facts produces a visible warning. | **PASS** |
| 22 | `test_22_prompt_sends_only_summary_not_csv` | Privacy/size rule: the prompt holds a small facts object, never the CSV rows. | **PASS** |
| 23 | `test_app_runs_end_to_end_on_sample_csv` | App runs on the bundled sample with a comparison city and produces a download. | **PASS** |
| 24 | `test_app_shows_error_for_wrong_file` | An uploaded CSV with wrong columns shows st.error and stops (no crash). | **PASS** |

**24 / 24 passed.**

Edge cases covered: week with missing days (#5), AQI above 500 (#2, #10), wrong/empty file (#6, #7).

## Part B – Live LLM tests (real Groq API) – TO RUN

Run `python tests/live_eval.py report` (and `precautions`). Each of the 12 inputs is tried once
without retries. Paste the table printed by the script here.

| Run date | Model | Feature | First-attempt pass rate | Notes |
|----------|-------|---------|-------------------------|-------|
| _TODO_   | _TODO_ | report  | _TODO_ / 12             |       |
| _TODO_   | _TODO_ | precautions | _TODO_ / 12         |       |

## Part C – ONE prompt change and re-test – TO RUN

Rule: change exactly ONE thing, re-run the same 12 inputs, report honestly.

| Item | Value |
|------|-------|
| Baseline | `prompts/weekly_report.txt` as committed – pass rate: _TODO_ / 12 |
| The ONE change | _TODO – e.g. add to the prompt: "Before answering, check that your category equals weekly_aqi_category."_ |
| After the change | pass rate: _TODO_ / 12 |
| Did it help? | _TODO – state plainly: improved / no change / got worse, and any caveat (12 inputs is a small sample, the model is not deterministic)._ |
