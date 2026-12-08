"""Asynchronous client for the sidebar saying, offline corpus first."""

from __future__ import annotations

import json
from collections.abc import Callable

from PyQt6.QtCore import QObject, QUrl
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from ...config.manager import get_logger
from ..quote_corpus import QuoteCorpus, is_modern_chinese

logger = get_logger()
_ENDPOINT = "http://127.0.0.1:8787/api/random?channel=meiwen&count=1"
_TIMEOUT_MS = 8_000
_MAX_TEXT_LENGTH = 500


class SidebarServices(QObject):
    """Fetch optional sidebar data without blocking the GUI thread.

    优先使用随包分发的离线美文语料：不联网也能出句，且同一天的默认句固定。
    只有语料缺失或不可解析时，才回退到本地 8787 的在线接口。
    """

    def __init__(self, parent=None, *, corpus: QuoteCorpus | None = None):
        super().__init__(parent)
        self._manager = QNetworkAccessManager(self)
        self._replies: set[QNetworkReply] = set()
        self._stopped = False
        self._corpus = corpus if corpus is not None else QuoteCorpus()

    def fetch(
        self,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
        *,
        daily: bool = False,
    ) -> None:
        if self._stopped:
            on_error("网络服务已关闭")
            return

        saying = self._corpus.quote_of_the_day() if daily else self._corpus.random_quote()
        if saying is not None:
            on_success(saying)
            return
        self._fetch_online(on_success, on_error)

    def _fetch_online(
        self,
        on_success: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        request = QNetworkRequest(QUrl(_ENDPOINT))
        request.setTransferTimeout(_TIMEOUT_MS)
        reply = self._manager.get(request)
        self._replies.add(reply)

        def finish() -> None:
            self._replies.discard(reply)
            if self._stopped:
                reply.deleteLater()
                return
            if reply.error() != QNetworkReply.NetworkError.NoError:
                error = reply.errorString()
                logger.warning("UAPIS 随机一言请求失败: %s", error)
                reply.deleteLater()
                on_error(error)
                return
            try:
                payload = json.loads(bytes(reply.readAll()).decode("utf-8"))
                result = self._parse_saying(payload)
            except (
                KeyError,
                TypeError,
                ValueError,
                UnicodeDecodeError,
                OverflowError,
            ) as error:
                logger.warning("UAPIS 随机一言响应无效: %s", error)
                reply.deleteLater()
                on_error(str(error))
                return
            reply.deleteLater()
            on_success(result)

        reply.finished.connect(finish)

    @staticmethod
    def _parse_saying(payload) -> str:
        if isinstance(payload, dict):
            if payload.get("ok") is True and isinstance(payload.get("data"), dict):
                payload = payload["data"]
            value = payload.get("content") or payload.get("text")
            source = next(
                (
                    payload.get(key)
                    for key in ("author", "source", "from", "origin")
                    if isinstance(payload.get(key), str) and payload.get(key).strip()
                ),
                None,
            )
        else:
            value = payload
        if not isinstance(value, str) or not value.strip():
            raise ValueError("UAPIS 未返回可显示的一言")
        text = value.strip()[:_MAX_TEXT_LENGTH]
        if not is_modern_chinese(text):
            raise ValueError("UAPIS 返回的不是现代中文一言")
        if (
            isinstance(payload, dict)
            and isinstance(source, str)
            and is_modern_chinese(source.strip())
        ):
            text = f"{text}\n— {source.strip()[:80]}"
        return text

    def shutdown(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        replies = tuple(self._replies)
        self._replies.clear()
        for reply in replies:
            reply.abort()
