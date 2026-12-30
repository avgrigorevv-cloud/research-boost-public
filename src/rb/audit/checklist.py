"""Checklist audit: the model gives a verdict for every rule of the catalog, in catalog order.

Compared with the free search prompt (v1) this removes most of the run-to-run variance:
every rule is considered on every screen, each issue goes to one primary rule, the score
follows fixed anchors and the class is derived from the score, not chosen by the model.
"""

import jsonschema

from rb.audit.schema import AuditResponseError, _valid_box
from rb.audit.types import Finding
from rb.heuristics.catalog import load_catalog
from rb.schema import ResponseError, _first_object

PROMPT_VERSION = "checklist-1"

_BOX = {
    "type": ["object", "null"],
    "properties": {k: {"type": "number"} for k in ("x", "y", "w", "h")},
    "required": ["x", "y", "w", "h"],
}

CHECKLIST_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rule_id": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["issue", "ok"]},
                    "score": {"type": ["integer", "null"], "minimum": 1, "maximum": 5},
                    "element": {"type": ["string", "null"]},
                    "problem": {"type": ["string", "null"]},
                    "fix": {"type": ["string", "null"]},
                    "box": _BOX,
                },
                "required": ["rule_id", "verdict"],
            },
        },
    },
    "required": ["verdicts"],
}

# Which rule owns a kind of problem. One problem goes to one rule only.
PRIMARY_RULES = """\
- Мелкая кнопка, иконка или область нажатия; главное действие далеко от места внимания: Y2.
- Мелкий или бледный текст, низкий контраст, лишний текст и декор, перегруженный блок: N8.
- Главное действие не выделяется, или выделено слишком много сразу; яркий элемент отвлекает от задачи: Y9.
- Непонятное слово, жаргон, канцелярит, ошибка в склонении, неестественный порядок: N2.
- Элементы с одной ролью выглядят по-разному, или ссылка не отличается от текста: Y7.
- Расположение или поведение не как в привычных сервисах и на платформе: Y4.
- Разные слова или разный вид для одного и того же действия в разных местах экрана: N4.
- Не видно, где пользователь, что выбрано, что произошло, сколько шагов осталось: N1.
- Нужные данные или варианты не видны и их надо помнить или искать: N6.
- Нет объяснения, откуда цифра, метка или условие; нет подсказки или справки: N10.
- Нет кнопки назад, отмены или закрытия; нельзя выйти без потери данных: N3.
- Нет подсказки формата, ограничений поля, подтверждения опасного действия: N5.
- Плохой текст ошибки или нет пути исправления: N9.
- Нет поиска, фильтров, быстрых действий там, где они нужны: N7.
- Слишком много равноправных вариантов выбора: Y3.
- Связанные элементы не объединены фоном или рамкой, границы блоков не видны: Y5.
- Отступы путают, что к чему относится: Y6.
- Длинный список или меню без разбивки на группы: Y8.
- Поле придирается к формату ввода: Y10.
- Приятный вид скрывает реальную трудность: Y1."""

SCORES = """\
1: косметика. Заметит только дизайнер, на задачу не влияет.
2: лёгкое неудобство. Пользователь заметит, но справится без задержки.
3: заметная заминка. Часть пользователей задумается или ошибётся, но справится сама.
4: серьёзная помеха. Многие ошибутся или потратят много сил, есть риск бросить шаг.
5: блокирует задачу. Сделать шаг нельзя, или результат будет неверным без возможности исправить."""

_HEAD = """Ты проводишь эвристическую оценку интерфейса по чек-листу. Перед тобой скриншот экрана: {label}. Размер картинки {w}x{h} пикселей.

Пройди по всем правилам ниже строго по порядку и для каждого вынеси вердикт. Судить можно только о том, что видно на скриншоте. Не придумывай проблем.

Правила:

{rules}

Как выносить вердикт:
- "issue": на экране есть конкретный видимый элемент, который нарушает это правило. Назови его.
- "ok": такого элемента нет, правило к экрану не относится, или для суждения не хватает того, что видно.

Каждая проблема относится к одному главному правилу. Не записывай один и тот же элемент под несколько правил. Главное правило выбирай по этой таблице:
{primary}

Оценка "score" по этой шкале (5 самое тяжёлое):
{scores}

Для каждого правила верни объект:
- "rule_id": идентификатор правила.
- "verdict": "issue" или "ok".
- "score": целое число от 1 до 5 для "issue", null для "ok".
- "element": название элемента так, как оно написано на экране, в кавычках «», или короткое описание, если текста нет. null для "ok".
- "problem": одно предложение, что не так с этим элементом. null для "ok".
- "fix": одно предложение в повелительном наклонении, что сделать. null для "ok".
- "box": рамка {{"x": 0, "y": 0, "w": 0, "h": 0}} в пикселях картинки {w}x{h}. Рамка плотно охватывает один этот элемент. Если проблема в группе элементов, охвати самый маленький блок, где лежит вся группа. Если элемента не хватает, обведи место, где он должен быть. null для "ok".

Если правило нарушено в нескольких местах, выбери самое серьёзное. Пиши кратко и по делу, на русском.

Верни ровно {n} объектов, по одному на каждое правило, в том же порядке, что в списке: {ids}.

Ответь только JSON-объектом без пояснений и без текста вокруг:
{{"verdicts": [{{"rule_id": "N1", "verdict": "issue", "score": 3, "element": "«Далее»", "problem": "...", "fix": "...", "box": {{"x": 10, "y": 20, "w": 100, "h": 40}}}}, {{"rule_id": "N2", "verdict": "ok", "score": null, "element": null, "problem": null, "fix": null, "box": null}}]}}
"""


def build_checklist_prompt(screen_label: str, size: tuple[int, int]) -> str:
    catalog = load_catalog()
    rules = "\n\n".join(
        f"{r.id}. {r.title}\n{r.description}\nНа что смотреть: {r.look_for}" for r in catalog)
    w, h = size
    return _HEAD.format(label=" ".join(screen_label.split())[:80], w=w, h=h, rules=rules,
                        primary=PRIMARY_RULES, scores=SCORES, n=len(catalog),
                        ids=", ".join(r.id for r in catalog))


def class_for(score: int) -> str:
    if score >= 5:
        return "critical"
    if score >= 3:
        return "debt"
    return "minor"


def parse_checklist(raw: str, size: tuple[int, int]) -> list[Finding]:
    try:
        obj = _first_object(raw)
    except ResponseError as e:
        raise AuditResponseError("В ответе модели нет JSON") from e
    try:
        jsonschema.validate(obj, CHECKLIST_SCHEMA)
    except jsonschema.ValidationError as e:
        raise AuditResponseError(e.message) from e
    order = [r.id for r in load_catalog()]
    seen: dict[str, dict] = {}
    for v in obj["verdicts"]:
        if v["rule_id"] not in order:
            raise AuditResponseError(f"Неизвестное правило: {v['rule_id']}")
        seen.setdefault(v["rule_id"], v)
    missing = [r for r in order if r not in seen]
    if missing:
        raise AuditResponseError("Нет вердикта по правилам: " + ", ".join(missing))
    out = []
    for rid in order:
        v = seen[rid]
        if v["verdict"] != "issue":
            continue
        if v.get("score") is None or not (v.get("problem") or "").strip():
            raise AuditResponseError(f"У нарушения {rid} нет оценки или описания")
        score = int(v["score"])
        out.append(Finding(rid, score, class_for(score), v["problem"].strip(), (v.get("fix") or "").strip(),
                           _valid_box(v.get("box"), size), (v.get("element") or "").strip() or None))
    return out


# --- checklist-2: a yes/no test per rule and up to MAX_PER_RULE elements per rule ---

PROMPT_VERSION_2 = "checklist-2"
MAX_PER_RULE = 3

# "issue" when the test is true for a visible element. Ambiguous cases name the one rule they belong to.
RULE_TESTS = {
    "N1": "выбранный вариант не отмечен; не видно, на каком шаге пользователь или что действие сработало; "
          "значок статуса без подписи (что значит галочка, точка, цвет).",
    "N2": "подпись с жаргоном, внутренним термином, канцеляритом или ошибкой согласования (например «минут(ы)»); "
          "название экрана или раздела не совпадает с тем, что на нём.",
    "N3": "экран внутри сценария (не главный экран с таб-баром) без видимой стрелки назад, крестика или «Отмена».",
    "N4": "одно и то же действие или понятие на экране названо или оформлено по-разному; карточка или блок "
          "выбивается из общей сетки и стиля соседних.",
    "N5": "поле ввода без подсказки формата; оплата, удаление или отправка без сводки того, что произойдёт; "
          "важная настройка по умолчанию выключена так, что легко ошибиться.",
    "N6": "нужные для решения данные не видны на экране (дата, цена, специальность, адрес); иконка-кнопка без подписи, "
          "и непонятно, что она делает; ряд или список обрезан без признака прокрутки.",
    "N7": "список больше 5 однотипных вариантов (врачи, клиники, товары) без поиска, сортировки или фильтров.",
    "N8": "мелкий или бледный текст с низким контрастом; блок перегружен второстепенными деталями.",
    "N9": "на экране есть сообщение об ошибке, и оно не говорит, что случилось и что делать. Если ошибки нет, ok.",
    "N10": "цифра, процент, метка или условие без объяснения, откуда они и что значат, и рядом нет подсказки.",
    "Y1": "крупный красивый элемент можно принять за элемент управления, или оформление скрывает трудность.",
    "Y2": "элемент, на который нажимают, меньше {tap} px по короткой стороне на этой картинке; "
          "главная кнопка стоит далеко от места, где пользователь смотрит и действует.",
    "Y3": "в одном выборе больше 7 равноправных вариантов, и основной не выделен.",
    "Y4": "элемент стоит или ведёт себя не так, как в популярных приложениях (назад вверху слева, таб-бар внизу, "
          "поиск вверху, главная кнопка внизу экрана).",
    "Y5": "связанные элементы не объединены общим фоном или рамкой, или границы между разными блоками не видны.",
    "Y6": "подпись стоит ближе к чужому элементу, чем к своему, и из-за отступов неясно, что к чему относится.",
    "Y7": "элементы с одной ролью выглядят по-разному, или элементы с разной ролью (метка и кнопка, текст и ссылка) "
          "выглядят одинаково.",
    "Y8": "список или меню больше 7 пунктов без разбивки на группы.",
    "Y9": "нет одного главного действия, выделенного сильнее всех, или ярче всех выделено второстепенное, "
          "или яркий элемент отвлекает от задачи.",
    "Y10": "поле ввода требует строгий формат (телефон, дата, адрес). Если полей ввода нет, ok.",
}

_ISSUE = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 5},
        "element": {"type": "string"},
        "problem": {"type": "string"},
        "fix": {"type": "string"},
        "box": _BOX,
    },
    "required": ["score", "element", "problem", "fix"],
}

CHECKLIST2_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rule_id": {"type": "string"},
                    "verdict": {"type": "string", "enum": ["issue", "ok"]},
                    "issues": {"type": "array", "items": _ISSUE},
                },
                "required": ["rule_id", "verdict", "issues"],
            },
        },
    },
    "required": ["verdicts"],
}

_HEAD2 = """Ты проводишь эвристическую оценку интерфейса по чек-листу. Перед тобой скриншот экрана: {label}. Размер картинки {w}x{h} пикселей.

Пройди по всем правилам строго по порядку. Для каждого правила примени его проверку к каждому видимому элементу экрана. Судить можно только о том, что видно на скриншоте. Не придумывай проблем.

Правила и проверки:

{rules}

Вердикт:
- "issue", если проверка правила верна хотя бы для одного видимого элемента.
- "ok", если ни один элемент не подходит под проверку.

Одна проблема относится к одному правилу: к тому, чья проверка описывает её точнее. Не записывай одну и ту же проблему одного элемента под несколько правил. Разные проблемы одного элемента можно записать под разные правила.

Для "issue" перечисли в "issues" каждый элемент, для которого проверка верна, но не больше {max_per} самых серьёзных, по порядку сверху вниз по экрану. Для "ok" список "issues" пустой.

Оценка "score" по этой шкале (5 самое тяжёлое):
{scores}

Поля каждой проблемы:
- "score": целое число от 1 до 5 по шкале выше.
- "element": название элемента так, как оно написано на экране, в кавычках «», или короткое описание, если текста нет.
- "problem": одно предложение: что не так с этим элементом.
- "fix": одно предложение в повелительном наклонении: что сделать.
- "box": рамка {{"x": 0, "y": 0, "w": 0, "h": 0}} в пикселях картинки {w}x{h}. {box_rule}

Пиши кратко, по делу, на русском.

Верни ровно {n} вердиктов, по одному на каждое правило, в порядке: {ids}.

Ответь только JSON-объектом без пояснений и без текста вокруг:
{{"verdicts": [{{"rule_id": "N1", "verdict": "issue", "issues": [{{"score": 3, "element": "«Далее»", "problem": "...", "fix": "...", "box": {{"x": 10, "y": 20, "w": 100, "h": 40}}}}]}}, {{"rule_id": "N2", "verdict": "ok", "issues": []}}]}}
"""


BOX_RULE_2 = ("Рамка плотно охватывает один этот элемент. Если проблема в группе элементов, охвати самый маленький "
              "блок, где лежит вся группа. Если элемента не хватает, обведи место, где он должен быть.")

# checklist-3: smaller boxes and a looser N7 test (checklist-2 never reported N7)
PROMPT_VERSION_3 = "checklist-3"
BOX_RULE_3 = ("Рамка плотно охватывает самый маленький элемент, в котором видна проблема: подпись, кнопку, иконку, "
              "строку или поле, а не всю карточку или экран. Целый блок обводи, только если проблема в блоке целиком "
              "(перегружен, выбивается из сетки, не отделён от соседних). Если элемента не хватает, обведи место, "
              "где он должен быть.")
RULE_TESTS_3 = {
    **RULE_TESTS,
    "N7": "в длинном списке или каталоге нет фильтров по важным для выбора признакам (дата, цена, расстояние) "
          "или сортировки; для частого действия нет быстрого пути.",
}


# checklist-4: checklist-3 + one finding per repeated problem, boxed on its first instance from the top
PROMPT_VERSION_4 = "checklist-4"
BOX_RULE_4 = BOX_RULE_3 + (" Если одна и та же проблема повторяется в нескольких одинаковых элементах (например, в каждой "
                           "карточке списка), запиши её один раз и обведи первый такой элемент сверху.")


# checklist-5: checklist-4 + narrower N6 and Y9 tests that say which element to box (most box misses were there)
PROMPT_VERSION_5 = "checklist-5"
RULE_TESTS_5 = {
    **RULE_TESTS_3,
    "N6": "иконка-кнопка без подписи, и непонятно, что она делает (такая иконка относится только к N6); ряд или "
          "список обрезан без признака прокрутки; в карточках выбора нет данных, нужных для решения (цена, дата, "
          "специальность, адрес): это одна проблема на все такие карточки, обведи первую карточку сверху.",
    "Y9": "самый заметный по цвету и размеру элемент экрана не является главным действием: обведи этот самый "
          "заметный элемент; или главного действия на экране нет совсем: обведи место, где оно должно быть.",
}


def tap_px(width: int) -> int:
    """About 44 pt for a phone screenshot (430 px wide at 1x), 24 px for wider screens."""
    return round(width * 44 / 430) if width <= 600 else 24


def build_checklist2_prompt(screen_label: str, size: tuple[int, int], tests: dict = RULE_TESTS,
                            box_rule: str = BOX_RULE_2, scores: str = SCORES) -> str:
    catalog = load_catalog()
    w, h = size
    rules = "\n\n".join(
        f"{r.id}. {r.title}\n{r.description}\nПроверка: issue, если {tests[r.id].format(tap=tap_px(w))}"
        for r in catalog)
    return _HEAD2.format(label=" ".join(screen_label.split())[:80], w=w, h=h, rules=rules,
                         scores=scores, max_per=MAX_PER_RULE, n=len(catalog),
                         ids=", ".join(r.id for r in catalog), box_rule=box_rule)


def build_checklist3_prompt(screen_label: str, size: tuple[int, int]) -> str:
    return build_checklist2_prompt(screen_label, size, RULE_TESTS_3, BOX_RULE_3)


def build_checklist5_prompt(screen_label: str, size: tuple[int, int]) -> str:
    return build_checklist2_prompt(screen_label, size, RULE_TESTS_5, BOX_RULE_4)


# checklist-6: checklist-4 + cosmetic remarks (score 1) are not reported, a doubtful case is "ok"
PROMPT_VERSION_6 = "checklist-6"
SCORES_6 = SCORES.replace("1: косметика. Заметит только дизайнер, на задачу не влияет.",
                          "1: косметика. Заметит только дизайнер, на задачу не влияет. Такое не записывай: для этого правила ставь ok.") \
    + "\nЕсли сомневаешься между issue и ok, ставь ok. В отчёт попадают только проблемы с оценкой от 2."


def build_checklist6_prompt(screen_label: str, size: tuple[int, int]) -> str:
    return build_checklist2_prompt(screen_label, size, RULE_TESTS_3, BOX_RULE_4, SCORES_6)


def build_checklist4_prompt(screen_label: str, size: tuple[int, int]) -> str:
    return build_checklist2_prompt(screen_label, size, RULE_TESTS_3, BOX_RULE_4)


def parse_checklist2(raw: str, size: tuple[int, int]) -> list[Finding]:
    try:
        obj = _first_object(raw)
    except ResponseError as e:
        raise AuditResponseError("В ответе модели нет JSON") from e
    try:
        jsonschema.validate(obj, CHECKLIST2_SCHEMA)
    except jsonschema.ValidationError as e:
        raise AuditResponseError(e.message) from e
    order = [r.id for r in load_catalog()]
    seen: dict[str, dict] = {}
    for v in obj["verdicts"]:
        if v["rule_id"] not in order:
            raise AuditResponseError(f"Неизвестное правило: {v['rule_id']}")
        seen.setdefault(v["rule_id"], v)
    missing = [r for r in order if r not in seen]
    if missing:
        raise AuditResponseError("Нет вердикта по правилам: " + ", ".join(missing))
    out = []
    for rid in order:
        v = seen[rid]
        if v["verdict"] != "issue":
            continue
        for i in v["issues"][:MAX_PER_RULE]:
            score = int(i["score"])
            out.append(Finding(rid, score, class_for(score), i["problem"].strip(), i["fix"].strip(),
                               _valid_box(i.get("box"), size), i["element"].strip() or None))
    return out
