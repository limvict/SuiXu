# coding: utf-8
"""内置「今日灵感」语料的生成脚本：筛选、去重与来源解析。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_ROOT / "scripts"))

from build_quote_corpus import (  # noqa: E402
    build_payload,
    build_quotes,
    card_quote,
    parse_source_text,
)

_MODERN = "时间并不会真的帮我们解决什么问题，它只是让原来想不通的变得不再重要。"


def _item(text: str, *, channel: str = "meiwen", author=None, source=None) -> dict:
    return {
        "id": "test",
        "channel": channel,
        "text": text,
        "author": author,
        "source": source,
        "topic": "其他",
        "tags": [],
        "like": None,
        "length": len(text),
    }


def test_card_quote_keeps_only_short_modern_sentences():
    assert card_quote(_item(_MODERN)) == (_MODERN, "")
    # 英文、文言腔、过短/过长、台词弹幕、三行以上都进不了卡片
    assert card_quote(_item("Good morning, everyone.", source="某处")) is None
    assert card_quote(_item("子曰：“学而时习之，不亦说乎？”", source="论语")) is None
    assert card_quote(_item("太短。")) is None
    assert card_quote(_item("长" * 91)) is None
    assert card_quote(_item("我在玩游戏没听他往下讲。", channel="taici")) is None
    assert card_quote(_item("第一行\n第二行\n第三行")) is None


def test_card_quote_combines_author_and_source():
    text, attribution = card_quote(
        _item(
            "但愿人长久，千里共婵娟。",
            channel="shici",
            author="苏轼",
            source="水调歌头·丙辰中秋",
        )
    )

    assert text == "但愿人长久，千里共婵娟。"
    assert attribution == "苏轼 · 水调歌头·丙辰中秋"


def test_card_quote_does_not_repeat_author_in_source():
    assert card_quote(_item(_MODERN, author="叔本华", source="叔本华")) == (
        _MODERN,
        "叔本华",
    )


def test_build_quotes_deduplicates_by_text():
    rows, duplicates = build_quotes([_item(_MODERN), _item(_MODERN), _item(_MODERN + "。")])

    assert [row[0] for row in rows] == [_MODERN, _MODERN + "。"]
    assert duplicates == 1


def test_build_payload_carries_metadata():
    payload = build_payload([_item(_MODERN)], "corpus.html")

    assert payload["count"] == 1
    assert payload["source"] == "corpus.html"
    assert payload["quotes"] == [[_MODERN, ""]]
    assert payload["generated"]


def test_parse_source_text_reads_html_wrapper_and_bare_json():
    items = [_item(_MODERN)]
    html = (
        "<html><script id='unrelated'></script>"
        f'<script id="corpus" type="application/json">{json.dumps(items, ensure_ascii=False)}'
        "</script></html>"
    )
    assert parse_source_text(html) == items
    assert parse_source_text(json.dumps(items, ensure_ascii=False)) == items


def test_parse_source_text_rejects_non_list_payload():
    try:
        parse_source_text(json.dumps({"items": []}))
    except ValueError:
        pass
    else:
        raise AssertionError("Expected a non-list payload to be rejected")
