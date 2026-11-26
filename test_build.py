from build import parse_calendar, streaks


def day(i, date, n, lvl):
    tip = "No" if n == 0 else str(n)
    return (f'<td data-date="{date}" id="contribution-day-component-{i}" data-level="{lvl}"></td>'
            f'<tool-tip for="contribution-day-component-{i}" popover="manual">{tip} contributions on x.</tool-tip>')


html = "".join(day(i, f"2026-01-0{i + 1}", n, 1 if n else 0) for i, n in enumerate([3, 1, 0, 2, 1, 4, 0]))
days = parse_calendar(html)
assert [n for _, n, _ in days] == [3, 1, 0, 2, 1, 4, 0], days
assert streaks(days) == (3, 3), streaks(days)          # empty "today" does not break the current streak
assert streaks(days[:4]) == (1, 2), streaks(days[:4])  # a zero before today does
assert streaks(days[:3] + days[6:]) == (0, 2)          # two empty days in a row: streak is over
print("ok")
