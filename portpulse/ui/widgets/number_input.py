"""Number stepper: [−] value [+].

Replaces the stock spinbox arrows with a clean, tappable stepper that reads
like a control from a modern settings screen. The value stays keyboard
editable and clamps to ``[minimum, maximum]`` on edit/step.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from portpulse.ui.icons import icon
from portpulse.ui.theme import Palette
from portpulse.ui.widgets.push_button import PushButton

__all__ = ["NumberInput"]


class NumberInput(QFrame):
    """Horizontal stepper with − / editable value / +."""

    valueChanged = Signal(float)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        palette: Palette | None = None,
        minimum: float = 0,
        maximum: float = 999999,
        step: float = 1,
        decimals: int = 0,
        suffix: str = "",
        width: int = 168,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = float(step)
        self._decimals = int(decimals)
        self._suffix = suffix
        self._value = float(minimum)
        self.setObjectName("Stepper")
        self.setFixedWidth(width)
        self.setFixedHeight(38)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 3, 4, 3)
        layout.setSpacing(2)

        self.btn_minus = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="minus")
        self.btn_minus.setFixedSize(30, 30)
        self.btn_minus.clicked.connect(lambda: self.step_by(-self._step))
        layout.addWidget(self.btn_minus)

        self.edit = QLineEdit(self)
        self.edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.edit.setFrame(False)
        self.edit.setFixedHeight(30)
        self.edit.setStyleSheet("background: transparent; border: none; padding: 0px;")
        self.edit.editingFinished.connect(self._commit)
        self.edit.returnPressed.connect(self._commit)
        layout.addWidget(self.edit, 1)

        self.btn_plus = PushButton("", self, palette=palette, variant="ghost", small=True, icon_name="plus")
        self.btn_plus.setFixedSize(30, 30)
        self.btn_plus.clicked.connect(lambda: self.step_by(self._step))
        layout.addWidget(self.btn_plus)

        self._apply_style()
        self.set_value(self._value)

    # ------------------------------------------------------------------ #
    def _apply_style(self) -> None:
        palette = self._palette
        if palette is None:
            self.setStyleSheet(
                "#Stepper { background: #232429; border: 1px solid #2A2B30; border-radius: 9px; }"
            )
            return
        self.setStyleSheet(
            f"#Stepper {{ background: {palette.surface_alt}; border: 1px solid {palette.border}; "
            f"border-radius: 9px; }}"
            f"#Stepper:focus-within {{ border-color: {palette.accent}; }}"
        )

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._apply_style()
        self.btn_minus.set_palette(palette)
        self.btn_plus.set_palette(palette)

    # ------------------------------------------------------------------ #
    def value(self) -> float:
        return self._value

    def int_value(self) -> int:
        return int(round(self._value))

    def set_value(self, value: float) -> None:
        clamped = max(self._min, min(self._max, float(value)))
        self._value = clamped
        text = f"{clamped:.{self._decimals}f}" if self._decimals else f"{int(round(clamped))}"
        self.edit.setText(text + self._suffix)
        self.btn_minus.setEnabled(clamped > self._min)
        self.btn_plus.setEnabled(clamped < self._max)

    def step_by(self, delta: float) -> None:
        before = self._value
        self.set_value(self._value + delta)
        if self._value != before:
            self.valueChanged.emit(self._value)

    def _commit(self) -> None:
        raw = self.edit.text().replace(self._suffix, "").strip()
        try:
            parsed = float(raw)
        except ValueError:
            self.set_value(self._value)
            return
        before = self._value
        self.set_value(parsed)
        if self._value != before:
            self.valueChanged.emit(self._value)

    # ------------------------------------------------------------------ #
    def set_enabled(self, enabled: bool) -> None:  # noqa: F811 - Qt style API
        super().setEnabled(enabled)
        self.edit.setEnabled(enabled)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Plus):
            self.step_by(self._step)
            return
        if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Minus):
            self.step_by(-self._step)
            return
        super().keyPressEvent(event)
