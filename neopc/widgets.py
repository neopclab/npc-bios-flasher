"""Small display controls shared by the desktop pages."""
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QListView, QSizePolicy, QWidget

from .schematics import diagram
from .theme import ACCENT, SUBTLE, icon


def glyph(name, size=18, color=SUBTLE):
    label = QLabel()
    label.setAlignment(Qt.AlignCenter)
    label.setPixmap(icon(name,color).pixmap(QSize(size,size),label.devicePixelRatioF()))
    return label


def text_label(text, style="", *, wrap=False):
    label = QLabel()
    label.setTextFormat(Qt.PlainText)
    label.setText(text)
    label.setWordWrap(wrap)
    if style:
        label.setObjectName(style)
    return label


class FileName(QLabel):
    """Show both ends of a long filename while keeping its full path available."""
    def __init__(self,path):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setText(path.name)
        self.setObjectName("fileName")
        self.setToolTip(str(path))
        self.setAccessibleDescription(str(path))
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setPen(self.palette().windowText().color())
        title = self.fontMetrics().elidedText(self.text(),Qt.ElideMiddle,self.width())
        painter.drawText(self.rect(),Qt.AlignVCenter | Qt.AlignLeft,title)
        painter.end()


class Picker(QComboBox):
    """Use the full adapter identity in the menu, with a shorter card title."""
    def __init__(self):
        super().__init__()
        self.setProperty("customArrow",True)
        self.setView(QListView())
        self.setCursor(Qt.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)

    def showPopup(self):
        if self.count():
            width = self.view().sizeHintForColumn(0) + 32
            self.view().setMinimumWidth(min(width, self.screen().availableGeometry().width() - 30))
        super().showPopup()

    def wheelEvent(self,event):
        # Scrolling through a page must not silently select a different target.
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()

    def paintEvent(self,event):
        card = self.objectName() == "cardDevice"
        if not card:
            super().paintEvent(event)
        painter = QPainter(self)
        arrow_x = self.width()-23
        if card:
            if self.hasFocus() or self.underMouse():
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setPen(QPen(QColor(ACCENT)) if self.hasFocus() else Qt.NoPen)
                painter.setBrush(QColor(255,166,192,24))
                painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),5,5)
            name = self.currentData() or self.currentText().split("   ·   PCI ")[0] or self.placeholderText()
            metrics = self.fontMetrics()
            if metrics.horizontalAdvance(name) > self.width()-25:
                font = self.font()
                font.setPixelSize(16)
                painter.setFont(font)
                metrics = QFontMetrics(font)
            title = metrics.elidedText(name, Qt.ElideMiddle, max(0,self.width()-25))
            painter.setPen(QColor("#fff4f7"))
            painter.drawText(self.rect().adjusted(0,0,-20,0),Qt.AlignVCenter | Qt.AlignLeft,title)
            arrow_x = min(arrow_x,metrics.horizontalAdvance(title)+6)
        if self.count():
            icon("down",ACCENT if card else SUBTLE).paint(painter,QRect(arrow_x,(self.height()-16)//2,16,16))
        painter.end()


class Toggle(QCheckBox):
    """A full-row click target with native checkbox state and keyboard handling."""
    def __init__(self,text):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)

    def sizeHint(self):
        metrics = self.fontMetrics()
        return QSize(50 + metrics.horizontalAdvance(self.text()),max(28,metrics.height()+6))

    def hitButton(self,point):
        return self.rect().contains(point)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(.55)
        y = (self.height()-18)/2
        track = QRectF(3,y,32,18)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#e75981" if self.isChecked() else "#765160" if self.underMouse() else "#614351"))
        painter.drawRoundedRect(track,9,9)
        painter.setBrush(QColor("#fffbfc" if self.isChecked() else "#e5cdd6"))
        painter.drawEllipse(QPointF(26 if self.isChecked() else 12,y+9),6.6,6.6)
        if self.hasFocus():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(ACCENT),1))
            painter.drawRoundedRect(track.adjusted(-2,-2,2,2),11,11)
        painter.setPen(QColor("#f3dfe7"))
        painter.drawText(self.rect().adjusted(44,0,-1,0),Qt.AlignLeft | Qt.AlignVCenter,self.text())
        painter.end()


class HardwareCard(QWidget):
    """Keep text and hardware artwork in separate parts of the card at every width."""
    def __init__(self,kind,family):
        super().__init__()
        self.is_gpu = kind == "gpu"
        self.art = diagram(kind,family)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.setMinimumHeight(124)
        self.setObjectName("hardwareCard")

    def resizeEvent(self,event):
        width = self.width()
        limit = min(264,round(self.height()*1.55)) if self.is_gpu else min(220,round(self.height()*1.43))
        artwork = max(0,min(limit,round(width*.4),width-(306 if self.is_gpu else 218)))
        if artwork < 76:
            artwork = 0
        self.layout().setContentsMargins(20,6,artwork+16,6)
        self.art_width = artwork
        super().resizeEvent(event)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        bounds = QRectF(self.rect()).adjusted(.5,.5,-.5,-.5)
        shape = QPainterPath()
        shape.addRoundedRect(bounds,16,16)
        painter.setClipPath(shape)
        wash = QLinearGradient(bounds.topLeft(),bounds.bottomRight())
        wash.setColorAt(0,QColor("#3d1929" if self.is_gpu else "#311924"))
        wash.setColorAt(1,QColor("#661934" if self.is_gpu else "#45182c"))
        painter.fillRect(bounds,wash)
        width = self.width()
        height = self.height()
        light = QRadialGradient(width*.82,height*.4,width*.5)
        light.setColorAt(0,QColor(224,55,99,114 if self.is_gpu else 78))
        light.setColorAt(1,QColor(146,18,61,0))
        painter.fillRect(bounds,light)
        painter.setPen(QPen(QColor(255,181,199,40),1.3))
        for x in range(width-8,int(width*.52),-13):
            for y in range(8,height,13):
                painter.drawPoint(x,y)
        painter.setPen(QPen(QColor(255,168,196,36),1.1))
        for radius in (80,108,136):
            painter.drawEllipse(QPointF(width-92,height*.6),radius,radius)
        art_width = getattr(self,"art_width",0)
        if art_width:
            size = self.art.size().scaled(art_width,height-12,Qt.KeepAspectRatio)
            target = QRect(width-10-(art_width+size.width())//2,(height-size.height())//2,
                           size.width(),size.height())
            painter.drawPixmap(target,self.art)
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#763149" if self.is_gpu else "#613046"),1))
        painter.drawPath(shape)
        painter.end()
