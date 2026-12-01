"""GUI real. Habilita control manual únicamente con firma FrED-TEC verificada."""
import sys
import time
import math
from datetime import datetime
import serial
import serial.tools.list_ports
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtWidgets import (QApplication, QPushButton, QLabel, QDialog, QVBoxLayout,
    QPlainTextEdit, QComboBox, QHBoxLayout, QCheckBox, QSpinBox, QSlider,
    QFileDialog, QMessageBox)
import gui
from session_export import export_csv, export_excel


class ArduinoWindow(gui.Window):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Al-FrED-0 · Arduino')
        self.port = None
        self.compatible = False
        self.temperature_valid = False
        self.actuator_buttons = []
        self.buffer = bytearray()
        self.started = time.monotonic()
        self.firmware = 'Sin identificar'
        self.last_rx = None
        self.pwm_supported = False
        self.data_supported = False
        self.samples = []
        self.session_started = datetime.now().isoformat(timespec='seconds')
        self.applied = {'TEMP': None, 'SPEED': None, 'DCSPEED': None, 'FANSPEED': None}
        self.pwm_applied = {'hotend': None, 'motor': None}
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1500)
        self.log_dialog = QDialog(self)
        self.log_dialog.setWindowTitle('Arduino · Monitor serial · Solo lectura')
        self.log_dialog.resize(950, 450)
        QVBoxLayout(self.log_dialog).addWidget(self.log)
        self.metrics = self.findChildren(QLabel, 'metric')
        for label in self.metrics:
            label.setText('—')
        # Remove synthetic curves and stop generation before opening any serial port.
        for chart in self.charts:
            chart.timer.stop()
            chart.times, chart.values = [], []
            chart.signal.set_data([], [])
            chart.readout.setText('Sin datos reales')
            chart.tick = lambda: None
            chart.measure_button.setEnabled(False)
            chart.pause_button.setEnabled(False)
            chart.follow_button.setEnabled(False)
            chart.canvas.draw_idle()
        for widget, es, en in self.bindings:
            if isinstance(widget, QPushButton) and widget.isCheckable():
                self.actuator_buttons.append(widget)
                widget.clicked.connect(self.actuate)
            if isinstance(widget, QPushButton) and es == 'Aplicar valores · demo':
                widget.clicked.disconnect()
                widget.clicked.connect(self.apply_values)
                self.apply_button = widget
            if isinstance(widget, QPushButton) and es == 'Detener · demo':
                widget.clicked.disconnect()
                widget.clicked.connect(self.stop_device)
                self.stop_button = widget
            if isinstance(widget, QPushButton) and es == 'Aplicar PID · demo':
                widget.clicked.disconnect()
                widget.clicked.connect(lambda checked=False, button=widget: self.apply_pid(button))
            if isinstance(widget, QPushButton) and es == 'Exportar sesión':
                widget.clicked.disconnect()
                widget.clicked.connect(self.export_session)
            if isinstance(widget, QPushButton) and (
                widget.isCheckable() or es in ('Aplicar valores · demo', 'Aplicar PID · demo',
                'Detener · demo', 'Calibrar', 'Ajustar imagen', 'Exportar sesión')):
                widget.setEnabled(False)
                widget.setToolTip('Solo lectura: protocolo del firmware pendiente de verificar.')
            if isinstance(widget, QLabel) and es.startswith('Referencia ·'):
                widget.setText('Referencia del equipo: desconocida')
            if isinstance(widget, QLabel) and es.startswith('— Señal ilustrativa'):
                widget.setText('Sin datos sintéticos · solo telemetría identificada')
        for spin in self.inputs:
            spin.setEnabled(False)
        self.mode.setEnabled(False)
        self.badge = self.findChild(QLabel, 'badge')
        self.connection_label = QLabel('Arduino: desconectado · controles bloqueados')
        self.connection_label.setWordWrap(True)
        self.centralWidget().layout().insertWidget(1, self.connection_label)
        row = QHBoxLayout()
        self.ports = QComboBox()
        self.refresh_ports()
        refresh = QPushButton('Actualizar puertos')
        refresh.clicked.connect(self.refresh_ports)
        self.connect_button = QPushButton('Conectar · lectura')
        self.connect_button.clicked.connect(self.toggle_connection)
        monitor = QPushButton('Monitor serial')
        monitor.clicked.connect(self.log_dialog.show)
        for widget in (self.ports, refresh, self.connect_button, monitor):
            row.addWidget(widget)
        self.centralWidget().layout().insertLayout(2, row)
        self.build_pwm_dialog()
        pwm_button = QPushButton('PWM directo…')
        pwm_button.clicked.connect(self.pwm_dialog.show)
        row.addWidget(pwm_button)
        for widget, es, en in self.bindings:
            if isinstance(widget, QPushButton) and es == 'Exportar sesión':
                widget.setEnabled(True)
                widget.setToolTip('CSV completo o Excel de motor / hotend')
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.poll_timer.start(50)
        self.pwm_timer = QTimer(self)
        self.pwm_timer.timeout.connect(self.pwm_heartbeat)
        self.pwm_timer.start(500)
        from PyQt5.QtWidgets import QDoubleSpinBox
        for key, gains in [('Temperatura', (1.8, 0.9, 0.3)), ('Spooler', (25, 2.5, 1.5))]:
            for spin, value in zip(self.pid_dialogs[key][0].findChildren(QDoubleSpinBox), gains):
                spin.setValue(value)
        self.translate()

    def build_pwm_dialog(self):
        self.pwm_dialog = QDialog(self)
        self.pwm_dialog.setWindowTitle('PWM directo · Hotend / Motor DC')
        layout = QVBoxLayout(self.pwm_dialog)
        self.pwm_note = QLabel()
        self.pwm_note.setWordWrap(True)
        layout.addWidget(self.pwm_note)
        self.pwm_widgets = {}
        for key, title in [('hotend', 'Hotend'), ('motor', 'Motor DC')]:
            check = QCheckBox(f'{title}: PWM manual (sin PID)')
            layout.addWidget(check)
            row = QHBoxLayout()
            slider, spin = QSlider(Qt.Horizontal), QSpinBox()
            slider.setRange(0, 255)
            spin.setRange(0, 255)
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            row.addWidget(slider)
            row.addWidget(spin)
            layout.addLayout(row)
            self.pwm_widgets[key] = (check, spin, slider)
            check.toggled.connect(lambda enabled, k=key: self.toggle_pwm(k, enabled))
        self.pwm_apply = QPushButton('Aplicar PWM')
        self.pwm_apply.clicked.connect(self.apply_pwm)
        layout.addWidget(self.pwm_apply)
        note = QLabel('Activar el modo inicia en 0. Edita el valor y pulsa Aplicar PWM.\n'
                      'El actuador también debe estar en ON. El hotend conserva el corte a 250 °C.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.update_pwm_controls()

    def update_pwm_controls(self):
        ready = self.compatible and self.pwm_supported
        self.pwm_note.setText('Firmware con PWM directo reconocido.' if ready else
                              'PWM bloqueado: requiere el firmware MAIN_F actualizado con PWM_V1.')
        self.pwm_apply.setEnabled(ready)
        for key, (check, spin, slider) in self.pwm_widgets.items():
            allowed = ready and (key != 'hotend' or self.temperature_valid)
            check.setEnabled(ready and (allowed or check.isChecked()))
            for widget in (spin, slider):
                widget.setEnabled(allowed and check.isChecked())
        self.inputs[0].setEnabled(self.compatible and not self.pwm_widgets['hotend'][0].isChecked())
        self.inputs[2].setEnabled(self.compatible and not self.pwm_widgets['motor'][0].isChecked())

    def toggle_pwm(self, key, enabled):
        check, spin, _ = self.pwm_widgets[key]
        allowed = self.compatible and self.pwm_supported and (key != 'hotend' or self.temperature_valid or not enabled)
        if enabled and not allowed:
            check.blockSignals(True)
            check.setChecked(False)
            check.blockSignals(False)
            return
        spin.setValue(0)
        value = 0 if enabled else -1
        if allowed and self.send(f'{self.pwm_prefix(key)}:{value}'):
            self.pwm_applied[key] = value if enabled else None
        self.update_pwm_controls()

    @staticmethod
    def pwm_prefix(key):
        return 'PWMH' if key == 'hotend' else 'PWMM'

    def apply_pwm(self):
        if not (self.compatible and self.pwm_supported):
            return
        for key, (check, spin, _) in self.pwm_widgets.items():
            if check.isChecked() and (key != 'hotend' or self.temperature_valid):
                if self.send(f'{self.pwm_prefix(key)}:{spin.value()}'):
                    self.pwm_applied[key] = spin.value()

    def pwm_heartbeat(self):
        if not (self.compatible and self.pwm_supported):
            return
        for key, (check, _, _) in self.pwm_widgets.items():
            if check.isChecked() and self.pwm_applied[key] is not None:
                self.send(f'{self.pwm_prefix(key)}:{self.pwm_applied[key]}')

    def reset_pwm(self):
        for key, (check, spin, _) in self.pwm_widgets.items():
            if self.compatible and self.pwm_supported:
                self.send(f'{self.pwm_prefix(key)}:0')
                self.send(f'{self.pwm_prefix(key)}:-1')
            check.blockSignals(True)
            check.setChecked(False)
            check.blockSignals(False)
            spin.setValue(0)
            self.pwm_applied[key] = None
        self.update_pwm_controls()

    def translate(self):
        super().translate()
        if not hasattr(self, 'connection_label'):
            return
        for chart in self.charts:
            chart.readout.setText('Real telemetry only' if self.english else 'Solo telemetría real')
        self.badge.setText(('●  ARDUINO · MANUAL' if self.compatible else '●  ARDUINO · SOLO LECTURA'))
        for widget, es, en in self.bindings:
            if es in ('Aplicar valores · demo', 'Detener · demo', 'Actuadores · demo'):
                widget.setText({'Aplicar valores · demo': ('Aplicar valores', 'Apply values'),
                                'Detener · demo': ('Detener', 'Stop'),
                                'Actuadores · demo': ('Actuadores', 'Actuators')}[es][self.english])
            if isinstance(widget, QLabel) and es.startswith('Referencia ·'):
                widget.setText('Device setpoint: unknown' if self.english else 'Referencia del equipo: desconocida')
            if isinstance(widget, QLabel) and es.startswith('— Señal ilustrativa'):
                widget.setText('No synthetic data · identified telemetry only' if self.english else
                               'Sin datos sintéticos · solo telemetría identificada')

    def refresh_ports(self):
        self.ports.clear()
        ports = sorted(serial.tools.list_ports.comports(), key=lambda p: 'USB' not in p.hwid)
        for port in ports:
            self.ports.addItem(f'{port.device} · {port.description}', port.device)

    def toggle_connection(self):
        if self.port:
            self.disconnect()
            return
        name = self.ports.currentData()
        if not name:
            self.connection_label.setText('No hay puertos disponibles')
            return
        try:
            self.port = serial.Serial(name, 115200, timeout=0, write_timeout=0.2)
            self.buffer.clear()
            self.firmware = 'Sin identificar'
            self.last_rx = None
            self.started = time.monotonic()
            self.samples = []
            self.session_started = datetime.now().isoformat(timespec='seconds')
            self.temperature_valid = False
            self.pwm_supported = self.data_supported = False
            self.applied = dict.fromkeys(self.applied)
            self.pwm_applied = dict.fromkeys(self.pwm_applied)
            self.connect_button.setText('Desconectar')
            self.ports.setEnabled(False)
            for chart in self.charts:
                chart.times, chart.values = [], []
                chart.signal.set_data([], [])
                chart.canvas.draw_idle()
            for label in self.metrics:
                label.setText('—')
            self.connection_label.setText(f'{name} abierto a 115200 · esperando identificación · solo lectura')
            self.log.appendPlainText(f'>>> Conexión: {name} / 115200. Actuadores apagados al reconocer FrED-TEC.')
        except (serial.SerialException, OSError) as error:
            self.port = None
            self.connection_label.setText(f'No se pudo abrir {name}: {error}')

    def disconnect(self):
        if self.port:
            if self.compatible:
                self.stop_device()
            self.port.close()
        self.enable_control(False)
        self.port = None
        self.temperature_valid = False
        self.pwm_supported = self.data_supported = False
        self.update_pwm_controls()
        self.connect_button.setText('Conectar · lectura')
        self.ports.setEnabled(True)
        self.connection_label.setText('Arduino desconectado · controles bloqueados')

    def poll(self):
        if not self.port:
            return
        try:
            self.buffer.extend(self.port.read(min(self.port.in_waiting, 16384)))
            if len(self.buffer) > 65536:
                self.buffer.clear()
            while b'\n' in self.buffer:
                raw, _, self.buffer = self.buffer.partition(b'\n')
                self.parse_line(raw.decode('utf-8', errors='replace').strip())
            if self.last_rx and time.monotonic() - self.last_rx > 5:
                if self.compatible:
                    self.stop_device()
                    self.enable_control(False)
                self.connection_label.setText(f'{self.port.port} · {self.firmware} · sin mensajes recientes · solo lectura')
        except (serial.SerialException, OSError) as error:
            self.disconnect()
            self.connection_label.setText(f'Conexión perdida: {error}')

    def parse_line(self, line):
        if not line:
            return
        self.log.appendPlainText(line)
        self.last_rx = time.monotonic()
        if line.startswith('# CAMPANA'):
            self.firmware = line
        elif line == 'Connection established with custom PID control.':
            self.firmware = 'FrED-TEC · custom PID'
            self.temperature_valid = False
            self.enable_control(True)
            self.stop_device()
            self.pwm_supported = self.data_supported = False
            self.update_pwm_controls()
        elif line.startswith('# FRED_CAPS:') and self.compatible:
            caps = line.split(':', 1)[1].split(',')
            self.pwm_supported = 'PWM_V1' in caps
            self.data_supported = 'DATA_V1' in caps
            self.update_pwm_controls()
        self.connection_label.setText(f'{self.port.port if self.port else "Registro"} · {self.firmware} · ' + ('control manual' if self.compatible else 'solo lectura'))
        if self.compatible and not self.temperature_valid:
            self.connection_label.setText('Temperatura inválida o fuera de rango · solo calentador bloqueado · revisar T0/A13')
        if line.startswith('DATA:') and self.compatible and self.data_supported:
            try:
                fields = line[5:].split(',')
                if len(fields) != 5:
                    raise ValueError('DATA requiere cinco campos')
                millis, temp, heater_pwm, rpm, motor_pwm = map(float, fields)
                if not all(math.isfinite(v) for v in (millis, heater_pwm, rpm, motor_pwm)):
                    raise ValueError('DATA inválida')
                if millis < 0 or not all(0 <= v <= 255 for v in (heater_pwm, motor_pwm)):
                    raise ValueError('DATA fuera de rango')
            except ValueError:
                self.log.appendPlainText('>>> DATA descartada: formato inválido')
                return
            self.accept_temperature(temp)
            self.update_channel(1, rpm, 'RPM')
            self.record_sample(temp=temp if math.isfinite(temp) and temp != -999 else None,
                               rpm=rpm, heater_pwm=heater_pwm, motor_pwm=motor_pwm,
                               arduino_ms=millis)
            return
        # Only parse explicitly named channels. Never guess the CAMPANA column schema.
        for prefix, index, unit in [('Temp:', 0, '°C'), ('Motor DC RPM:', 1, 'RPM')]:
            if line.startswith(prefix):
                if not self.compatible or self.data_supported:
                    return
                try:
                    value = float(line.split(':', 1)[1])
                    if not math.isfinite(value) or value == -999:
                        raise ValueError()
                except ValueError:
                    self.metrics[index].setText('Error sensor')
                    if index == 0:
                        self.accept_temperature(float('nan'))
                        self.record_sample()
                    return
                if index == 0:
                    self.accept_temperature(value)
                    self.record_sample(temp=value)
                else:
                    self.update_channel(index, value, unit)
                    self.record_sample(rpm=value)

    def accept_temperature(self, value):
        finite = math.isfinite(value) and value != -999
        self.temperature_valid = finite and 10 <= value < 250
        self.actuator_buttons[0].setEnabled(self.compatible and self.temperature_valid)
        if not self.temperature_valid:
            heater = self.actuator_buttons[0]
            was_on = heater.isChecked()
            heater.setChecked(False)
            if self.compatible:
                if self.pwm_supported and self.pwm_widgets['hotend'][0].isChecked():
                    self.send('PWMH:0')
                    self.pwm_applied['hotend'] = 0
                    self.pwm_widgets['hotend'][1].setValue(0)
                if was_on:
                    self.send_actuator_states()
            self.connection_label.setText('Temperatura inválida o fuera de rango: solo calentador bloqueado. Revisar T0/A13.')
        self.update_pwm_controls()
        if finite:
            self.update_channel(0, value, '°C')
        else:
            self.metrics[0].setText('Error sensor')

    def update_channel(self, index, value, unit):
        self.metrics[index].setText(f'{value:.2f} {unit}')
        chart = self.charts[index]
        chart.times.append(time.monotonic() - self.started)
        chart.values.append(value)
        chart.times, chart.values = chart.times[-3600:], chart.values[-3600:]
        for button in (chart.measure_button, chart.pause_button, chart.follow_button):
            button.setEnabled(True)
        if not chart.paused:
            chart.signal.set_data(chart.times, chart.values)
            if len(chart.times) > 1 and chart.following:
                chart.axes.set_xlim(max(0, chart.times[-1] - 60), max(60, chart.times[-1]))
            chart.canvas.draw_idle()

    def enable_control(self, enabled):
        self.compatible = enabled
        for widget in self.actuator_buttons + [self.apply_button, self.stop_button]:
            widget.setEnabled(enabled)
        self.actuator_buttons[0].setEnabled(enabled and self.temperature_valid)
        for spin in self.inputs[:4]:
            spin.setEnabled(enabled)
        for widget, es, en in self.bindings:
            if isinstance(widget, QPushButton) and es == 'Aplicar PID · demo':
                widget.setEnabled(enabled and widget.parentWidget() in
                                  [self.pid_dialogs[key][0] for key in ('Temperatura', 'Spooler')])
        if not enabled:
            self.reset_actuators()
            self.reset_pwm()
        self.update_pwm_controls()
        self.translate()

    def send(self, command):
        if not self.port or not self.compatible:
            return False
        try:
            self.port.write((command + '\n').encode('ascii'))
            self.log.appendPlainText('>>> ' + command)
            return True
        except (serial.SerialException, OSError) as error:
            self.connection_label.setText(f'Error de envío: {error}')
            return False

    def apply_values(self):
        if not self.compatible:
            return
        for prefix, spin in zip(('TEMP', 'SPEED', 'DCSPEED', 'FANSPEED'), self.inputs):
            if prefix == 'TEMP' and self.pwm_widgets['hotend'][0].isChecked():
                continue
            if prefix == 'DCSPEED' and self.pwm_widgets['motor'][0].isChecked():
                continue
            if self.send(f'{prefix}:{spin.value():g}'):
                self.applied[prefix] = spin.value()
        for chart, index in ((self.charts[0], 0), (self.charts[1], 2)):
            chart.set_tolerance(self.inputs[index].value(), 0)

    def actuate(self):
        if not self.compatible:
            return
        self.apply_values()
        if not self.temperature_valid:
            self.actuator_buttons[0].setChecked(False)
        self.send_actuator_states()

    def send_actuator_states(self):
        # UI order: Heater, Extruder, Spooler, Fan. Firmware: DC, Fan, Extruder, Heater.
        states = ['1' if b.isChecked() else '0' for b in self.actuator_buttons]
        self.send('ACTUATE:' + ''.join(states[i] for i in (2, 3, 1, 0)))

    def stop_device(self):
        self.send('ACTUATE:0000')
        self.reset_actuators()
        self.reset_pwm()

    def apply_pid(self, button):
        for key, prefix in [('Temperatura', 'PIDH'), ('Spooler', 'PIDM')]:
            dialog = self.pid_dialogs[key][0]
            if button.parentWidget() == dialog:
                from PyQt5.QtWidgets import QDoubleSpinBox
                values = [spin.value() for spin in dialog.findChildren(QDoubleSpinBox)]
                self.send(prefix + ':' + ','.join(f'{value:g}' for value in values))

    def record_sample(self, temp=None, rpm=None, heater_pwm=None, motor_pwm=None, arduino_ms=None):
        self.samples.append({
            'Sample': len(self.samples) + 1, 'Time_s': time.monotonic() - self.started,
            'Arduino_ms': arduino_ms, 'Temperature_C': temp, 'Heater_PWM': heater_pwm,
            'Motor_RPM': rpm, 'Motor_PWM': motor_pwm, 'Temperature_valid': self.temperature_valid,
            'Heater_requested': self.actuator_buttons[0].isChecked(),
            'Extruder_requested': self.actuator_buttons[1].isChecked(),
            'Motor_requested': self.actuator_buttons[2].isChecked(),
            'Fan_requested': self.actuator_buttons[3].isChecked(),
            'Hotend_mode_requested': 'PWM' if self.pwm_widgets['hotend'][0].isChecked() else 'PID',
            'Motor_mode_requested': 'PWM' if self.pwm_widgets['motor'][0].isChecked() else 'PID',
            'Setpoint_C_sent': self.applied['TEMP'], 'Setpoint_RPM_sent': self.applied['DCSPEED'],
            'Extruder_steps_s_sent': self.applied['SPEED'], 'Fan_percent_sent': self.applied['FANSPEED'],
            'Hotend_PWM_sent': self.pwm_applied['hotend'], 'Motor_PWM_sent': self.pwm_applied['motor'],
            'Session_started': self.session_started, 'Firmware': self.firmware,
        })

    def export_session(self):
        if not self.samples:
            QMessageBox.information(self, 'Exportar sesión', 'Todavía no hay telemetría recibida para exportar.')
            return
        filters = 'CSV completo (*.csv);;Excel · Motor DC (*.xlsx);;Excel · Hotend (*.xlsx)'
        path, selected = QFileDialog.getSaveFileName(self, 'Exportar sesión', 'sesion', filters)
        if not path:
            return
        try:
            if selected.startswith('CSV'):
                if not path.lower().endswith('.csv'):
                    path += '.csv'
                export_csv(path, self.samples)
            else:
                if not path.lower().endswith('.xlsx'):
                    path += '.xlsx'
                export_excel(path, self.samples, 'motor' if 'Motor DC' in selected else 'hotend')
            self.statusBar().showMessage(f'Sesión exportada: {path}', 10000)
        except ImportError:
            QMessageBox.warning(self, 'Exportar Excel', 'Instala openpyxl: python -m pip install -r requirements.txt\nCSV sigue disponible.')
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, 'Exportar sesión', str(error))

    def closeEvent(self, event):
        self.poll_timer.stop()
        self.pwm_timer.stop()
        self.disconnect()
        self.log_dialog.close()
        self.pwm_dialog.close()
        for chart in self.charts:
            if chart.expanded_dialog:
                chart.expanded_dialog.close()
        for dialog, _, _ in self.pid_dialogs.values():
            dialog.close()
        event.accept()
        QTimer.singleShot(0, QApplication.instance().quit)


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(gui.STYLE)
    window = ArduinoWindow()
    window.show()
    for argument in sys.argv[1:]:
        if argument.startswith('--connect='):
            index = window.ports.findData(argument.split('=', 1)[1])
            if index >= 0:
                window.ports.setCurrentIndex(index)
                QTimer.singleShot(100, window.toggle_connection)
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
