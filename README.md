# ⚡ OmniRGB — Controlador Universal de Teclados y Ratones (Linux)

> **Versión actual: [`omnirgb-rs/`](omnirgb-rs/)** (Rust, Windows y Linux, con mapeador de teclas). Lo que sigue es la versión Python original, que se conserva como respaldo.

**OmniRGB** es una suite moderna, modular y ligera desarrollada en Python y Qt6 (PySide6) para Linux, diseñada para detectar, gestionar y personalizar la iluminación RGB y las funciones nativas avanzadas de teclados y ratones sin depender de software privativo de Windows (como Logitech G-HUB, Epomaker Driver o Redragon Software).

---

## 🔍 Análisis de tu Hardware Detectado

OmniRGB fue analizado y calibrado específicamente para la configuración de hardware de tu equipo:

| Dispositivo | Rol asignado | Identificador USB | Endpoint de Control | Protocolo / Características |
|---|---|---|---|---|
| **ROYUAN Gaming Keyboard** | *Teclado para Jugar* | `VID: 0x3151` `PID: 0x4010` | `/dev/hidraw10` | 64-byte HID Feature Reports (Usage Page `0xFFFF`, Usage `2`), Checksum Bit8. Soporte para modos estáticos, olas, respiración, arcoíris y matriz personalizada de sectores (modo 13). |
| **Evision RGB Keyboard** | *Teclado para Escribir* | `VID: 0x320f` `PID: 0x5000` | `/dev/hidraw13` | 64-byte HID Output Reports (Usage Page `0xFF1C`, Usage `0x92`, Report ID `0x04`), Checksum 16-bit LE. Modos nativos de Sonix/Evision, bloques de memoria para personalización por sectores. |
| **Logitech G502 X LIGHTSPEED** | *Ratón Inalámbrico* | `VID: 0x046d` `PID: 0x409f` | `/dev/hidraw11` | Logitech HID++ 2.0 y telemetría de kernel Linux (`hidpp_battery_0`). Emulación nativa de G-HUB: Batería en tiempo real, selector de etapas de DPI (100–25,600 DPI HERO), polling rate (125/250/500/1000 Hz) y LED de estado. |

---

## 🚀 Inicio Rápido

### 1. Otorgar permisos udev (Sin necesidad de ejecutar como root en el futuro)
Por defecto en Linux, los nodos `/dev/hidraw*` pertenecen a `root:root (0600)`. Para permitir que tu usuario acceda al hardware sin requerir `sudo`:

```bash
cd ~/OmniRGB
sudo ./scripts/install_udev.sh
```

*(Esto instalará `/etc/udev/rules.d/99-omnirgb.rules` con etiquetas `uaccess` para tu sesión de KDE Plasma).*

### 2. Iniciar la Interfaz Gráfica (GUI)
Puedes abrir la aplicación desde el menú de inicio de KDE Plasma buscando **"OmniRGB"**, o desde la terminal:

```bash
omnirgb-gui
# O también:
omnirgb gui
```

### 3. Comandos rápidos por Consola (CLI)

```bash
# Ver todos los teclados y ratones conectados y su estado:
omnirgb scan

# Consultar el nivel de batería del ratón inalámbrico:
omnirgb battery

# Establecer color RGB primario (HEX):
omnirgb set-color --device royuan --color "#00FFC8"
omnirgb set-color --device evision --color "#FF007F"

# Cambiar los DPI del ratón:
omnirgb set-dpi --dpi 1600

# Ver y aplicar perfiles guardados:
omnirgb profile --list
omnirgb profile --apply Gaming
omnirgb profile --apply Typing
omnirgb profile --apply Cyberpunk
omnirgb profile --apply Eco_Stealth
```

---

## ✨ Características Principales

### 1. Personalización por Sectores en Teclados
Permite seleccionar zonas clave del teclado para darles iluminación independiente o combinada:
- ⚡ **Zona WASD (Gaming)**: Resalta las teclas W, A, S, D y espacio en colores contrastantes.
- 🎯 **Flechas de Dirección**: Iluminación dedicada para juegos o navegación.
- 🔤 **Bloque Alfanumérico**: Zona central de escritura.
- 🛠️ **Fila de Función (F1–F12)**: Acceso rápido visual a atajos.
- ⌨️ **Modificadores (Shift, Ctrl, Alt, Enter)**: Iluminación perimetral.
- 🌈 **Todo el Teclado**: Efecto global unificado.

### 2. Emulación Nativa para Ratones (G-HUB Replacement)
- **Monitoreo de Batería en Vivo**: Lee la capacidad real (`87%`) y estado de carga directo del driver de energía del kernel de Linux.
- **Selector de Etapas de DPI**: 5 niveles personalizables con botón directo y deslizador con paso de 50 DPI hasta 25,600 DPI.
- **Tasa de Sondeo (Polling Rate)**: Conmuta entre 1000 Hz (Esports 1ms), 500 Hz (2ms), 250 Hz (4ms) y 125 Hz (Modo ahorro).
- **Iluminación**: Control de modo estático, respiración, ciclo de espectro o apagado.

### 3. Sistema de Perfiles Inteligentes
- **Gaming**: WASD en rojo reactivo, ratón a 1000 Hz y 1600 DPI, teclado de juego al 100% de brillo.
- **Typing**: Teclado de escritura en blanco cálido/ámbar estático suave, ratón en modo balanceado de 500 Hz.
- **Cyberpunk**: Olas de neón Cyan (`#00F0FF`) y Magenta (`#FF0055`) sincronizadas.
- **Eco / Stealth**: Todo el RGB apagado para máxima duración de batería del ratón y trabajo discreto.
- **Creación de Perfiles Propios**: Guarda perfiles con un clic desde la barra superior de la interfaz.

### 4. Efecto Sonido (Audio Reactive) 🔊
- **Lluvia de RGB según el sonido**: Captura el nivel de audio en tiempo real (RMS) desde el micrófono / línea de entrada.
- **Movimiento de abajo hacia arriba**: El efecto de sonido ilumina la banda inferior del teclado primero y va subiendo hacia las teclas superiores conforme aumenta el volumen del sonido, con intensidad proporcional al nivel sonoro (efecto relativo).
- **Color dinámico**: El brillo y el color del RGB se escalan según la energía sonora (suave para susurros, máximo para golpes/claps).

---

## 🧪 Pruebas Unitarias

Para ejecutar el banco de pruebas de paquetes HID y lógica de detección:

```bash
cd ~/OmniRGB
PYTHONPATH=. python3 -m unittest tests/test_protocol.py
```
