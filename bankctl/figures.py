"""Draw results/figures/ from results/seeds.csv: the ten data sets together.  python -m bankctl.figures"""
from __future__ import annotations

import csv
from html import escape

from .__main__ import RESULTS

LABELS = {
    "negative_amount": "Withdrawal stored as a negative amount",
    "orphan_account": "Account number that does not exist",
    "bad_birth_date": "Empty or impossible birth date",
    "duplicate": "Transaction sent twice",
    "swapped_date": "Day and month swapped",
    "scale": "Decimal point lost (amount x 100)",
    "(none) wrong_account": "Another customer's account number",
}
THEMES = {   # surface, text, quieter text, found, missed: both pairs checked for colour-blind readers on their own background
    "light": ("#ffffff", "#191919", "#666666", "#257de0", "#f47230"),
    "dark": ("#0d1117", "#efefef", "#9c9c9c", "#338ced", "#e76624"),
}
WIDTH, LEFT, BAR, ROW, TOP = 880, 300, 330, 34, 92
FOUND_X, FALSE_X = LEFT + BAR + 104, WIDTH - 24


def bar(x: float, y: float, width: float, colour: str, round_left: bool, round_right: bool) -> str:
    h, r = 16, 4
    a, b = (r if round_left else 0), (r if round_right else 0)
    return (f'<path fill="{colour}" d="M{x + a:.1f},{y}h{width - a - b:.1f}q{b},0 {b},{b}v{h - 2 * b}q0,{b} {-b},{b}'
            f'h{-(width - a - b):.1f}q{-a},0 {-a},{-a}v{-(h - 2 * a)}q0,{-a} {a},{-a}z"/>')


def detection(rows: dict[str, dict[str, int]], theme: str) -> str:
    surface, ink, quiet, found, missed = THEMES[theme]
    height = TOP + ROW * len(LABELS) + 14
    text = lambda x, y, s, colour=ink, anchor="start", size=14, weight=400: (
        f'<text x="{x}" y="{y}" fill="{colour}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}">{escape(s)}</text>')
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img" '
        f'aria-labelledby="t d" font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">',
        '<title id="t">Share of the planted errors that each check found</title>',
        '<desc id="d">' + escape("; ".join(f"{LABELS[k]}: {rows[k]['correct']:,} of {rows[k]['planted']:,}" for k in LABELS)) + "</desc>",
        f'<rect width="{WIDTH}" height="{height}" fill="{surface}"/>',
        text(24, 32, "Six kinds of error show up in the data. The seventh looks normal.", size=18, weight=600),
        f'<rect x="{LEFT}" y="57" width="12" height="12" rx="3" fill="{found}"/>', text(LEFT + 18, 68, "found", quiet, size=13),
        f'<rect x="{LEFT + 74}" y="57" width="12" height="12" rx="3" fill="{missed}"/>', text(LEFT + 92, 68, "missed", quiet, size=13),
        text(FOUND_X, 68, "found", quiet, "end", 13), text(FALSE_X, 68, "false alarms", quiet, "end", 13),
    ]
    for i, (key, label) in enumerate(LABELS.items()):
        r, y = rows[key], TOP + ROW * i
        planted, right, wrong = r["planted"], r["correct"], r["flagged"] - r["correct"]
        out.append(text(24, y + 13, label))
        whole = right in (0, planted)
        split = BAR * right / planted
        if right:
            out.append(bar(LEFT, y, split if whole else split - 1, found, True, whole))
        if right < planted:
            out.append(bar(LEFT if whole else LEFT + split + 1, y, BAR - (0 if whole else split + 1), missed, whole, True))
        out.append(text(FOUND_X, y + 13, f"{right:,} of {planted:,}", anchor="end"))
        out.append(text(FALSE_X, y + 13, f"{wrong:,}" if r["flagged"] else "no check", anchor="end"))
    return "\n".join(out + ["</svg>"]) + "\n"


def main() -> None:
    rows: dict[str, dict[str, int]] = {}
    with open(RESULTS / "seeds.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            total = rows.setdefault(r["check"], {"planted": 0, "flagged": 0, "correct": 0})
            for k in total:
                total[k] += int(r[k])
    (RESULTS / "figures").mkdir(exist_ok=True)
    for theme in THEMES:
        (RESULTS / "figures" / f"detection-{theme}.svg").write_text(detection(rows, theme), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
