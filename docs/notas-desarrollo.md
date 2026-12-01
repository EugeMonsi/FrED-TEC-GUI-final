# Al-FrED-0 · Prueba de GUI

Prototipo de escritorio independiente con PyQt5. No importa el código original, no abre puertos seriales, no accede al microscopio y no controla hardware.

## Ejecutar

Desde esta carpeta:

```powershell
python -m pip install -r requirements.txt
python gui.py
```

- EN / ES cambia los textos sin perder los valores editados.
- Los botones de actuadores alternan su apariencia ON/OFF.
- El modo automático deshabilita la referencia manual del spooler.
- Los campos numéricos permiten explorar la distribución de controles.
- Aplicar, calibrar y exportar muestran un aviso de demostración.
- Detener desactiva los botones de actuadores únicamente en pantalla.
- Las curvas reciben muestras sintéticas cada 200 ms; las tarjetas superiores son ejemplos fijos. Los controles no simulan la física del equipo.
- La cámara es un espacio reservado, sin captura.
- Los rangos numéricos son provisionales para diseño, no especificaciones del equipo.

La pantalla de operación reúne métricas, gráficas, parámetros y microscopio. Cada lazo tiene su botón PID… y su ventana independiente: temperatura del extrusor, motor del spooler y diámetro. La velocidad del motor de pasos y el ventilador no tienen PID en el firmware actual. Los valores se conservan al cerrar y volver a abrir la ventana durante la sesión. El estilo está centralizado en `STYLE` para facilitar futuras variantes de tema.

## Gráficas interactivas

Cada gráfica tiene una barra: Home restaura la vista, las flechas recorren el historial, Pan permite arrastrar y Zoom permite seleccionar un rectángulo para ampliar. La lectura de coordenadas aparece al mover el cursor. Los datos siguen siendo ilustrativos: el zoom no calcula métricas de control automáticamente.

Trackpad: desplazar con dos dedos sobre la gráfica amplía o reduce alrededor del cursor. Clic y arrastre desplaza la vista. El gesto de pellizco depende de cómo Windows y el controlador lo traduzcan; no se garantiza soporte nativo. El botón junto a EN / ES alterna tema claro y oscuro, incluidas las gráficas.

## Análisis y configuración

- **Ampliar** abre esa misma gráfica en una ventana grande. **Restaurar** o cerrar la ventana la devuelve a su lugar conservando vista, datos y mediciones.
- **Medir A/B** pausa la vista. Dos clics seleccionan muestras de la curva visible y muestran A, B, Δt y Δy con unidades. Un tercer clic inicia otra medición.
- **Pausar vista** congela el dibujo mientras la demo sigue generando muestras. **Reanudar vista** actualiza la curva; **Seguir demo** vuelve a la ventana móvil de 60 segundos y restablece la escala vertical. El zoom o arrastre desactiva el seguimiento.
- **Tolerancia ±** dibuja una banda alrededor del diámetro objetivo. Es una referencia visual, no un controlador ni una alarma.
- **Guardar ajustes** escribe `configuracion.json` en esta misma carpeta con setpoints, los tres PID, tolerancia, idioma y tema. **Cargar ajustes** los recupera y valida antes de aplicarlos. Los actuadores no se guardan ni se encienden al cargar. La carga es manual.
- Las mediciones corresponden exclusivamente a datos sintéticos. No se calculan aún sobreimpulso ni tiempo de establecimiento automáticamente.

La pantalla principal no utiliza desplazamiento vertical: muestra las tres gráficas y solo el botón Ampliar por gráfica. Las barras de navegación, zoom, cursores, pausa y seguimiento están disponibles únicamente en la ventana ampliada. Al restaurarla se limpia la medición y se vuelve al seguimiento de la demo.

## Conexión real al Arduino

Ejecutar `python arduino_gui.py --connect=COM5`. `gui.py` permanece como demo independiente. La conexión usa 115200 baudios y habilita el control manual solo al reconocer la firma del firmware FrED-TEC. Envía ACTUATE:0000 al conectar con firmware reconocido, detener, desconectar y cerrar normalmente. Los botones indican la orden solicitada; el monitor muestra los estados reportados.

El firmware original no tiene watchdog de comunicación: ante cierre forzado o pérdida física del cable no se garantiza el apagado desde la GUI. La versión local actualizada agrega vencimiento de PWM manual (ver abajo); no agrega watchdog al modo PID original.

Verificación 2026-10-26: se sustituyó CAMPANA v3 por la copia de MAIN_F original, compilada para Mega. Se observaron RPM=0 y todos los estados Off. Temperatura=-999 (fallo de lectura); calentador y extrusor se bloquean en la GUI. Revisar termistor y cableado T0/A13 antes de operar. El microscopio y el control automático de diámetro siguen pendientes; el diámetro muestra —, sin datos simulados.

## PWM y exportaciones · actualización 2026-11-21

Estos cambios corresponden a `arduino_gui.py`; `gui.py` conserva su demostración visual.

- **PWM directo…** abre controles independientes para hotend y motor DC, de 0 a 255. Activar una casilla entra al modo manual con salida solicitada en cero. Edita el valor y pulsa **Aplicar PWM**; el actuador también debe estar en ON. Desmarcar la casilla regresa a PID. Mientras está seleccionado PWM, no se envía la consigna de temperatura o RPM de ese canal. Los campos PWM no se guardan en la configuración.
- La GUI exige la firma FrED-TEC y la capacidad `# FRED_CAPS:PWM_V1,DATA_V1` antes de permitir PWM. El firmware anterior sigue admitiendo control manual y exportación de sus lecturas, pero no PWM directo.
- **Exportar sesión** permite elegir CSV completo, Excel de motor DC o Excel de hotend en el selector de tipo de archivo. Cada Excel contiene los datos, dos gráficas (salida medida y PWM frente al tiempo) y una hoja con notas. Instalar las dependencias con `python -m pip install -r requirements.txt`; Excel usa `openpyxl`, CSV no lo necesita.
- Se conserva la sesión completa en memoria, aunque las gráficas solo retengan sus últimas 3600 muestras. Desconectar conserva los datos para exportar; una nueva conexión inicia un registro nuevo. Los datos sin medición recibida quedan vacíos, incluidos los PWM cuando se usa firmware anterior. En ese caso cada mensaje de temperatura o RPM ocupa una fila independiente. Los estados y modos exportados son los solicitados por la GUI; no prueban el estado físico del equipo.
- Una lectura inválida del termistor (-999, NaN, infinito), menor de 10 °C o desde 250 °C apaga y bloquea **solo el calentador**. Extrusor, motor DC y ventilador conservan sus estados. Al recuperarse la lectura, el calentador queda apagado hasta una nueva orden ON. Se mantienen los límites térmicos del firmware.

La copia local `../firmware/MAIN_F/MAIN_F.ino` agrega `PWMH:n` y `PWMM:n` (0–255 manual, -1 PID), anuncia capacidades y envía `DATA:millis,temp,heaterPWM,rpm,motorPWM` cada 100 ms. Los PWM de DATA son valores escritos a la salida, no mediciones eléctricas. Los límites del termistor se verifican también en modo manual. La GUI renueva las consignas PWM aplicadas cada 500 ms; tras 2 s sin renovación, el firmware pone en cero y desactiva ese actuador, que requiere una nueva orden ON. Detener, desconectar y cerrar normalmente solicitan apagado, PWM cero y retorno a PID.

Actualizar este archivo no carga el firmware al Arduino. Para habilitar PWM y telemetría completa en el equipo hay que compilar y cargar esta versión de MAIN_F para Mega 2560. Las verificaciones nuevas usan serial simulado; no certifican operación física. Cámara y diámetro automático siguen pendientes.

Pruebas sin hardware, desde esta carpeta: `python -m unittest -v test_arduino_gui.py`.
