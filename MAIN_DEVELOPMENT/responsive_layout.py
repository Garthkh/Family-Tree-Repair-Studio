"""Q10D: common screen-aware widget chrome; no DPI override or tree geometry changes."""
from PySide6.QtCore import QSize
from PySide6.QtWidgets import (QApplication, QFrame, QScrollArea, QStackedWidget,
                               QSizePolicy)


def compact_screen(widget=None):
    screen = widget.screen() if widget is not None else QApplication.primaryScreen()
    if screen is None:
        return False
    area = screen.availableGeometry()
    # Based on Qt logical geometry, never the platform name or a DPI override.
    return area.width() <= 1450 or area.height() <= 820


def fit_initial_window(widget, preferred=None):
    """Choose a normal restore size once, before showing; no resize-event feedback."""
    screen = widget.screen() or QApplication.primaryScreen()
    if screen is None:
        return
    area = screen.availableGeometry()
    # Leave room for native window decorations and the taskbar, even when a
    # duplicated display reports its entire geometry as available.
    limit_w = max(1, area.width() - 48)
    limit_h = max(1, area.height() - 80)
    w, h = preferred or (limit_w, limit_h)
    w, h = min(w, limit_w), min(h, limit_h)
    widget.resize(w, h)
    widget.move(area.x() + max(0, (area.width()-w)//2),
                area.y() + max(0, (area.height()-h-32)//2))


class ActivePageStack(QStackedWidget):
    """Hidden pages must not impose their wider/taller size hints on active UI."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.currentChanged.connect(self._page_changed)

    def _page_changed(self, _index):
        self.updateGeometry()

    def minimumSizeHint(self):
        page = self.currentWidget()
        if page is None:
            return super().minimumSizeHint()
        m = self.contentsMargins()
        return page.minimumSizeHint().expandedTo(page.minimumSize()).expandedTo(QSize(0,0)) + QSize(m.left()+m.right(), m.top()+m.bottom())

    def sizeHint(self):
        page = self.currentWidget()
        if page is None:
            return super().sizeHint()
        m = self.contentsMargins()
        return (page.sizeHint() + QSize(m.left()+m.right(), m.top()+m.bottom())).expandedTo(self.minimumSizeHint())


def scrollable_page(page):
    """Fallback for small restored windows: keep full text and all controls reachable."""
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    area.setWidget(page)
    return area


def compact_button(button):
    # Change padding only; preserve font, colour, labels and click handlers.
    button.setStyleSheet(button.styleSheet() + ' QPushButton { padding: 3px 5px; }')


def compact_layout(layout, margin=3, spacing=3):
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
