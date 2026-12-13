"""Reusable Sonance widgets: toggle switch, tone/EQ sliders, profile cards.

All decorative surfaces (panels, EQ band glass, slider tracks and profile
cards) are painted with QPainter so the charcoal/silver finish is consistent
and can carry restrained gradients, edge highlights and soft depth.  No
backdrop blur is used anywhere: depth comes from layered translucent painting
over the existing window gradient.
"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
)

from ui.theme import current_tokens


# ---------------------------------------------------------------------------
# small colour/painting helpers
# ---------------------------------------------------------------------------
def _lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
        int(a.alpha() + (b.alpha() - a.alpha()) * t),
    )


def _with_alpha(color: QColor, alpha: int) -> QColor:
    out = QColor(color)
    out.setAlpha(max(0, min(255, int(alpha))))
    return out


def _animate(anim: QVariantAnimation, start: float, end: float) -> None:
    anim.stop()
    anim.setStartValue(float(start))
    anim.setEndValue(float(end))
    anim.start()


def _draw_wrapped_text(
    painter: QPainter,
    text: str,
    font: QFont,
    color: QColor,
    rect: QRectF,
    *,
    max_lines: int,
) -> None:
    """Draw left-aligned word-wrapped text, eliding the final visible line."""
    if rect.width() <= 2 or rect.height() <= 2 or not text:
        return
    painter.save()
    painter.setFont(font)
    painter.setPen(color)
    fm = painter.fontMetrics()

    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if not current or fm.horizontalAdvance(candidate) <= rect.width():
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)

    if len(lines) > max_lines:
        remaining = " ".join(lines[max_lines - 1:])
        lines = lines[: max_lines - 1]
        lines.append(
            fm.elidedText(remaining, Qt.TextElideMode.ElideRight, int(rect.width())))
    lines = lines[:max_lines]

    y = rect.top()
    line_height = fm.height()
    for line in lines:
        if y + line_height > rect.bottom() + 1:
            break
        painter.drawText(
            QRectF(rect.left(), y, rect.width(), line_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            line,
        )
        y += line_height
    painter.restore()


# ---------------------------------------------------------------------------
# panels
# ---------------------------------------------------------------------------
class GlassPanel(QFrame):
    """Charcoal glass panel with a vertical gradient, silver top edge and depth."""

    def __init__(
        self,
        radius: float = 18.0,
        prominence: float = 0.0,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._radius = float(radius)
        self._prominence = max(0.0, min(1.0, float(prominence)))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        t = current_tokens()
        radius = self._radius
        outer = QRectF(self.rect())
        # A 2px inset body leaves a restrained dark rim that reads as depth
        # against the window gradient.  This is layered painting, not blur.
        body = outer.adjusted(2.0, 1.5, -2.0, -2.5)
        shadow = t.shadow_strength

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int(54 * shadow)))
        painter.drawRoundedRect(
            outer.adjusted(0.5, 0.5, -0.5, -0.5), radius + 1.0, radius + 1.0)
        painter.setBrush(QColor(0, 0, 0, int(26 * shadow)))
        painter.drawRoundedRect(
            outer.adjusted(1.25, 1.0, -1.25, -1.75), radius + 0.5, radius + 0.5)

        top = _lerp_color(QColor(t.panel_top), QColor(t.panel_prominent_top), self._prominence)
        bottom = _lerp_color(
            QColor(t.panel_bottom), QColor(t.panel_prominent_bottom), self._prominence)
        gradient = QLinearGradient(body.topLeft(), body.bottomLeft())
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(0.55, _lerp_color(top, bottom, 0.55))
        gradient.setColorAt(1.0, bottom)
        painter.setBrush(gradient)
        painter.drawRoundedRect(body, radius, radius)

        path = QPainterPath()
        path.addRoundedRect(body, radius, radius)
        painter.save()
        painter.setClipPath(path)

        # Fine silver top edge: fades out before the rounded corners.
        light = t.highlight_strength
        highlight = QLinearGradient(body.left(), body.top(), body.right(), body.top())
        highlight.setColorAt(0.0, QColor(255, 255, 255, 0))
        highlight.setColorAt(0.16, QColor(255, 255, 255, int(28 * light)))
        highlight.setColorAt(
            0.5,
            _with_alpha(QColor(t.accent), int((68 + 34 * self._prominence) * light)),
        )
        highlight.setColorAt(0.84, QColor(255, 255, 255, int(28 * light)))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(highlight, 1.0))
        painter.drawLine(
            QPointF(body.left() + radius * 0.7, body.top() + 1.0),
            QPointF(body.right() - radius * 0.7, body.top() + 1.0),
        )

        # Restrained inner rim light, strongest at the top.
        rim = QLinearGradient(body.topLeft(), body.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, int(26 * light)))
        rim.setColorAt(0.45, QColor(255, 255, 255, int(8 * light)))
        rim.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim, 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.75, 0.75, -0.75, -0.75), radius - 0.75, radius - 0.75)

        # Soft bottom inner shadow.
        shade = QLinearGradient(body.topLeft(), body.bottomLeft())
        shade.setColorAt(0.68, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, int(34 * shadow)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawRect(body)
        painter.restore()

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(t.panel_border), 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.5, 0.5, -0.5, -0.5), radius - 0.5, radius - 0.5)


# ---------------------------------------------------------------------------
# combo box
# ---------------------------------------------------------------------------
class GlassComboBox(QComboBox):
    """QComboBox that keeps the themed frame and paints its own chevron.

    Qt's stylesheet cannot draw a CSS triangle for ``::down-arrow`` reliably,
    so the indicator is painted here with the active theme tokens instead.
    """

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = current_tokens()
        pen = QPen(QColor(t.text_secondary), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx = self.width() - 16.0
        cy = self.height() / 2.0
        painter.drawLine(QPointF(cx - 4.0, cy - 2.0), QPointF(cx, cy + 2.0))
        painter.drawLine(QPointF(cx, cy + 2.0), QPointF(cx + 4.0, cy - 2.0))
        painter.end()


# ---------------------------------------------------------------------------
# toggle
# ---------------------------------------------------------------------------
class ToggleSwitch(QWidget):
    """Animated monochrome ON/OFF switch (white track when on, no accents)."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._checked = bool(checked)
        self._position = 1.0 if checked else 0.0
        self._hover = False
        self.setFixedSize(66, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_animation_value)

    # -- public API -------------------------------------------------------
    def isChecked(self) -> bool:  # noqa: N802 - Qt naming
        return self._checked

    def setChecked(self, checked: bool, *, animate: bool = True, emit: bool = False) -> None:  # noqa: N802
        checked = bool(checked)
        changed = checked != self._checked
        self._checked = checked
        target = 1.0 if checked else 0.0
        if animate and changed:
            self._anim.stop()
            self._anim.setStartValue(self._position)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._position = target
            self.update()
        if changed and emit:
            self.toggled.emit(checked)

    def set_value_silent(self, checked: bool) -> None:
        self.setChecked(checked, animate=False, emit=False)

    # -- internals --------------------------------------------------------
    def _on_animation_value(self, value) -> None:
        self._position = float(value)
        self.update()

    def _toggle(self) -> None:
        self.setChecked(not self._checked, animate=True, emit=True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._toggle()
            event.accept()
            return
        super().keyPressEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = current_tokens()
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        track_color = _lerp_color(
            QColor(t.toggle_off_track), QColor(t.toggle_on_track), self._position)
        if self._hover:
            track_color = _lerp_color(
                track_color,
                QColor(t.text_secondary),
                0.14,
            )
        painter.setPen(QPen(QColor(t.toggle_border), 1.0))
        painter.setBrush(track_color)
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        knob_diameter = rect.height() - 8.0
        travel = rect.width() - knob_diameter - 8.0
        knob_x = rect.left() + 4.0 + travel * self._position
        knob_color = _lerp_color(
            QColor(t.toggle_off_knob), QColor(t.toggle_on_knob), self._position)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(knob_color)
        knob_rect = QRectF(knob_x, rect.top() + 4.0, knob_diameter, knob_diameter)
        painter.drawEllipse(knob_rect)

        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_with_alpha(QColor(t.accent), 120), 1.4))
            painter.drawRoundedRect(
                rect.adjusted(-1.5, -1.5, 1.5, 1.5),
                rect.height() / 2 + 1.5,
                rect.height() / 2 + 1.5,
            )


# ---------------------------------------------------------------------------
# sliders
# ---------------------------------------------------------------------------
class SilverSlider(QSlider):
    """A QSlider painted as a recessed charcoal track with a silver handle.

    The widget keeps QSlider's full interaction model (drag, wheel, keyboard,
    page steps, ticks) and uses the style's own groove/handle rectangles so the
    painted handle always aligns with the actual hit area.
    """

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None):
        super().__init__(orientation, parent)
        self._hover_t = 0.0
        self._fill_from_zero = False
        if orientation == Qt.Orientation.Horizontal:
            # Keep the 18px painted handle fully inside the widget when a
            # compact layout row would otherwise clip its top and bottom.
            self.setMinimumHeight(18)
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)

    # -- hover animation --------------------------------------------------
    def _on_hover_value(self, value) -> None:
        self._hover_t = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        if abs(self._hover_t - target) < 0.001:
            return
        _animate(self._hover_anim, self._hover_t, target)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        super().mousePressEvent(event)
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        super().mouseReleaseEvent(event)
        self.update()

    def wheelEvent(self, event) -> None:  # noqa: N802
        super().wheelEvent(event)
        self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        super().keyPressEvent(event)
        self.update()

    # -- geometry helpers -------------------------------------------------
    def _option(self) -> QStyleOptionSlider:
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        return opt

    def _pixel_for_value(
        self, opt: QStyleOptionSlider, groove: QRectF, handle: QRectF, value: int
    ) -> float:
        if self.orientation() == Qt.Orientation.Vertical:
            span = max(1, int(groove.height() - handle.height()))
            pos = QStyle.sliderPositionFromValue(
                self.minimum(), self.maximum(), int(value), span, opt.upsideDown)
            return groove.top() + pos + handle.height() / 2.0
        span = max(1, int(groove.width() - handle.width()))
        pos = QStyle.sliderPositionFromValue(
            self.minimum(), self.maximum(), int(value), span, opt.upsideDown)
        return groove.left() + pos + handle.width() / 2.0

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        opt = self._option()
        style = self.style()
        groove = QRectF(
            style.subControlRect(
                QStyle.ComplexControl.CC_Slider,
                opt,
                QStyle.SubControl.SC_SliderGroove,
                self,
            )
        )
        handle = QRectF(
            style.subControlRect(
                QStyle.ComplexControl.CC_Slider,
                opt,
                QStyle.SubControl.SC_SliderHandle,
                self,
            )
        )
        if groove.width() <= 0 or groove.height() <= 0 or handle.width() <= 0:
            return

        vertical = self.orientation() == Qt.Orientation.Vertical
        if vertical:
            track = QRectF(
                groove.center().x() - 3.0, groove.top() + 1.0, 6.0, groove.height() - 2.0)
        else:
            track = QRectF(
                groove.left() + 1.0, groove.center().y() - 3.0, groove.width() - 2.0, 6.0)
        if track.width() <= 0 or track.height() <= 0:
            return

        enabled = self.isEnabled()
        self._draw_track(painter, track, vertical, enabled)
        self._draw_ticks(painter, opt, groove, handle, track, vertical, enabled)

        zero_y: float | None = None
        fill_start: float
        if vertical:
            current = handle.center().y()
            if self._fill_from_zero and self.minimum() <= 0 <= self.maximum():
                zero_y = self._pixel_for_value(opt, groove, handle, 0)
                fill_start = zero_y
            else:
                fill_start = self._pixel_for_value(
                    opt, groove, handle, self.minimum())
            fill_rect = QRectF(
                track.left() + 1.0,
                min(fill_start, current),
                max(1.0, track.width() - 2.0),
                abs(current - fill_start),
            )
        else:
            current = handle.center().x()
            fill_start = track.left() + 1.0
            fill_rect = QRectF(
                fill_start,
                track.top() + 1.0,
                max(0.0, current - fill_start),
                max(1.0, track.height() - 2.0),
            )

        self._draw_fill(painter, track, fill_rect, vertical, enabled)
        if zero_y is not None:
            self._draw_zero_reference(painter, zero_y)
        self._draw_handle(painter, handle, enabled)

    def _draw_track(
        self, painter: QPainter, track: QRectF, vertical: bool, enabled: bool
    ) -> None:
        t = current_tokens()
        radius = 3.0
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int((120 if enabled else 70) * t.shadow_strength)))
        painter.drawRoundedRect(
            track.adjusted(-0.5, -0.5, 0.5, 0.5), radius + 0.5, radius + 0.5)

        dark = QColor(t.track_dark)
        mid = QColor(t.track_mid)
        light = QColor(t.track_light)
        if not enabled:
            dark = _lerp_color(dark, QColor(t.panel_bottom), 0.45)
            mid = _lerp_color(mid, QColor(t.panel_bottom), 0.45)
            light = _lerp_color(light, QColor(t.panel_bottom), 0.45)
        if vertical:
            gradient = QLinearGradient(track.left(), 0, track.right(), 0)
        else:
            gradient = QLinearGradient(0, track.top(), 0, track.bottom())
        gradient.setColorAt(0.0, dark)
        gradient.setColorAt(0.5, mid)
        gradient.setColorAt(1.0, light)
        painter.setBrush(gradient)
        painter.drawRoundedRect(track, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(
            QPen(_with_alpha(QColor(t.text_secondary), 40 if enabled else 22), 1.0))
        painter.drawRoundedRect(track.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        painter.restore()

    def _draw_ticks(
        self,
        painter: QPainter,
        opt: QStyleOptionSlider,
        groove: QRectF,
        handle: QRectF,
        track: QRectF,
        vertical: bool,
        enabled: bool,
    ) -> None:
        if opt.tickPosition == QSlider.TickPosition.NoTicks or opt.tickInterval <= 0:
            return
        t = current_tokens()
        interval = max(1, int(opt.tickInterval))
        painter.save()
        for value in range(self.minimum(), self.maximum() + 1, interval):
            pos = self._pixel_for_value(opt, groove, handle, value)
            is_zero = value == 0 and self.minimum() < 0 < self.maximum()
            alpha = (96 if is_zero else 46) if enabled else (42 if is_zero else 22)
            painter.setPen(
                QPen(_with_alpha(QColor(t.text_secondary), alpha), 1.0))
            length = 3.5 if is_zero else 2.5
            if vertical:
                painter.drawLine(
                    QPointF(track.left() - length - 1.0, pos),
                    QPointF(track.left() - 1.0, pos),
                )
                painter.drawLine(
                    QPointF(track.right() + 1.0, pos),
                    QPointF(track.right() + length + 1.0, pos),
                )
            else:
                painter.drawLine(
                    QPointF(pos, track.bottom() + 1.0),
                    QPointF(pos, track.bottom() + length + 1.0),
                )
        painter.restore()

    def _draw_fill(
        self,
        painter: QPainter,
        track: QRectF,
        fill_rect: QRectF,
        vertical: bool,
        enabled: bool,
    ) -> None:
        if fill_rect.width() <= 0 or fill_rect.height() <= 0:
            return
        t = current_tokens()
        painter.save()
        clip = QPainterPath()
        clip.addRoundedRect(track.adjusted(0.5, 0.5, -0.5, -0.5), 2.5, 2.5)
        painter.setClipPath(clip)
        top = QColor(t.fill_top)
        bottom = QColor(t.fill_bottom)
        if not enabled:
            top = _lerp_color(top, QColor(t.track_mid), 0.55)
            bottom = _lerp_color(bottom, QColor(t.track_mid), 0.55)
        if vertical:
            gradient = QLinearGradient(track.left(), 0, track.right(), 0)
        else:
            gradient = QLinearGradient(0, fill_rect.top(), 0, fill_rect.bottom())
        gradient.setColorAt(0.0, _with_alpha(top, 190 if enabled else 92))
        gradient.setColorAt(1.0, _with_alpha(bottom, 190 if enabled else 92))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRect(fill_rect)
        painter.restore()

    def _draw_zero_reference(self, painter: QPainter, zero_y: float) -> None:
        t = current_tokens()
        painter.save()
        painter.setPen(QPen(_with_alpha(QColor(t.accent), 34), 3.0))
        painter.drawLine(QPointF(0.5, zero_y), QPointF(self.width() - 0.5, zero_y))
        painter.setPen(QPen(QColor(t.zero_line), 1.0))
        painter.drawLine(QPointF(0.5, zero_y), QPointF(self.width() - 0.5, zero_y))
        painter.restore()

    def _draw_handle(
        self, painter: QPainter, handle: QRectF, enabled: bool
    ) -> None:
        t = current_tokens()
        pressed = self.isSliderDown()
        body = handle.adjusted(0.75, 0.75, -0.75, -0.75)
        if pressed:
            body = body.translated(0.0, 0.35)
        radius = min(body.width(), body.height()) / 2.0

        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int((80 if enabled else 40) * t.shadow_strength)))
        painter.drawRoundedRect(
            body.adjusted(-0.5, 1.0 if not pressed else 0.5, 0.5, 1.5),
            radius,
            radius,
        )

        if enabled:
            top = _lerp_color(
                QColor(t.handle_top), QColor(t.accent), self._hover_t * 0.35)
            bottom = _lerp_color(
                QColor(t.handle_bottom), QColor(t.accent), self._hover_t * 0.25)
            if pressed:
                top = _lerp_color(top, QColor(t.text_muted), 0.32)
                bottom = _lerp_color(bottom, QColor(t.text_muted), 0.32)
        else:
            top = _lerp_color(QColor(t.handle_top), QColor(t.panel_bottom), 0.55)
            bottom = _lerp_color(QColor(t.handle_bottom), QColor(t.panel_bottom), 0.55)

        gradient = QLinearGradient(body.topLeft(), body.bottomLeft())
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(0.5, _lerp_color(top, bottom, 0.42))
        gradient.setColorAt(1.0, bottom)
        painter.setBrush(gradient)
        painter.setPen(QPen(_with_alpha(QColor(t.handle_edge), 150 if enabled else 80), 1.0))
        painter.drawRoundedRect(body, radius, radius)

        # Fine top edge and an inner silver line keep the handle from looking flat.
        light = t.highlight_strength
        clip = QPainterPath()
        clip.addRoundedRect(body, radius, radius)
        painter.setClipPath(clip)
        painter.setPen(QPen(QColor(255, 255, 255, int((165 if enabled else 60) * light)), 1.0))
        painter.drawLine(
            QPointF(body.left() + radius * 0.75, body.top() + 1.0),
            QPointF(body.right() - radius * 0.75, body.top() + 1.0),
        )
        inner = QLinearGradient(body.topLeft(), body.bottomLeft())
        inner.setColorAt(0.0, QColor(255, 255, 255, int((34 if enabled else 0) * light)))
        inner.setColorAt(0.5, QColor(255, 255, 255, 0))
        painter.setPen(QPen(inner, 1.0))
        painter.drawRoundedRect(
            body.adjusted(1.0, 1.0, -1.0, -1.0), radius - 1.0, radius - 1.0)

        if self.hasFocus() and enabled:
            painter.setClipping(False)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_with_alpha(QColor(t.accent), 90), 1.0))
            painter.drawRoundedRect(
                body.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1.5, radius + 1.5)
        painter.restore()


class ZeroReferenceSlider(SilverSlider):
    """Vertical EQ fader with a silver 0 dB reference line and centre fill."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(Qt.Orientation.Vertical, parent)
        self._fill_from_zero = True
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


class DecibelSlider(QWidget):
    """Horizontal tone slider in dB (-12..+12, 0.5 dB steps) with readouts."""

    valueChanged = Signal(float)

    def __init__(self, title: str, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QHBoxLayout()
        title_label = QLabel(title)
        title_label.setObjectName("controlTitle")
        self._value_label = QLabel("0.0 dB")
        self._value_label.setObjectName("valueLabel")
        header.addWidget(title_label)
        header.addStretch()
        header.addWidget(self._value_label)
        layout.addLayout(header)

        self.slider = SilverSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(-120, 120)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setTickInterval(60)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider.valueChanged.connect(self._forward)
        layout.addWidget(self.slider)

    def _forward(self, raw: int) -> None:
        db = raw / 10.0
        self._value_label.setText(self._format(db))
        if not getattr(self, "_suspended", False):
            self.valueChanged.emit(db)

    @staticmethod
    def _format(db: float) -> str:
        sign = "+" if db > 0 else ""
        return f"{sign}{db:.1f} dB"

    def set_value(self, db: float, *, emit: bool = False) -> None:
        self._suspended = True
        try:
            self.slider.setValue(int(round(db * 10)))
        finally:
            self._suspended = False
        self._value_label.setText(self._format(db))
        if emit:
            self.valueChanged.emit(db)

    def value(self) -> float:
        return self.slider.value() / 10.0


# ---------------------------------------------------------------------------
# EQ band
# ---------------------------------------------------------------------------
class VerticalEQBand(QFrame):
    """One vertical band of the 10-band equalizer with frequency/dB labels."""

    valueChanged = Signal(int, float)  # band index, effective dB

    def __init__(self, index: int, freq_label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.index = index
        self.setObjectName("eqBand")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._hover_t = 0.0
        self._hover_active = False
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(170)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)
        self._hover_off_timer = QTimer(self)
        self._hover_off_timer.setSingleShot(True)
        self._hover_off_timer.setInterval(0)
        self._hover_off_timer.timeout.connect(self._clear_hover)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self._db_label = QLabel("0.0")
        self._db_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._db_label.setObjectName("valueLabel")
        self._db_label.setStyleSheet("font-size: 11px;")
        layout.addWidget(self._db_label)

        self.slider = ZeroReferenceSlider()
        self.slider.setRange(-120, 120)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setTickInterval(60)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBothSides)
        self.slider.setMinimumHeight(170)
        self.slider.setToolTip("Double-click to reset this band to 0 dB")
        self.slider.valueChanged.connect(self._forward)
        layout.addWidget(self.slider, 0, Qt.AlignmentFlag.AlignHCenter)

        self._freq_label = QLabel(freq_label)
        self._freq_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._freq_label.setObjectName("muted")
        self._freq_label.setStyleSheet("font-size: 11px;")
        layout.addWidget(self._freq_label)
        self._suspended = False

        # Hover follows the whole glass surface, not just the gaps around the
        # slider, so moving onto a child does not flicker the highlight off.
        for child in (self, self._db_label, self.slider, self._freq_label):
            child.installEventFilter(self)

    # -- hover ------------------------------------------------------------
    def _on_hover_value(self, value) -> None:
        self._hover_t = float(value)
        self.update()

    def _clear_hover(self) -> None:
        self._hover_active = False
        self._sync_hover()

    def _sync_hover(self) -> None:
        target = 1.0 if (self._hover_active or self.slider.hasFocus()) else 0.0
        if abs(self._hover_t - target) < 0.001:
            return
        _animate(self._hover_anim, self._hover_t, target)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self.slider and event.type() == QEvent.Type.MouseButtonDblClick:
            self.set_value(0.0, emit=True)
            return True
        if event.type() == QEvent.Type.Enter:
            # Entering any child keeps the whole glass surface highlighted.
            self._hover_active = True
            self._hover_off_timer.stop()
            self._sync_hover()
        elif event.type() == QEvent.Type.Leave:
            # Leave is followed synchronously by Enter when moving between the
            # band and its slider/labels, so a zero-delay check avoids flicker.
            self._hover_off_timer.start()
        elif event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._sync_hover()
        return super().eventFilter(watched, event)

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = current_tokens()
        radius = 12.0
        outer = QRectF(self.rect())
        body = outer.adjusted(0.75, 0.75, -0.75, -0.75)
        hover = self._hover_t
        shadow = t.shadow_strength
        light = t.highlight_strength

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int(46 * shadow)))
        painter.drawRoundedRect(
            outer.adjusted(0.0, 0.5, 0.0, 0.5), radius, radius)
        painter.setBrush(QColor(0, 0, 0, int(20 * shadow)))
        painter.drawRoundedRect(outer.adjusted(1.25, 1.25, -1.25, 1.0), radius, radius)

        top = _lerp_color(QColor(t.band_top), QColor(t.band_hover_top), hover)
        bottom = _lerp_color(QColor(t.band_bottom), QColor(t.band_hover_bottom), hover)
        gradient = QLinearGradient(body.topLeft(), body.bottomLeft())
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(0.5, _lerp_color(top, bottom, 0.55))
        gradient.setColorAt(1.0, bottom)
        painter.setBrush(gradient)
        painter.drawRoundedRect(body, radius, radius)

        path = QPainterPath()
        path.addRoundedRect(body, radius, radius)
        painter.save()
        painter.setClipPath(path)

        # Fine silver top-edge highlight.
        highlight = QLinearGradient(body.left(), body.top(), body.right(), body.top())
        highlight.setColorAt(0.0, QColor(255, 255, 255, 0))
        highlight.setColorAt(0.22, QColor(255, 255, 255, int(34 * light)))
        highlight.setColorAt(
            0.5, _with_alpha(QColor(t.accent), int((88 + 28 * hover) * light)))
        highlight.setColorAt(0.78, QColor(255, 255, 255, int(34 * light)))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(highlight, 1.0))
        painter.drawLine(
            QPointF(body.left() + 4.0, body.top() + 1.0),
            QPointF(body.right() - 4.0, body.top() + 1.0),
        )

        # Restrained inner rim.
        rim = QLinearGradient(body.topLeft(), body.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, int((24 if hover < 0.5 else 32) * light)))
        rim.setColorAt(0.5, QColor(255, 255, 255, int(7 * light)))
        rim.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim, 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.75, 0.75, -0.75, -0.75), radius - 0.75, radius - 0.75)

        shade = QLinearGradient(body.topLeft(), body.bottomLeft())
        shade.setColorAt(0.68, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, int(38 * shadow)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawRect(body)
        painter.restore()

        border = _lerp_color(
            QColor(t.band_border), QColor(t.text_faint), hover * 0.5)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.5, 0.5, -0.5, -0.5), radius - 0.5, radius - 0.5)

    def _forward(self, raw: int) -> None:
        db = raw / 10.0
        self._db_label.setText(self._format(db))
        if not self._suspended:
            self.valueChanged.emit(self.index, db)

    @staticmethod
    def _format(db: float) -> str:
        sign = "+" if db > 0 else ""
        return f"{sign}{db:.1f}"

    def set_value(self, db: float, *, emit: bool = False) -> None:
        self._suspended = True
        try:
            self.slider.setValue(int(round(db * 10)))
        finally:
            self._suspended = False
        self._db_label.setText(self._format(db))
        if emit:
            self.valueChanged.emit(self.index, db)

    def value(self) -> float:
        return self.slider.value() / 10.0


# ---------------------------------------------------------------------------
# profile cards
# ---------------------------------------------------------------------------
class ProfileButton(QPushButton):
    """Selectable profile card with custom silver/charcoal selected state."""

    def __init__(self, name: str, description: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._name = name
        self._description = description
        self.setObjectName("profileButton")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(76)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name)
        self.setAccessibleDescription(description)

        self._title_font = QFont(self.font())
        self._title_font.setPixelSize(15)
        self._title_font.setWeight(QFont.Weight.DemiBold)
        self._desc_font = QFont(self.font())
        self._desc_font.setPixelSize(11)

        self._hover_t = 0.0
        self._selected_t = 1.0 if self.isChecked() else 0.0
        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(150)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_value)
        self._selected_anim = QVariantAnimation(self)
        self._selected_anim.setDuration(190)
        self._selected_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._selected_anim.valueChanged.connect(self._on_selected_value)
        self.toggled.connect(self._on_toggled)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(190, 76)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(120, 76)

    # -- animation --------------------------------------------------------
    def _on_hover_value(self, value) -> None:
        self._hover_t = float(value)
        self.update()

    def _on_selected_value(self, value) -> None:
        self._selected_t = float(value)
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        if not self.isVisible():
            self._selected_t = target
            self.update()
            return
        if abs(self._selected_t - target) < 0.001:
            return
        _animate(self._selected_anim, self._selected_t, target)

    def enterEvent(self, event) -> None:  # noqa: N802
        if abs(self._hover_t - 1.0) > 0.001:
            _animate(self._hover_anim, self._hover_t, 1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if abs(self._hover_t) > 0.001:
            _animate(self._hover_anim, self._hover_t, 0.0)
        super().leaveEvent(event)

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = current_tokens()
        radius = 14.0
        outer = QRectF(self.rect())
        body = outer.adjusted(0.75, 0.75, -0.75, -0.75)
        sel = max(0.0, min(1.0, self._selected_t))
        hover = max(0.0, min(1.0, self._hover_t))
        pressed = self.isDown()
        shadow = t.shadow_strength
        light = t.highlight_strength

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, int(64 * shadow)))
        painter.drawRoundedRect(
            outer.adjusted(0.0, 0.5, 0.0, 1.5), radius, radius)
        if sel > 0.01:
            painter.setBrush(
                _with_alpha(QColor(t.card_border_selected), int(40 * sel)))
            painter.drawRoundedRect(
                outer.adjusted(-0.5, -0.5, 0.5, 0.5), radius + 1.0, radius + 1.0)

        top = _lerp_color(QColor(t.card_top), QColor(t.card_selected_top), sel)
        bottom = _lerp_color(QColor(t.card_bottom), QColor(t.card_selected_bottom), sel)
        top = _lerp_color(
            top,
            _lerp_color(QColor(t.card_hover_top), QColor(t.card_selected_hover_top), sel),
            hover,
        )
        bottom = _lerp_color(
            bottom,
            _lerp_color(
                QColor(t.card_hover_bottom), QColor(t.card_selected_hover_bottom), sel),
            hover,
        )
        if pressed:
            top = _lerp_color(top, QColor(t.button_pressed), 0.22)
            bottom = _lerp_color(bottom, QColor(t.button_pressed), 0.22)

        gradient = QLinearGradient(body.topLeft(), body.bottomLeft())
        gradient.setColorAt(0.0, top)
        gradient.setColorAt(0.58, _lerp_color(top, bottom, 0.6))
        gradient.setColorAt(1.0, bottom)
        painter.setBrush(gradient)
        painter.drawRoundedRect(body, radius, radius)

        path = QPainterPath()
        path.addRoundedRect(body, radius, radius)
        painter.save()
        painter.setClipPath(path)

        highlight_alpha = (34 + int(86 * sel) + int(18 * hover)) * light
        highlight = QLinearGradient(body.left(), body.top(), body.right(), body.top())
        highlight.setColorAt(0.0, QColor(255, 255, 255, 0))
        highlight.setColorAt(0.18, QColor(255, 255, 255, int(highlight_alpha * 0.45)))
        highlight.setColorAt(0.5, QColor(244, 244, 250, int(highlight_alpha)))
        highlight.setColorAt(0.82, QColor(255, 255, 255, int(highlight_alpha * 0.45)))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(QPen(highlight, 1.0))
        painter.drawLine(
            QPointF(body.left() + radius * 0.7, body.top() + 1.0),
            QPointF(body.right() - radius * 0.7, body.top() + 1.0),
        )

        rim = QLinearGradient(body.topLeft(), body.bottomLeft())
        rim.setColorAt(0.0, QColor(255, 255, 255, int((28 + int(26 * sel)) * light)))
        rim.setColorAt(0.6, QColor(255, 255, 255, int((6 + int(8 * sel)) * light)))
        rim.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(rim, 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.75, 0.75, -0.75, -0.75), radius - 0.75, radius - 0.75)
        painter.restore()

        border = _lerp_color(
            QColor(t.card_border), QColor(t.card_border_selected), sel)
        border = _lerp_color(border, QColor(t.text_secondary), hover * 0.18)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 1.0))
        painter.drawRoundedRect(
            body.adjusted(0.5, 0.5, -0.5, -0.5), radius - 0.5, radius - 0.5)

        # Selected silver accent hairline.
        if sel > 0.01:
            accent = QRectF(
                body.left() + 6.5,
                body.top() + 13.0,
                1.6,
                max(10.0, body.height() - 26.0),
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_with_alpha(QColor(t.card_text_selected), int(176 * sel)))
            painter.drawRoundedRect(accent, 0.8, 0.8)

        # Text.
        content = body.adjusted(14.0, 11.0, -14.0, -10.0)
        if pressed:
            content = content.translated(0.0, 1.0)
        title_color = _lerp_color(
            QColor(t.card_text), QColor(t.card_text_selected), sel)
        desc_color = _lerp_color(
            QColor(t.card_desc), QColor(t.card_desc_selected), sel)

        painter.setFont(self._title_font)
        title_metrics = painter.fontMetrics()
        title_rect = QRectF(
            content.left(), content.top(), content.width(), title_metrics.height() + 2)
        painter.setPen(title_color)
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._name,
        )

        desc_rect = QRectF(
            content.left(),
            title_rect.bottom() + 2.0,
            content.width(),
            max(1.0, content.bottom() - title_rect.bottom() - 2.0),
        )
        painter.setFont(self._desc_font)
        fm = painter.fontMetrics()
        max_lines = max(1, int(desc_rect.height() // max(1, fm.height())))
        _draw_wrapped_text(
            painter,
            self._description,
            self._desc_font,
            desc_color,
            desc_rect,
            max_lines=max_lines,
        )

        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(_with_alpha(QColor(t.accent), 100), 1.0))
            painter.drawRoundedRect(
                body.adjusted(2.0, 2.0, -2.0, -2.0), radius - 2.0, radius - 2.0)
