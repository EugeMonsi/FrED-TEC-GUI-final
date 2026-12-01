"""Offline checks: no serial port is opened and no hardware is actuated."""
import csv
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PyQt5.QtWidgets import QApplication
from arduino_gui import ArduinoWindow
from session_export import FIELDS, export_csv, export_excel


class FakePort:
    port = 'SIMULATED'

    def __init__(self):
        self.commands = []

    def write(self, data):
        self.commands.append(data.decode('ascii').strip())
        return len(data)

    def close(self):
        pass


class ArduinoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        with patch('serial.tools.list_ports.comports', return_value=[]):
            self.window = ArduinoWindow()
        self.window.poll_timer.stop()
        self.window.pwm_timer.stop()
        self.window.port = FakePort()
        self.port = self.window.port

    def tearDown(self):
        self.window.disconnect()
        self.window.deleteLater()
        self.app.sendPostedEvents()

    def identify(self, extended=True):
        self.window.parse_line('Connection established with custom PID control.')
        if extended:
            self.window.parse_line('# FRED_CAPS:PWM_V1,DATA_V1')

    def test_unidentified_device_cannot_enable_pwm(self):
        self.window.parse_line('# FRED_CAPS:PWM_V1,DATA_V1')
        self.window.toggle_pwm('motor', True)
        self.assertFalse(self.window.pwm_supported)
        self.assertEqual(self.port.commands, [])

    def test_legacy_controls_and_export_without_invented_pwm(self):
        self.identify(False)
        self.window.parse_line('Temp:22.5')
        self.window.parse_line('Motor DC RPM:14.2')
        self.assertFalse(self.window.pwm_widgets['motor'][0].isEnabled())
        self.assertEqual(len(self.window.samples), 2)
        self.assertIsNone(self.window.samples[0]['Heater_PWM'])
        self.assertIsNone(self.window.samples[0]['Motor_RPM'])
        self.assertEqual(self.window.samples[1]['Motor_RPM'], 14.2)

    def test_sensor_fault_only_stops_heater(self):
        self.identify()
        self.window.parse_line('DATA:100,23,0,0,0')
        for button in self.window.actuator_buttons:
            button.setChecked(True)
        self.window.pwm_widgets['hotend'][0].setChecked(True)
        self.window.pwm_widgets['hotend'][1].setValue(60)
        self.window.apply_pwm()
        self.window.parse_line('DATA:200,-999,0,12,30')
        self.assertFalse(self.window.actuator_buttons[0].isEnabled())
        self.assertFalse(self.window.actuator_buttons[0].isChecked())
        self.assertTrue(all(b.isChecked() and b.isEnabled() for b in self.window.actuator_buttons[1:]))
        self.assertIn('ACTUATE:1110', self.port.commands)
        self.assertEqual(self.window.pwm_applied['hotend'], 0)
        self.assertIsNone(self.window.samples[-1]['Temperature_C'])
        self.window.parse_line('DATA:300,24,0,12,30')
        self.assertTrue(self.window.actuator_buttons[0].isEnabled())
        self.assertFalse(self.window.actuator_buttons[0].isChecked())

    def test_overtemperature_and_nan_block_only_heater(self):
        self.identify()
        for value in ('250', 'nan', 'inf', '-999', '9'):
            self.window.parse_line(f'DATA:100,{value},0,0,0')
            self.assertFalse(self.window.temperature_valid)
            self.assertTrue(self.window.actuator_buttons[1].isEnabled())

    def test_pwm_independent_modes_apply_heartbeat_and_stop(self):
        self.identify()
        check, spin, _ = self.window.pwm_widgets['motor']
        check.setChecked(True)
        self.assertIn('PWMM:0', self.port.commands)
        spin.setValue(200)
        self.window.pwm_heartbeat()
        self.assertEqual(self.port.commands[-1], 'PWMM:0')
        self.window.apply_pwm()
        self.assertEqual(self.port.commands[-1], 'PWMM:200')
        self.port.commands.clear()
        self.window.apply_values()
        self.assertFalse(any(c.startswith('DCSPEED:') for c in self.port.commands))
        self.window.pwm_heartbeat()
        self.assertEqual(self.port.commands[-1], 'PWMM:200')
        check.setChecked(False)
        self.assertEqual(self.port.commands[-1], 'PWMM:-1')
        self.assertTrue(self.window.inputs[2].isEnabled())
        check.setChecked(True)
        self.window.stop_device()
        self.assertIn('ACTUATE:0000', self.port.commands)
        self.assertFalse(check.isChecked())
        self.assertIsNone(self.window.pwm_applied['motor'])

    def test_disconnect_blocks_pwm_preserves_samples(self):
        self.identify()
        self.window.parse_line('DATA:100,23,0,0,0')
        self.window.pwm_widgets['motor'][0].setChecked(True)
        self.window.disconnect()
        self.assertIn('PWMM:0', self.port.commands)
        self.assertFalse(self.window.pwm_widgets['motor'][0].isEnabled())
        self.assertFalse(self.window.temperature_valid)
        self.assertEqual(len(self.window.samples), 1)

    def test_firmware_restart_clears_previous_pwm_and_temperature(self):
        self.identify()
        self.window.parse_line('DATA:100,23,0,0,0')
        self.window.pwm_widgets['motor'][0].setChecked(True)
        self.window.actuator_buttons[2].setChecked(True)
        self.window.parse_line('Connection established with custom PID control.')
        self.assertFalse(self.window.temperature_valid)
        self.assertFalse(self.window.pwm_supported)
        self.assertFalse(self.window.pwm_widgets['motor'][0].isChecked())
        self.assertFalse(any(b.isChecked() for b in self.window.actuator_buttons))

    def test_legacy_fault_does_not_stop_extruder(self):
        self.identify(False)
        self.window.actuator_buttons[1].setChecked(True)
        self.window.parse_line('Temp:-999')
        self.assertTrue(self.window.actuator_buttons[1].isChecked())
        self.assertTrue(self.window.actuator_buttons[1].isEnabled())

    def test_data_validation_and_no_duplicate_legacy_samples(self):
        self.identify()
        for line in ('DATA:1,2', 'DATA:100,23,256,4,0', 'DATA:100,23,0,nan,0'):
            self.window.parse_line(line)
        self.assertEqual(self.window.samples, [])
        self.window.parse_line('DATA:100,23,40,15,70')
        self.window.parse_line('Temp:23')
        self.window.parse_line('Motor DC RPM:15')
        self.assertEqual(len(self.window.samples), 1)
        self.assertEqual(set(self.window.samples[0]), set(FIELDS))
        self.assertEqual(self.window.samples[0]['Motor_PWM'], 70)

    def test_exports_round_trip(self):
        from openpyxl import load_workbook
        self.identify()
        self.window.parse_line('DATA:100,23,40,15,70')
        self.window.parse_line('DATA:200,-999,0,16,71')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.csv'
            export_csv(path, self.window.samples)
            with path.open(encoding='utf-8-sig', newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[0]['Motor_PWM'], '70.0')
            self.assertEqual(rows[1]['Temperature_C'], '')
            for kind in ('hotend', 'motor'):
                path = Path(directory) / f'{kind}.xlsx'
                export_excel(path, self.window.samples, kind)
                book = load_workbook(path)
                sheet = book.worksheets[0]
                self.assertEqual(sheet.max_row, 3)
                self.assertEqual(len(sheet._charts), 2)
                self.assertEqual(sheet.freeze_panes, 'A2')
                self.assertEqual(book['Información']['A1'].value, 'Sesión iniciada')
                book.close()


if __name__ == '__main__':
    unittest.main()
