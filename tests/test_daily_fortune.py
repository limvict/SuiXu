from datetime import date

from desktop_calendar.ui.widgets.daily_fortune_widget import (
    _CHINESE_ZODIACS,
    _GENERAL_FORTUNES,
    _WESTERN_SIGNS,
    DailyFortuneWidget,
    _daily_pick,
)


def test_daily_fortunes_are_stable_for_the_same_date():
    today = date(2026, 12, 4)
    fortune = _daily_pick(_GENERAL_FORTUNES, today)
    assert fortune == _daily_pick(_GENERAL_FORTUNES, today)
    assert fortune != _daily_pick(_GENERAL_FORTUNES, date(2026, 12, 5))


def test_daily_fortune_widget_shows_all_categories_and_remembers_signs(qapp):
    config = {}
    widget = DailyFortuneWidget(config)
    try:
        assert widget._toggle.isChecked()
        assert not widget._body.isHidden()
        assert "综合运势：" in widget._general_label.text()
        assert widget._western_selector.count() == len(_WESTERN_SIGNS) + 1
        assert widget._chinese_selector.count() == len(_CHINESE_ZODIACS) + 1
        assert "选择星座" in widget._western_label.text()
        assert "选择生肖" in widget._chinese_label.text()

        widget._western_selector.setCurrentIndex(1)
        widget._chinese_selector.setCurrentIndex(1)
        assert config["western_sign"] == _WESTERN_SIGNS[0]
        assert config["chinese_zodiac"] == _CHINESE_ZODIACS[0]
        assert _WESTERN_SIGNS[0] in widget._western_label.text()
        assert _CHINESE_ZODIACS[0] in widget._chinese_label.text()
    finally:
        widget._day_timer.stop()
        widget.deleteLater()
