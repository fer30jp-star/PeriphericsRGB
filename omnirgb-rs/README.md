# OmniRGB

Luces RGB de teclados, por tecla y por grupos, en Windows y Linux (64 bits).

## ¿Sirve mi teclado?

Solo los de estos dos chips, conectados **por cable**:

| USB | Probado con |
|---|---|
| `320f` (EVision / Sonix) | Redragon K585 |
| `3151` (ROYUAN) | 3151:4010 tamaño completo |

Otros modelos con esos chips pueden funcionar; si se enciende la tecla equivocada, usa el mapeador.
Para ver el tuyo: `omnirgb scan`.

## Instalar

**Windows:** descomprime el ZIP y abre `instalar.bat`. El programa no está firmado, así que Windows
puede avisar: *Más información → Ejecutar de todas formas*. Cierra antes el programa de luces del
fabricante. Para quitarlo: `desinstalar.bat`.

**Linux:** descomprime y ejecuta `./install.sh`. Para quitarlo: `./install.sh --uninstall`.

## Usar

Abre **OmniRGB** (o escribe `omnirgb`) y sale un menú: efecto, color, velocidad, brillo y colores
para unas teclas.

## Mapeador

Sirve si al colorear una tecla se enciende otra. Opción 7 del menú:

- Teclados `320f` con color en vivo: se enciende **una luz**, pulsas esa tecla, y pasa a la siguiente.
- Teclados `3151`: guardan cada imagen en su memoria, así que se pinta todo de **rojo, verde y azul**
  en 5 rondas y pulsas las teclas del color que te pida.

Velocidad: `lenta`, `normal`, `rapida` o los segundos que quieras. `Ctrl+C` cancela sin guardar.

- Deja la ventana al frente: las teclas también llegan al programa que tengas delante.
- Teclas como Fn no mandan señal y no se pueden detectar.
- Solo lee el teclado elegido y solo mientras está abierto; no guarda lo que escribes.

## Límites

- Los `3151` muestran los grupos fijos (sin animación) y tardan unos segundos en cambiar.
- Los efectos "Reactive" (al pulsar) solo funcionan para todo el teclado.

## Compilar

    cargo test
    ./empaquetar.sh     # dist/: ZIP de Windows y tar.gz de Linux; usa cargo-zigbuild

Licencia: GPL-3.0-or-later.
