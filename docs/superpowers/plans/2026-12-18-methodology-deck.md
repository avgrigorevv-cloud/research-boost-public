# Methodology Deck Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Один самодостаточный HTML из 5 интерактивных слайдов в стиле keynote, который объясняет Research Boost на настоящих данных из прогонов.

**Architecture:** Скрипт `scripts/build_deck.py` собирает данные из `runs/` (скриншоты, шаги прогона, находки двух аудитов, каталог правил) в один JSON, вставляет его вместе с шаблоном (HTML, CSS, JS без библиотек) в файл `runs/deck/research-boost.html`. Движок слайдов на чистом JS: стрелки, колёсико, свайп, точки, общий вид. Скриншоты встроены как data URI, рамки находок рисует разметка по тем же правилам, что отчёт аудита.

**Tech Stack:** Python 3.11 (сборщик, как в основном проекте), чистые HTML, CSS, JS, Playwright для проверки.

**Spec:** `docs/superpowers/specs/2026-12-18-methodology-deck-design.md`

## Global Constraints

- Ровно 5 слайдов: Research Boost; Как это работает; Агент №4; Агент №2; Границы и дальше.
- Один файл `runs/deck/research-boost.html`, без внешних скриптов, стилей, картинок; допустима только ссылка на Google Fonts с запасными системными шрифтами.
- Все цифры и тексты данных берутся из `runs/` на момент сборки: никаких вписанных чисел вроде 56 или 16 в шаблоне, только вычисленные.
- Тема тёмная, токены те же, что в `src/rb/theme.py` (`--bg #070B13`, `--surface #0E1522`, `--ink #E7ECF4`, `--muted #8E9AAD`, `--line #202B3D`, `--accent #FF6A3D`); цвета классов для рамок: Критичная `#e11942`, UX-долг `#f5851a`, Незначительная `#1a5cf0`, как у отчёта аудита.
- Шрифты: Geologica (заголовки), Golos Text (текст), JetBrains Mono (подписи); шкала 44 / 27 / 19 / 16 / 14,5 / 11,5 px плюс крупные размеры для заголовков слайдов.
- Управление: ← → Пробел PageUp PageDown, колёсико (одно переключение на жест, защита от двойного срабатывания), свайп, точки внизу, клавиша Esc открывает общий вид 5 слайдов. `prefers-reduced-motion: reduce` отключает анимации. Анимируются только `transform` и `opacity`.
- Весь контент слайда виден сразу при показе слайда, ничего не ждёт прокрутки.
- Весь текст на русском, простые предложения, без длинных тире и без букв «е с точками».
- Данные, попадающие в `<script>`, экранируются так, что `</script>`, `<!--` и U+2028 не ломают страницу; весь текст моделей вставляется через `textContent`, не через `innerHTML`.
- Не более 8 скриншотов в файле, итоговый файл не больше 6 МБ.
- Ничего нового в `pyproject.toml` (нет новых зависимостей); результат сборки в `.gitignore` уже есть (`runs/`).
- Коммиты без строки `Co-Authored-By`.

## Review Focus

- Папки `runs/` нет, прогона или аудита в ней нет, или в audit.json нет находок на экране. Ожидание: сборщик печатает понятное сообщение на русском и завершается кодом 2, слайд с пустыми данными не ломается.
- Текст находки содержит `</script>`, `<img onerror>`, кириллицу, переводы строк. Ожидание: показывается как текст, страница не ломается.
- Узкий экран 390 px и широкий 1920 px, трекпад (много событий колёсика подряд). Ожидание: один слайд за жест, без горизонтальной прокрутки, телефон помещается.
- Нет интернета (шрифты не загрузились). Ожидание: читаемый вид на системных шрифтах.
- У прогона агента №4 меньше шагов, чем ожидалось, или один шаг без скриншота. Ожидание: слайд показывает то, что есть.

---

### Task 1: Сборщик данных

**Files:**
- Create: `scripts/build_deck.py` (только данные, без шаблона на этом шаге), `tests/test_deck_data.py`

**Interfaces:**
- Produces: `class DeckDataError(Exception)`; `load_deck_data(runs_dir: Path, run4: str, audit_a: str, audit_b: str) -> dict` с ключами `run4` (`model`, `steps: [{index, comment, action_text, note_type, image_uri}]`), `audits` (список из двух: `model`, `cli_model`, `total`, `by_class: {critical,debt,minor}`, `screens: [{label, image_uri, size: [w,h], findings: [{rule_id, score, klass, problem, fix, box|None}]}]`), `rules` (20 правил: `id, title, description, look_for`), `catalog_version`; `js_safe_json(data: dict) -> str` (JSON, безопасный для вставки в `<script>`); `image_uri(path: Path) -> str` (data URI png или jpeg по суффиксу, иначе `DeckDataError`).
- Consumes: `rb.report.load_run`, `rb.audit.store.load_audit`, `rb.heuristics.catalog.load_catalog`, `rb.imgsize.image_size`.

- [ ] **Step 1: Тесты** (на маленьких PNG в `tmp_path` и поддельных run/audit через `save_run` и `save_audit`): `test_loads_run4_steps_with_comments_and_images`, `test_audit_totals_match_findings` (total и by_class считаются из находок, не вписываются), `test_rules_has_20_with_titles`, `test_js_safe_json_escapes_script_end_and_line_separators` (строка с `</script>`, `<!--`, U+2028 после вставки в `<script>` и разбора JSON возвращается без потерь, а в тексте нет `</script`), `test_missing_runs_dir_raises_deck_data_error_in_russian`, `test_audit_dir_without_json_raises`, `test_image_uri_unknown_suffix_raises`, `test_screens_without_findings_kept`, `test_image_limit_caps_total_images_at_8` (общее число встроенных картинок не больше 8: шаги агента №4 и экраны аудита используют одни и те же файлы без повторов по содержимому).
- [ ] **Step 2: Запустить, ожидание FAIL.**
- [ ] **Step 3: Реализовать** названные функции. Картинки дедуплицируются по хэшу содержимого, общий лимит 8, шаги и экраны ссылаются на них по индексу (`image_uri` кладётся в словарь `images` на верхнем уровне, в шагах и экранах остаётся `image: <индекс>`; приведите интерфейс к этому виду и отразите в тестах).
- [ ] **Step 4: Тесты PASS. Commit** `git commit -m "feat: deck data builder"`

### Task 2: Каркас презентации, слайды 1 и 2

**Files:**
- Modify: `scripts/build_deck.py` (шаблон, `build_deck(runs_dir, run4, audit_a, audit_b, out: Path) -> Path`, командная строка `python scripts/build_deck.py [--runs runs] [--run4 NAME] [--audit-a NAME] [--audit-b NAME] [--out runs/deck/research-boost.html]` с значениями по умолчанию: прогон `2026-12-17_claude_12-09-13`, аудиты `2026-12-17_audit_claude_13-45-52` и `2026-12-17_audit_codex_13-47-27`), `tests/test_deck_build.py`

**Interfaces:**
- Consumes: Task 1 (`load_deck_data`, `js_safe_json`).
- Produces: HTML с 5 элементами `<section class="slide" data-slide="1..5">`, движок `window.deck = {go(n), next(), prev(), overview(on)}`, JSON данных в `<script type="application/json" id="deck-data">`; слайды 3 до 5 пока с заглушкой-заголовком.

- [ ] **Step 1: Тесты** (сборка на поддельных данных, проверка текста HTML и браузерная проверка Playwright Chromium на локальном файле): `test_has_exactly_5_slides`, `test_no_external_scripts_or_images` (нет `<script src`, нет `<img src="http`, единственный внешний адрес это fonts.googleapis.com и fonts.gstatic.com), `test_data_embedded_once_and_script_safe`, `test_keyboard_arrows_change_slide` (Playwright: нажатие → меняется `data-active`), `test_wheel_one_step_per_gesture` (много событий колёсика подряд дают один переход), `test_dots_and_overview_esc`, `test_no_horizontal_scroll_at_390_and_1920`, `test_slide1_shows_phone_with_boxes_appearing` (на слайде 1 после показа видны рамки с цифрами), `test_slide2_click_opens_detail_and_has_no_api_key_claims_missing` (три шага, по клику у шага появляется деталь с текстом про отсутствие ключей API и режим только чтение), `test_reduced_motion_disables_animation` (эмуляция `prefers-reduced-motion`).
- [ ] **Step 2: Запустить, ожидание FAIL.**
- [ ] **Step 3: Реализовать** шаблон и движок (CSS, JS в одном файле, без библиотек). Слайд 1: заголовок «Research Boost», одна фраза, телефон со скриншотом первого экрана аудита и рамками находок, которые появляются поочерёдно (по данным аудита, цвета и значки как в отчёте: рамка 3 px с ореолом, круглый значок 24 px), мягкое свечение, плавающие подписи находок. Слайд 2: три шага «Экран», «Модель по вашей подписке», «Отчёт» с анимированной линией и иллюстрациями встроенным SVG; по клику деталь (запускается официальная программа модели на вашем компьютере; без ключей API; модель не видит адрес и код страницы; режим только чтение; всё остаётся у вас).
- [ ] **Step 4: Тесты PASS. Настоящая сборка** `python scripts/build_deck.py`, снимки Chromium 1440 на 900 и 390 на 844 слайдов 1 и 2 в `/private/tmp/claude-501/s/222791922827/scratchpad/`, посмотреть их (Read) и довести вид, пока не будет «как у Apple»: много воздуха, крупный заголовок, одна мысль. **Commit** `git commit -m "feat: methodology deck skeleton and first slides"`

### Task 3: Слайды 3 и 4

**Files:**
- Modify: `scripts/build_deck.py`, `tests/test_deck_build.py`

**Interfaces:**
- Consumes: Task 2 (движок, данные `run4`, `audits`, `rules`).
- Produces: интерактивы слайдов 3 и 4 внутри существующих `<section>`.

- [ ] **Step 1: Тесты:** `test_slide3_stepper_changes_phone_and_comment` (стрелка внутри слайда или клик по миниатюре меняет изображение телефона и реплику модели, число миниатюр равно числу шагов данных), `test_slide3_handles_step_without_image` (шаг без скриншота показывает заглушку, не падает), `test_slide4_model_toggle_switches_findings_and_counters` (после переключения Claude и Codex счётчик равен total из данных этой модели), `test_slide4_class_filter_hides_other_classes`, `test_slide4_score_filter` (фильтр оценки 1 до 5 оставляет находки не ниже выбранной), `test_slide4_max_3_findings_per_card_with_part_label` (больше трёх находок разбиваются на части «часть 2 из K», нумерация сквозная), `test_slide4_rule_tooltip_shows_catalog_text` (наведение или фокус на метке правила показывает описание из каталога), `test_slide4_counters_animate_to_values_and_final_text_exact` (после анимации число равно данным; при reduced-motion сразу), `test_model_text_inserted_as_text_not_html` (находка с `<img onerror=...>` не создаёт элемент img).
- [ ] **Step 2: Запустить, ожидание FAIL.**
- [ ] **Step 3: Реализовать.** Слайд 3: большой телефон со скриншотом шага, рядом реплика модели (что нажала, что думает, тип заметки), плёнка миниатюр, ползунок. Слайд 4: телефон с рамками для текущей карточки, переключатель моделей, фильтры класса и оценки, три крупных счётчика по классам и общий, карточки находок по 3 с метками правил и шкалой из 5 сегментов, подсказки правил.
- [ ] **Step 4: Тесты PASS. Настоящая сборка и снимки** слайдов 3 и 4 (1440 на 900 и 390 на 844), просмотр и доводка. **Commit** `git commit -m "feat: deck slides for agents 4 and 2"`

### Task 4: Слайд 5, финальная доводка, проверка

**Files:**
- Modify: `scripts/build_deck.py`, `tests/test_deck_build.py`, `README.md` (две строки про сборку презентации)

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces: готовый файл `runs/deck/research-boost.html`.

- [ ] **Step 1: Тесты:** `test_slide5_has_limits_and_roadmap_items` (ограничения: кадры Figma задаются вручную; заставка с таймером не снимается; условия вендоров неоднозначны; у моделей разный объём находок; дорожная карта: Gemini, агенты №1 и №3, взгляд глазами ЦА, автоматический поиск кадров), `test_copy_button_copies_commands` (кнопка копирования кладёт в буфер три команды; в тесте подменить `navigator.clipboard`), `test_file_size_under_6mb_and_at_most_8_images`, `test_build_cli_missing_audit_exits_2_with_russian_message`, `test_file_opens_alone_in_empty_folder` (скопировать html в пустую папку, открыть, все изображения загружены).
- [ ] **Step 2: Запустить, ожидание FAIL.**
- [ ] **Step 3: Реализовать слайд 5** (честные ограничения и карта пути как лента из 4 карточек, три команды старта с кнопкой копирования: клон, установка, запуск аудита) и довести общий вид: переходы между слайдами, подсказка управления, общий вид по Esc. Прочитать итоговый текст всех слайдов и убрать всё, что похоже на рекламу или не подтверждено данными.
- [ ] **Step 4: Полная проверка:** весь набор тестов; сборка; снимки всех 5 слайдов в 1440 на 900, 1920 на 1080 и 390 на 844; нет горизонтальной прокрутки; файл открывается из пустой папки; посмотреть снимки и исправить найденное. **Commit** `git commit -m "feat: methodology deck final slide and polish"`
