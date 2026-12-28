# Heuristic Agent (агент №2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Команда `rb audit`, которая оценивает экраны (из прогона агента №4, папки скриншотов или кадров Figma) по каталогу из 20 правил (Нильсен и Яблонски) через программу модели и строит отчёт с находками, оценкой 1 до 5 и классом Критичная, UX-долг, Незначительная.

**Architecture:** Каталог правил лежит в файле данных. Для каждого экрана выполняется один независимый вызов модели через существующий адаптер, ответ проверяется по одной схеме. Результаты сохраняются в `audit.json`, из них строятся `audit.html` с рамками поверх скриншота и страница сравнения моделей.

**Tech Stack:** Python 3.11+, Playwright, jsonschema, pytest (как в основном проекте).

**Spec:** `docs/superpowers/specs/2026-12-17-heuristic-agent-design.md`

## Global Constraints

- Работа по подписке: адаптеры `codex` и `claude` из `rb.adapters`, ключ API не используется.
- Одна JSON-схема ответа для всех моделей. Неверный ответ повторяется один раз, потом экран помечается ошибкой. Три ошибки подряд останавливают прогон.
- Каждый вызов модели независимый. В запросе нет адреса, кода страницы, названий кадров Figma и идентификаторов узлов.
- Оценка серьёзности целое число от 1 до 5, где 5 самое тяжёлое. Класс один из `critical`, `debt`, `minor`, подписи "Критичная", "UX-долг", "Незначительная", цвета красный, оранжевый, синий.
- Каталог содержит ровно 20 правил: 10 Нильсена (названия дословно со страницы usabilitylab.ru) и 10 законов UX (названия дословно со страницы awdee.ru/laws-of-ux): Эффект эстетики в юзабилити, Закон Фиттса, Закон Хика, Закон Якоба, Закон общего пространства, Закон близости, Закон подобия, Закон Миллера, Эффект Фон Ресторфф, Закон Постеля.
- В отчёте указаны модель, версия программы, дата, источник экранов и версия каталога.
- Весь текст от модели, пользователя и Figma проходит `html.escape` в HTML.
- Коммиты без строки `Co-Authored-By`. Папки `runs/` и `logs/` в `.gitignore`.
- Текст README и сообщений для пользователя на простом русском, без тире.

## Review Focus

- Модель вернула находку с неизвестным `rule_id`. Ожидание: ответ считается неверным, запрос повторяется один раз, потом экран с ошибкой, без падения.
- Рамка находки выходит за границы картинки или имеет нулевой размер. Ожидание: рамка отбрасывается, находка остаётся.
- На экране нет находок (пустой список). Ожидание: это допустимый ответ, в отчёте "находок нет".
- В тексте находки теги HTML и кириллица. Ожидание: экранируется, кириллица читается.
- Папка со скриншотами пуста, содержит не картинки или повреждённый файл. Ожидание: понятное сообщение до вызова модели, код выхода 2.

---

### Task 1: Каталог правил

**Files:**
- Create: `src/rb/heuristics/__init__.py`, `src/rb/heuristics/catalog.json`, `src/rb/heuristics/catalog.py`
- Test: `tests/test_catalog.py`

**Interfaces:**
- Produces: `Rule(id: str, source: str, title: str, description: str, look_for: str, related: list[str])` (dataclass), `CATALOG_VERSION: str`, `load_catalog() -> list[Rule]`, `rule_ids() -> set[str]`. Идентификаторы: `N1` до `N10` для Нильсена, `Y1` до `Y10` для Яблонски. `source` равен `"nielsen"` или `"yablonski"`.

- [ ] **Step 1: Тесты.** `test_catalog_has_20_rules` (10 с источником nielsen и 10 с yablonski), `test_ids_unique_and_formatted`, `test_nielsen_titles_verbatim` (список из 10 названий со страницы, в порядке страницы), `test_laws_titles_verbatim` (10 названий законов UX из страницы awdee.ru, в порядке, заданном в шаге 3), `test_related_refer_to_existing_ids`, `test_every_rule_has_nonempty_fields`.
- [ ] **Step 2: Запустить `pytest tests/test_catalog.py -v`. Ожидание: FAIL.**
- [ ] **Step 3: Написать `catalog.json` и `load_catalog`.** Названия Нильсена: Видимость статуса системы; Соответствие между системой и реальным миром; Свобода и контроль пользователя; Единообразие и стандарты; Предотвращение ошибок; Узнавание, а не припоминание; Гибкость и эффективность использования; Эстетичный и минималистичный дизайн; Помощь в распознавании, диагностике и исправлении ошибок; Справка и документация. Описания и `look_for` (что искать на скриншоте) короткие, по одному-двум предложениям на простом русском. Названия законов UX дословно со страницы awdee.ru/laws-of-ux в таком порядке: Эффект эстетики в юзабилити (Y1), Закон Фиттса (Y2), Закон Хика (Y3), Закон Якоба (Y4), Закон общего пространства (Y5), Закон близости (Y6), Закон подобия (Y7), Закон Миллера (Y8), Эффект Фон Ресторфф (Y9), Закон Постеля (Y10). Описания пересказывают текст этой страницы одним-двумя предложениями. Связи: N8 с Y3, N4 с Y4, N6 с Y8, N8 с Y1. Исполнитель прочитает страницу сам, чтобы описания опирались на её текст.
- [ ] **Step 4: Тесты PASS. Commit** `git commit -m "feat: heuristics catalog"`

### Task 2: Типы, схема ответа и хранение

**Files:**
- Create: `src/rb/audit/__init__.py`, `src/rb/audit/types.py`, `src/rb/audit/schema.py`, `src/rb/audit/store.py`, `src/rb/imgsize.py`
- Test: `tests/test_audit_schema.py`, `tests/test_imgsize.py`

**Interfaces:**
- Consumes: `rule_ids()`.
- Produces in `rb.audit.types`: `CLASSES = ("critical", "debt", "minor")`, `Box(x: float, y: float, w: float, h: float)`, `Finding(rule_id: str, score: int, klass: str, problem: str, fix: str, box: Box | None)`, `Screen(id: str, label: str, image: Path)`, `ScreenAudit(screen: Screen, findings: list[Finding], status: str, error: str | None)` где `status` один из `ok`, `error`, `AuditRun(model: str, cli_model: str | None, cli_version: str, source: str, catalog_version: str, started: str, screens: list[ScreenAudit], stop_reason: str)`.
- Produces in `rb.audit.schema`: `AUDIT_SCHEMA: dict`, `parse_audit(raw: str, size: tuple[int, int]) -> list[Finding]` (бросает `AuditResponseError`), `MAX_FINDINGS = 15`.
- Produces in `rb.audit.store`: `save_audit(run: AuditRun, out_dir: Path) -> None` (пишет `audit.json`, пути картинок относительные), `load_audit(out_dir: Path) -> AuditRun`.
- Produces in `rb.imgsize`: `image_size(path: Path) -> tuple[int, int]` для PNG и JPEG, `ImageError` для остальных и для повреждённых файлов.

- [ ] **Step 1: Тесты.**
  - `test_parse_valid_findings` (две находки разбираются в `Finding`).
  - `test_parse_empty_list_is_valid` (пустой список находок допустим).
  - `test_unknown_rule_id_rejected`.
  - `test_score_out_of_range_rejected` (0 и 6).
  - `test_unknown_class_rejected`.
  - `test_box_outside_image_dropped_but_finding_kept` (рамка за границей картинки или с нулевым размером становится `None`).
  - `test_json_inside_prose_extracted`.
  - `test_more_than_max_findings_truncated_to_15`.
  - `test_store_roundtrip_with_none_box_and_error_screen`.
  - `test_image_size_png_and_jpeg` (маленькие файлы, созданные в тесте) и `test_image_size_rejects_garbage`.
- [ ] **Step 2: Запустить, ожидание FAIL.**
- [ ] **Step 3: Реализовать.** Извлечение JSON как в `rb.schema.parse_response` (первый разбираемый объект). `AUDIT_SCHEMA` описывает объект `{"findings": [...]}`. Размеры читаются из заголовков через `struct`, без новых зависимостей.
- [ ] **Step 4: Тесты PASS. Commit** `git commit -m "feat: audit types, schema and storage"`

### Task 3: Запрос к модели

**Files:**
- Create: `src/rb/audit/prompt.py`
- Test: `tests/test_audit_prompt.py`

**Interfaces:**
- Consumes: `load_catalog()`, `Screen`.
- Produces: `build_audit_prompt(screen_label: str, size: tuple[int, int]) -> str`.

- [ ] **Step 1: Тесты.** `test_prompt_lists_all_20_rule_ids_and_titles`, `test_prompt_defines_scale_1_to_5_with_5_worst`, `test_prompt_defines_three_classes_in_russian`, `test_prompt_has_image_size_and_box_instruction`, `test_prompt_requires_json_only_and_limits_findings_to_15`, `test_prompt_has_no_urls_or_node_ids` (в запросе нет `http`, `figma`, `node-id`), `test_prompt_says_empty_list_is_ok`.
- [ ] **Step 2: Реализовать.** Запрос просит оценивать только то, что видно на скриншоте, ссылаться на правило по идентификатору, давать рамку в пикселях картинки, не придумывать проблем при их отсутствии и ограничиться не более чем 15 находками, самыми существенными.
- [ ] **Step 3: Тесты PASS. Commit** `git commit -m "feat: audit prompt"`

### Task 4: Источники экранов (прогон и папка)

**Files:**
- Create: `src/rb/audit/sources.py`
- Test: `tests/test_audit_sources.py`

**Interfaces:**
- Consumes: `load_run` из `rb.report`, `image_size`, `Screen`.
- Produces: `run_screens(run_dir: Path) -> list[Screen]` (все скриншоты шагов без повторов по хэшу содержимого, метка "шаг N"), `folder_screens(folder: Path) -> list[Screen]` (PNG и JPEG по порядку имён, метка имя файла), `class SourceError(Exception)`.

- [ ] **Step 1: Тесты.** `test_run_screens_dedupes_identical_images`, `test_run_screens_labels_steps`, `test_folder_screens_sorted_and_filtered` (другие файлы игнорируются), `test_empty_folder_raises_source_error`, `test_corrupt_image_raises_source_error_naming_file`, `test_missing_folder_raises_source_error`.
- [ ] **Step 2: Реализовать, тесты PASS. Commit** `git commit -m "feat: audit screen sources"`

### Task 5: Цикл аудита

**Files:**
- Create: `src/rb/audit/loop.py`
- Test: `tests/test_audit_loop.py`

**Interfaces:**
- Consumes: `Adapter`, `build_audit_prompt`, `parse_audit`, `AuditResponseError`, `AdapterError`, `image_size`, `AUDIT_SCHEMA`.
- Produces: `audit_screens(adapter: Adapter, screens: list[Screen], source: str, out_dir: Path | None = None) -> AuditRun`.

- [ ] **Step 1: Тесты с `FakeAdapter` из `tests/fakes.py`.**
  - `test_audits_every_screen` (запрос на каждый экран, один вызов на экран).
  - `test_invalid_then_valid_response_retries_once`.
  - `test_two_invalid_responses_make_error_screen_and_run_continues`.
  - `test_adapter_error_makes_error_screen`.
  - `test_three_consecutive_errors_stop_run` (`stop_reason == "errors"`).
  - `test_error_counter_resets_after_success`.
  - `test_run_fields_filled` (модель, `cli_model` из `adapter.model`, версия, `catalog_version`).
  - `test_keyboard_interrupt_returns_partial_run` (`stop_reason == "interrupted"`).
- [ ] **Step 2: Реализовать как `rb.loop.run_session`:** `adapter.check()` в начале, повтор при неверном ответе один раз с коротким напоминанием, `stop_reason` равен `done`, `errors` или `interrupted`.
- [ ] **Step 3: Тесты PASS. Commit** `git commit -m "feat: audit loop"`

### Task 6: HTML-отчёт аудита

**Files:**
- Create: `src/rb/audit/report.py`
- Test: `tests/test_audit_report.py`

**Interfaces:**
- Consumes: `AuditRun`, `Rule`, `_e`, `CSS` и `model_label` из `rb.report`.
- Produces: `render_audit(run: AuditRun, base_dir: Path | None = None) -> str`, `write_audit(run: AuditRun, out_dir: Path) -> Path` (пишет `audit.json` и `audit.html`).

- [ ] **Step 1: Тесты.**
  - `test_header_has_model_version_date_source_catalog`.
  - `test_summary_counts_by_class_and_by_rule`.
  - `test_findings_sorted_by_class_then_score`.
  - `test_class_labels_and_colors` (подписи "Критичная", "UX-долг", "Незначительная").
  - `test_box_overlay_uses_percentages_and_class_color`.
  - `test_finding_without_box_has_no_overlay`.
  - `test_zero_findings_screen_says_none_found`.
  - `test_error_screen_shows_error_text`.
  - `test_all_model_text_escaped` (в проблеме, совете и ошибке `<script>`).
  - `test_cyrillic_kept`.
  - `test_related_rules_shown_as_links_text`.
  - `test_scale_is_labelled_5_worst`.
- [ ] **Step 2: Реализовать.** Самодостаточный HTML, тёмная тема как у отчёта агента №4, без JavaScript. Рамки это абсолютно позиционированные блоки над `<img>` в процентах от размера картинки, нумерованные.
- [ ] **Step 3: Тесты PASS. Commit** `git commit -m "feat: audit html report"`

### Task 7: Команда `rb audit` (прогон и папка) и первый настоящий запуск

**Files:**
- Modify: `src/rb/cli.py`
- Test: `tests/test_cli_audit.py`

**Interfaces:**
- Consumes: всё выше и `make_adapter` из `rb.cli`.
- Produces: подкоманда `rb audit (--run DIR | --folder DIR) --model {codex,claude} [--cli-model NAME] [--out DIR]`. Папка результата `<out>/<дата>_audit_<модель>_<время>/`, по умолчанию `--out runs`. Код выхода 0 при успехе, 2 при ошибке источника, 1 при отсутствии программы модели, 130 при прерывании.

- [ ] **Step 1: Тесты.** `test_audit_requires_exactly_one_source`, `test_missing_binary_exits_1_before_reading_screens`, `test_source_error_exits_2_with_message`, `test_audit_end_to_end_with_fake_adapter` (создаются `audit.json` и `audit.html`, путь выводится), `test_audit_interrupt_saves_partial_and_returns_130`. Подкоманда `run` остаётся как есть.
- [ ] **Step 2: Реализовать, тесты PASS.**
- [ ] **Step 3: Настоящий запуск.** Нужны `runs/2026-12-17_claude_12-09-13` и `runs/2026-12-17_codex_12-09-17` (прогоны главного экрана Figma). Запустить `rb audit --run runs/2026-12-17_claude_12-09-13 --model claude` и `rb audit --run runs/2026-12-17_claude_12-09-13 --model codex --cli-model gpt-5.6-terra`, каждый с `2>&1 | tee logs/<дата>_audit_<модель>.log`. Показать пользователю оба `audit.html`, записать в отчёте число находок по классам, число ошибочных экранов, примеры находок и своё впечатление об их качестве. Если находки пустые или бессмысленные, поправить запрос (Task 3) и повторить один раз, описав изменение.
- [ ] **Step 4: Добавить в `README.md` короткий раздел "Проверка экранов по эвристикам" с командами `rb audit`, описанием оценки 1 до 5 (5 самое тяжёлое), классов и ссылками на источники каталога (usabilitylab.ru и awdee.ru).**
- [ ] **Step 5: Commit** `git commit -m "feat: rb audit command"`

### Task 8: Кадры Figma как источник

**Files:**
- Create: `docs/spikes/2026-12-figma-frames-export.md`, `src/rb/audit/figma_frames.py`
- Modify: `src/rb/cli.py`
- Test: `tests/test_figma_frames.py`

**Interfaces:**
- Consumes: `FigmaEye`, `Screen`, `SourceError`, `ClaudeAdapter` (только для сравнения флагов).
- Produces: `Frame(id: str, name: str)`, `list_frames(url: str, nodes: list[str] | None = None) -> list[Frame]`, `figma_screens(url: str, out_dir: Path, nodes: list[str] | None = None) -> list[Screen]`, а также опция `--figma URL [--nodes id,id]` у `rb audit`.

- [ ] **Step 1: Пробная проверка (результат в документе).** Через `claude -p` с разрешёнными только инструментами Figma вызвать `get_metadata` для узла из ссылки и получить список дочерних кадров текстом. Проверить, умеют ли `get_screenshot` и `download_assets` сохранять файл на диск или отдают только модели. Проверить, отображается ли кадр по `node-id` в режиме Present для кадров вне потока. Записать выбранный путь и ограничения. Если список кадров получить нельзя, остановиться и сообщить пользователю.
- [ ] **Step 2: Тесты.** `test_list_frames_parses_metadata_json` (разбор ответа с поддельным `subprocess.run`), `test_list_frames_uses_only_metadata_tool_and_no_file_tools` (в команде разрешён один инструмент Figma, остальные запрещены), `test_nodes_option_overrides_children`, `test_figma_screens_builds_node_id_urls` (с поддельным `FigmaEye`, адреса отличаются только `node-id`), `test_unrenderable_frame_skipped_with_message`, `test_audit_figma_and_folder_are_exclusive`.
- [ ] **Step 3: Реализовать, тесты PASS.**
- [ ] **Step 4: Настоящий запуск** на последней ссылке пользователя (главный экран, кадры страницы `1002:2014`), ограничив выгрузку первыми 8 кадрами. Показать результат пользователю.
- [ ] **Step 5: Commit** `git commit -m "feat: figma frames as audit source"`

### Task 9: Сравнение моделей для аудита

**Files:**
- Create: `src/rb/audit/compare.py`
- Modify: `src/rb/cli.py`
- Test: `tests/test_audit_compare.py`

**Interfaces:**
- Consumes: `load_audit`, `render` helpers из `rb.audit.report`.
- Produces: `render_audit_comparison(runs: list[AuditRun], base_dir: Path | None = None) -> str` и подкоманда `rb audit-compare DIR [DIR ...] --out FILE`.

- [ ] **Step 1: Тесты.**
  - `test_matrix_rules_by_model_counts`.
  - `test_screens_aligned_by_screen_label` (экран есть не у всех, пустая ячейка без ошибки).
  - `test_different_catalog_versions_show_warning`.
  - `test_different_sources_raise_value_error`.
  - `test_single_run_raises`.
  - `test_escaping_in_comparison`.
  - `test_cli_exit_2_on_bad_dir`.
- [ ] **Step 2: Реализовать, тесты PASS.**
- [ ] **Step 3: Сравнить два настоящих аудита из Task 7 и показать пользователю. Commit** `git commit -m "feat: audit model comparison"`

---

README дополняется разделом про `rb audit` в Task 7 (короткий раздел, простой русский, примеры команд).
