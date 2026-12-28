"""Non-blocking, notification-only GitHub release checks for the quick panel."""

import json

from loguru import logger
from packaging.version import Version
from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextDocument
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

import version


LATEST = "https://api.github.com/repos/s0d3s/Positioner/releases/latest"


def newer_release(data: dict, installed: str) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("tag_name"), str):
        raise ValueError("Missing GitHub release tag")
    tag = data["tag_name"]
    if data.get("draft") or data.get("prerelease") or Version(tag) <= Version(installed):
        return {}
    url = data.get("html_url")
    if url != f"{version.home_page}/releases/tag/{tag}":
        raise ValueError("Unexpected Positioner release URL")
    for key in ("name", "body", "published_at"):
        if data.get(key) is not None and not isinstance(data[key], str):
            raise ValueError(f"Invalid GitHub release field: {key}")
    return {
        "tag": tag,
        "title": (data.get("name") or "").strip() or tag,
        "notes": (data.get("body") or "").strip(),
        "date": (data.get("published_at") or "")[:10],
        "url": url,
    }


class ReleaseChecker(QObject):
    releaseChanged = Signal()

    def __init__(self, parent: QObject):
        super().__init__(parent)
        self._release = {}
        self._network = QNetworkAccessManager(self)
        self._timer = QTimer(self, interval=6 * 60 * 60 * 1000)
        self._timer.timeout.connect(self.check)
        self._network.finished.connect(self._finished)

    @Property("QVariantMap", notify=releaseChanged)
    def release(self):
        return self._release

    def start(self):
        self._timer.start()
        self.check()

    @Slot()
    def check(self):
        request = QNetworkRequest(QUrl(LATEST))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", f"Positioner/{version.version}".encode("ascii"))
        request.setTransferTimeout(12000)
        self._network.get(request)

    @Slot(QNetworkReply)
    def _finished(self, reply: QNetworkReply):
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            logger.warning("GitHub update check failed: {}", reply.errorString())
            return
        try:
            release = newer_release(json.loads(bytes(reply.readAll())), version.version)
        except ValueError as exc:
            logger.warning("Invalid GitHub release response: {}", exc)
            return
        if release and release["notes"]:
            # Display plain text only: no embedded remote images or clickable third-party links.
            document = QTextDocument()
            document.setMarkdown(release["notes"], QTextDocument.MarkdownFeature.MarkdownDialectGitHub
                                 | QTextDocument.MarkdownFeature.MarkdownNoHTML)
            release["notes"] = document.toPlainText().strip()
        if self._release != release:
            self._release = release
            self.releaseChanged.emit()

    @Slot(result=bool)
    def copyReleaseUrl(self) -> bool:
        if not self._release:
            return False
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(self._release["url"])
        return clipboard.text() == self._release["url"]

    @Slot(result=bool)
    def openRelease(self) -> bool:
        return bool(self._release) and QDesktopServices.openUrl(QUrl(self._release["url"]))
