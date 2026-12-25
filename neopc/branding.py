"""NeoPC application mark and startup screen."""
from PySide6.QtCore import QByteArray, QElapsedTimer, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

from .schematics import diagram


ICON_SIZES = (16,24,32,48,64,128,256)
MARK = b"""
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="wine" x1="0" y1="0" x2=".75" y2="1">
      <stop stop-color="#fa7390"/><stop offset=".5" stop-color="#bc2956"/><stop offset="1" stop-color="#780b36"/>
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="62" height="62" rx="17" fill="url(#wine)" stroke="#ed658f" stroke-width="1.4"/>
  <path d="M10 48 20 16h9l11 19 6-19h9L45 48h-9L25 29l-6 19Z" fill="#fffbf9"/>
  <path d="m20 16 5 13-6 19h-9Z" fill="#ffe0e9"/>
  <path d="M45 48 40 35l6-19h9Z" fill="#ffc2d3"/>
</svg>
"""


def brand_image(size):
    image = QImage(size,size,QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(MARK)).render(painter)
    painter.end()
    return image


def brand_pixmap(size):
    return QPixmap.fromImage(brand_image(size))


def app_icon():
    result = QIcon()
    for size in ICON_SIZES:
        result.addPixmap(brand_pixmap(size))
    return result


class Logo(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setFixedSize(230,84)
        self.setAccessibleName("NeoPC")
        self.mark = brand_pixmap(192)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(QRect(10,10,64,64),self.mark)
        painter.setFont(QFont("Segoe UI",28,QFont.Bold))
        painter.setPen(QColor("#ffeff4"))
        painter.drawText(QRect(88,0,142,82),Qt.AlignVCenter,"NeoPC")
        painter.end()


class BootScreen(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__(None,Qt.SplashScreen | Qt.FramelessWindowHint)
        self.setWindowTitle("NeoPC GPU BIOS Flasher")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(474,188)
        self.mark = brand_pixmap(128)
        self.gpu = diagram("gpu",None)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.step)

    def showEvent(self,event):
        self.clock.start()
        self.timer.start()

    def step(self):
        self.update()
        if self.clock.elapsed() >= 3000:
            self.timer.stop()
            self.finished.emit()
            self.close()

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        wash = QLinearGradient(0,0,474,188)
        wash.setColorAt(0,QColor("#21101b"))
        wash.setColorAt(1,QColor("#681932"))
        painter.setPen(QColor("#89415a"))
        painter.setBrush(wash)
        painter.drawRoundedRect(QRectF(.5,.5,473,187),18,18)
        painter.drawPixmap(QRect(27,38,53,53),self.mark)
        painter.setPen(QColor("#fff2f5"))
        painter.setFont(QFont("Segoe UI",17,QFont.Bold))
        painter.drawText(92,62,"NeoPC")
        painter.setFont(QFont("Segoe UI",10))
        painter.setPen(QColor("#e4bbc9"))
        painter.drawText(93,83,"GPU BIOS Flasher")
        painter.drawPixmap(QRect(265,15,188,107),self.gpu)
        progress = min(max(0,self.clock.elapsed())/3000,1)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#814258"))
        painter.drawRoundedRect(QRectF(28,128,418,4),2,2)
        painter.setBrush(QColor("#ff9ab4"))
        painter.drawRoundedRect(QRectF(28,128,418*progress,4),2,2)
        painter.setPen(QColor("#f2d6de"))
        painter.drawText(28,159,"Starting…")
        painter.drawText(QRect(370,141,76,24),Qt.AlignRight | Qt.AlignVCenter,f"{int(progress*100)}%")
        painter.end()
