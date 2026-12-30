import sys, json, time, math, ctypes, subprocess
from ctypes import wintypes
from pathlib import Path
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

APP = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
RES = Path(getattr(sys, "_MEIPASS", APP))
CFG = APP / "settings.json"
u32 = ctypes.windll.user32
DEF = dict(place="TR", alpha=45, blur=75, refract=60, scale=80, normal="#00E5FF",
           warm="#FF9100", hot="#FF3D00", through=False, top=True, auto=False)
PLACES = {"TOP": "Thanh trên", "BOTTOM": "Thanh dưới", "TL": "Góc trên trái",
          "TR": "Góc trên phải", "BL": "Góc dưới trái", "BR": "Góc dưới phải"}
ICON_COLORS = dict(CPU="#4FD8FF", GPU="#FF9D4A", SSD="#35E0D0", RAM="#D56BFF", FAN="#6BE8E0", VRM="#FFB060")

class Sensors(QThread):
    data = Signal(dict, list)
    failed = Signal(str)

    def run(self):
        try:
            sys.path.append(str(RES / "lib"))
            import clr
            clr.AddReference(str(RES / "lib" / "LibreHardwareMonitorLib.dll"))
            from LibreHardwareMonitor.Hardware import Computer
            pc = Computer()
            for part in ("Cpu", "Gpu", "Memory", "Motherboard", "Controller", "Storage"):
                setattr(pc, f"Is{part}Enabled", True)
            pc.Open()
        except Exception as e:
            self.failed.emit(str(e))
            return
        while not self.isInterruptionRequested():
            try:
                rows = []
                for hw in pc.Hardware:
                    hw.Update()
                    for h in [hw, *hw.SubHardware]:
                        if h is not hw:
                            h.Update()
                        for s in h.Sensors:
                            if s.Value is not None:
                                rows.append((hw.HardwareType.ToString(), str(h.Name),
                                             s.SensorType.ToString(), str(s.Name), float(s.Value)))
                self.data.emit(summarize(rows), rows)
            except Exception as e:
                self.failed.emit(str(e))
            self.msleep(1000)
        pc.Close()

def summarize(rows):
    skip = ("Limit", "Warning", "Critical", "Resolution", "Distance")
    def find(hw, kind, *names):
        found = [r for r in rows if r[0].startswith(hw) and r[2] == kind
                 and not any(x in r[3] for x in skip)]
        for n in names:
            hit = [r[4] for r in found if n in r[3]]
            if hit:
                return max(hit)
        return None if names else max((r[4] for r in found), default=None)
    def fmt(v, pattern):
        return pattern.format(v) if v is not None else "--"
    gpu = "Gpu"
    for g in ("GpuNvidia", "GpuAmd", "GpuIntel"):
        if any(r[0] == g for r in rows):
            gpu = g
            break
    cpu_t = find("Cpu", "Temperature", "CPU Package", "Tctl", "Core")
    read = find("Storage", "Throughput", "Read")
    used = find("Memory", "Data", "Memory Used")
    free = find("Memory", "Data", "Memory Available")
    fans = [r[4] for r in rows if r[2] == "Fan" and r[4] > 0]
    ram_sub = f"{used:.1f} / {used + free:.0f} GB" if used is not None and free is not None else ""
    return {
        "CPU": (cpu_t, "°C", f"{fmt(find('Cpu', 'Clock', 'Core'), '{:.0f}')} MHz, {fmt(find('Cpu', 'Power', 'Package'), '{:.0f}')} W, tải {fmt(find('Cpu', 'Load', 'Total'), '{:.0f}')}%"),
        "GPU": (find(gpu, "Temperature", "GPU Core"), "°C", f"Hotspot {fmt(find(gpu, 'Temperature', 'Hot Spot'), '{:.0f}°C')}, tải {fmt(find(gpu, 'Load', 'GPU Core'), '{:.0f}')}%"),
        "SSD": (find("Storage", "Temperature"), "°C", f"Đọc {fmt(read / 1e6 if read is not None else None, '{:.1f}')} MB/s"),
        "RAM": (find("Memory", "Temperature"), "°C", ram_sub),
        "FAN": (max(fans, default=None), " RPM", f"{len(fans)} quạt đang quay"),
        "VRM": (find("Motherboard", "Temperature", "VRM", "MOS"), "°C", ""),
    }

def glass(win, cfg):
    """Làm mờ nền bằng Acrylic của Windows và bo góc cửa sổ."""
    class Accent(ctypes.Structure):
        _fields_ = [("state", ctypes.c_int), ("flags", ctypes.c_int),
                    ("color", ctypes.c_uint), ("anim", ctypes.c_int)]
    class Data(ctypes.Structure):
        _fields_ = [("attr", ctypes.c_int), ("data", ctypes.c_void_p), ("size", ctypes.c_size_t)]
    hwnd = wintypes.HWND(int(win.winId()))
    a = Accent(4 if cfg["blur"] else 0, 0, 0x01201810, 0)
    d = Data(19, ctypes.cast(ctypes.pointer(a), ctypes.c_void_p), ctypes.sizeof(a))
    u32.SetWindowCompositionAttribute(hwnd, ctypes.byref(d))
    r = win.devicePixelRatioF()
    make = ctypes.windll.gdi32.CreateRoundRectRgn
    make.restype = wintypes.HRGN
    rgn = make(0, 0, int(win.width() * r) + 1, int(win.height() * r) + 1, int(44 * r), int(44 * r))
    u32.SetWindowRgn(hwnd, wintypes.HRGN(rgn), True)

def draw_icon(p, key, box):
    png = APP / "icons" / f"{key.lower()}.png"
    if png.exists():
        p.drawPixmap(box.toRect(), QPixmap(str(png)))
        return
    c = QColor(ICON_COLORS[key])
    g = QLinearGradient(box.topLeft(), box.bottomRight())
    g.setColorAt(0, QColor(255, 255, 255, 190)); g.setColorAt(.45, c); g.setColorAt(1, c.darker(280))
    p.setPen(QPen(c.lighter(140), 2)); p.setBrush(g)
    m = box.center()
    if key == "FAN":
        p.drawEllipse(box.adjusted(4, 4, -4, -4))
        p.setBrush(QColor(10, 25, 35, 190))
        for i in range(6):
            p.drawPie(box.adjusted(12, 12, -12, -12), i * 960, 450)
        p.setBrush(g); p.drawEllipse(m, 9, 9)
    elif key == "CPU":
        for i in (-18, -6, 6, 18):
            p.drawLine(QPointF(m.x() + i, box.top() + 4), QPointF(m.x() + i, box.bottom() - 4))
            p.drawLine(QPointF(box.left() + 4, m.y() + i), QPointF(box.right() - 4, m.y() + i))
        p.drawRoundedRect(box.adjusted(12, 12, -12, -12), 8, 8)
    else:
        card = box.adjusted(3, 18, -3, -18)
        p.drawRoundedRect(card, 6, 6)
        p.setBrush(QColor(10, 25, 35, 190))
        if key == "GPU":
            for x in (-15, 15):
                p.drawEllipse(QPointF(m.x() + x, m.y()), 11, 11)
        else:
            for i in range(4):
                p.drawRect(QRectF(card.left() + 7 + i * 13, card.top() + 7, 9, card.height() - 14))

class Hud(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.values, self.message, self.drag = app, {}, "Đang đọc cảm biến…", None
        self.setAttribute(Qt.WA_TranslucentBackground)

    def apply(self):
        cfg = self.app.cfg
        flags = Qt.FramelessWindowHint | Qt.Tool
        if cfg["top"]:
            flags |= Qt.WindowStaysOnTopHint
        if cfg["through"]:
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)
        place = cfg["place"]
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.bar = place in ("TOP", "BOTTOM")
        base = QSize(1500, 120) if self.bar else QSize(820, 440)
        self.k = min(cfg["scale"] / 100, (area.width() - 24) / base.width())
        self.setFixedSize(base * self.k)
        x = area.center().x() - self.width() // 2 if self.bar else (area.left() + 12 if "L" in place else area.right() - self.width() - 12)
        y = area.top() + 12 if place in ("TOP", "TL", "TR") else area.bottom() - self.height() - 12
        self.move(x, y)
        self.show()
        glass(self, cfg)

    def paintEvent(self, _):
        cfg, p = self.app.cfg, QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.k, self.k)
        w, h = self.width() / self.k, self.height() / self.k
        box = QRectF(1, 1, w - 2, h - 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(22, 32, 45, int(255 * (100 - cfg["alpha"]) / 100)))
        p.drawRoundedRect(box, 28, 28)
        sheen = QLinearGradient(0, 0, w * .7, h)
        sheen.setColorAt(0, QColor(255, 255, 255, int(cfg["refract"] * .7 + cfg["blur"] * .2)))
        sheen.setColorAt(.4, QColor(255, 255, 255, int(cfg["blur"] * .15)))
        sheen.setColorAt(1, QColor(120, 210, 255, int(cfg["refract"] * .4)))
        p.setBrush(sheen)
        p.setPen(QPen(QColor(190, 230, 255, 60 + cfg["refract"]), 1.5))
        p.drawRoundedRect(box, 28, 28)
        def text(x, y, s, size, color, bold=False):
            f = QFont("Segoe UI"); f.setPixelSize(size); f.setBold(bold)
            p.setFont(f); p.setPen(QColor(color)); p.drawText(QPointF(x, y), s)
            return QFontMetricsF(f).horizontalAdvance(s)
        if not self.values:
            text(30, h / 2, self.message[:90], 18, "white")
            return
        for i, key in enumerate(ICON_COLORS):
            value, unit, sub = self.values[key]
            cw = w / 6 if self.bar else w / 2
            x = i * cw + 10 if self.bar else (i % 2) * cw + 20
            y = 20 if self.bar else (i // 2) * 140 + 25
            size = 64 if self.bar else 100
            draw_icon(p, key, QRectF(x, y + 8, size, size))
            tx, big = x + size + 10, 22 if self.bar else 40
            color = cfg["normal"]
            if unit == "°C" and value is not None and value >= 60:
                color = cfg["hot"] if value >= 80 else cfg["warm"]
            shown = "--" if value is None else f"{value:,.0f}{unit}"
            if self.bar:
                text(tx, y + 35, key, 18, "white", True)
                text(tx, y + 66, shown, big, color, True)
            else:
                used = text(tx, y + 55, f"{key}: ", 36 if key != "FAN" else 30, "white", True)
                text(tx + used, y + 55, shown, big if key != "FAN" else 30, color, True)
                text(tx, y + 88, sub, 17, "#B5C2CF")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, _):
        self.drag = None

    def mouseDoubleClickEvent(self, _):
        self.app.panel.open()

STYLE = """QWidget{background:#1b232e;color:#eef4fa;font:13px 'Segoe UI'}
QGroupBox{border:1px solid #3a4757;border-radius:10px;margin-top:12px;padding:10px;font-weight:600}
QGroupBox::title{subcontrol-origin:margin;left:10px}
QPushButton,QComboBox{background:#2a3645;border:1px solid #47576a;border-radius:7px;padding:7px}
QSlider::groove:horizontal{height:4px;background:#46515f}
QSlider::sub-page:horizontal{background:#4aa8e8}
QSlider::handle:horizontal{background:#dde6ee;width:16px;margin:-6px 0;border-radius:8px}
QTabBar::tab{padding:8px 16px}QTabBar::tab:selected{border-bottom:2px solid #4aa8e8}"""

class Panel(QTabWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        cfg = app.cfg
        self.setWindowTitle("TEMPFLOW Control Panel")
        self.setStyleSheet(STYLE)
        self.resize(620, 640)
        page = QWidget(); root = QVBoxLayout(page)
        def group(title):
            g = QGroupBox(title); root.addWidget(g)
            return QVBoxLayout(g)
        place = QComboBox()
        for k, v in PLACES.items():
            place.addItem(v, k)
        place.setCurrentIndex(place.findData(cfg["place"]))
        place.currentIndexChanged.connect(lambda: app.set("place", place.currentData()))
        self.place = place
        lay = group("Vị trí hiển thị (Ctrl+Alt+1..4 cho 4 góc)"); lay.addWidget(place)
        lay = group("Phong cách Liquid Glass")
        for key, name, low, high in (("alpha", "Độ trong suốt", 0, 90), ("blur", "Độ mờ kính", 0, 100),
                                     ("refract", "Độ phản chiếu", 0, 100), ("scale", "Kích thước", 50, 120)):
            label = QLabel(f"{name}: {cfg[key]}%")
            s = QSlider(Qt.Horizontal); s.setRange(low, high); s.setValue(cfg[key])
            s.valueChanged.connect(lambda v, k=key, l=label, n=name: (l.setText(f"{n}: {v}%"), app.set(k, v)))
            lay.addWidget(label); lay.addWidget(s)
        row = QHBoxLayout(); group("Màu chữ và cảnh báo").addLayout(row)
        for key, name in (("normal", "Mát (<60°C)"), ("warm", "Ấm (60–79°C)"), ("hot", "Nóng (≥80°C)")):
            b = QPushButton(name)
            paint = lambda c, b=b: b.setStyleSheet(f"background:{c};color:#06121c;font-weight:600")
            paint(cfg[key])
            def pick(_, k=key, paint=paint):
                c = QColorDialog.getColor(QColor(cfg[k]), self)
                if c.isValid():
                    paint(c.name()); app.set(k, c.name())
            b.clicked.connect(pick); row.addWidget(b)
        lay = group("Chế độ")
        for key, name in (("through", "Xuyên chuột"), ("top", "Luôn hiển thị trên cùng"), ("auto", "Khởi động cùng Windows")):
            c = QCheckBox(name); c.setChecked(cfg[key])
            c.toggled.connect(lambda v, k=key: app.set(k, v))
            lay.addWidget(c)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Phần cứng / cảm biến", "Loại", "Giá trị"])
        self.tree.setColumnWidth(0, 330)
        self.nodes = {}
        self.addTab(page, "Cài đặt"); self.addTab(self.tree, "Thông số chi tiết")

    def update_rows(self, rows):
        for _, hw, kind, name, value in rows:
            if hw not in self.nodes:
                self.nodes[hw] = QTreeWidgetItem(self.tree, [hw])
                self.nodes[hw].setExpanded(True)
            key = (hw, kind, name)
            if key not in self.nodes:
                self.nodes[key] = QTreeWidgetItem(self.nodes[hw], [name, kind])
            self.nodes[key].setText(2, f"{value:,.1f}")

    def open(self):
        self.show(); self.raise_(); self.activateWindow()

class HotKeys(QAbstractNativeEventFilter):
    def __init__(self, app):
        super().__init__()
        self.app = app
        for i in range(4):
            u32.RegisterHotKey(None, i + 1, 0x0001 | 0x0002, ord("1") + i)

    def nativeEventFilter(self, kind, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x0312 and 1 <= msg.wParam <= 4:
            code = ("TL", "TR", "BL", "BR")[msg.wParam - 1]
            self.app.panel.place.setCurrentIndex(self.app.panel.place.findData(code))
        return False, 0

def ensure_pawnio():
    """Đề nghị cài driver PawnIO nếu máy chưa có."""
    import winreg, webbrowser
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\PawnIO"))
        return
    except OSError:
        pass
    ask = "Cần driver PawnIO để đọc nhiệt độ CPU và mainboard. Cài ngay bằng winget?"
    if QMessageBox.question(None, "TEMPFLOW", ask) != QMessageBox.Yes:
        return
    try:
        ok = subprocess.run(["winget", "install", "-e", "--id", "namazso.PawnIO"]).returncode == 0
    except OSError:
        ok = False
    if not ok:
        webbrowser.open("https://pawnio.eu")

class App:
    def __init__(self, qt):
        try:
            self.cfg = {**DEF, **json.loads(CFG.read_text("utf-8"))}
        except (OSError, ValueError):
            self.cfg = dict(DEF)
        self.hud = Hud(self)
        self.panel = Panel(self)
        icon = qt.style().standardIcon(QStyle.SP_ComputerIcon)
        self.tray = QSystemTrayIcon(icon)
        menu = QMenu()
        menu.addAction("Cài đặt", self.panel.open)
        menu.addAction("Ẩn / hiện HUD", lambda: self.hud.setVisible(not self.hud.isVisible()))
        menu.addAction("Thoát", qt.quit)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: r == QSystemTrayIcon.DoubleClick and self.panel.open())
        self.tray.show()
        self.keys = HotKeys(self)
        qt.installNativeEventFilter(self.keys)
        self.sensors = Sensors()
        self.sensors.data.connect(self.on_data)
        self.sensors.failed.connect(self.on_error)
        self.sensors.start()
        qt.aboutToQuit.connect(lambda: (self.sensors.requestInterruption(), self.sensors.wait(3000)))
        self.hud.apply()
        self.panel.open()

    def on_data(self, values, rows):
        self.hud.values = values
        self.hud.update()
        if self.panel.isVisible():
            self.panel.update_rows(rows)

    def on_error(self, text):
        self.hud.values, self.hud.message = {}, "Lỗi cảm biến: " + text
        self.hud.update()
        self.tray.showMessage("TEMPFLOW", text)

    def set(self, key, value):
        self.cfg[key] = value
        CFG.write_text(json.dumps(self.cfg), "utf-8")
        if key == "auto":
            self.autostart(value)
        elif key in ("normal", "warm", "hot"):
            self.hud.update()
        else:
            self.hud.apply()

    def autostart(self, on):
        if getattr(sys, "frozen", False):
            run = f'"{sys.executable}"'
        else:
            run = f'"{Path(sys.executable).with_name("pythonw.exe")}" "{Path(__file__).resolve()}"'
        args = ["/create", "/tn", "TempflowHUD", "/tr", run, "/sc", "onlogon", "/rl", "highest", "/f"] if on else ["/delete", "/tn", "TempflowHUD", "/f"]
        result = subprocess.run(["schtasks", *args], capture_output=True, creationflags=0x08000000)
        if result.returncode:
            self.tray.showMessage("TEMPFLOW", "Không thay đổi được chế độ khởi động cùng Windows.")

if __name__ == "__main__":
    if not ctypes.windll.shell32.IsUserAnAdmin():
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(args), None, 1)
        sys.exit()
    qt = QApplication(sys.argv)
    qt.setQuitOnLastWindowClosed(False)
    ensure_pawnio()
    app = App(qt)
    sys.exit(qt.exec())
