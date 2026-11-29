from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path

import pytest

from weekly_diff import paths
from weekly_diff.config import ConfigError, load_config
from weekly_diff.dates import as_utc
from weekly_diff.schedule import is_due

FIX = Path(__file__).parent / 'fixtures'
CFG = load_config(FIX / 'config.yaml')


def at(value: str) -> datetime:
    return datetime.fromisoformat(value)


def publish(tmp_path: Path, issue_id: str, published_at: str) -> None:
    row = json.loads((FIX / 'issues/legacy-2026-42.json').read_text())
    row['id'], row['published_at'] = issue_id, as_utc(at(published_at)).isoformat()
    (tmp_path / f'{issue_id}.json').write_text(json.dumps(row))


@pytest.fixture(autouse=True)
def issues(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, 'ISSUES', tmp_path)


@pytest.mark.parametrize(('slot', 'now', 'due'), [
    ('weekly', '2026-11-30T06:59:00+11:00', False), ('weekly', '2026-11-30T07:00:00+11:00', True),
    ('weekly', '2026-11-30T12:27:00+11:00', True), ('weekly', '2026-12-01T03:00:00+11:00', True),
    ('weekly', '2026-12-02T00:00:00+11:00', False), ('weekly', '2026-11-29T23:00:00+11:00', False),
    ('weekly', '2027-07-05T07:30:00+10:00', True), ('preview', '2026-11-27T16:59:00+11:00', False),
    ('preview', '2026-11-27T17:00:00+11:00', True), ('preview', '2026-11-28T05:35:00+11:00', True),
    ('preview', '2026-11-29T01:00:00+11:00', False)])
def test_slot(slot: str, now: str, due: bool) -> None:
    assert is_due(CFG, slot, '2026-48', at(now)) is due


def test_second_attempt_never_publishes_again(tmp_path: Path) -> None:
    publish(tmp_path, '2026-48', '2026-11-30T07:05:00+11:00')
    for now in ('2026-11-30T09:00:00+11:00', '2026-12-01T09:00:00+11:00'):
        assert not is_due(CFG, 'weekly', '2026-48', at(now))


def test_midweek_test_build_does_not_block_monday(tmp_path: Path) -> None:
    publish(tmp_path, '2026-48', '2026-11-27T20:00:00+11:00')
    assert is_due(CFG, 'weekly', '2026-48', at('2026-11-30T08:00:00+11:00'))


def test_paused() -> None:
    assert not is_due(replace(CFG, paused=True), 'weekly', '2026-48', at('2026-11-30T08:00:00+11:00'))


@pytest.mark.parametrize(('delay', 'expected'), [(0, '08:17'), (1.9, '08:11'), (3.0, '07:17'), (4.45, '08:44'), (7, '11:17')])
def test_whatever_the_delay_exactly_one_attempt_publishes(tmp_path: Path, delay: float, expected: str) -> None:
    from datetime import timedelta
    ran = []
    for hour in (17, 19, 21, 23):
        now = at(f'2026-11-29T{hour}:17:00+00:00') + timedelta(hours=delay)
        if is_due(CFG, 'weekly', '2026-48', now):
            ran.append(now.astimezone(at('2026-11-30T00:00:00+11:00').tzinfo).strftime('%H:%M'))
            publish(tmp_path, '2026-48', now.isoformat())
    assert ran == [expected]


@pytest.mark.parametrize('hour', [-1, 24])
def test_hours_validated(tmp_path: Path, hour: int) -> None:
    path = tmp_path / 'config.yaml'
    path.write_text((FIX / 'config.yaml').read_text() + f'\nschedule: {{weekly_earliest_hour: {hour}}}\n')
    with pytest.raises(ConfigError, match='schedule.weekly_earliest_hour'):
        load_config(path)
