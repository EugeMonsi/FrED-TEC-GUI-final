"""Export received telemetry; missing measurements remain empty, never synthetic."""
import csv

FIELDS = [
    'Sample', 'Time_s', 'Arduino_ms', 'Temperature_C', 'Heater_PWM', 'Motor_RPM',
    'Motor_PWM', 'Temperature_valid', 'Heater_requested', 'Extruder_requested',
    'Motor_requested', 'Fan_requested', 'Hotend_mode_requested', 'Motor_mode_requested',
    'Setpoint_C_sent', 'Setpoint_RPM_sent', 'Extruder_steps_s_sent', 'Fan_percent_sent',
    'Hotend_PWM_sent', 'Motor_PWM_sent', 'Session_started', 'Firmware',
]


def export_csv(path, samples):
    with open(path, 'w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(samples)


def export_excel(path, samples, kind):
    from openpyxl import Workbook
    from openpyxl.chart import ScatterChart, Series, Reference
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    if kind == 'motor':
        fields = ['Sample', 'Time_s', 'Motor_RPM', 'Motor_PWM', 'Motor_requested',
                  'Motor_mode_requested', 'Setpoint_RPM_sent', 'Motor_PWM_sent']
        title, unit = 'Motor DC', 'RPM'
    elif kind == 'hotend':
        fields = ['Sample', 'Time_s', 'Temperature_C', 'Heater_PWM', 'Heater_requested',
                  'Hotend_mode_requested', 'Setpoint_C_sent', 'Hotend_PWM_sent', 'Temperature_valid']
        title, unit = 'Hotend', '°C'
    else:
        raise ValueError('Tipo de exportación inválido')
    book = Workbook()
    sheet = book.active
    sheet.title = title
    sheet.append(fields)
    # Keep independent legacy channel messages on their own actual timestamps.
    for sample in samples:
        if sample[fields[2]] is not None or sample[fields[3]] is not None or (
                kind == 'hotend' and sample['Temperature_valid'] is False):
            sheet.append([sample[field] for field in fields])
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='315B7C')
    for index, field in enumerate(fields, 1):
        sheet.column_dimensions[get_column_letter(index)].width = max(16, len(field) + 2)
    if sheet.max_row > 1:
        for column, label, axis, anchor in [(3, title, unit, 'L2'), (4, 'PWM real', 'PWM (0–255)', 'L18')]:
            chart = ScatterChart()
            chart.title, chart.x_axis.title, chart.y_axis.title = label, 'Tiempo (s)', axis
            chart.scatterStyle = 'line'
            chart.series.append(Series(Reference(sheet, min_col=column, min_row=2, max_row=sheet.max_row),
                                       Reference(sheet, min_col=2, min_row=2, max_row=sheet.max_row),
                                       title=fields[column - 1]))
            sheet.add_chart(chart, anchor)
    info = book.create_sheet('Información')
    info.append(['Sesión iniciada', samples[0]['Session_started']])
    info.append(['Firmware', samples[0]['Firmware']])
    info.append(['Campos vacíos', 'Dato no recibido o consigna no enviada. No se sustituye por cero.'])
    info.append(['Estados y modos', 'Órdenes solicitadas por la GUI; no confirman el estado físico.'])
    info.append(['Time_s', 'Segundos desde la conexión, reloj monotónico de la computadora.'])
    info.column_dimensions['A'].width = 24
    info.column_dimensions['B'].width = 100
    book.save(path)
