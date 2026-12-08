# coding: utf-8
"""全局搜索过滤与选择。"""

from datetime import date

from desktop_calendar.ui.dialogs.global_search import GlobalSearchDialog, SearchEntry


def test_global_search_filters_and_selects(qapp):
    entries = [
        SearchEntry("schedule", "项目会议", "日程 · 2024-06-03 10:00", "2024-06-03"),
        SearchEntry("important_day", "领证纪念日", "重要日子 · 公历 12月24日", {}),
        SearchEntry("action", "打开设置", "操作", "settings"),
    ]
    dialog = GlobalSearchDialog(entries)
    try:
        dialog._search.setText("会议")
        assert dialog._list.count() == 1
        assert "项目会议" in dialog._list.item(0).text()
        dialog._choose_current()
        assert dialog.selected_entry is not None
        assert dialog.selected_entry.kind == "schedule"

        dialog = GlobalSearchDialog(entries)
        dialog._search.setText("设置")
        assert dialog._list.count() == 1
        dialog._search.setText("不存在")
        assert dialog._list.count() == 0
    finally:
        dialog.deleteLater()


def test_global_search_task_filters_tags_status_and_due_date(qapp):
    task = SearchEntry(
        "task",
        "准备评审",
        "待办 · 高",
        "task-id",
        date_text=date.today().isoformat(),
        tags=("工作", "项目"),
        done=False,
    )
    dialog = GlobalSearchDialog([task])
    try:
        dialog._search.setText("#工作 未完成 @今天")
        assert dialog._list.count() == 1
        dialog._search.setText("#生活 未完成 @今天")
        assert dialog._list.count() == 0
        dialog._search.setText("已完成")
        assert dialog._list.count() == 0
    finally:
        dialog.deleteLater()
