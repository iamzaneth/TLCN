"""Local calendar-window bounds shared by historical presentation."""
from datetime import timedelta


def calendar_window(anchor, months=12):
    last = anchor.replace(day=1)
    end = (last.replace(day=28) + timedelta(days=4)).replace(day=1)
    index = last.year * 12 + last.month - months
    start = last.replace(year=index // 12, month=index % 12 + 1)
    return start, end
