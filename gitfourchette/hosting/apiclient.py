import json
import logging

from gitfourchette.qt import *

logger = logging.getLogger(__name__)


class ApiResponse:
    def __init__(self, status_code: int, data: dict | list, headers: dict):
        self.status_code = status_code
        self.data = data
        self.headers = headers

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


class _ReplyBuffer(QObject):
    finished = Signal()

    def __init__(self, reply: QNetworkReply, parent: QObject | None = None):
        super().__init__(parent)
        self._reply = reply
        self._chunks: list[bytes] = []
        self._headers: dict[str, str] = {}
        self._statusCode: int = 0

        reply.readyRead.connect(self._onReadyRead)
        reply.finished.connect(self._onFinished)

    def _onReadyRead(self):
        data = self._reply.readAll()
        if data:
            self._chunks.append(bytes(data))

    def _onFinished(self):
        self._statusCode = self._reply.attribute(
            QNetworkRequest.Attribute.HttpStatusCodeAttribute
        )
        if self._statusCode is None:
            self._statusCode = 0
        else:
            self._statusCode = int(self._statusCode)

        for header in self._reply.rawHeaderList():
            key = bytes(header).decode("utf-8", errors="replace")
            value = bytes(self._reply.rawHeader(header)).decode("utf-8", errors="replace")
            self._headers[key] = value

        remaining = self._reply.readAll()
        if remaining:
            self._chunks.append(bytes(remaining))

        self._reply.deleteLater()
        self._reply = None

        self.finished.emit()

    def toResponse(self) -> ApiResponse:
        body = b"".join(self._chunks).decode("utf-8", errors="replace")

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            data = {"raw": body}

        if not isinstance(data, (dict, list)):
            data = {"raw": body}

        return ApiResponse(self._statusCode, data, self._headers)


class ApiClient(QObject):
    requestFinished = Signal(object)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._manager = QNetworkAccessManager(self)

    def get(self, url: str, headers: dict | None = None, callback=None):
        request = QNetworkRequest(QUrl(url))
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        for key, value in (headers or {}).items():
            request.setRawHeader(key.encode("utf-8"), value.encode("utf-8"))

        reply = self._manager.get(request)
        buf = _ReplyBuffer(reply, self)

        if callback:
            buf.finished.connect(lambda: callback(buf.toResponse()))
        else:
            buf.finished.connect(lambda: self.requestFinished.emit(buf.toResponse()))

        return reply
