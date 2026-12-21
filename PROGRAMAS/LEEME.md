# Programas — Brazo Robótico de 6 GDL (XK-LS5B) · Gestión II-2026

Código desarrollado por el grupo para el laboratorio integrado ETN-902 / ETN-1034 / ETN-1000.

| Carpeta | Contenido |
|---|---|
| `1_PIC_firmware/` | Firmware del PIC16F1946 (XC8 / HI-TECH PICC 9.83) |
| `1_PIC_firmware/controlador_clasico.c` | Control de posición de la base con el compensador D(z), Ts = 15 ms |
| `1_PIC_firmware/escalon_base.c` | Ensayos escalón y tren de pulsos de la base (Lab 5) |
| `1_PIC_firmware/identificacion_base.c` | Firmware de identificación del eje 1 (envía datos a la PC) |
| `1_PIC_firmware/fase3_modbus/` | Firmware de la Fase III: control D(z)/LQR, seguridad y esclavo Modbus RTU |
| `1_PIC_firmware/hex_corregidos/` | `.hex` heredados con la ISR del encoder corregida (la base ya no avanza a saltos) |
| `1_PIC_firmware/reconstruidos/` | Código C reconstruido a partir de los `.hex` heredados (referencia) |
| `2_MATLAB/gemelo_digital/` | Parámetros, discretización (ZOH, Ts = 15 ms), índice FIT y gemelo en Simulink |
| `2_MATLAB/cinematica/` | Cinemática directa e inversa del brazo |
| `3_Python/` | Identificación, diseño del control, simulador SIL, middleware Modbus y API REST |
| `4_BaseDeDatos/` | Esquema MySQL para Workbench, scripts PostgreSQL de la Fase III, consultas y respaldo |
| `5_HMI/` | Tablero web de operación |
| `6_SolidWorks/` | Macro VBA para los límites de ángulo del ensamblaje |

Las credenciales de la base de datos y de la API se pasan por variables de entorno; no se guardan en el repositorio.
