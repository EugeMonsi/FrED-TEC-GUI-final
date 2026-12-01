# Protocolo serial

Arduino Mega 2560, **115200 baudios**, comandos ASCII terminados en `\n`. La GUI espera la firma `Connection established with custom PID control.` y la capacidad `# FRED_CAPS:PWM_V1,DATA_V1` antes de habilitar PWM directo.

| Comando | Significado |
| --- | --- |
| `ACTUATE:abcd` | Cuatro bits: motor DC, ventilador, extrusor, hotend. `1` solicita ON, `0` OFF. |
| `TEMP:n` | Consigna de temperatura en °C. |
| `SPEED:n` | Velocidad del extrusor en pasos/s. |
| `DCSPEED:n` | Consigna de velocidad del motor DC en RPM. |
| `FANSPEED:n` | Ventilador en porcentaje, 0–100. |
| `PIDH:kp,ki,kd` | Ganancias PID del hotend. |
| `PIDM:kp,ki,kd` | Ganancias PID del motor DC. |
| `PWMH:n` | Hotend: 0–255 activa PWM manual; -1 vuelve a PID. |
| `PWMM:n` | Motor DC: 0–255 activa PWM manual; -1 vuelve a PID. |

PWM requiere además el bit ON del actuador. La GUI renueva el último PWM aplicado cada 500 ms. Si transcurren más de 2000 ms sin renovación, el firmware apaga ese canal manual y exige una nueva orden ON. El modo PID no tiene ese watchdog.

Cada 100 ms el firmware emite:

```text
DATA:millis,temp,heaterPWM,rpm,motorPWM
DATA:100,23.00,0,0.00,0
```

`millis` es el tiempo del Arduino desde el arranque; los PWM son valores escritos a las salidas. `temp=-999` indica fallo de lectura. La GUI también rechaza temperaturas no finitas y bloquea el calentador por debajo de 10 °C o desde 250 °C.

El firmware mantiene mensajes legados `Temp:...`, `Motor DC RPM:...` y estados de componentes. Cuando hay `DATA_V1`, la GUI no agrega muestras duplicadas a partir de esos mensajes. Los mensajes `Received:...` son ecos de comandos, no confirmaciones eléctricas del estado del equipo.
