"""Wrapping flow layout with equal-height rows (like a CSS grid).

Cards in the same row stretch to the tallest one, so button rows line up -
the reason hand-rolled grids look broken next to ``display: grid``.
"""

from __future__ import annotations

from PySide6.QtCore import QMargins, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QWidget

__all__ = ["FlowLayout"]


class FlowContainer(QWidget):
    """Container that reports its wrapped height to :class:`QScrollArea`.

    ``QScrollArea`` sizes its child from ``minimumSizeHint()``; without this
    override a flow grid claims to be one row tall and the rest is clipped.
    """

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        layout = self.layout()
        return layout.heightForWidth(width) if layout is not None else super().heightForWidth(width)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        layout = self.layout()
        width = max(200, self.width())
        height = layout.heightForWidth(width) if layout is not None else 0
        return QSize(200, height)


class FlowLayout(QLayout):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        margin: int = 0,
        spacing: int = 16,
    ) -> None:
        self._items: list = []
        self._spacing = spacing
        super().__init__(parent)
        self._margins = QMargins(margin, margin, margin, margin)
        self.setContentsMargins(self._margins)

    # ------------------------------------------------------------------ #
    def addItem(self, item) -> None:  # noqa: ANN001
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: ANN001
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: ANN001
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: ANN001
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: ANN001
        super().setGeometry(rect)
        self._layout(rect, apply=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    # ------------------------------------------------------------------ #
    def _rows(self, max_width: int) -> list[list[tuple[object, int, int]]]:
        """Group items into rows of ``(item, width, height)``."""
        rows: list[list[tuple[object, int, int]]] = []
        current: list[tuple[object, int, int]] = []
        used = 0
        for item in self._items:
            widget = item.widget()
            hint = item.sizeHint()
            width = hint.width()
            if widget is not None:
                width = max(width, widget.minimumWidth())
                if widget.maximumWidth() < 16777215:
                    width = min(width, widget.maximumWidth())
            width = min(width, max_width)
            # wrapped labels are shorter than they claim: QLayoutItem forwards
            # heightForWidth to the widget's own layout - QWidget does not.
            height = hint.height()
            if item.hasHeightForWidth():
                height = max(height, item.heightForWidth(width))
            if current and used + self._spacing + width > max_width:
                rows.append(current)
                current, used = [], 0
            current.append((item, width, height))
            used += width + self._spacing
        if current:
            rows.append(current)
        return rows

    def _layout(self, rect: QRect, *, apply: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        y = effective.y()
        for row in self._rows(effective.width()):
            row_height = max(height for _, _, height in row)
            x = effective.x()
            for item, width, _height in row:
                if apply:
                    # equal height inside the row -> button rows line up
                    item.setGeometry(QRect(x, y, width, row_height))
                x += width + self._spacing
            y += row_height + self._spacing
        return y - rect.y() - self._spacing + margins.bottom()
