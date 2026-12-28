# Research Boost Harness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Харнес, который проводит симуляцию пользователя (агент №4) по HTML или Figma прототипу, вызывая локальную программу модели (Codex CLI, Claude Code), и собирает сопоставимый HTML-отчёт.

**Architecture:** Цикл `run_session` держит браузер ("глаз") и на каждом шаге независимо вызывает адаптер модели со скриншотом и списком мест для нажатия. Модель отвечает JSON по одной схеме. Харнес выполняет действие, пишет шаг и в конце строит отчёт. Глаз и адаптер подключаются через небольшие интерфейсы, поэтому HTML и Figma, Codex и Claude взаимозаменяемы.

**Tech Stack:** Python 3.11+, Playwright, pytest, jsonschema.

**Spec:** `docs/superpowers/specs/2026-12-17-research-boost-harness-design.md`

## Global Constraints

- Работа по подписке: адаптеры запускают установленные программы (`codex`, `claude`), ключ API не используется.
- Модель не видит код прототипа и не знает, куда ведёт кнопка. Ей передаются только скриншот и список мест для нажатия.
- Каждый вызов модели независимый. Историю шагов передаёт харнес.
- Программа модели запускается с минимальными правами, только чтение картинки и ответ JSON.
- Одна JSON-схема ответа для всех моделей. Неверный ответ повторяется один раз, потом шаг помечается ошибкой.
- Клик без изменения экрана записывается как статус `no_reaction`.
- В отчёте указаны модель, версия программы, дата и режим (`html` или `figma`).
- Агенты №1, №2, №3, DeepSeek и режим через ключ API вне этого плана.
- Коммиты без строки `Co-Authored-By`. Папки `logs/` и `runs/` в `.gitignore`.

## Review Focus

- Модель дважды вернула не JSON или JSON с лишним текстом вокруг. Ожидание: шаг с ошибкой, прогон продолжается или останавливается без падения.
- Модель выбрала идентификатор места, которого нет в списке. Ожидание: шаг с ошибкой, без исключения.
- На странице нет ни одного кликабельного элемента. Ожидание: модель всё равно получает запрос и может выбрать `stop` или `scroll`.
- Программы `codex` или `claude` нет в PATH. Ожидание: понятная ошибка до начала прогона.
- В комментарии модели есть HTML-теги или кириллица. Ожидание: отчёт экранирует теги и показывает текст в UTF-8.

---

### Task 1: Проба Figma (до остального кода)

**Files:**
- Create: `docs/spikes/2026-12-figma-prototype.md`

**Interfaces:**
- Produces: решение, от которого зависит Task 9. Документ отвечает на четыре вопроса ниже.

- [ ] **Step 1: Попросить у пользователя ссылку на один прототип Figma с настроенными переходами и доступ к Figma MCP (облачный или локальный).**
- [ ] **Step 2: Открыть прототип в Playwright в режиме Present и записать, меняется ли адрес страницы (параметр node-id) после клика по кнопке.**
- [ ] **Step 3: Вызвать Figma MCP для текущего кадра и записать, возвращает ли он имена слоёв с положением и размером, и в каких единицах.**
- [ ] **Step 4: Проверить, что центр слоя из MCP, пересчитанный в координаты окна, попадает по нужной кнопке (клик, затем сравнение скриншотов до и после).**
- [ ] **Step 5: Записать в документе выбранный MCP, способ определения кадра, формулу пересчёта координат и решение "идём по основному пути" или "идём по запасному пути (точка на скриншоте)". Закоммитить.**

```bash
git add docs/spikes && git commit -m "docs: figma prototype spike result"
```

### Task 2: Каркас проекта и схема ответа

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/rb/__init__.py`, `src/rb/types.py`, `src/rb/schema.py`
- Test: `tests/test_schema.py`

**Interfaces:**
- Produces in `rb.types` (dataclasses): `Candidate(id: str, label: str, kind: str)`, `Observation(screenshot: Path, candidates: list[Candidate], url: str)`, `Action(type: str, target: str | None = None, text: str | None = None)` где `type` одно из `open, click, click_text, scroll, back, type, stop`, `StepRecord(index: int, action: Action, comment: str, note_type: str, screenshot: Path, candidate_count: int, status: str, error: str | None)` где `note_type` одно из `good, warning, note` и `status` одно из `ok, error, no_reaction`, `Run(model: str, cli_version: str, mode: str, persona: str, goal: str, target: str, started: str, steps: list[StepRecord], stop_reason: str)`.
- Produces in `rb.schema`: `RESPONSE_SCHEMA: dict`, `parse_response(raw: str) -> StepResponse`, `class ResponseError(Exception)`. `StepResponse(action: Action, comment: str, note_type: str)`.

- [ ] **Step 1: Написать тесты.** `test_parse_plain_json` (чистый JSON даёт `StepResponse`), `test_parse_json_inside_text` (JSON в блоке ```json с текстом вокруг тоже разбирается), `test_rejects_unknown_action` (`action="fly"` даёт `ResponseError`), `test_rejects_missing_comment`.
- [ ] **Step 2: Запустить `pytest tests/test_schema.py -v`. Ожидание: FAIL (модуля нет).**
- [ ] **Step 3: Создать `pyproject.toml` (пакет `rb`, зависимости `playwright`, `jsonschema`, `pytest`, консольная команда `rb = rb.cli:main`), `.gitignore` (`logs/`, `runs/`, `.venv/`, `__pycache__/`), типы и схему.** `parse_response` ищет первый сбалансированный объект `{...}` в тексте и проверяет его по `RESPONSE_SCHEMA`.
- [ ] **Step 4: Запустить тесты. Ожидание: PASS.**
- [ ] **Step 5: Commit** `git commit -m "feat: types and response schema"`

### Task 3: Адаптер Codex

**Files:**
- Create: `src/rb/adapters/__init__.py`, `src/rb/adapters/base.py`, `src/rb/adapters/codex.py`, `tests/fakes.py`
- Test: `tests/test_adapters.py`

**Interfaces:**
- Consumes: `RESPONSE_SCHEMA`.
- Produces in `rb.adapters.base`: `class AdapterUnavailable(Exception)`, протокол `Adapter` с полями `name: str` и методами `check() -> None` (бросает `AdapterUnavailable`, если программы нет в PATH), `version() -> str`, `ask(prompt: str, image: Path, schema: dict) -> str` (возвращает сырой текст ответа).
- Produces: `CodexAdapter(name="codex")` и функция `build_command(prompt: str, image: Path, schema_path: Path) -> list[str]`. В `tests/fakes.py`: `FakeAdapter(responses: list[str])` для тестов цикла.

- [ ] **Step 1: Запустить `codex exec --help` и записать в docstring модуля реальные ключи для картинки (`-i`), схемы ответа и режима без прав на запись.** Если ключа для схемы нет, схема вставляется в текст запроса.
- [ ] **Step 2: Написать тесты.** `test_build_command_has_image_and_readonly` (в команде есть путь картинки и режим только для чтения), `test_check_raises_when_missing` (при пустом PATH `check()` бросает `AdapterUnavailable` с названием программы). Тест `test_live_codex_returns_json` помечен `@pytest.mark.live`, по умолчанию пропускается, и просит модель описать белый квадрат.
- [ ] **Step 3: Запустить, ожидание FAIL. Реализовать `build_command` и `CodexAdapter` (запуск через `subprocess.run`, таймаут 180 секунд, при ненулевом коде выхода бросать `AdapterError` с текстом stderr). Запустить, ожидание PASS.**
- [ ] **Step 4: Запустить живой тест `pytest -m live tests/test_adapters.py -v` на машине пользователя. Ожидание: PASS.**
- [ ] **Step 5: Commit** `git commit -m "feat: codex adapter"`

### Task 4: Адаптер Claude Code

**Files:**
- Create: `src/rb/adapters/claude.py`
- Test: `tests/test_adapters.py` (дополнить)

**Interfaces:**
- Consumes: `Adapter` из Task 3.
- Produces: `ClaudeAdapter(name="claude")` и `build_command` в `claude.py` с той же сигнатурой.

- [ ] **Step 1: Запустить `claude --help` и записать в docstring ключи для режима `-p`, формата вывода и схемы ответа.** Картинка передаётся как путь в тексте запроса, а инструмент чтения файлов разрешается только для этого пути. Остальные инструменты запрещены.
- [ ] **Step 2: Тесты.** `test_claude_command_allows_only_read` (в команде разрешено только чтение, запрещено остальное), `test_check_raises_when_missing`, и живой `test_live_claude_returns_json`.
- [ ] **Step 3: Реализовать, запустить обычные и живой тесты. Ожидание: PASS.**
- [ ] **Step 4: Commit** `git commit -m "feat: claude adapter"`

### Task 5: Глаз для HTML

**Files:**
- Create: `src/rb/eye/__init__.py`, `src/rb/eye/base.py`, `src/rb/eye/html.py`, `tests/fixtures/shop.html`
- Test: `tests/test_eye_html.py`

**Interfaces:**
- Consumes: `Action`, `Observation`, `Candidate`.
- Produces in `rb.eye.base`: протокол `Eye` с методами `start(target: str) -> None`, `observe(shot_path: Path) -> Observation`, `act(action: Action) -> bool` (возвращает `True`, если экран изменился), `close() -> None`.
- Produces: `HtmlEye(viewport=(390, 844))`. Идентификаторы мест вида `c1`, `c2` присваиваются по порядку в документе. Список строится из `a, button, input, select, textarea, [role=button]`, видимых на экране.

- [ ] **Step 1: Создать `shop.html`.** Заголовок "Магазин" (не кликабельный), кнопка "Продолжить" (меняет вид на второй экран с кнопкой "Назад") и поле ввода.
- [ ] **Step 2: Тесты.** `test_candidates_list_buttons_and_input` (в списке есть "Продолжить" и поле), `test_click_changes_screen` (`act(click c1)` возвращает `True`), `test_dead_click_returns_false` (`act(click_text "Магазин")` возвращает `False`), `test_back_returns_to_first_screen`, `test_no_candidates_on_empty_page` (пустая страница даёт пустой список без ошибки).
- [ ] **Step 3: Запустить, ожидание FAIL. Реализовать на Playwright.** Изменение экрана определяется сравнением хэша скриншота до и после действия после короткого ожидания стабилизации (300 мс).
- [ ] **Step 4: Запустить тесты, ожидание PASS. Commit** `git commit -m "feat: html eye"`

### Task 6: Цикл сессии

**Files:**
- Create: `src/rb/prompt.py`, `src/rb/loop.py`
- Test: `tests/test_loop.py`

**Interfaces:**
- Consumes: `Eye`, `Adapter`, `parse_response`, `ResponseError`, `Run`, `StepRecord`.
- Produces: `build_prompt(persona: str, goal: str, history: list[StepRecord], candidates: list[Candidate]) -> str` и `run_session(eye: Eye, adapter: Adapter, persona: str, goal: str, target: str, mode: str, out_dir: Path, max_steps: int = 15) -> Run`. Скриншоты сохраняются как `out_dir/step_NN.png`.

- [ ] **Step 1: Тесты с `FakeAdapter` и `HtmlEye` на `shop.html`.**
  - `test_runs_until_stop` (ответы "click c1", "stop" дают два шага и `stop_reason == "stop"`).
  - `test_stops_at_max_steps` (адаптер всегда отвечает "scroll", результат ровно `max_steps` шагов, `stop_reason == "max_steps"`).
  - `test_invalid_json_retries_once_then_error` (два неверных ответа подряд дают шаг со статусом `error`, прогон не падает).
  - `test_unknown_candidate_is_error_step` (`target="c99"` даёт шаг `error` без исключения).
  - `test_dead_click_marked_no_reaction`.
  - `test_prompt_has_no_html_source` (в тексте запроса нет тегов `<`, только названия мест).
  - `test_prompt_works_with_empty_candidates`.
- [ ] **Step 2: Запустить, ожидание FAIL. Реализовать.** Запрос содержит персону, цель, список прошлых шагов (действие и комментарий) и список мест `id: label (kind)`, а также требование отвечать только JSON по схеме. Действие `stop` заканчивает цикл, но шаг записывается.
- [ ] **Step 3: Запустить тесты, ожидание PASS. Commit** `git commit -m "feat: session loop"`

### Task 7: Отчёт

**Files:**
- Create: `src/rb/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `Run`, `StepRecord`.
- Produces: `save_run(run: Run, out_dir: Path) -> None` (пишет `run.json`), `load_run(out_dir: Path) -> Run`, `render_report(run: Run) -> str`, `write_report(run: Run, out_dir: Path) -> Path` (пишет `report.html`).

- [ ] **Step 1: Тесты.** `test_report_has_header_fields` (в HTML есть модель, версия программы, режим, персона), `test_report_summary_counts` (числа шагов, успешных и с ошибкой), `test_report_note_labels` (для `good`, `warning`, `note` есть подписи "Хорошо", "Замечание", "Заметка"), `test_report_escapes_html` (комментарий `<script>x</script>` выводится экранированным), `test_report_keeps_cyrillic`, `test_run_roundtrip` (`load_run(save_run(...))` равен исходному).
- [ ] **Step 2: Запустить, ожидание FAIL. Реализовать.** Тёмная тема как в презентации. Скриншоты подключаются относительными ссылками. Реализация без внешних шаблонизаторов.
- [ ] **Step 3: Запустить, ожидание PASS. Commit** `git commit -m "feat: html report"`

### Task 8: Команда `rb run` и первый сквозной прогон

**Files:**
- Create: `src/rb/cli.py`, `tests/fixtures/persona.md`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: всё выше.
- Produces: `main(argv: list[str] | None = None) -> int`. Команда `rb run --target T --persona FILE --goal TEXT --model codex|claude [--max-steps N] [--out runs]`. Режим `figma`, если в адресе есть `figma.com`, иначе `html`. Папка прогона `runs/<дата>_<модель>_<время>/`.

- [ ] **Step 1: Тесты.** `test_cli_unknown_model_exits_2`, `test_cli_missing_binary_exits_before_run` (при отсутствии программы код выхода не 0 и сообщение называет программу, браузер не запускался), `test_mode_detection` (адрес Figma даёт `figma`, файл даёт `html`), `test_cli_end_to_end_with_fake` (с подменённым адаптером создаются `report.html` и `run.json`).
- [ ] **Step 2: Запустить, ожидание FAIL. Реализовать.**
- [ ] **Step 3: Сквозной прогон на `shop.html` с Codex.** Команда `rb run ... 2>&1 | tee logs/$(date +%F_%H-%M-%S)_codex_shop.log`. Ожидание: создан `report.html`, в нём есть хотя бы один шаг с комментарием. Показать отчёт пользователю.
- [ ] **Step 4: То же с Claude. Сравнить два отчёта: у обоих одинаковые поля и пометки.**
- [ ] **Step 5: Commit** `git commit -m "feat: rb run command"`

### Task 9: Глаз для Figma

**Files:**
- Create: `src/rb/eye/figma.py`
- Test: `tests/test_eye_figma.py`

**Interfaces:**
- Consumes: результат Task 1 (способ определения кадра, MCP, формула координат).
- Produces: `FigmaEye(layers_provider: Callable[[str], list[LayerBox]])`, где `LayerBox(name: str, x: float, y: float, w: float, h: float)`. `layers_provider(node_id)` вызывает Figma MCP. Класс реализует протокол `Eye`. Если слоёв нет, `observe` возвращает пустой список мест, а действие `click` принимает координаты в поле `text` как `"x,y"` (запасной путь).

- [ ] **Step 1: Если Task 1 выбрал запасной путь, изменить эту задачу так, чтобы основным стал ввод координат, и сообщить пользователю.**
- [ ] **Step 2: Тесты с поддельным `layers_provider` и локальной страницей-имитацией.** `test_candidates_from_layers` (слои превращаются в `c1..cN` с именами), `test_click_maps_layer_center_to_viewport` (клик по `c1` попадает в центр слоя после пересчёта), `test_node_id_read_from_url`, `test_fallback_click_by_coordinates`.
- [ ] **Step 3: Запустить, ожидание FAIL. Реализовать, запустить, ожидание PASS.**
- [ ] **Step 4: Прогон на реальном прототипе пользователя с Codex. Показать отчёт, записать замечания. Commit** `git commit -m "feat: figma eye"`

### Task 10: Сравнение моделей

**Files:**
- Modify: `src/rb/report.py`, `src/rb/cli.py`
- Test: `tests/test_report.py` (дополнить)

**Interfaces:**
- Consumes: `load_run`, `Run`.
- Produces: `render_comparison(runs: list[Run]) -> str` и команда `rb compare DIR [DIR ...] --out FILE`.

- [ ] **Step 1: Тесты.** `test_comparison_has_column_per_model`, `test_comparison_aligns_steps_by_index` (прогон из 3 шагов рядом с прогоном из 5 даёт пустые ячейки, не ошибку), `test_comparison_rejects_different_targets` (прогоны разных прототипов дают понятную ошибку).
- [ ] **Step 2: Запустить, ожидание FAIL. Реализовать, запустить, ожидание PASS.**
- [ ] **Step 3: Сравнить прогоны Codex и Claude из Task 8 на одном прототипе. Commit** `git commit -m "feat: model comparison page"`

---

Агент №2 (эвристики) делается отдельным планом после этого.
