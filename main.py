import sys
import math
import random
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QTimer, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont

NUM_SEGMENTS = 16
BASE_LEN = 28
TAPER    = 0.88
SEG_LENS = [BASE_LEN * (TAPER ** i) for i in range(NUM_SEGMENTS)]
GRAVITY  = 0.15
DAMPING  = 0.85

GRIP_W  = 14
GRIP_H  = 50
GUARD_H = 10

TIP_OX = -20
TIP_OY = -23

WORDS = ["Hoch!", "휙!", "팍!", "쐐!", "탁!", "크악!", "퍽!"]

def max_angle_for(i):
    t = i / (NUM_SEGMENTS - 1)
    return math.radians(3 + t * 10)

def constrain_angle(pn, cn, nn, max_a):
    dx1 = cn[0]-pn[0]; dy1 = cn[1]-pn[1]
    dx2 = nn[0]-cn[0]; dy2 = nn[1]-cn[1]
    a1   = math.atan2(dy1, dx1)
    diff = math.atan2(dy2, dx2) - a1
    while diff >  math.pi: diff -= 2*math.pi
    while diff < -math.pi: diff += 2*math.pi
    if abs(diff) > max_a:
        na = a1 + math.copysign(max_a, diff)
        L  = math.hypot(dx2, dy2)
        nn[0] = cn[0] + math.cos(na)*L
        nn[1] = cn[1] + math.sin(na)*L


class PopText:
    """메이플 스타일 팝업 텍스트"""
    def __init__(self, x, y, text):
        self.x = x
        self.y = y
        self.text = text
        self.life = 40        # 프레임 수
        self.max_life = 40
        self.vy = -3.5        # 위로 올라감
        self.scale = 0.0

    def update(self):
        self.life -= 1
        self.y += self.vy
        self.vy *= 0.92
        t = self.life / self.max_life
        # 팍 커졌다가 작아지는 느낌
        if t > 0.7:
            self.scale = (1.0 - t) / 0.3
        else:
            self.scale = t / 0.7 * 0.6 + 0.4
        return self.life > 0

    def draw(self, p):
        t = self.life / self.max_life
        alpha = int(255 * min(1.0, t * 2))
        size = int(28 * self.scale)
        if size < 4:
            return

        p.save()
        p.translate(self.x, self.y)

        # 외곽선 (검정)
        font = QFont("Arial Black", size)
        font.setBold(True)
        p.setFont(font)

        # 테두리
        for ox, oy in [(-2,0),(2,0),(0,-2),(0,2),(-2,-2),(2,-2),(-2,2),(2,2)]:
            p.setPen(QColor(0, 0, 0, alpha))
            p.drawText(QPointF(ox, oy), self.text)

        # 메인 색 (노란~주황)
        r = 255
        g = int(200 * t + 100 * (1-t))
        p.setPen(QColor(r, g, 0, alpha))
        p.drawText(QPointF(0, 0), self.text)

        p.restore()


class WhipWidget(QWidget):
    def __init__(self):
        super().__init__()

        screen = QApplication.primaryScreen().geometry()
        self.W = screen.width()
        self.H = screen.height()

        self.setGeometry(0, 0, self.W, self.H)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.pivot = [float(self.W // 2), float(self.H // 3)]
        self.dragging = False
        self.drag_offset = [0.0, 0.0]

        ro = self.rope_origin()
        rdx = math.cos(math.radians(45))
        rdy = math.sin(math.radians(45))
        nodes = []
        cumlen = 0.0
        for i in range(NUM_SEGMENTS + 1):
            nodes.append([ro[0] + rdx * cumlen, ro[1] + rdy * cumlen])
            if i < NUM_SEGMENTS:
                cumlen += SEG_LENS[i]
        self.nodes = nodes
        self.vel = [[0.0, 0.0] for _ in range(NUM_SEGMENTS + 1)]

        self.prev_tip = list(self.nodes[-1])
        self.pop_texts = []
        self.crack_cooldown = 0   # 너무 자주 안 뜨게

        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    def rope_origin(self):
        return [self.pivot[0] + TIP_OX, self.pivot[1] + TIP_OY]

    def simulate(self):
        ro = self.rope_origin()
        self.nodes[0][0] = ro[0]
        self.nodes[0][1] = ro[1]
        self.vel[0] = [0.0, 0.0]

        for i in range(1, NUM_SEGMENTS+1):
            self.vel[i][1] += GRAVITY
            self.vel[i][0] *= DAMPING
            self.vel[i][1] *= DAMPING
            self.nodes[i][0] += self.vel[i][0]
            self.nodes[i][1] += self.vel[i][1]

        # 길이 제약 — 더 많은 반복으로 늘어남 방지
        for _ in range(20):
            for i in range(1, NUM_SEGMENTS+1):
                dx   = self.nodes[i][0] - self.nodes[i-1][0]
                dy   = self.nodes[i][1] - self.nodes[i-1][1]
                dist = math.hypot(dx, dy) or 0.001
                # 늘어나는 방향만 제한 (압축은 허용)
                if dist > SEG_LENS[i-1]:
                    diff = (dist - SEG_LENS[i-1]) / dist
                    cx   = dx*diff*0.5
                    cy   = dy*diff*0.5
                    self.nodes[i][0] -= cx
                    self.nodes[i][1] -= cy
                    if i > 1:
                        self.nodes[i-1][0] += cx*0.3
                        self.nodes[i-1][1] += cy*0.3
            for i in range(1, NUM_SEGMENTS):
                constrain_angle(self.nodes[i-1], self.nodes[i], self.nodes[i+1], max_angle_for(i))
            for i in range(1, NUM_SEGMENTS+1):
                self.nodes[i][0] = max(4, min(self.W-4, self.nodes[i][0]))
                self.nodes[i][1] = max(4, min(self.H-4, self.nodes[i][1]))

    def check_crack(self):
        """채찍 끝 속도가 빠르면 팝업 텍스트 생성"""
        if self.crack_cooldown > 0:
            self.crack_cooldown -= 1
            return
        tip = self.nodes[-1]
        dx = tip[0] - self.prev_tip[0]
        dy = tip[1] - self.prev_tip[1]
        speed = math.hypot(dx, dy)
        if speed > 18:
            word = random.choice(WORDS)
            self.pop_texts.append(PopText(tip[0], tip[1] - 20, word))
            self.crack_cooldown = 25
        self.prev_tip = list(tip)

    def tick(self):
        self.simulate()
        self.check_crack()
        self.pop_texts = [pt for pt in self.pop_texts if pt.update()]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.draw_rope(p)
        self.draw_handle(p)
        self.draw_pops(p)
        self.draw_hint(p)

    def draw_handle(self, p):
        px, py = self.pivot[0], self.pivot[1]
        p.save()
        p.translate(px, py)
        p.rotate(225 - 90)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(80, 45, 20)))
        p.drawRoundedRect(-GRIP_W//2, -GRIP_H//2, GRIP_W, GRIP_H, 4, 4)
        p.setBrush(QBrush(QColor(110, 65, 30)))
        p.drawRoundedRect(-GRIP_W//2+2, -GRIP_H//2+2, GRIP_W-4, GRIP_H-6, 3, 3)

        pen = QPen(QColor(60, 30, 10), 2)
        p.setPen(pen)
        for j in range(6):
            yy = -GRIP_H//2 + 4 + j * 8
            p.drawLine(-GRIP_W//2, yy, GRIP_W//2, yy)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(180, 145, 40)))
        p.drawRoundedRect(-GRIP_W//2 - 2, GRIP_H//2 - 4, GRIP_W+4, GUARD_H, 3, 3)

        p.restore()

    def draw_rope(self, p):
        def lerp(a, b, t):
            return int(a + (b-a)*t)

        for i in range(NUM_SEGMENTS):
            t  = i / NUM_SEGMENTS
            x1, y1 = self.nodes[i]
            x2, y2 = self.nodes[i+1]
            w  = max(1, int(7 * (1 - t*0.85)))

            r = lerp(120, 175, t)
            g = lerp(55,  95,  t)
            b = lerp(18,  35,  t)

            pen = QPen(QColor(r, g, b), w, Qt.PenStyle.SolidLine,
                       Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            if w >= 3:
                angle = math.atan2(y2-y1, x2-x1)
                ox = -math.sin(angle) * w * 0.25
                oy =  math.cos(angle) * w * 0.25
                hp = QPen(QColor(220, 170, 90, 80), max(1, w//3),
                          Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                p.setPen(hp)
                p.drawLine(QPointF(x1+ox, y1+oy), QPointF(x2+ox, y2+oy))

        tx, ty = self.nodes[-1]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(230, 200, 60)))
        p.drawEllipse(QPointF(tx, ty), 3, 3)

    def draw_pops(self, p):
        for pt in self.pop_texts:
            pt.draw(p)

    def draw_hint(self, p):
        p.setPen(QColor(160, 140, 110))
        p.setFont(QFont("Arial", 11))
        p.drawText(10, 20, "손잡이 드래그: 이동  |  ESC: 종료")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            mx, my = event.position().x(), event.position().y()
            if math.hypot(mx - self.pivot[0], my - self.pivot[1]) < 50:
                self.dragging = True
                self.drag_offset = [self.pivot[0]-mx, self.pivot[1]-my]

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False

    def mouseMoveEvent(self, event):
        if self.dragging:
            mx, my = event.position().x(), event.position().y()
            self.pivot[0] = mx + self.drag_offset[0]
            self.pivot[1] = my + self.drag_offset[1]

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            QApplication.quit()


app = QApplication(sys.argv)
w = WhipWidget()
w.show()
sys.exit(app.exec())