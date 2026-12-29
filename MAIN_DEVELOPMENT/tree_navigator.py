"""Reusable overview of a QGraphicsView, with click/drag navigation."""
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QWidget, QPushButton, QGraphicsRectItem, QGraphicsLineItem

class TreeNavigator(QWidget):
    def __init__(self, view):
        super().__init__(view)
        self.view=view
        self.focal=None
        self.resize(260,145)
        self.setToolTip('Click or drag to navigate the tree')
        self.expanded=False
        self.button=QPushButton('Navigator +',self)
        self.button.clicked.connect(self.toggle)
        self.set_expanded(False)
        view.horizontalScrollBar().valueChanged.connect(self.update)
        view.verticalScrollBar().valueChanged.connect(self.update)
    def toggle(self):
        self.set_expanded(not self.expanded)
    def set_expanded(self, expanded):
        self.expanded=expanded
        self.resize(260,145) if expanded else self.resize(110,30)
        self.button.setText('−' if expanded else 'Navigator +')
        self.button.setGeometry(self.width()-28,2,26,22) if expanded else self.button.setGeometry(0,0,110,30)
        self.reposition()
    def reposition(self):
        v=self.view.viewport().geometry()
        self.move(v.left()+10,max(v.top(),v.bottom()-self.height()-9))
        self.raise_()
        self.update()
    def geometry_map(self):
        bounds=self.view.scene().sceneRect()
        if bounds.isEmpty(): return None
        s=min((self.width()-16)/bounds.width(),(self.height()-28)/bounds.height())
        target=QRectF((self.width()-bounds.width()*s)/2,20+(self.height()-28-bounds.height()*s)/2,bounds.width()*s,bounds.height()*s)
        return bounds,target,s
    def paintEvent(self,event):
        if not self.expanded: return
        p=QPainter(self); p.fillRect(self.rect(),QColor('#ffffff')); p.setPen(QColor('#45627b')); p.drawRect(self.rect().adjusted(0,0,-1,-1)); p.drawText(8,15,'Tree Navigator')
        mapping=self.geometry_map()
        if not mapping or not self.view.scene().items(): return
        bounds,target,s=mapping
        def mapped(pt): return target.topLeft()+(pt-bounds.topLeft())*s
        p.save(); p.setClipRect(target)
        for item in self.view.scene().items(Qt.SortOrder.AscendingOrder):
            if isinstance(item,QGraphicsLineItem):
                p.setPen(QPen(item.pen().color(),1)); ln=item.line()
                p.drawLine(mapped(item.mapToScene(ln.p1())),mapped(item.mapToScene(ln.p2())))
            elif isinstance(item,QGraphicsRectItem) and item.rect().width()>100:
                r=item.sceneBoundingRect(); a=mapped(r.topLeft()); b=mapped(r.bottomRight())
                p.setPen(QPen(QColor('#45627b'),1)); p.setBrush(item.brush()); p.drawRect(QRectF(a,b))
        p.restore()
        visible=self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        rect=QRectF(mapped(visible.topLeft()),mapped(visible.bottomRight())).intersected(target)
        p.setPen(QPen(QColor('#1475c4'),2)); p.setBrush(QColor(20,117,196,35)); p.drawRect(rect)
        if self.focal is not None:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor('#d32f2f')); p.drawEllipse(mapped(self.focal),4,4)
    def navigate(self,event):
        if not self.expanded:return
        mapping=self.geometry_map()
        if not mapping:return
        bounds,target,s=mapping
        pos=event.position(); x=max(target.left(),min(target.right(),pos.x())); y=max(target.top(),min(target.bottom(),pos.y()))
        self.view.centerOn(bounds.topLeft()+(QPointF(x,y)-target.topLeft())/s); self.update()
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.navigate(event)
    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.MouseButton.LeftButton:self.navigate(event)
