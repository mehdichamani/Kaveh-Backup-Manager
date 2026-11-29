from dataclasses import dataclass
from typing import Callable, List, Optional

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt
from PyQt6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget


@dataclass
class _ShortcutEntry:
    widget: QWidget
    key_text: str
    qt_key: int
    callback: Callable[[], None]
    badge: Optional[QLabel] = None
    badge_offset: QPoint = None  # type: ignore[assignment]


class AltShortcutManager(QObject):
    """Shows floating key-tip badges while Alt is held and triggers Alt+<key> shortcuts."""

    BADGE_STYLE = (
        "background-color: #f9e2af;"
        "color: #11111b;"
        "border: 1px solid #11111b;"
        "border-radius: 4px;"
        "font-family: 'Consolas', 'Segoe UI', sans-serif;"
        "font-size: 11px;"
        "font-weight: bold;"
        "padding: 1px 5px;"
    )

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._window = window
        self._entries: List[_ShortcutEntry] = []
        self._badges_visible = False

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def register(
        self,
        widget: QWidget,
        key_char: str,
        callback: Optional[Callable[[], None]] = None,
        offset: Optional[QPoint] = None,
    ) -> None:
        key_upper = key_char.upper()
        qt_key = getattr(Qt.Key, f"Key_{key_upper}", None)
        if qt_key is None:
            raise ValueError(f"Unsupported shortcut key: {key_char!r}")

        if callback is None:
            if isinstance(widget, QAbstractButton):
                callback = widget.click
            else:
                callback = widget.setFocus

        self._entries.append(
            _ShortcutEntry(
                widget=widget,
                key_text=key_upper,
                qt_key=int(qt_key),
                callback=callback,
                badge_offset=offset or QPoint(0, 0),
            )
        )

    def show_badges(self) -> None:
        if self._badges_visible:
            return
        self._badges_visible = True
        for entry in self._entries:
            if not (entry.widget.isVisible() and entry.widget.isEnabled()):
                continue
            if entry.badge is None:
                badge = QLabel(entry.key_text, self._window)
                badge.setStyleSheet(self.BADGE_STYLE)
                badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                badge.adjustSize()
                entry.badge = badge

            # Position at the top-left corner of the target widget (works cleanly in RTL too)
            top_left = entry.widget.mapTo(self._window, QPoint(0, 0))
            x = max(2, top_left.x() + entry.badge_offset.x() - 4)
            y = max(2, top_left.y() + entry.badge_offset.y() - 8)
            entry.badge.move(x, y)
            entry.badge.raise_()
            entry.badge.show()

    def hide_badges(self) -> None:
        if not self._badges_visible:
            return
        self._badges_visible = False
        for entry in self._entries:
            if entry.badge is not None:
                entry.badge.hide()

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        try:
            if not self._window.isVisible() or QApplication.activeWindow() is not self._window:
                if self._badges_visible:
                    self.hide_badges()
                return False
        except RuntimeError:
            return False

        etype = event.type()

        if etype == QEvent.Type.WindowDeactivate:
            self.hide_badges()
            return False

        if etype == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Alt and not event.isAutoRepeat():
                self.show_badges()
                return False

            if event.modifiers() & Qt.KeyboardModifier.AltModifier:
                for entry in self._entries:
                    if (
                        entry.qt_key == key
                        and entry.widget.isVisible()
                        and entry.widget.isEnabled()
                    ):
                        self.hide_badges()
                        entry.callback()
                        return True

        elif etype == QEvent.Type.KeyRelease:
            if event.key() == Qt.Key.Key_Alt:
                self.hide_badges()
                return False

        return False
