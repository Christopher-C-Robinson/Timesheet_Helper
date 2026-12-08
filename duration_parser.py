"""Shared parsing for legacy time ranges and submitted source-hour totals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Optional, Tuple


# One time range such as 8-9, 12:45-5, or 10:30-11:30 (12-hour clock).
TIME_RANGE = r"\d{1,2}(?::\d{1,2})?-\d{1,2}(?::\d{1,2})?"
# Separators accepted between ranges: comma, semicolon, period, ampersand,
# "and", or plain whitespace, with any amount of surrounding space.
RANGE_SEP = r"(?:\s*[,;&.]\s*(?:and\s+)?|\s+(?:and\s+)?)"
# The time-range list at the end of a task line, plus the separators and
# whitespace around it. The lookbehind keeps it from starting inside a title
# token such as 39305-39309, 2610.0.0, or Check-In.
TRAILING_RANGES = re.compile(
    r"[\s,;]*(?<![\w:.\-])(" + TIME_RANGE + r"(?:" + RANGE_SEP + TIME_RANGE + r")*)[\s,;.]*$"
)
TIME_RANGE_PATTERN = re.compile(r"(\b\d{1,2})(:\d{1,2})?-(\d{1,2})(:\d{1,2})?\b")
SUBMITTED_HOURS_PATTERN = re.compile(
    r"\s[-\u2013\u2014]\s*(\d+(?:\.\d+)?)\s*(?:hrs?|hours?)\s*$",
    re.IGNORECASE,
)
WORK_ITEM_REFERENCE_PATTERN = re.compile(
    r"\b(?:QA\s+)?(?:Task|Bug|Defect|User\s+Story|Pull\s+Request|PR)\s*#?\s*(\d+)\b"
    r"|(?<![\w#])#(\d+)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedDuration:
    hours: float
    source: Literal["submitted-total", "time-ranges"]
    task_text: str


def duration_from_time_ranges(text: str) -> timedelta:
    total = timedelta()
    for match in TIME_RANGE_PATTERN.finditer(text):
        start = datetime(2000, 1, 1, int(match.group(1)), int(match.group(2)[1:]) if match.group(2) else 0)
        end = datetime(2000, 1, 1, int(match.group(3)), int(match.group(4)[1:]) if match.group(4) else 0)
        if end < start:
            end += timedelta(hours=12)
        total += end - start
    return total


def split_task_line(line: str) -> Tuple[str, str]:
    """
    Split a task line into (title, ranges_text).

    Only the trailing time-range list and its separators are removed, so
    commas and numbers inside the title are kept as typed. Mirrors
    splitTaskLine in docs/index.html.
    """
    m = TRAILING_RANGES.search(line)
    if m:
        return line[: m.start()].rstrip(), m.group(1)
    if TIME_RANGE_PATTERN.search(line):
        # Fallback for ranges that are not at the end of the line.
        title = re.sub(r"\b" + TIME_RANGE + r"\b(?:\s*[,;.])?", "", line)
        title = re.sub(r"[ \t]{2,}", " ", title)
        title = re.sub(r"[\s,;]+$", "", title)
        return title, line
    return line, ""


def strip_time_ranges(text: str) -> str:
    return split_task_line(text)[0].strip()


def strip_duration_annotations(text: str) -> str:
    submitted_match = SUBMITTED_HOURS_PATTERN.search(text)
    if submitted_match:
        text = text[: submitted_match.start()]
    return strip_time_ranges(text)


def parse_duration(text: str) -> Optional[ParsedDuration]:
    submitted_match = SUBMITTED_HOURS_PATTERN.search(text)
    if submitted_match:
        return ParsedDuration(
            hours=float(submitted_match.group(1)),
            source="submitted-total",
            task_text=strip_time_ranges(text[: submitted_match.start()]),
        )
    title, ranges = split_task_line(text)
    if not TIME_RANGE_PATTERN.search(ranges):
        return None
    duration = duration_from_time_ranges(ranges)
    return ParsedDuration(
        hours=duration.total_seconds() / 3600,
        source="time-ranges",
        task_text=title.strip(),
    )


def referenced_work_item_ids(text: str) -> Tuple[str, ...]:
    ids = (labeled or unlabeled for labeled, unlabeled in WORK_ITEM_REFERENCE_PATTERN.findall(text))
    return tuple(dict.fromkeys(ids))
