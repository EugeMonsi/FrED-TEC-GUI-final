"""Prototipo visual independiente. No utiliza hardware ni datos reales."""
import sys
import math
import json
from pathlib import Path
import time
from PyQt5.QtCore import Qt, QSize, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen, QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QVBoxLayout,
    QHBoxLayout, QGridLayout, QFrame, QDoubleSpinBox, QComboBox,
    QDialog, QFormLayout, QMessageBox, QScrollArea, QSizePolicy,
)


from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT


class PlotToolbar(NavigationToolbar2QT):
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems
                     if item[0] in ('Home', 'Back', 'Forward', 'Pan', 'Zoom', None))


class Chart(QWidget):
    def __init__(self, color, kind):
        super().__init__()
        self.color, self.kind = color, kind
        self.english = False
        self.paused = False
        self.following = True
        self.points = []
        self.markers = []
        self.expanded_dialog = None
        self.setMinimumHeight(125)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        figure = Figure(facecolor='white', layout='constrained')
        self.canvas = FigureCanvasQTAgg(figure)
        self.canvas.setMinimumSize(0, 0)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.axes = figure.add_subplot(111)
        t = [i * 60 / 599 for i in range(600)]
        if kind == 0:
            values = [240 * (1 - (0.94 - 0.73 * (1 - math.exp(-x / 6)))) for x in t]
            target, limits = 190, (0, 240)
        elif kind == 1:
            values = [40 * (1 - (0.91 - 0.41 * (1 - math.exp(-x / 4))
                      + 0.018 * math.sin(x))) for x in t]
            target, limits = 20, (0, 40)
        else:
            values = [2 - 0.4 * (0.625 + 0.055 * math.sin(x * 0.75)
                      * math.exp(-x / 30)) for x in t]
            target, limits = 1.75, (1.6, 2.0)
        self.times, self.values = t, values
        self.target = target
        self.limits = limits
        self.band = None
        self.tolerance = 0.05
        self.signal, = self.axes.plot(t, values, color=color, linewidth=1.6)
        self.reference = self.axes.axhline(target, color='#A5B3C5', linestyle='--', linewidth=1)
        self.axes.set_xlim(0, 60)
        self.axes.set_ylim(*limits)
        self.axes.grid(True, color='#E7ECF2', linewidth=0.8)
        self.axes.tick_params(axis='both', labelsize=11, colors='#657B91', length=0, pad=7)
        from matplotlib.ticker import FuncFormatter, MaxNLocator
        self.axes.xaxis.set_major_formatter(FuncFormatter(lambda value, pos: f'{value:g} s'))
        self.axes.yaxis.set_major_locator(MaxNLocator(nbins=4))
        for spine in self.axes.spines.values():
            spine.set_color('#E7ECF2')
        self.canvas.mpl_connect('scroll_event', self.zoom_trackpad)
        self.canvas.mpl_connect('button_press_event', self.begin_drag)
        self.canvas.mpl_connect('motion_notify_event', self.drag)
        self.canvas.mpl_connect('button_release_event', self.end_drag)
        self.drag_origin = None
        self.toolbar = PlotToolbar(self.canvas, self)
        for action in self.toolbar.actions():
            action.triggered.connect(lambda checked=False: setattr(self, 'following', False))
        self.toolbar.setIconSize(QSize(18, 18))
        self.toolbar.setStyleSheet('QToolBar { background: white; border: none; spacing: 3px; }')
        actions = QHBoxLayout()
        self.expand_button = QPushButton()
        self.expand_button.clicked.connect(self.expand)
        self.measure_button = QPushButton()
        self.measure_button.setCheckable(True)
        self.measure_button.toggled.connect(self.measure_mode)
        self.pause_button = QPushButton()
        self.pause_button.clicked.connect(self.toggle_pause)
        self.follow_button = QPushButton()
        self.follow_button.clicked.connect(self.follow)
        for button in (self.expand_button, self.measure_button, self.pause_button, self.follow_button):
            button.setStyleSheet('padding: 5px 8px; font-size: 14px;')
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        self.readout = QLabel()
        self.readout.setObjectName('muted')
        self.readout.setWordWrap(True)
        layout.addWidget(self.readout)
        self.setMinimumHeight(125)
        self.set_advanced(False)
        self.set_tolerance(target, self.tolerance)
        self.translate(False)
        self.last_tick = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(200)


    def set_advanced(self, expanded):
        for widget in (self.measure_button, self.pause_button, self.follow_button, self.toolbar, self.readout):
            widget.setVisible(expanded)
        self.setMinimumHeight(260 if expanded else 125)
        if not expanded:
            self.measure_button.setChecked(False)
            self.clear_measurements()
            self.follow()

    def translate(self, english):
        self.english = english
        self.expand_button.setText(('Restore' if english else 'Restaurar') if self.expanded_dialog else
                                   ('Expand' if english else 'Ampliar'))
        self.measure_button.setText('Measure A/B' if english else 'Medir A/B')
        self.pause_button.setText(('Resume view' if english else 'Reanudar vista') if self.paused else
                                  ('Pause view' if english else 'Pausar vista'))
        self.follow_button.setText('Follow demo' if english else 'Seguir demo')
        self.update_readout()

    def tick(self):
        now = time.monotonic()
        dt = now - self.last_tick
        self.last_tick = now
        x = self.times[-1] + dt
        if self.kind == 0:
            y = 189.6 + 0.5 * math.sin(x / 5)
        elif self.kind == 1:
            y = 20 + 0.6 * math.sin(x)
        else:
            y = 1.75 + 0.008 * math.sin(x * 0.75)
        self.times.append(x)
        self.values.append(y)
        # Keep at most about one hour of demonstration data.
        if len(self.times) > 20000:
            self.times, self.values = self.times[-20000:], self.values[-20000:]
        if not self.paused:
            self.signal.set_data(self.times, self.values)
            if self.following:
                self.axes.set_xlim(max(0, x - 60), x)
            self.canvas.draw_idle()

    def toggle_pause(self):
        self.paused = not self.paused
        if not self.paused:
            self.signal.set_data(self.times, self.values)
            self.canvas.draw_idle()
        self.translate(self.english)

    def follow(self):
        self.measure_button.setChecked(False)
        self.paused = False
        self.following = True
        self.signal.set_data(self.times, self.values)
        self.axes.set_xlim(max(0, self.times[-1] - 60), self.times[-1]) if self.times else self.axes.set_xlim(0, 60)
        self.axes.set_ylim(*self.limits)
        self.canvas.draw_idle()
        self.translate(self.english)

    def measure_mode(self, enabled):
        if enabled:
            if self.toolbar.mode == 'pan/zoom':
                self.toolbar.pan()
            elif self.toolbar.mode:
                self.toolbar.zoom()
            self.paused = True
            self.following = False
            self.clear_measurements()
        self.translate(self.english)

    def clear_measurements(self):
        for artist in self.markers:
            artist.remove()
        self.points, self.markers = [], []
        self.canvas.draw_idle()

    def update_readout(self):
        unit = ['°C', 'RPM', 'mm'][self.kind]
        if self.points:
            text = '   |   '.join(f'{name}: {x:.3f} s, {y:.4f} {unit}'
                                  for name, (x, y) in zip(('A', 'B'), self.points))
            if len(self.points) == 2:
                a, b = self.points
                text += f'   |   Δt = {b[0]-a[0]:.3f} s · Δy = {b[1]-a[1]:.4f} {unit}'
        elif self.measure_button.isChecked():
            text = ('Click two points on the curve.' if self.english else
                    'Selecciona dos puntos de la curva. Se ajustan a muestras de la demo.')
        else:
            text = ('Illustrative data · view paused' if self.paused else 'Illustrative data · updating') if self.english else (
                   'Datos ilustrativos · vista pausada' if self.paused else 'Datos ilustrativos · actualizando')
        self.readout.setText(text)

    def set_tolerance(self, target, tolerance):
        self.target, self.tolerance = target, tolerance
        self.reference.set_ydata([target, target])
        if self.kind == 2:
            if self.band is not None:
                self.band.remove()
            self.band = self.axes.axhspan(target - tolerance, target + tolerance,
                                         color='#38BDF8', alpha=0.13, zorder=0)
            self.limits = (target - max(0.15, tolerance * 1.5),
                           target + max(0.15, tolerance * 1.5))
            self.axes.set_ylim(*self.limits)
        self.canvas.draw_idle()

    def expand(self):
        if self.expanded_dialog:
            self.expanded_dialog.close()
            return
        self.original_layout = self.parentWidget().layout()
        self.original_index = self.original_layout.indexOf(self)
        self.original_layout.removeWidget(self)
        dialog = QDialog(self.window())
        dialog.setWindowTitle(['Al-FrED-0 · °C', 'Al-FrED-0 · RPM', 'Al-FrED-0 · mm'][self.kind])
        dialog.resize(1100, 700)
        box = QVBoxLayout(dialog)
        box.addWidget(self)
        self.expanded_dialog = dialog
        self.set_advanced(True)
        dialog.finished.connect(self.restore)
        self.translate(self.english)
        dialog.show()

    def restore(self, result=0):
        dialog = self.expanded_dialog
        dialog.layout().removeWidget(self)
        self.original_layout.insertWidget(self.original_index, self, 1)
        self.expanded_dialog = None
        self.set_advanced(False)
        self.translate(self.english)
        dialog.deleteLater()

    def zoom_trackpad(self, event):
        if self.expanded_dialog is None or event.inaxes != self.axes or event.xdata is None or event.ydata is None:
            return
        self.following = False
        if not self.toolbar._nav_stack():
            self.toolbar.push_current()
        scale = 1.15 ** (-max(-5, min(5, event.step)))
        x, y = event.xdata, event.ydata
        low, high = self.axes.get_xlim()
        bottom, top = self.axes.get_ylim()
        self.axes.set_xlim(x + (low - x) * scale, x + (high - x) * scale)
        self.axes.set_ylim(y + (bottom - y) * scale, y + (top - y) * scale)
        self.toolbar.push_current()
        self.canvas.draw_idle()

    def begin_drag(self, event):
        if self.expanded_dialog is None:
            return
        if event.inaxes == self.axes and event.button == 1 and self.measure_button.isChecked():
            if event.xdata is None:
                return
            if len(self.points) == 2:
                self.clear_measurements()
            # Read the displayed line, so paused measurements never select newer hidden samples.
            xs, ys = self.signal.get_data()
            index = min(range(len(xs)), key=lambda i: abs(xs[i] - event.xdata))
            x, y = float(xs[index]), float(ys[index])
            self.points.append((x, y))
            self.markers.append(self.axes.axvline(x, color='#B88038', linestyle=':', linewidth=1))
            marker, = self.axes.plot([x], [y], 'o', color='#B88038', markersize=6)
            self.markers.append(marker)
            self.update_readout()
            self.canvas.draw_idle()
            return
        if event.inaxes == self.axes and event.button == 1 and not self.toolbar.mode:
            self.following = False
            self.toolbar.push_current()
            self.drag_origin = (event.x, event.y, self.axes.get_xlim(), self.axes.get_ylim())

    def drag(self, event):
        if self.drag_origin is None:
            return
        x, y, xlim, ylim = self.drag_origin
        dx = (event.x - x) / self.axes.bbox.width * (xlim[1] - xlim[0])
        dy = (event.y - y) / self.axes.bbox.height * (ylim[1] - ylim[0])
        self.axes.set_xlim(xlim[0] - dx, xlim[1] - dx)
        self.axes.set_ylim(ylim[0] - dy, ylim[1] - dy)
        self.canvas.draw_idle()

    def end_drag(self, event):
        if self.drag_origin is not None:
            self.drag_origin = None
            self.toolbar.push_current()

    def set_dark(self, dark):
        background = '#0D1B2A' if dark else '#FFFFFF'
        grid = '#26394D' if dark else '#E7ECF2'
        text = '#B4C4D5' if dark else '#657B91'
        self.canvas.figure.set_facecolor(background)
        self.axes.set_facecolor(background)
        self.axes.tick_params(colors=text)
        self.axes.grid(True, color=grid, linewidth=0.8)
        self.signal.set_color(
            ['#86B7DC', '#67A5FF', '#56CDD4'][self.kind] if dark else self.color)
        for spine in self.axes.spines.values():
            spine.set_color(grid)
        self.toolbar.setStyleSheet('QToolBar { background: ' + background + '; border: none; spacing: 3px; }')
        # Recolor the existing toolbar icons to keep them legible on both themes.
        from PyQt5.QtGui import QIcon, QPixmap
        for action in self.toolbar.actions():
            if action.icon().isNull():
                continue
            pixmap = action.icon().pixmap(24, 24)
            painter = QPainter(pixmap)
            painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(), QColor(text))
            painter.end()
            action.setIcon(QIcon(pixmap))
        self.canvas.draw_idle()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.english = False
        self.dark = False
        self.bindings = []
        self.setWindowTitle('Al-FrED-0 · GUI Preview')
        self.resize(1440, 960)
        self.setMinimumSize(1050, 740)
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 14, 22, 14)
        outer.setSpacing(10)

        header = QHBoxLayout()
        brand = QLabel('Al-FrED-0')
        brand.setObjectName('brand')
        header.addWidget(brand)
        header.addStretch()
        header.addWidget(self.label('●  VISTA PREVIA · SIN HARDWARE', '●  PREVIEW · NO HARDWARE', 'badge'))
        self.theme_button = QPushButton()
        self.theme_button.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme_button)
        self.language = QPushButton('EN / ES')
        self.language.clicked.connect(self.toggle_language)
        header.addWidget(self.language)
        outer.addLayout(header)

        dashboard = QWidget()
        outer.addWidget(dashboard, 1)
        layout = QVBoxLayout(dashboard)
        layout.setContentsMargins(0, 4, 0, 0)
        metrics = QHBoxLayout()
        for es, en, value, subes, suben in [
            ('Temperatura', 'Temperature', '190.0 °C', 'Referencia · 190 °C', 'Setpoint · 190 °C'),
            ('Velocidad del spooler', 'Spooler speed', '20.0 RPM', 'Referencia · 20 RPM', 'Setpoint · 20 RPM'),
            ('Diámetro del filamento', 'Filament diameter', '1.752 mm', 'Referencia · 1.750 mm', 'Setpoint · 1.750 mm'),
        ]:
            card, box = self.card()
            box.addWidget(self.label(es, en, 'muted'))
            number = QLabel(value)
            number.setObjectName('metric')
            box.addWidget(number)
            box.addWidget(self.label(subes, suben, 'muted'))
            metrics.addWidget(card)
        layout.addLayout(metrics)

        content = QHBoxLayout()
        layout.addLayout(content, 1)
        plots, plots_box = self.card()
        plots_box.addWidget(self.label('Comportamiento del proceso', 'Process response', 'title'))
        plots_box.addWidget(self.label('— Señal ilustrativa     - - Referencia     · Ventana de 60 s',
                                       '— Illustrative signal     - - Setpoint     · 60 s window', 'muted'))
        self.charts = []
        for i, (es, en, color) in enumerate([
            ('Temperatura · °C', 'Temperature · °C', '#315B7C'),
            ('Spooler · RPM', 'Spooler · RPM', '#3B82F6'),
            ('Diámetro · mm', 'Diameter · mm', '#168C98'),
        ]):
            plots_box.addWidget(self.label(es, en, 'section'))
            chart = Chart(color, i)
            self.charts.append(chart)
            plots_box.addWidget(chart, 1)
        content.addWidget(plots, 3)

        side = QWidget()
        side_box = QVBoxLayout(side)
        side_box.setContentsMargins(0, 0, 0, 0)
        side_box.setSpacing(8)
        side.setMinimumWidth(440)
        content.addWidget(side, 1)

        controls, box = self.card()
        box.addWidget(self.label('Control del proceso', 'Process control', 'title'))
        self.mode = QComboBox()
        self.mode.addItems(['', ''])
        box.addWidget(self.mode)
        form = QFormLayout()
        self.inputs = []
        for es, en, value, suffix, maximum in [
            ('Temperatura', 'Temperature', 190, ' °C', 250),
            ('Extrusor', 'Extruder', 100, ' steps/s', 2000),
            ('Spooler', 'Spooler', 20, ' RPM', 55),
            ('Ventilador', 'Fan', 30, ' %', 100),
            ('Diámetro objetivo', 'Target diameter', 1.75, ' mm', 10),
        ]:
            spin = QDoubleSpinBox()
            spin.setRange(0, maximum)
            spin.setDecimals(3 if suffix == ' mm' else 1)
            spin.setSingleStep(0.05 if suffix == ' mm' else 1)
            spin.setValue(value)
            spin.setSuffix(suffix)
            if es in ('Temperatura', 'Spooler', 'Diámetro objetivo'):
                field = QWidget()
                field_layout = QHBoxLayout(field)
                field_layout.setContentsMargins(0, 0, 0, 0)
                field_layout.addWidget(spin, 1)
                advanced = QPushButton('PID…')
                advanced.setToolTip('Opciones avanzadas / Advanced settings')
                advanced.clicked.connect(lambda checked=False, key=es: self.open_pid(key))
                field_layout.addWidget(advanced)
                form.addRow(self.label(es, en), field)
            else:
                form.addRow(self.label(es, en), spin)
            self.inputs.append(spin)
        self.tolerance_input = QDoubleSpinBox()
        self.tolerance_input.setRange(0.001, 1.0)
        self.tolerance_input.setDecimals(3)
        self.tolerance_input.setValue(0.05)
        self.tolerance_input.setSingleStep(0.005)
        self.tolerance_input.setSuffix(' mm')
        form.addRow(self.label('Tolerancia ±', 'Tolerance ±'), self.tolerance_input)
        self.tolerance_input.valueChanged.connect(self.update_tolerance)
        self.inputs[4].valueChanged.connect(self.update_tolerance)
        box.addLayout(form)
        box.addWidget(self.button('Aplicar valores · demo', 'Apply values · demo'))
        self.mode.currentIndexChanged.connect(lambda index: self.inputs[2].setEnabled(index == 0))
        side_box.addWidget(controls)

        actuators, box = self.card()
        box.addWidget(self.label('Actuadores · demo', 'Actuators · demo', 'title'))
        grid = QGridLayout()
        for i, (es, en) in enumerate([('Calentador', 'Heater'), ('Extrusor', 'Extruder'), ('Spooler', 'Spooler'), ('Ventilador', 'Fan')]):
            button = self.button(es, en, checkable=True)
            grid.addWidget(button, i // 2, i % 2)
        box.addLayout(grid)
        side_box.insertWidget(0, actuators)

        camera, box = self.card()
        box.addWidget(self.label('Microscopio digital', 'Digital microscope', 'title'))
        placeholder = self.label('Vista del microscopio · sin captura',
                                 'Microscope view · no capture', 'camera')
        placeholder.setMinimumHeight(60)
        placeholder.setAlignment(Qt.AlignCenter)
        box.addWidget(placeholder)
        row = QHBoxLayout()
        row.addWidget(self.button('Calibrar', 'Calibrate'))
        row.addWidget(self.button('Ajustar imagen', 'Image settings'))
        box.addLayout(row)
        side_box.addWidget(camera)
        side_box.addStretch()

        self.pid_dialogs = {}
        for key, es, en in [
            ('Temperatura', 'PID del extrusor · Temperatura', 'Extruder PID · Temperature'),
            ('Spooler', 'PID del motor · Spooler', 'Motor PID · Spooler'),
            ('Diámetro objetivo', 'PID del diámetro · Cascada', 'Diameter PID · Cascade'),
        ]:
            dialog = QDialog(self)
            dialog.setMinimumWidth(430)
            tuning_box = QVBoxLayout(dialog)
            tuning_box.setContentsMargins(24, 24, 24, 24)
            tuning_box.setSpacing(16)
            tuning_box.addWidget(self.label(es, en, 'title'))
            note = self.label('Ajustes de demostración, sin conexión al equipo.',
                              'Demonstration settings, no device connection.', 'muted')
            note.setWordWrap(True)
            tuning_box.addWidget(note)
            form_pid = QFormLayout()
            for name, value in [('Kp', 2.0), ('Ki', 0.5), ('Kd', 0.1)]:
                spin = QDoubleSpinBox()
                spin.setRange(0, 1000)
                spin.setDecimals(4)
                spin.setValue(value)
                form_pid.addRow(name, spin)
            tuning_box.addLayout(form_pid)
            tuning_box.addWidget(self.button('Aplicar PID · demo', 'Apply PID · demo'))
            close_pid = QPushButton()
            self.bindings.append((close_pid, 'Cerrar', 'Close'))
            close_pid.clicked.connect(dialog.accept)
            tuning_box.addWidget(close_pid)
            self.pid_dialogs[key] = (dialog, es, en)

        footer = QHBoxLayout()
        footer.addWidget(self.label('TEC DE MONTERREY  /  Al-FrED-0', 'TEC DE MONTERREY  /  Al-FrED-0', 'muted'))
        footer.addStretch()
        save = QPushButton()
        self.bindings.append((save, 'Guardar ajustes', 'Save settings'))
        save.clicked.connect(self.save_settings)
        footer.addWidget(save)
        load = QPushButton()
        self.bindings.append((load, 'Cargar ajustes', 'Load settings'))
        load.clicked.connect(self.load_settings)
        footer.addWidget(load)
        footer.addWidget(self.button('Exportar sesión', 'Export session'))
        stop = self.button('Detener · demo', 'Stop · demo')
        stop.setObjectName('stop')
        stop.clicked.connect(self.reset_actuators)
        footer.addWidget(stop)
        outer.addLayout(footer)
        self.translate()

    def label(self, es, en, name=''):
        widget = QLabel(es)
        widget.setObjectName(name)
        self.bindings.append((widget, es, en))
        return widget

    def button(self, es, en, checkable=False):
        widget = QPushButton(es)
        widget.setCheckable(checkable)
        self.bindings.append((widget, es, en))
        if checkable:
            widget.toggled.connect(lambda: self.translate())
        else:
            widget.clicked.connect(self.demo_message)
        return widget

    def card(self):
        frame = QFrame()
        frame.setObjectName('card')
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        return frame, layout

    def toggle_theme(self):
        self.dark = not self.dark
        QApplication.instance().setStyleSheet(DARK_STYLE if self.dark else STYLE)
        for chart in self.charts:
            chart.set_dark(self.dark)
        self.translate()

    def toggle_language(self):
        self.english = not self.english
        self.translate()

    def translate(self):
        for chart in self.charts:
            chart.translate(self.english)
        self.theme_button.setText(
            ('Light mode' if self.english else 'Modo claro') if self.dark else
            ('Dark mode' if self.english else 'Modo oscuro'))
        for widget, es, en in self.bindings:
            text = en if self.english else es
            if isinstance(widget, QPushButton) and widget.isCheckable():
                text += ' · ON' if widget.isChecked() else ' · OFF'
            widget.setText(text)
        for dialog, es, en in self.pid_dialogs.values():
            dialog.setWindowTitle(en if self.english else es)
        self.mode.setItemText(0, 'Manual mode' if self.english else 'Modo manual')
        self.mode.setItemText(1, 'Automatic diameter · demo' if self.english else 'Diámetro automático · demo')

    def update_tolerance(self):
        self.charts[2].set_tolerance(self.inputs[4].value(), self.tolerance_input.value())

    @property
    def settings_path(self):
        return Path(__file__).resolve().with_name('configuracion.json')

    def save_settings(self):
        data = {
            'version': 1, 'english': self.english, 'dark': self.dark,
            'setpoints': [spin.value() for spin in self.inputs],
            'tolerance': self.tolerance_input.value(),
            'pid': {key: [spin.value() for spin in dialog.findChildren(QDoubleSpinBox)]
                    for key, (dialog, _, _) in self.pid_dialogs.items()},
        }
        try:
            temporary = self.settings_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
            temporary.replace(self.settings_path)
            self.statusBar().showMessage('Settings saved' if self.english else 'Ajustes guardados', 5000)
        except OSError as error:
            QMessageBox.warning(self, 'Al-FrED-0', str(error))

    def load_settings(self):
        try:
            data = json.loads(self.settings_path.read_text(encoding='utf-8'))
            if data.get('version') != 1 or type(data.get('english')) is not bool or type(data.get('dark')) is not bool:
                raise ValueError('Formato de configuración inválido / Invalid configuration format')
            def validate(values, widgets):
                if not isinstance(values, list) or len(values) != len(widgets):
                    raise ValueError('Cantidad de parámetros inválida / Invalid parameter count')
                for value, widget in zip(values, widgets):
                    if type(value) not in (int, float) or not math.isfinite(value) or not widget.minimum() <= value <= widget.maximum():
                        raise ValueError('Parámetro fuera de rango / Parameter out of range')
            validate(data['setpoints'], self.inputs)
            validate([data['tolerance']], [self.tolerance_input])
            pid_widgets = {key: dialog.findChildren(QDoubleSpinBox)
                           for key, (dialog, _, _) in self.pid_dialogs.items()}
            for key, widgets in pid_widgets.items():
                validate(data['pid'][key], widgets)
            # Apply only after the entire document has been validated.
            for spin, value in zip(self.inputs, data['setpoints']):
                spin.setValue(value)
            self.tolerance_input.setValue(data['tolerance'])
            for key, widgets in pid_widgets.items():
                for spin, value in zip(widgets, data['pid'][key]):
                    spin.setValue(value)
            self.english = data['english']
            if self.dark != data['dark']:
                self.toggle_theme()
            self.translate()
            self.statusBar().showMessage('Settings loaded' if self.english else 'Ajustes cargados', 5000)
        except (OSError, ValueError, KeyError, TypeError) as error:
            QMessageBox.warning(self, 'Al-FrED-0', str(error))

    def open_pid(self, key):
        dialog = self.pid_dialogs[key][0]
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def demo_message(self):
        QMessageBox.information(self, 'Al-FrED-0 · Demo',
            'Visual prototype only. No commands were sent and no files were exported.' if self.english else
            'Solo es una prueba visual. No se enviaron comandos ni se exportaron archivos.')

    def reset_actuators(self):
        for widget, _, _ in self.bindings:
            if isinstance(widget, QPushButton) and widget.isCheckable():
                widget.setChecked(False)


STYLE = '''
QWidget { background: #F7F9FC; color: #20364B; font-family: "Segoe UI"; font-size: 17px; }
QLabel { background: transparent; }
QLabel#brand { font-size: 34px; font-weight: 700; }
QLabel#eyebrow { color: #8797A9; font-size: 14px; margin-left: 16px; }
QLabel#badge { color: #426B89; background: #EAF0F6; padding: 9px 13px; border-radius: 5px; font-size: 14px; }
QLabel#banner { background: #EDF3F9; color: #526C85; padding: 12px; border: 1px solid #DEE7F0; border-radius: 6px; }
QFrame#card { background: white; border: 1px solid #E1E7EF; border-radius: 8px; }
QLabel#title { font-size: 21px; font-weight: 600; }
QLabel#metric { font-size: 36px; font-weight: 600; }
QLabel#muted { color: #8493A5; font-size: 15px; }
QLabel#section { color: #597087; font-size: 15px; font-weight: 600; }
QLabel#camera { background: #F1F4F8; color: #8B9BAE; border: 1px dashed #CED8E4; border-radius: 5px; font-size: 15px; }
QPushButton { background: white; border: 1px solid #D6DFE9; padding: 6px 10px; border-radius: 5px; font-weight: 500; }
QPushButton:hover { background: #EFF5FC; border-color: #8CAECD; }
QPushButton:checked { background: #E6F0FF; color: #2563A6; border-color: #89AFE2; }
QPushButton#stop { background: #FFF3F2; border-color: #E9C8C5; color: #A34A43; }
QDoubleSpinBox, QComboBox { background: #F8FAFD; border: 1px solid #DCE4ED; border-radius: 4px; padding: 4px; min-height: 18px; }
QDoubleSpinBox:disabled { color: #A8B3C0; background: #EDF0F4; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 10px 23px; color: #8493A5; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #285A89; border-bottom: 2px solid #3B82F6; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { width: 7px; background: #F1F4F8; }
QScrollBar::handle:vertical { background: #CAD5E1; border-radius: 3px; min-height: 25px; }
'''


_DARK_COLORS = dict([
    ('#F7F9FC', '#07111F'), ('#20364B', '#EAF0F6'),
    ('background: white', 'background: #0D1B2A'),
    ('#E1E7EF', '#26394D'), ('#8493A5', '#A6B6C8'),
    ('#597087', '#B4C4D5'), ('#EDF3F9', '#12263B'),
    ('#526C85', '#B4C4D5'), ('#DEE7F0', '#294159'),
    ('#EAF0F6', '#18314A'), ('#426B89', '#9CC7EF'),
    ('#F8FAFD', '#12263B'), ('#DCE4ED', '#304960'),
    ('#D6DFE9', '#304960'), ('#EFF5FC', '#19334E'),
    ('#E6F0FF', '#1B3B60'), ('#2563A6', '#A6CFFF'),
    ('#FFF3F2', '#39252B'), ('#A34A43', '#FFB8AE'),
    ('#E9C8C5', '#71464C'), ('#F1F4F8', '#102033'),
    ('#8B9BAE', '#A6B6C8'), ('#CED8E4', '#304960'),
    ('#EDF0F4', '#152333'), ('#CAD5E1', '#3C5670'),
])
# Substitute original tokens in one pass so a replacement cannot be replaced again.
import re
DARK_STYLE = re.sub(
    '|'.join(re.escape(token) for token in _DARK_COLORS),
    lambda match: _DARK_COLORS[match.group(0)], STYLE)
DARK_STYLE += """
QWidget { color: #EAF0F6; }
QLabel#muted { color: #A6B6C8; }
QLabel#section { color: #B4C4D5; }
QLabel#banner { color: #B4C4D5; }
QLabel#badge { color: #9CC7EF; }
QLabel#camera { color: #A6B6C8; }
QPushButton { color: #EAF0F6; }
QPushButton:checked { color: #A6CFFF; }
QPushButton#stop { color: #FFB8AE; }
QDoubleSpinBox, QComboBox, QComboBox QAbstractItemView { color: #EAF0F6; selection-background-color: #285A89; }
QDoubleSpinBox:disabled { color: #8092A6; }
QToolTip { color: #EAF0F6; background: #18314A; border: 1px solid #304960; }
"""


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
