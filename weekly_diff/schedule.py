"""Decide whether a scheduled run should do its work or leave it to another attempt."""
from datetime import datetime, time, timedelta
import json
from zoneinfo import ZoneInfo

from weekly_diff import paths
from weekly_diff.config import Config
from weekly_diff.dates import as_utc
from weekly_diff.models import Issue

SLOT_DAYS = {'weekly': 0, 'preview': 4}  # Monday, Friday


def is_due(cfg: Config, slot: str, issue_id: str, now: datetime) -> bool:
    """True inside the slot (its day from the earliest hour, and the day after) if not done yet."""
    if cfg.paused:
        return False
    hour = cfg.schedule.weekly_earliest_hour if slot == 'weekly' else cfg.schedule.preview_earliest_hour
    local = as_utc(now).astimezone(ZoneInfo(cfg.site.timezone))
    late = (local.weekday() - SLOT_DAYS[slot]) % 7
    if late > 1 or (late == 0 and local.hour < hour):
        return False
    return slot != 'weekly' or not _published(issue_id, local, late)


def _published(issue_id: str, local: datetime, late: int) -> bool:
    """A mid-week test build of the same issue does not count as the Monday edition."""
    path = paths.ISSUES / f'{issue_id}.json'
    if not path.is_file():
        return False
    issue = Issue.from_dict(json.loads(path.read_text(encoding='utf-8')))
    monday = datetime.combine(local.date() - timedelta(days=late), time(), local.tzinfo)
    return issue.published_at >= monday
