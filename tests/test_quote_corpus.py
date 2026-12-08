# coding: utf-8
"""内置「今日灵感」语料：读取、每日稳定与在线回退。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from desktop_calendar.infrastructure.network.sidebar_services import SidebarServices
from desktop_calendar.infrastructure.quote_corpus import (
    Quote,
    QuoteCorpus,
    _quotes_from_payload,
    is_modern_chinese,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_TODAY = date(2026, 12, 4)


def test_payload_pairs_become_quotes():
    quotes = _quotes_from_payload(
        {
            "count": 3,
            "quotes": [
                ["愿你心中有光。", "佚名"],
                ["没有出处的句子也应该能显示。", ""],
                ["", "空正文应跳过"],
                "不是一行数据",
                ["  首尾空白会被去掉。  ", "  出处  "],
            ],
        }
    )

    assert [quote.text for quote in quotes] == [
        "愿你心中有光。",
        "没有出处的句子也应该能显示。",
        "首尾空白会被去掉。",
    ]
    assert quotes[0].as_saying() == "愿你心中有光。\n—— 佚名"
    assert quotes[1].as_saying() == "没有出处的句子也应该能显示。"
    assert quotes[2].attribution == "出处"


def test_bare_payload_array_is_accepted():
    assert len(_quotes_from_payload([["愿你心中有光。"]])) == 1


def test_payload_without_quote_rows_is_rejected():
    try:
        _quotes_from_payload({"foo": 1})
    except ValueError:
        pass
    else:
        raise AssertionError("Expected a payload without quote rows to be rejected")


def test_daily_saying_is_stable_within_a_day():
    quotes = [Quote(f"这是第{index}条用于每日灵感的现代短句。", "") for index in range(20)]
    corpus = QuoteCorpus.from_quotes(quotes)

    assert corpus.quote_of_the_day(_TODAY) == corpus.quote_of_the_day(_TODAY)
    # 20 条里连续 10 天不会都撞同一句
    variants = {corpus.quote_of_the_day(_TODAY + timedelta(days=offset)) for offset in range(10)}
    assert len(variants) > 1


def test_empty_corpus_returns_none():
    corpus = QuoteCorpus.from_quotes([])

    assert len(corpus) == 0
    assert corpus.quote_of_the_day() is None
    assert corpus.random_quote() is None


def test_missing_or_malformed_corpus_returns_none():
    missing = QuoteCorpus(str(_REPO_ROOT / "no-such-corpus.json"))
    assert missing.random_quote() is None

    # README 不是语料 JSON，按「语料不可用」处理而不是抛异常
    assert QuoteCorpus(str(_REPO_ROOT / "README.md")).random_quote() is None


def test_bundled_corpus_snapshot_is_usable():
    corpus = QuoteCorpus()

    assert len(corpus) > 1000
    for quote in corpus._ensure_quotes():
        assert 8 <= len(quote.text) <= 90
        assert quote.text.count("\n") <= 1
        assert is_modern_chinese(quote.text)
        assert len(quote.attribution) <= 60
    assert corpus.quote_of_the_day(_TODAY) == corpus.quote_of_the_day(_TODAY)


def test_services_prefer_offline_corpus(qapp, monkeypatch):
    services = SidebarServices(corpus=QuoteCorpus.from_quotes([Quote("愿你心中有光。", "佚名")]))
    network_calls: list[tuple] = []
    monkeypatch.setattr(services, "_fetch_online", lambda *args: network_calls.append(args))

    received: list[str] = []
    errors: list[str] = []
    services.fetch(received.append, errors.append)

    assert received == ["愿你心中有光。\n—— 佚名"]
    assert errors == []
    assert network_calls == []


def test_services_fall_back_to_online_when_corpus_is_missing(qapp, monkeypatch):
    services = SidebarServices(corpus=QuoteCorpus(str(_REPO_ROOT / "no-such-corpus.json")))
    monkeypatch.setattr(
        services, "_fetch_online", lambda on_success, on_error: on_success("在线一句")
    )

    received: list[str] = []
    services.fetch(received.append, lambda error: None)

    assert received == ["在线一句"]
