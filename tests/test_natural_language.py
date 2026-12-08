from datetime import date

import pytest

from desktop_calendar.core.natural_language import parse_natural_schedule


@pytest.mark.parametrize(
    ("text", "expected_date", "expected_time", "expected_repeat", "expected_reminder", "title"),
    [
        ("明天下午3点 设计评审 提前10分钟提醒", date(2025, 1, 2), "15:00", "none", 10, "设计评审"),
        ("下周三晚上8点 读书会", date(2025, 1, 8), "20:00", "none", 0, "读书会"),
        ("每周一上午9点 团队例会", date(2025, 1, 6), "09:00", "weekly", 0, "团队例会"),
        ("每月15日 账单检查", date(2025, 1, 15), "", "monthly", 0, "账单检查"),
        ("2025年2月3日 12:30 午餐", date(2025, 2, 3), "12:30", "none", 0, "午餐"),
    ],
)
def test_parse_common_chinese_schedule(
    text, expected_date, expected_time, expected_repeat, expected_reminder, title
):
    parsed = parse_natural_schedule(text, base_date=date(2025, 1, 1))

    assert parsed is not None
    assert (parsed.date, parsed.time, parsed.repeat, parsed.remind_minutes, parsed.title) == (
        expected_date,
        expected_time,
        expected_repeat,
        expected_reminder,
        title,
    )


def test_invalid_date_and_empty_title_are_rejected():
    assert parse_natural_schedule("2月30日 看医生", base_date=date(2025, 1, 1)) is None
    assert parse_natural_schedule("明天下午3点", base_date=date(2025, 1, 1)) is None
    assert parse_natural_schedule("明天25点 会议", base_date=date(2025, 1, 1)) is None
    assert parse_natural_schedule("明天 会议 提前10分钟提醒", base_date=date(2025, 1, 1)) is None
