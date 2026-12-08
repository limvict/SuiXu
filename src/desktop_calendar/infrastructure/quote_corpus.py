# coding: utf-8
"""内置「今日灵感」语料：随包分发的一小组短句，不依赖任何网页或本地服务。

数据文件 ``assets/quote_corpus.json`` 由 ``scripts/build_quote_corpus.py``
从美文语料快照生成，结构为::

    {"generated": "...", "source": "...", "count": 6478,
     "quotes": [["正文", "作者 · 出处"], ...]}

运行时只做读取：

- 首次取句时解析并缓存，之后复用；
- 「每日」按日期稳定选取，同一天反复打开看到同一句，「换一句」才随机；
- 文件缺失或结构变化时返回 ``None``，由 ``SidebarServices`` 回退到在线接口。

筛选（频道、长度、现代中文）在生成阶段完成，见 ``scripts/build_quote_corpus.py``；
语料更新后重跑脚本并提交生成的文件，其他用户随安装包即可获得。
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from random import Random

from ..config.manager import get_logger
from ..utils.paths import get_resource_path

logger = get_logger()

CORPUS_ASSET = "assets/quote_corpus.json"
_DAILY_STRIDE = 2_654_435_761

_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")
_CLASSICAL_MARKERS = frozenset("之乎者也焉哉矣兮曰于於其乃焉")
_CLASSICAL_PHRASES = (
    "不忘初心",
    "方得始终",
    "知行合一",
    "修身齐家",
    "三省吾身",
    "吾日三省",
)


def is_modern_chinese(text: str) -> bool:
    """拒绝纯英文/中英混排和明显的文言腔（老子曰、之乎者也堆叠）。"""
    if not text:
        return False
    if _ASCII_LETTER_RE.search(text):
        return False
    if not any("\u4e00" <= char <= "\u9fff" for char in text):
        return False
    if any(phrase in text for phrase in _CLASSICAL_PHRASES):
        return False
    distinct_markers = {char for char in text if char in _CLASSICAL_MARKERS}
    if len(distinct_markers) >= 2:
        return False
    if sum(text.count(marker) for marker in ("之", "乎", "者", "也")) >= 3:
        return False
    return True


@dataclass(frozen=True)
class Quote:
    """一条可直接显示的「今日灵感」：正文 + 可选出处。"""

    text: str
    attribution: str

    def as_saying(self) -> str:
        """按侧栏卡片约定的 ``正文\\n—— 出处`` 拼一句。"""
        return f"{self.text}\n—— {self.attribution}" if self.attribution else self.text


def _quotes_from_payload(payload: object) -> tuple[Quote, ...]:
    """把 ``{"quotes": [[正文, 出处], ...]}``（或裸数组）转成句子表。"""
    rows = payload.get("quotes") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("语料内容不是句子数组")

    quotes: list[Quote] = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or not row:
            continue
        text = row[0]
        if not isinstance(text, str) or not text.strip():
            continue
        attribution = row[1] if len(row) > 1 else ""
        quotes.append(
            Quote(
                text=text.strip(),
                attribution=attribution.strip() if isinstance(attribution, str) else "",
            )
        )
    return tuple(quotes)


class QuoteCorpus:
    """内置语料快照的只读视图，负责取句。"""

    def __init__(self, path: str | None = None, *, rng: Random | None = None) -> None:
        self._path = path
        self._rng = rng or Random()
        self._quotes: tuple[Quote, ...] = ()
        self._loaded = False

    @classmethod
    def from_quotes(cls, quotes: Iterable[Quote], *, rng: Random | None = None) -> QuoteCorpus:
        """绕过文件直接用现成的句子构造（测试与将来的其他语料源）。"""
        corpus = cls(rng=rng)
        corpus._quotes = tuple(quotes)
        corpus._loaded = True
        return corpus

    def __len__(self) -> int:
        return len(self._ensure_quotes())

    def quote_of_the_day(self, day: date | None = None) -> str | None:
        """同一天稳定返回同一句，跨天自动换。"""
        quotes = self._ensure_quotes()
        if not quotes:
            return None
        ordinal = (day or date.today()).toordinal()
        return quotes[(ordinal * _DAILY_STRIDE) % len(quotes)].as_saying()

    def random_quote(self) -> str | None:
        quotes = self._ensure_quotes()
        if not quotes:
            return None
        return quotes[self._rng.randrange(len(quotes))].as_saying()

    def _ensure_quotes(self) -> tuple[Quote, ...]:
        if self._loaded:
            return self._quotes
        self._loaded = True
        try:
            self._quotes = self._load()
        except (OSError, TypeError, ValueError) as error:
            # 语料缺失不该让侧栏报错：记一条日志，交给在线接口兜底。
            logger.warning("内置今日灵感语料不可用，回退在线接口: %s", error)
            self._quotes = ()
        return self._quotes

    def _load(self) -> tuple[Quote, ...]:
        path = self._path or get_resource_path(CORPUS_ASSET)
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        return _quotes_from_payload(payload)
