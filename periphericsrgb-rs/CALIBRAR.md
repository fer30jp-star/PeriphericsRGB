# Calibrar tu teclado

Calibrar es decirle a PeriphericsRGB **qué luz está debajo de cada tecla**. Hazlo si al colorear una tecla se
enciende otra. Tarda unos minutos y siempre se puede deshacer.

> **Solo teclados.** Esta versión no controla ratones.

## 1. Mira si tu teclado es compatible

Conéctalo **por cable** y ejecuta:

```bash
periphericsrgb scan
```

Si aparece una línea `✅ soportado`, sigue. Si no aparece, calibrar no lo va a arreglar: hace falta un
controlador nuevo (mira [Mi teclado no aparece](#mi-teclado-no-aparece)).

En los comandos de abajo, `<kb>` es `evision` para los `320f` y `royuan` para los `3151`.

## 2. Elige la distribución

La distribución es el dibujo del teclado: qué teclas tiene y dónde. Elígela **antes** de calibrar, porque
cada calibración se guarda para una distribución.

```bash
periphericsrgb layouts
periphericsrgb layout <kb> full_104
```

| Distribución | Para |
|---|---|
| `full_104` | Completo, con teclado numérico |
| `compact_60` | Compacto 60 % |
| `redragon_k585` | Redragon K585, de una mano (42 teclas) |

¿El tuyo no se parece a ninguna? Mira [Crear una distribución](#crear-una-distribución).

## 3. Calibra

Cierra antes el programa de luces del fabricante y OpenRGB. Luego:

```bash
periphericsrgb map <kb>
```

También está en el menú (`periphericsrgb`, opción 7). El programa elige el método según tu teclado:

| | Teclados `320f` (luz en RAM) | Teclados `3151` (memoria flash) |
|---|---|---|
| Qué ves | Se enciende **una** luz blanca | Todo se pinta de rojo, verde y azul |
| Qué haces | Pulsas esa tecla | Pulsas **todas** las teclas del color que te pide |
| Si no ves nada | No toques nada, sigue sola | Las teclas apagadas no se pulsan |
| Cuánto graba | Nada mientras calibras | Una imagen por ronda, 5 rondas |

Consejos:

- Deja la terminal al frente: lo que pulses también le llega al programa que tengas delante.
- Si vas justo de tiempo, usa `--speed lenta` (8 s) o los segundos que quieras: `--speed 6`.
- `Ctrl+C` cancela sin guardar.
- `Fn` y algunas teclas especiales no avisan a la PC al pulsarlas, así que no se pueden detectar. Se
  ponen [a mano](#corregir-una-tecla-a-mano).

Al final dibuja el teclado: verde es mapeada, amarillo es dudosa y gris es sin mapear (usa la de fábrica).
Si quedó alguna dudosa, te ofrece repetir solo esas.

## 4. Comprueba

En los `320f`, el propio mapeador te deja pulsar teclas para ver si se enciende la correcta. En cualquiera
de los dos puedes colorear unas teclas y mirar:

```bash
periphericsrgb effect <kb> static --color 0000FF --mode single
periphericsrgb group add <kb> prueba wasd --color FF0000
periphericsrgb group del <kb> prueba
```

¿Quedó mal? Vuelve a la calibración de fábrica:

```bash
periphericsrgb map <kb> --reset
```

## Dónde se guarda

En un archivo por teclado y distribución:

- **Linux:** `~/.config/periphericsrgb/ledmaps/`
- **Windows:** `%APPDATA%\periphericsrgb\ledmaps\`

El nombre es `<vid>_<pid>_<distribución>.json`, por ejemplo `3151_4010_full_104.json`:

```json
{
  "vendor_id": "0x3151",
  "product_id": "0x4010",
  "layout": "full_104",
  "keys": { "KEY_ESC": 0, "KEY_W": 14, "KEY_A": 9 }
}
```

El número es la posición de la luz. Las teclas que no estén en el archivo usan la de fábrica.

### Corregir una tecla a mano

Edita el número en ese archivo y reinicia el servicio:

```bash
periphericsrgb stop
```

```bash
periphericsrgb start
```

En los `320f` puedes averiguar el número encendiendo las luces una por una. Escribes el nombre de la tecla
que se encendió, así que también sirve para `Fn`:

```bash
periphericsrgb calibrate evision
```

## Calibraciones incluidas

En [`calibraciones/`](calibraciones/) están las de los dos teclados con los que se hizo el proyecto,
leídas con una cámara en los teclados reales. **Ya vienen dentro del programa: si tienes uno de estos, no
tienes que hacer nada.**

| Archivo | Teclado | Teclas |
|---|---|---|
| `3151_4010_full_104.json` | ROYUAN 3151:4010, completo, ISO | 106 |
| `320f_5000_redragon_k585.json` | Redragon K585 DITI | 42 |

Los K585 numeran sus luces distinto a otros teclados con el mismo chip, por eso tienen distribución propia.
Hay teclados completos con el mismo identificador `320f:5000`. Si el tuyo es completo
y PeriphericsRGB lo toma por un K585, cámbialo con `periphericsrgb layout evision full_104`.

Para usar la calibración de otra persona, copia su archivo a la carpeta `ledmaps` sin cambiarle el nombre y
reinicia el servicio.

## Crear una distribución

Si tu teclado tiene otra forma, crea un archivo `.json` en `~/.config/periphericsrgb/layouts/` (en Windows,
`%APPDATA%\periphericsrgb\layouts\`):

```json
{
  "id": "mi_teclado",
  "name": "Mi teclado",
  "devices": [{ "vid": "0x320f", "pid": "0x1234" }],
  "rows": [
    ["KEY_ESC", { "gap": 1 }, "KEY_F1", "KEY_F2"],
    ["KEY_TAB", "KEY_Q", "KEY_W", { "id": "KEY_G1", "label": "G1", "w": 1.5 }]
  ]
}
```

- `rows`: las filas, de arriba abajo. `gap` es un hueco y `w` el ancho, medidos en teclas normales.
- `devices`: los teclados que la usan por defecto. Los números salen en `periphericsrgb scan`.
- Los nombres de tecla están en [`layouts/full_104.json`](layouts/full_104.json).

Reinicia el servicio, elígela con `periphericsrgb layout <kb> mi_teclado` y calibra. Como ejemplo completo mira
[`layouts/redragon_k585.json`](layouts/redragon_k585.json).

## Comparte tu calibración

Así el siguiente con tu teclado no tendrá que hacerla. Abre un *issue* o un *pull request* con:

1. La marca y el modelo.
2. Lo que muestra `periphericsrgb scan`.
3. Tu archivo de `ledmaps`, y el de `layouts` si creaste uno.

Esos archivos solo llevan nombres de teclas y números, nada personal.

## Problemas

### Mi teclado no aparece

- Conéctalo por cable: por Bluetooth o receptor inalámbrico no funciona.
- En Linux, si acabas de instalar, desconéctalo y vuelve a conectarlo para que tome el permiso.
- Si su identificador no empieza por `320f` ni `3151`, no está soportado. Abre un *issue* con la salida de
  `periphericsrgb scan`.

### El teclado dejó de responder a las luces

Puede pasar en los `3151` si otro programa graba en ellos a la vez. Desconéctalo y vuelve a conectarlo.

### Calibrar con cámara (avanzado, Linux)

[`calib/cam/`](calib/cam/) tiene los scripts con los que se leyó el K585: `run.py` enciende cada luz y toma
una foto, y `analyze.py` la localiza. Son para teclados `320f` y están ajustados a una cámara concreta: hay que cambiar el
recorte en `analyze.py`. Necesitan `ffmpeg`, `numpy` y `Pillow`.
