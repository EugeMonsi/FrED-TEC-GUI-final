# Al-FrED-0 · GUI PyQt5 y firmware

Paquete de control de FrED-TEC para **Arduino Mega 2560 + RAMPS 1.4**. Incluye la GUI conectada al equipo, firmware con PWM y telemetría, dependencias, pruebas y documentación. Versión recopilada el 1 de diciembre de 2026 a partir de la actualización local del 21 de noviembre.

![GUI conectada al Arduino](docs/gui-arduino.png)

## Qué funciona y qué está pendiente

- Conexión serial a 115200 baudios con identificación del firmware.
- Control de hotend, extrusor de pasos, motor DC y ventilador.
- Ajuste PID de temperatura y motor DC; PWM directo independiente de hotend y motor DC.
- Gráficas de temperatura y RPM con datos recibidos del Arduino.
- Exportación de sesión completa a CSV y Excel con gráficas.
- Interfaz ES/EN, temas claro/oscuro y guardado manual de ajustes.
- **Pendiente:** captura del microscopio, medición real de diámetro y control automático de diámetro. Esos controles permanecen deshabilitados en la GUI real.

Las diez pruebas de serial simulado pasan. Esto no certifica la operación física. La última nota de hardware disponible reporta temperatura `-999`; revisar termistor y cableado T0/A13 antes de operar el calentador.

## Archivos

```text
main.py                   Arranque de la GUI real
gui/arduino_gui.py        Conexión y control del equipo
gui/gui.py                Componentes visuales compartidos; ejecutable como demo
gui/session_export.py     Exportación CSV/Excel
gui/test_arduino_gui.py   Pruebas sin hardware
firmware/MAIN_F/          Sketch y los tres encabezados necesarios
requirements.txt          Rangos de dependencias admitidos
requirements-tested.txt   Versiones verificadas con Python 3.11
docs/                     Protocolo, notas y captura
```

`gui.py` es una dependencia necesaria de la GUI real. Ejecutarlo directamente inicia una demo visual con datos sintéticos. Para controlar el equipo usa **`python main.py`**.

## Instalar y arrancar en Windows

Instala Python 3.11 de 64 bits con acceso desde la terminal. Descarga este repositorio y abre PowerShell en su carpeta:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
.\.venv\Scripts\python.exe main.py
```

También puedes ejecutar `./instalar.ps1` y después `./iniciar.ps1` si tu configuración de PowerShell permite scripts.

Selecciona el puerto del Mega y pulsa **Conectar**. Para elegir el puerto al arrancar:

```powershell
.\.venv\Scripts\python.exe main.py --connect=COM5
```

Sustituye `COM5` por el puerto de tu equipo. La conexión bloquea los actuadores hasta reconocer el firmware. Cierra el monitor serial de Arduino IDE antes de conectar.

En Linux/macOS se puede usar `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements-tested.txt` y `.venv/bin/python main.py`; se necesita un entorno gráfico y permisos de acceso al puerto serial. Estas plataformas no se han verificado físicamente.

## Compilar y cargar el firmware

1. Instala Arduino IDE y el paquete **Arduino AVR Boards 1.8.6**.
2. En el gestor de bibliotecas instala **AccelStepper 1.64** (Mike McCauley).
3. Abre `firmware/MAIN_F/MAIN_F.ino`. Mantén `HOTEND.h`, `MOTORDC.h` y `PIN_MAP.h` en esa misma carpeta.
4. Selecciona **Arduino Mega or Mega 2560**, procesador **ATmega2560**, y el puerto del equipo.
5. Compila y carga. Cierra el monitor serial y abre la GUI.

Alternativamente, con Arduino CLI instalado:

```text
arduino-cli core update-index
arduino-cli core install arduino:avr@1.8.6
arduino-cli lib install "AccelStepper@1.64"
arduino-cli compile --fqbn arduino:avr:mega firmware/MAIN_F
arduino-cli upload --fqbn arduino:avr:mega --port COM5 firmware/MAIN_F
```

Las herramientas Arduino y la biblioteca se instalan por separado; no se incluyen cachés ni binarios locales de compilación.

## Cableado definido por el firmware

| Función | Pin Mega / RAMPS |
| --- | --- |
| Encoder A / B | 18 / 19 (Z-MIN / Z-MAX) |
| Ventilador | D8 |
| Motor DC | D9 |
| Calentador | D10 |
| Termistor | A13 (T0) |
| Extrusor STEP / DIR / ENABLE | 26 / 28 / 24 |

Usa la alimentación y los drivers correspondientes a tu montaje RAMPS. Los valores PID y la conversión del termistor provienen del equipo original y requieren validación en cada montaje.

## Operación

Con el firmware identificado, aplica consignas y activa los actuadores necesarios. **PWM directo…** inicia cada canal en cero; edita 0–255 y pulsa **Aplicar PWM** con el actuador en ON. Desmarca el modo PWM para volver a PID. **Detener** solicita el apagado y la salida del modo PWM.

**Exportar sesión** ofrece CSV completo, Excel de motor DC o Excel de hotend. Las muestras se conservan al desconectar y se reinician en una conexión nueva. Los PWM exportados son valores escritos por el firmware; no son mediciones eléctricas. Los estados y modos registrados por la GUI son órdenes solicitadas.

**Guardar ajustes** escribe `gui/configuracion.json`; **Cargar ajustes** valida y recupera esos valores sin encender actuadores. Los PWM no se guardan.

## Protecciones y límites actuales

- Una temperatura inválida, menor de 10 °C o desde 250 °C bloquea y apaga el calentador. Los demás actuadores conservan su estado.
- El PWM manual de hotend/motor vence tras 2 s sin renovación y requiere una orden ON nueva. La GUI lo renueva cada 500 ms.
- **El modo PID no tiene watchdog de comunicación.** Un cierre forzado o una pérdida de cable no garantizan el apagado en ese modo. Mantén disponible el corte físico de alimentación.
- Desconectar o cerrar normalmente solicita el apagado; no confirma por sí mismo el estado físico.

## Pruebas sin hardware

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s gui -p "test_*.py" -v
```

Las pruebas no abren puertos: verifican identificación, PWM, telemetría, fallos de temperatura, desconexión y exportaciones CSV/Excel. GitHub Actions ejecuta estas pruebas y compila el firmware para Mega.

Para detalles de mensajes seriales consulta [el protocolo](docs/protocolo.md). Las [notas de desarrollo](docs/notas-desarrollo.md) conservan el historial de la versión original; sus rutas relativas pertenecen a la carpeta de origen.
