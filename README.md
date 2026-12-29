# PeriphericsRGB

Luces RGB de teclados desde Linux y Windows (64 bits), sin el programa del fabricante. Un efecto para todo
el teclado y, encima, **grupos de teclas** con su propio color o efecto. Hecho en Rust.

*RGB lighting for keyboards with EVision (`320f`) and ROYUAN (`3151`) chips, on Linux and Windows. The docs
and the interface are in Spanish.*

## ¿Sirve mi teclado?

Solo teclados con uno de estos dos chips, conectados **por cable**. No controla ratones.

| Chip (USB) | Probado con | Efectos | Grupos de teclas |
|---|---|---|---|
| `320f` EVision / Sonix | Redragon K585 | 26 | Cada grupo con su propio efecto, animado |
| `3151` ROYUAN | 3151:4010, completo | 18 | Sectores de color fijo |

Para saber cuál tienes: `periphericsrgb scan`. Otros modelos con estos chips pueden funcionar, pero no están probados.
**Si se enciende la tecla equivocada, calíbralo:** [guía de calibración](periphericsrgb-rs/CALIBRAR.md). Los dos teclados de
la tabla ya vienen calibrados.

## Antes de usarlo

### Dónde vive la luz: en la PC (RAM) o en el teclado

Depende del chip, y cambia lo que puedes esperar. El programa siempre te dice cuál es tu caso.

| | `320f`: en vivo, desde la PC | `3151`: guardado en el teclado |
|---|---|---|
| Quién dibuja | PeriphericsRGB manda los colores a la RAM del teclado | El propio teclado |
| Si cierras PeriphericsRGB | **Se para la animación.** Queda una versión fija | Todo sigue igual |
| En otra PC o en la BIOS | Solo la versión fija | Funciona igual |
| Al cambiar algo | Se ve al instante | Un sector tarda unos segundos |
| Grupos | Animados | Un color fijo por sector |

**Si tienes un `320f`:**

- Los grupos animados y algunos efectos (Meteorito, Visor, Onda senoidal y otros) necesitan el servicio
  `periphericsrgbd` en marcha. El instalador lo deja arrancando con tu sesión.
- Gasta poco: medido en Linux con un K585 animado, unos 3 MB de RAM y menos del 1 % de un núcleo.
- ¿Prefieres que no dependa de la PC? `periphericsrgb storage evision teclado`. A cambio, los grupos se quedan quietos.

**Si tienes un `3151`:**

- Cada cambio se graba en su memoria flash, que admite un número limitado de escrituras. Para el uso normal
  no es problema, pero **no hagas scripts que cambien colores todo el rato**.
- PeriphericsRGB deja al menos 10 segundos entre imágenes y no vuelve a grabar una igual.
- Los sectores solo se ven con el efecto **Estático**. Con otro efecto quedan guardados, sin mostrarse.

### Otras advertencias

- **Cierra el programa del fabricante y OpenRGB.** Dos programas mandando luces a la vez dan colores raros y pueden
  trabar un `3151` hasta que lo reconectes.
- Es un proyecto hecho con ingeniería inversa, sin relación con Redragon, EVision ni ROYUAN, y **sin garantía**.
- No toca el firmware, las macros ni la asignación de teclas: solo las luces.
- **Windows es beta:** todavía no se ha probado ahí el Redragon.
- El efecto de sonido aparece en la lista de los `320f`, pero todavía no reacciona al sonido.

## Instalar

### Paquetes ya compilados

En [Releases](https://github.com/fer30jp-star/PeriphericsRGB/releases) hay paquetes para Windows y Linux, con la
ventana y el menú de consola.

- **Windows:** descomprime el ZIP completo y abre `instalar.bat`. No está firmado, así que Windows puede avisar:
  *Más información → Ejecutar de todas formas*. Para quitarlo: `desinstalar.bat`.
- **Linux:** descomprime y ejecuta `./install.sh`. Para quitarlo: `./install.sh --uninstall`. La ventana necesita
  glibc 2.31 o posterior (Ubuntu 20.04, Debian 11, Fedora 32 o más nuevos).

### Compilar en Linux

Necesitas [Rust](https://rustup.rs), un compilador de C y fontconfig (en Debian/Ubuntu, `build-essential pkg-config
libfontconfig-dev`; en Fedora, `gcc fontconfig-devel`).

```bash
git clone https://github.com/fer30jp-star/PeriphericsRGB.git
```

```bash
cd PeriphericsRGB/periphericsrgb-rs && cargo build --release --features gui
```

```bash
./paquete/linux/install.sh
```

No lo ejecutes con `sudo`: él pide tu contraseña una vez, para dar permiso sobre estos teclados (regla udev). Si no detecta el tuyo, desconéctalo y
vuelve a conectarlo. Para quitarlo: `./paquete/linux/install.sh --uninstall`.

### Compilar en Windows

Necesitas [Rust](https://rustup.rs) y las *Build Tools* de Visual Studio con C++ (el instalador de Rust las ofrece). Usa
una carpeta de ruta corta, como `C:\src`: con rutas muy largas falla `git clone`.

```powershell
cd PeriphericsRGB\periphericsrgb-rs
powershell -ExecutionPolicy Bypass -File .\empaquetar.ps1
```

Deja el ZIP y la carpeta `dist\PeriphericsRGB-windows`; abre ahí `instalar.bat`.

## Usar

**Ventana:** busca *PeriphericsRGB* en el menú de aplicaciones. Eliges efecto y color, y haces clic en las teclas de la
vista previa para meterlas en un grupo o sector.

**Consola:** escribe `periphericsrgb` y sale un menú (en Windows, abre *PeriphericsRGB consola* en el menú Inicio; para usar
comandos, entra antes en `%LOCALAPPDATA%\Programs\PeriphericsRGB`). O por comandos:

```bash
periphericsrgb status
periphericsrgb effects
periphericsrgb effect royuan "sine wave" --color 0000FF
periphericsrgb effect evision meteor --mode multicolor --speed 70
periphericsrgb group add evision WASD wasd --color FF0000 --effect breathing
periphericsrgb profile save Juego
```

`periphericsrgb --help` los lista todos. Tus perfiles se guardan en `~/.config/periphericsrgb` (en Windows, `%APPDATA%\periphericsrgb`).

## Qué hay en este repositorio

- [`periphericsrgb-rs/`](periphericsrgb-rs/): la versión actual, en Rust.
- [`periphericsrgb-rs/CALIBRAR.md`](periphericsrgb-rs/CALIBRAR.md): cómo calibrar tu teclado y compartir la calibración.
- [`periphericsrgb-rs/calibraciones/`](periphericsrgb-rs/calibraciones/): las calibraciones publicadas.
- [`omnirgb/`](omnirgb/): la versión anterior en Python (OmniRGB), solo para Linux. Se conserva como referencia y ya no se
  mantiene. Tiene funciones para un ratón Logitech que la de Rust no incluye. [Su documentación](omnirgb/README.md).

## Licencia

[GPL-3.0 o posterior](LICENSE).
