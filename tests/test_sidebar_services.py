from datetime import datetime, timedelta

from PyQt6.QtCore import Qt

from desktop_calendar.config.constants import DEFAULT_THEME
from desktop_calendar.infrastructure.network import sidebar_services
from desktop_calendar.infrastructure.network.sidebar_services import (
    SidebarServices,
)
from desktop_calendar.ui.theme.bundle import build_bundle
from desktop_calendar.ui.widgets.sidebar_services_widget import (
    SidebarServicesWidget,
)


def test_saying_parser_reads_uapis_random_response():
    assert sidebar_services._ENDPOINT == ("http://127.0.0.1:8787/api/random?channel=meiwen&count=1")
    assert (
        SidebarServices._parse_saying(
            {
                "uuid": "quote-id",
                "content": "今天也要好好生活。",
                "source": "测试",
            }
        )
        == "今天也要好好生活。\n— 测试"
    )


def test_saying_parser_accepts_standard_endpoint_response():
    assert SidebarServices._parse_saying({"text": "愿你心中有光。"}) == "愿你心中有光。"


def test_saying_parser_reads_local_chinese_prose_api_response():
    assert (
        SidebarServices._parse_saying(
            {
                "ok": True,
                "data": {
                    "text": "愿你在繁忙中仍留一点安静。",
                    "author": "佚名",
                    "source": "中文美文语料",
                },
            }
        )
        == "愿你在繁忙中仍留一点安静。\n— 佚名"
    )


def test_saying_parser_uses_author_as_attribution():
    assert (
        SidebarServices._parse_saying(
            {
                "content": "愿你心中有光。",
                "author": "佚名",
            }
        )
        == "愿你心中有光。\n— 佚名"
    )


def test_saying_parser_omits_english_attribution():
    assert (
        SidebarServices._parse_saying({"content": "愿你心中有光。", "author": "Unknown"})
        == "愿你心中有光。"
    )


def test_saying_parser_rejects_empty_response():
    try:
        SidebarServices._parse_saying({"content": ""})
    except ValueError as error:
        assert "UAPIS" in str(error)
    else:
        raise AssertionError("Expected an empty saying to be rejected")


def test_saying_parser_rejects_english_content():
    try:
        SidebarServices._parse_saying({"text": "Good morning, everyone."})
    except ValueError as error:
        assert "现代中文" in str(error)
    else:
        raise AssertionError("English saying should be rejected")


def test_saying_parser_rejects_classical_chinese_content():
    try:
        SidebarServices._parse_saying(
            {"content": "学而时习之，不亦说乎；有朋自远方来，不亦乐乎。", "source": "论语"}
        )
    except ValueError as error:
        assert "现代中文" in str(error)
    else:
        raise AssertionError("Classical-Chinese saying should be rejected")


def test_sidebar_widget_refreshes_random_saying_and_ignores_stale_response(qapp):
    class FakeSource:
        def __init__(self):
            self.requests = []
            self.stopped = False

        def fetch(self, on_success, on_error, *, daily=False):
            self.requests.append((on_success, on_error, daily))

        def shutdown(self):
            self.stopped = True

    source = FakeSource()
    widget = SidebarServicesWidget(source)
    widget.apply_theme(build_bundle("light", dict(DEFAULT_THEME)))
    try:
        widget.refresh()
        widget.refresh()
        assert len(source.requests) == 1
        # 首次打开取「每日」那句；同一天反复调用不会重新请求
        assert source.requests[0][2] is True
        assert widget._quote_label.text() == "正在加载…"

        widget.refresh(force=True)
        assert len(source.requests) == 2
        # 「换一句」走随机
        assert source.requests[1][2] is False
        source.requests[0][0]("旧的一言")
        assert widget._quote_label.text() == "正在加载…"
        source.requests[1][0]("新的一言\n— 佚名")
        # 正文与出处拆开：出处单独一行，正文不含署名
        assert widget._quote_label.text() == "新的一言"
        assert widget._source_label.text() == "—— 佚名"
        assert not widget._source_label.isHidden()

        # 默认展开：今日灵感与换一句直接可见
        assert widget._section_button.isChecked()
        assert not widget._body.isHidden()
        assert not widget._refresh_button.isHidden()
        assert widget._toggle.text().startswith("−")
        widget._section_button.click()
        assert widget._body.isHidden()
        assert widget._refresh_button.isHidden()
        assert widget._toggle.text().startswith("+")
        widget._section_button.click()
        assert not widget._body.isHidden()
        assert not widget._refresh_button.isHidden()

        widget.refresh(force=True)
        source.requests[-1][1]("服务暂不可用")
        assert widget._quote_label.text() == "今日灵感暂时不可用"
        assert "服务暂不可用" not in widget._quote_label.text()
        assert "换一句" in widget._quote_label.toolTip()
        assert widget._source_label.isHidden()
        assert widget._quote_label.alignment() == (
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
    finally:
        widget.stop()
        assert source.stopped
        widget.deleteLater()


def test_sidebar_widget_picks_a_new_daily_saying_after_midnight(qapp):
    class FakeSource:
        def __init__(self):
            self.requests = []

        def fetch(self, on_success, on_error, *, daily=False):
            self.requests.append((on_success, on_error, daily))

        def shutdown(self):
            pass

    source = FakeSource()
    widget = SidebarServicesWidget(source)
    widget.apply_theme(build_bundle("light", dict(DEFAULT_THEME)))
    try:
        widget.refresh()
        source.requests[0][0]("昨天的一句")
        assert widget._quote_label.text() == "昨天的一句"

        # 跨天后定时器直接取新的「每日」句，而不是随机一次
        widget._last_request = datetime.now() - timedelta(days=1)
        widget._refresh_if_new_day()
        assert len(source.requests) == 2
        assert source.requests[1][2] is True
        source.requests[1][0]("今天的一句")
        assert widget._quote_label.text() == "今天的一句"
    finally:
        widget.stop()
        widget.deleteLater()
