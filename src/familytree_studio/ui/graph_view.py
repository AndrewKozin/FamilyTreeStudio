"""Scene and card rendering for the family graph (PySide6)."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from ..core.viewmodel import GraphModel, PersonCard
from ..layouts import CARD_H, CARD_W, Box, Edge, Layout
from .theme import DARK, Palette

__all__ = ["CardItem", "EdgeItem", "GraphView"]

_CARD_RADIUS = 14.0
_AVATAR_R = 21.0


def _blend(first: str, second: str, amount: float) -> QColor:
    """Mix two colours, ``amount`` = share of ``first``."""
    a = QColor(first)
    b = QColor(second)
    return QColor(
        int(a.red() * amount + b.red() * (1 - amount)),
        int(a.green() * amount + b.green() * (1 - amount)),
        int(a.blue() * amount + b.blue() * (1 - amount)),
    )


def _towards(start: QPointF, target: QPointF, distance: float) -> QPointF:
    dx = target.x() - start.x()
    dy = target.y() - start.y()
    length = (dx * dx + dy * dy) ** 0.5
    if length == 0:
        return start
    step = min(distance, length / 2)
    return QPointF(start.x() + dx / length * step, start.y() + dy / length * step)


def rounded_polyline(points: tuple[tuple[float, float], ...], radius: float = 10.0) -> QPainterPath:
    """Build an orthogonal path with rounded corners."""
    coords = [QPointF(x, y) for x, y in points]
    path = QPainterPath(coords[0])
    for index in range(1, len(coords) - 1):
        current = coords[index]
        path.lineTo(_towards(current, coords[index - 1], radius))
        path.quadTo(current, _towards(current, coords[index + 1], radius))
    path.lineTo(coords[-1])
    return path


class CardItem(QGraphicsObject):
    """One person card, drawn entirely by us."""

    clicked = Signal(str)
    activated = Signal(str)
    avatarClicked = Signal(str)

    def __init__(
        self,
        card: PersonCard,
        box: Box,
        palette: Palette = DARK,
        focus: bool = False,
        shadows: bool = True,
        parent: QGraphicsItem | None = None,
    ) -> None:
        super().__init__(parent)
        self.card = card
        self.box_data = box
        self._palette = palette
        self._focus = focus
        self._hover = False
        self._compact = False
        self._photo = QPixmap(card.photo) if card.photo else QPixmap()

        self.setPos(QPointF(box.x, box.y))
        self.setZValue(3 if focus else 1)
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)

        self._font_name = QFont()
        self._font_name.setPointSizeF(11.0)
        self._font_name.setWeight(QFont.Weight.DemiBold)

        self._font_small = QFont()
        self._font_small.setPointSizeF(9.0)

        self._font_initials = QFont()
        self._font_initials.setPointSizeF(10.5)
        self._font_initials.setWeight(QFont.Weight.Bold)

        self._font_compact = QFont()
        self._font_compact.setPointSizeF(13.5)
        self._font_compact.setWeight(QFont.Weight.DemiBold)

        if shadows and focus:
            effect = QGraphicsDropShadowEffect()
            effect.setBlurRadius(26)
            effect.setOffset(0, 6)
            effect.setColor(QColor(0, 0, 0, 110))
            self.setGraphicsEffect(effect)

    # -- geometry ---------------------------------------------------------

    def boundingRect(self) -> QRectF:
        margin = 10.0
        return QRectF(-margin, -margin, CARD_W + margin * 2, CARD_H + margin * 2)

    def set_compact(self, compact: bool) -> None:
        if compact != self._compact:
            self._compact = compact
            self.update()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def set_focus(self, focus: bool) -> None:
        self._focus = focus
        self.setZValue(3 if focus else 1)
        self.update()

    def hoverEnterEvent(self, event) -> None:  # noqa: ANN001
        self._hover = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverMoveEvent(self, event) -> None:  # noqa: ANN001
        on_avatar = self._hit_avatar(event.pos())
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if on_avatar else Qt.CursorShape.ArrowCursor
        )
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: ANN001
        self._hover = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().hoverLeaveEvent(event)

    def _hit_avatar(self, pos: QPointF) -> bool:
        """True when a point in item coordinates lands on the round photo."""
        center = QPointF(30.0, CARD_H / 2)
        delta_x = pos.x() - center.x()
        delta_y = pos.y() - center.y()
        radius = _AVATAR_R + 6.0
        return delta_x * delta_x + delta_y * delta_y <= radius * radius

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            if self._hit_avatar(event.pos()):
                self.avatarClicked.emit(self.card.ref)
            else:
                self.clicked.emit(self.card.ref)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit(self.card.ref)
        super().mouseDoubleClickEvent(event)

    # -- painting ---------------------------------------------------------

    def paint(self, painter: QPainter, option, widget=None) -> None:  # noqa: ANN001
        palette = self._palette
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(0.0, 0.0, CARD_W, CARD_H)
        path = QPainterPath()
        path.addRoundedRect(rect, _CARD_RADIUS, _CARD_RADIUS)

        base = QColor(palette.card_selected if self._focus else palette.card)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0.0, base.lighter(112))
        gradient.setColorAt(1.0, base)
        painter.setBrush(QBrush(gradient))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)

        strip_color = QColor(palette.sex_color(self.card.sex))
        painter.save()
        painter.setClipPath(path)
        painter.setBrush(strip_color)
        painter.drawRect(QRectF(0.0, 0.0, 4.0, CARD_H))
        painter.restore()

        border = QColor(palette.accent if (self._focus or self._hover) else palette.stroke)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border, 2.0 if self._focus else 1.4))
        painter.drawPath(path)

        self._paint_avatar(painter, strip_color)

        text_left = 58
        text_width = int(CARD_W - text_left - 16)

        if self._compact:
            painter.setFont(self._font_compact)
            painter.setPen(QColor(palette.text))
            metrics = QFontMetrics(self._font_compact)
            painter.drawText(
                QRectF(text_left, 0, text_width, CARD_H),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                metrics.elidedText(self.card.name, Qt.TextElideMode.ElideRight, text_width),
            )
            return

        painter.setFont(self._font_name)
        painter.setPen(QColor(palette.text))
        metrics = QFontMetrics(self._font_name)
        elided = metrics.elidedText(self.card.name, Qt.TextElideMode.ElideRight, text_width)
        painter.drawText(
            QRectF(text_left, 16, text_width, 22),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            elided,
        )

        painter.setFont(self._font_small)
        metrics_small = QFontMetrics(self._font_small)
        painter.setPen(QColor(palette.text_dim))
        if self.card.lifespan:
            painter.drawText(
                QRectF(text_left, 40, text_width, 16),
                int(Qt.AlignmentFlag.AlignLeft),
                self.card.lifespan,
            )
        if self.card.place:
            place = metrics_small.elidedText(self.card.place, Qt.TextElideMode.ElideRight, text_width)
            painter.drawText(
                QRectF(text_left, 58, text_width, 16), int(Qt.AlignmentFlag.AlignLeft), place
            )

        if self.card.issues:
            self._paint_badge(painter)

    def _paint_avatar(self, painter: QPainter, strip: QColor) -> None:
        center = QPointF(30.0, CARD_H / 2)
        ring = _blend(strip.name(), self._palette.card, 0.6)

        if not self._photo.isNull():
            painter.save()
            clip = QPainterPath()
            clip.addEllipse(center, _AVATAR_R, _AVATAR_R)
            painter.setClipPath(clip)
            size = int(_AVATAR_R * 4)
            scaled = self._photo.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(
                QPointF(center.x() - scaled.width() / 2.0, center.y() - scaled.height() / 2.0),
                scaled,
            )
            painter.restore()
        else:
            fill = _blend(strip.name(), self._palette.card, 0.28)
            painter.setBrush(fill)
            painter.setPen(QPen(ring, 1.2))
            painter.drawEllipse(center, _AVATAR_R, _AVATAR_R)

            painter.setFont(self._font_initials)
            painter.setPen(QColor(self._palette.text))
            painter.drawText(
                QRectF(center.x() - _AVATAR_R, center.y() - _AVATAR_R, _AVATAR_R * 2, _AVATAR_R * 2),
                int(Qt.AlignmentFlag.AlignCenter),
                self.card.initials,
            )
            return

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ring, 1.6))
        painter.drawEllipse(center, _AVATAR_R, _AVATAR_R)

    def _paint_badge(self, painter: QPainter) -> None:
        text = str(min(self.card.issues, 99))
        radius = 9.0
        center = QPointF(CARD_W - 14, 14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._palette.danger))
        painter.drawEllipse(center, radius, radius)
        font = QFont(self._font_small)
        font.setPointSizeF(7.5)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(
            QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2),
            int(Qt.AlignmentFlag.AlignCenter),
            text,
        )


class EdgeItem(QGraphicsPathItem):
    """Orthogonal connector, kept thin and calm."""

    def __init__(self, edge: Edge, palette: Palette = DARK) -> None:
        super().__init__(rounded_polyline(edge.points))
        self._palette = palette
        self.setZValue(0)
        self._apply_pen(False)

    def _apply_pen(self, highlight: bool) -> None:
        color = QColor(self._palette.accent if highlight else self._palette.stroke)
        pen = QPen(color, 1.6 if highlight else 1.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self.setPen(pen)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._apply_pen(False)

    def set_highlight(self, highlight: bool) -> None:
        self._apply_pen(highlight)


class GraphView(QGraphicsView):
    """Zoomable, pannable canvas with generation bands and a minimap."""

    personClicked = Signal(str)
    personActivated = Signal(str)
    avatarClicked = Signal(str)

    MIN_SCALE = 0.15
    MAX_SCALE = 3.0
    MIN_READABLE_SCALE = 0.62

    def __init__(self, palette: Palette = DARK, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self._palette = palette
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._cards: dict[str, CardItem] = {}
        self._edges: list[EdgeItem] = []
        self._labels: list[QGraphicsSimpleTextItem] = []
        self._animations: list[QPropertyAnimation] = []
        self._panning = False
        self._pan_origin = QPointF()
        self._layout: Layout | None = None

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QBrush(QColor(palette.bg)))
        self.setCacheMode(QGraphicsView.CacheModeFlag.CacheBackground)

    # -- palette ----------------------------------------------------------

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.setBackgroundBrush(QBrush(QColor(palette.bg)))
        for card in self._cards.values():
            card.set_palette(palette)
        for edge in self._edges:
            edge.set_palette(palette)
        self.viewport().update()

    # -- content ----------------------------------------------------------

    def show_layout(
        self,
        layout: Layout,
        model: GraphModel,
        focus: str = "",
        animate: bool = True,
        fit: bool = True,
    ) -> None:
        self._layout = layout
        self._scene.clear()
        self._cards.clear()
        self._edges.clear()
        self._labels.clear()
        self._animations.clear()

        shadows = len(layout.boxes) <= 300
        for edge in layout.edges:
            item = EdgeItem(edge, self._palette)
            self._scene.addItem(item)
            self._edges.append(item)

        for box in layout.boxes:
            card = model.card(box.ref)
            if card is None:
                continue
            item = CardItem(
                card=card,
                box=box,
                palette=self._palette,
                focus=box.ref == focus,
                shadows=shadows,
            )
            item.clicked.connect(self.personClicked)
            item.activated.connect(self.personActivated)
            item.avatarClicked.connect(self.avatarClicked)
            self._scene.addItem(item)
            self._cards[box.ref] = item

            if animate:
                item.setScale(0.94)
                animation = QPropertyAnimation(item, b"scale", self)
                animation.setDuration(180)
                animation.setStartValue(0.94)
                animation.setEndValue(1.0)
                animation.setEasingCurve(QEasingCurve.Type.OutCubic)
                animation.start()
                self._animations.append(animation)

        for label in layout.labels:
            localized = {
                "Фокус": self.tr("Фокус"),
                "Родители": self.tr("Родители"),
                "Деды": self.tr("Деды"),
                "Прадеды": self.tr("Прадеды"),
                "Прапрадеды": self.tr("Прапрадеды"),
                "5-е поколение": self.tr("5-е поколение"),
                "6-е поколение": self.tr("6-е поколение"),
                "Дети": self.tr("Дети"),
                "Внуки": self.tr("Внуки"),
                "Правнуки": self.tr("Правнуки"),
                "Праправнуки": self.tr("Праправнуки"),
                "5-е поколение вниз": self.tr("5-е поколение вниз"),
            }.get(label.text, label.text)
            text = QGraphicsSimpleTextItem(localized.upper())
            font = QFont()
            font.setPointSizeF(8.5)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
            text.setFont(font)
            text.setBrush(QBrush(QColor(self._palette.text_dim)))
            text.setPos(-148.0, label.y + CARD_H / 2 - 9)
            self._scene.addItem(text)
            self._labels.append(text)

        self._scene.setSceneRect(
            QRectF(-156.0, -40.0, layout.width + 200.0, layout.height + 110.0)
        )
        if fit:
            self.fit_to_view(min_scale=self.MIN_READABLE_SCALE)

    def _apply_compact(self) -> None:
        scale = self.transform().m11()
        compact = scale < 0.55
        for card in self._cards.values():
            card.set_compact(compact)
        for label_item in self._labels:
            label_item.setVisible(not compact)

    @property
    def card_count(self) -> int:
        """How many person cards are currently in the scene."""
        return len(self._cards)

    @property
    def edge_count(self) -> int:
        """How many connector lines are currently in the scene."""
        return len(self._edges)

    def fit_to_view(self, min_scale: float = 0.0) -> None:
        """Fit the whole graph, but never below ``min_scale`` (readability first)."""
        rect = self._scene.sceneRect()
        if rect.isEmpty():
            return
        self.resetTransform()
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        scale = self.transform().m11()
        if min_scale and scale < min_scale:
            self.scale(min_scale / scale, min_scale / scale)
            focus_box = self._layout.box_for(self._layout.focus) if self._layout else None
            if focus_box is not None:
                self.centerOn(QPointF(focus_box.center_x, focus_box.center_y))
        elif scale > 1.0:
            self.scale(1.0 / scale, 1.0 / scale)
        self._apply_compact()

    def focus_on(self, ref: str) -> None:
        card = self._cards.get(ref)
        if card is not None:
            self.centerOn(card)

    def zoom(self, factor: float) -> None:
        current = self.transform().m11()
        if current <= 0:
            return
        target = max(self.MIN_SCALE, min(self.MAX_SCALE, current * factor))
        self.scale(target / current, target / current)
        self._apply_compact()

    # -- interaction ------------------------------------------------------

    def wheelEvent(self, event) -> None:  # noqa: ANN001
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            steps = event.angleDelta().y() / 120.0
            self.zoom(1.15**steps)
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = True
            self._pan_origin = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001
        if self._panning:
            delta = event.position() - self._pan_origin
            self._pan_origin = event.position()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001
        if self._panning and event.button() == Qt.MouseButton.MiddleButton:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- background -------------------------------------------------------

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: ANN001
        painter.fillRect(rect, QColor(self._palette.bg))

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(self._palette.bg_alt))
        gradient.setColorAt(0.55, QColor(self._palette.bg))
        gradient.setColorAt(1.0, QColor(self._palette.bg))
        painter.fillRect(rect, gradient)

        grid_color = QColor(self._palette.grid)
        step = 32
        left = int(rect.left()) - (int(rect.left()) % step)
        top = int(rect.top()) - (int(rect.top()) % step)
        points = []
        x = left
        while x < rect.right() and len(points) < 4000:
            y = top
            while y < rect.bottom() and len(points) < 4000:
                points.append(QPointF(x, y))
                y += step
            x += step
        if points:
            painter.setPen(QPen(grid_color, 1.8))
            painter.drawPoints(QPolygonF(points))

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:  # noqa: ANN001
        super().drawForeground(painter, rect)
        if len(self._cards) < 40 or self._layout is None:
            return

        painter.save()
        painter.resetTransform()
        viewport = self.viewport().rect()
        map_w, map_h, margin = 168.0, 116.0, 14.0
        frame = QRectF(
            viewport.width() - map_w - margin,
            viewport.height() - map_h - margin,
            map_w,
            map_h,
        )
        painter.setPen(QPen(QColor(self._palette.stroke), 1.0))
        painter.setBrush(QBrush(QColor(self._palette.bg_alt)))
        painter.drawRoundedRect(frame, 6.0, 6.0)

        scene_rect = self._scene.sceneRect()
        if scene_rect.width() > 0 and scene_rect.height() > 0:
            inner = frame.adjusted(6.0, 6.0, -6.0, -6.0)
            scale = min(inner.width() / scene_rect.width(), inner.height() / scene_rect.height())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(self._palette.text_dim)))
            for box in self._layout.boxes:
                x = inner.left() + (box.x - scene_rect.left()) * scale
                y = inner.top() + (box.y - scene_rect.top()) * scale
                painter.drawRect(QRectF(x, y, 3.0, 2.0))

            visible = self.mapToScene(viewport).boundingRect()
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(self._palette.accent), 1.2))
            painter.drawRect(
                QRectF(
                    inner.left() + (visible.left() - scene_rect.left()) * scale,
                    inner.top() + (visible.top() - scene_rect.top()) * scale,
                    visible.width() * scale,
                    visible.height() * scale,
                )
            )
        painter.restore()



