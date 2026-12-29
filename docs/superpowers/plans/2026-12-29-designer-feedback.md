# Designer feedback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Designers mark each finding in `audit.html` as agree or disagree with a comment, save a small JSON file, and `rb feedback` merges many such files into one CSV.

**Architecture:** `render_audit` adds an id and two buttons to each finding plus one inline script (answers in `localStorage`, export through a Blob download). A new module `src/rb/feedback.py` reads the exported files and writes the CSV. No server.

**Tech Stack:** Python 3.11+, plain inline JS, Playwright for browser tests (already used), pytest.

**Spec:** `docs/superpowers/specs/2026-12-29-designer-feedback-design.md`

## Global Constraints

- No new dependencies. No network calls. Russian UI text, the letter `ё` is never used in any file (an existing test checks the page, keep it true for the report).
- Finding id format `s<screen>-<n>`, for example `s2-3` (screen number from 1, `n` is the number already shown on the frame).
- Export file keys exactly: `report` (`started`, `model`, `source`), `reviewer`, `saved`, `answers` (`id`, `screen`, `rule_id`, `problem`, `verdict` of `agree|disagree|none`, `comment`).
- CSV is UTF-8 with BOM.
- The report stays one self-contained file; the existing "no `/Users/`" check in `tests/test_audit_report.py` must keep passing.

## Review Focus

- A comment typed, then the page reloaded: the text and verdict are still there.
- Switching ✗ to ✓ keeps the comment in storage but the export writes an empty comment for `agree`.
- A finding text with `<`, `&` or quotes must not break the page or the JSON (ids and text are escaped, data goes through `JSON.stringify`).
- Two reports in `localStorage` on one machine must not mix: the storage key includes `started` and `source`.
- `rb feedback` on an empty folder, on a folder with a non-feedback JSON, and on files from two different reports.

---

### Task 1: Marks, comments and export in the report

**Files:**
- Modify: `src/rb/audit/report.py` (`_finding_html`, `_card_html`, `_screen_html`, `render_audit`, `EXTRA_CSS`)
- Test: `tests/test_audit_feedback_ui.py` (new)

**Interfaces:**
- Produces: `_finding_html(n: int, f: Finding, rules: dict, fid: str) -> str` where `fid` is `s<idx>-<n>`; each finding root gets `data-fid`, `data-rule`, and contains buttons `.fb-agree`, `.fb-disagree` and a hidden `textarea.fb-comment`. Report header gets `#fb-name` (input), `#fb-count`, `#fb-save` (button). The script embeds the findings snapshot as JSON in `<script type="application/json" id="fb-data">` with `report` and the list of `{id, screen, rule_id, problem}`.

- [ ] **Step 1: Write failing browser tests** in `tests/test_audit_feedback_ui.py` using the existing way tests build an `AuditRun` (copy the helper from `tests/test_audit_report.py`) and open the HTML with `page.set_content`: `test_each_finding_has_id_and_two_buttons` (ids `s1-1`.. present), `test_disagree_shows_comment_and_counter_updates` (click ✗, textarea visible, `#fb-count` reads `Отмечено 1 из N`), `test_answers_survive_reload` (use `file://` page from `tmp_path`, reload, textarea text kept), `test_export_json_shape` (`page.expect_download`, read file, assert the exact keys, `verdict` values, `agree` has empty comment, unmarked is `none`), `test_special_characters_do_not_break_export` (problem text `a<b & "c"`), `test_two_reports_do_not_share_storage` (different `started`).
- [ ] **Step 2:** Run `pytest tests/test_audit_feedback_ui.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the id, buttons, `fb-data` JSON, header controls, CSS (✓ green, ✗ red, textarea full width) and the inline script in `report.py`. Storage key `rb-feedback:<started>:<source>`. Download name `ответы_<имя или "без-имени">_<YYYY-MM-DD>.json` (non-filename characters of the name replaced by `-`).
- [ ] **Step 4:** Run the new tests plus `pytest tests/test_audit_report.py tests/test_cli_audit.py tests/test_ui_page.py tests/test_ui_server.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "Report: agree/disagree marks, comments and JSON export"`.

### Task 2: `rb feedback` command

**Files:**
- Create: `src/rb/feedback.py`
- Modify: `src/rb/cli.py` (new subcommand `feedback`)
- Test: `tests/test_feedback.py` (new)

**Interfaces:**
- Produces: `load_answers(folder: Path) -> tuple[list[dict], list[str]]` (valid exports, skip messages); `build_tables(exports: list[dict]) -> dict[str, list[list[str]]]` (report key `"<started> <model>"` to CSV rows, header row first, rule summary after a blank row); `write_csv(tables, out: Path) -> list[Path]` (one file per report: `feedback.csv`, or `feedback_<n>.csv` when several). CLI: `rb feedback FOLDER [--out feedback.csv]`.

- [ ] **Step 1: Write failing tests**: `test_merge_counts_agree_disagree_and_none` (three files, assert counts and that comments carry names, joined with `; `), `test_rule_summary_percent_of_disagree`, `test_empty_folder_exits_1_with_message`, `test_non_feedback_json_is_skipped_with_message`, `test_two_reports_make_two_files`, `test_csv_has_bom`, `test_cli_feedback_end_to_end` (calls `main(["feedback", str(folder), "--out", str(out)])`, returns 0).
- [ ] **Step 2:** Run `pytest tests/test_feedback.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the three functions and the subcommand. Summary row per rule: findings count, disagree share as whole percent among marked answers. Unmarked answers count as `none`, never as agree.
- [ ] **Step 4:** Run `pytest tests/test_feedback.py tests/test_cli.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "Add rb feedback: merge designer answers into CSV"` (after `git add -A`).

### Task 3: Docs and a real browser check

**Files:**
- Modify: `README.md`, `AGENTS.md`
- Test: manual run of `rb ui` with the fake runner is not needed; the report served by `rb ui` is checked by one extra test in `tests/test_ui_page.py`.

- [ ] **Step 1: Add test** `test_report_served_by_ui_can_save_answers`: open `srv.url + "report"` after a finished run, click ✗ on the first finding, `expect_download` on `#fb-save`, assert the file is valid JSON with `answers`.
- [ ] **Step 2:** Run it. Expected: PASS if Task 1 is right (the report's security policy already allows the inline script); otherwise fix the policy in `src/rb/ui/server.py` `REPORT_CSP` minimally.
- [ ] **Step 3: README**: a section "Отметки дизайнеров" (how a designer marks and saves, how the owner runs `rb feedback ПАПКА`, what the CSV contains). `AGENTS.md`: one line, designers send the saved file to the owner, the agent does not need to do anything else.
- [ ] **Step 4:** Run the full suite once: `pytest -q` (about 7 minutes). Expected: all pass.
- [ ] **Step 5: Commit** `git add -A && git commit -m "Docs and UI check for designer feedback"`.
