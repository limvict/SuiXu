# coding: utf-8
"""把美文语料快照压成应用内置的「今日灵感」数据文件。

用法：

    python scripts/build_quote_corpus.py <语料来源> [--output assets/quote_corpus.json]

语料来源可以是：

- 美文语料服务导出的离线版 HTML（读取 ``<script id="corpus">`` 里的 JSON）；
- 采集产物 ``data/corpus.json``（JSON 数组）。

生成物随安装包分发，其他用户开箱即用，运行时不需要那个离线网页，也不需要
本地 8787 服务。语料更新后重跑本脚本并提交 ``assets/quote_corpus.json`` 即可。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from desktop_calendar.infrastructure.quote_corpus import is_modern_chinese  # noqa: E402

_DEFAULT_OUTPUT = _ROOT / "assets" / "quote_corpus.json"
_CORPUS_MARKER = '<script id="corpus" type="application/json">'
_CORPUS_END = "</script>"
_MIN_TEXT_LENGTH = 8
_MAX_TEXT_LENGTH = 90
_MAX_NEWLINES = 1
# 台词与网易云热评里常混着弹幕式的短评（「我弟说不好听 一赞一巴掌」），
# 放进「今日灵感」反而掉档次，卡片默认只取美文、名言与诗词。
_CARD_CHANNELS = frozenset({"meiwen", "mingyan", "shici"})
_ATTRIBUTION_LIMIT = 60


def parse_source_text(text: str) -> list:
    """解析语料文本：兼容离线版 HTML 包裹与裸 JSON 数组。"""
    if _CORPUS_MARKER in text:
        start = text.index(_CORPUS_MARKER) + len(_CORPUS_MARKER)
        end = text.index(_CORPUS_END, start)
        text = text[start:end]
    payload = json.loads(text)
    if not isinstance(payload, list):
        raise ValueError("语料里不是 JSON 数组")
    return payload


def read_items(path: Path) -> list:
    """读取语料数组：兼容离线版 HTML 与采集产物 JSON。"""
    return parse_source_text(path.read_text(encoding="utf-8"))


def _format_attribution(author: object, source: object) -> str:
    parts = [
        value.strip() for value in (author, source) if isinstance(value, str) and value.strip()
    ]
    if len(parts) == 2 and parts[1].startswith(parts[0]):
        # 出处里已经带了作者（如「《论语·为政篇》」配「孔子」）时不重复。
        parts.pop(0)
    return " · ".join(parts)[:_ATTRIBUTION_LIMIT]


def card_quote(item: object) -> tuple[str, str] | None:
    """把一条语料筛成卡片可用的 (正文, 出处)，不适合的返回 None。"""
    if not isinstance(item, dict):
        return None
    if item.get("channel") not in _CARD_CHANNELS:
        return None
    text = item.get("text")
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not _MIN_TEXT_LENGTH <= len(text) <= _MAX_TEXT_LENGTH:
        return None
    if text.count("\n") > _MAX_NEWLINES:
        return None
    if not is_modern_chinese(text):
        return None
    return text, _format_attribution(item.get("author"), item.get("source"))


def build_quotes(items: list) -> tuple[list[list[str]], int]:
    """返回 (句子表, 被去掉的重复条数)。"""
    rows: list[list[str]] = []
    seen: set[str] = set()
    duplicates = 0
    for item in items:
        quote = card_quote(item)
        if quote is None:
            continue
        if quote[0] in seen:
            duplicates += 1
            continue
        seen.add(quote[0])
        rows.append([quote[0], quote[1]])
    return rows, duplicates


def build_payload(items: list, source_name: str) -> dict:
    rows, duplicates = build_quotes(items)
    return {
        "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": source_name,
        "count": len(rows),
        "dropped_duplicates": duplicates,
        "quotes": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成内置「今日灵感」语料")
    parser.add_argument("source", help="离线版 HTML 或 data/corpus.json")
    parser.add_argument("--output", default=str(_DEFAULT_OUTPUT), help="输出 JSON 路径")
    args = parser.parse_args(argv)

    source = Path(args.source)
    payload = build_payload(read_items(source), source.name)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    size_kb = output.stat().st_size / 1024
    print(
        f"内置语料 {payload['count']} 条"
        f"（去重 {payload['dropped_duplicates']} 条）"
        f" → {output}（{size_kb:.0f} KB）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
