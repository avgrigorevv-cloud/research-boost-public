import re

from rb.types import Candidate, StepRecord

_ADDRESS = re.compile(r"(?:https?|file)://\S+")


def _describe(step: StepRecord) -> str:
    a = step.action
    if step.status == "error" and a.type == "stop":
        return "no valid action (error)"
    parts = [a.type]
    if a.target:
        parts.append(a.target)
    if a.text:
        parts.append(f'"{a.text}"')
    desc = " ".join(parts)
    if step.status == "error":
        desc += f" (не удалось выполнить: {_ADDRESS.sub('<адрес>', step.error or '')})"
    if step.status == "no_reaction":
        desc += " (the screen did not change)"
    return desc


def build_prompt(
    persona: str,
    goal: str,
    history: list[StepRecord],
    candidates: list[Candidate],
    mode: str = "html",
    viewport: tuple[int, int] | None = None,
) -> str:
    lines = [
        f"You are this person: {persona}",
        f"Your goal: {goal}",
        "",
        "Behave like this user would. You are a regular person using the product, "
        "not a QA engineer or a developer. React to what you see on the screenshot: "
        "what is clear, what confuses you, what annoys you or pleases you.",
        "",
        "Previous steps:",
    ]
    if history:
        for s in history:
            lines.append(f'{s.index}. {_describe(s)}. You said: "{s.comment}"')
    else:
        lines.append("(none yet, this is the first screen)")
    if mode == "figma":
        lines += _figma_actions(viewport or (430, 932))
    else:
        lines += _html_actions(candidates)
    lines += [
        "Use note_type good for something that works well, warning for a problem, note otherwise.",
    ]
    return "\n".join(lines)


def _html_actions(candidates: list[Candidate]) -> list[str]:
    lines = ["", "Clickable elements you can see:"]
    if candidates:
        lines += [f"{c.id}: {c.label} ({c.kind})" for c in candidates]
    else:
        lines.append("There are no clickable elements you can see on this screen.")
    return lines + [
        "",
        "Allowed actions:",
        "open: go to the start page again.",
        "click: press an element from the list above; put its id in target.",
        "click_text: press something you see on the screenshot but not in the list; put the visible text in text.",
        "scroll: scroll down one screen to see more.",
        "back: go back to the previous screen.",
        "type: enter text into an input from the list; put its id in target and the words in text.",
        "stop: finish when you reached the goal or gave up.",
        "",
        "Answer with JSON only, no other text, in this shape:",
        '{"action": "click", "target": "c1", "text": null, '
        '"comment": "what you think as this user, one or two sentences", '
        '"note_type": "good | warning | note"}',
    ]


def _figma_actions(viewport: tuple[int, int]) -> list[str]:
    w, h = viewport
    return [
        "",
        "This screen is a picture of a prototype. There is no list of elements: "
        "you press things by pointing at them on the screenshot.",
        f"The screenshot is {w} pixels wide and {h} pixels high. "
        "x is counted from the left edge, y from the top edge.",
        "",
        "Allowed actions:",
        "open: go to the start screen again.",
        'click: press a point on the screenshot; leave target null and put the pixel coordinates '
        'in text as "x,y" (for example "215,430"). Aim for the center of the thing you want to press.',
        "scroll: scroll down one screen to see more.",
        "back: go back to the previous screen.",
        "type: type words on the keyboard into the field you pressed before; put the words in text.",
        "stop: finish when you reached the goal or gave up.",
        "",
        "Answer with JSON only, no other text, in this shape:",
        '{"action": "click", "target": null, "text": "215,430", '
        '"comment": "what you think as this user, one or two sentences", '
        '"note_type": "good | warning | note"}',
    ]
