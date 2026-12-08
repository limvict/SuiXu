from datetime import date

from PyQt6.QtWidgets import QPushButton

from desktop_calendar.config.constants import DEFAULT_THEME
from desktop_calendar.ui.theme.bundle import build_bundle
from desktop_calendar.ui.widgets.daily_fortune_widget import (
    _CHINESE_ZODIACS,
    _GENERAL_FORTUNES,
    _WESTERN_SIGNS,
    DailyFortuneWidget,
    _daily_pick,
)
from desktop_calendar.utils.datetime_format import format_date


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
        assert widget._toggle.text().startswith("−")
        assert "综合运势：" in widget._general_label.text()
        assert widget._date_label.text() == format_date(date.today())
        assert widget._western_selector.count() == len(_WESTERN_SIGNS) + 1
        assert widget._chinese_selector.count() == len(_CHINESE_ZODIACS) + 1
        assert [
            widget._western_selector.itemText(index)
            for index in range(1, widget._western_selector.count())
        ] == list(_WESTERN_SIGNS)
        assert [
            widget._chinese_selector.itemText(index)
            for index in range(1, widget._chinese_selector.count())
        ] == list(_CHINESE_ZODIACS)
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


def test_daily_fortune_header_is_left_aligned_and_full_width(qapp):
    widget = DailyFortuneWidget({})
    try:
        widget.apply_theme(build_bundle("light", dict(DEFAULT_THEME)))
        widget.resize(240, 300)
        widget.show()
        qapp.processEvents()

        assert isinstance(widget._toggle, QPushButton)
        assert widget._toggle.width() == widget._header.width()
        assert "QPushButton#daily_fortune_toggle" in widget.styleSheet()
        assert "text-align: left;" in widget.styleSheet()
        assert "QComboBox#daily_fortune_western_selector QAbstractItemView" in widget.styleSheet()
        assert "QComboBox#daily_fortune_chinese_selector QAbstractItemView" in widget.styleSheet()
        assert "selection-background-color:" in widget.styleSheet()
    finally:
        widget._day_timer.stop()
        widget.deleteLater()
