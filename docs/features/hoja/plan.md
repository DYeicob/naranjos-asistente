# Plan: la hoja animada de Savia en la ventana
Estado: aprobado (Yeicob pidió el 2026-12-22 pasar de la spec al plan y a la implementación)

Spec: `docs/features/hoja/spec.md`. Comandos (no hay `AGENTS.md`): `uv run pytest -q`,
`uv run ruff check .`, `uv run ruff format --check .`, `uv run bandit -c pyproject.toml -r src scripts naranjos`,
`uv run pip-audit`.

## Enfoque
- **Tres piezas pequeñas, cada una con su responsabilidad:**
  - `asistente/hoja_svg.py` lee la geometría de `asistente/savia-hoja.svg`, que va como fichero de
    datos con `importlib.resources`;
  - `asistente/hoja.py` es la demo de Yeicob portada: motor de estados y dibujo en braille, en
    funciones puras que devuelven líneas de texto;
  - `asistente/ventana.py` decide si se dibuja y la coloca arriba con una zona de scroll (DECSTBM).
    La anima en un hilo, y todo lo que escribe el asistente pasa por ella, con un cerrojo, para que
    el texto y la hoja no se mezclen.
- **Los bucles no saben dibujar:** reciben un objeto `ventana` con `estado(nombre)` y
  `nivel(valor)`. Si la hoja está oculta, es un objeto que no hace nada, así que todo sigue como
  hoy.
- **Niveles:**
  - `AudioIn` acepta un `on_level(rms)` que se llama con el RMS de cada bloque, el que ya calcula
    `UtteranceDetector`;
  - `AudioOut.play` calcula la envolvente de la voz en tramos de 30 ms y la va dando al reloj
    mientras suena.
- **Alternativa descartada:** pintar fotogramas sin zona de scroll, limpiando la pantalla, como la
  demo. Borraría la conversación y estropearía la línea donde escribes.

## Tareas
| ID | Tarea | Archivos o partes | Criterios que cubre | Estado |
|---|---|---|---|---|
| T1 | SVG de datos limpio (sin `<metadata>`/C2PA) dentro del paquete y lector que saca contorno, tallo, nervio, venas y nodos, ignorando lo desconocido; si falta algo, `None` | `src/asistente/savia-hoja.svg`, `src/asistente/hoja_svg.py`, `tests/test_hoja_svg.py`, `tests/test_packaging.py` | CA1b, CA2, CA3, CA13b (hoja), CA13c | hecha |
| T2 | Motor y dibujo braille (la demo portada, leyendo de T1): `Hoja(filas)` con `fotograma(estado, t, nivel) -> list[str]` y `fija(estado)`; 16 y 20 filas | `src/asistente/hoja.py`, `tests/test_hoja.py` | CA4, CA15 | hecha |
| T3 | Ventana en el terminal: cuándo se dibuja (tty, COLORTERM, UTF-8, no Windows, tamaño), tamaño 16/20, zona de scroll, hilo a 30/8 fps o quieta, cambio de tamaño, restauración al salir, apagado si algo falla, `animacion=false` fija | `src/asistente/ventana.py`, `tests/test_ventana.py` | CA5, CA6, CA7, CA9, CA14 | hecha |
| T4 | Configuración y opción: `[ventana] hoja` / `animacion` (booleanos), `--sin-logo` en `--help`; `cli.main` crea la ventana y usa su `print` | `config.py`, `cli.py`, `tests/test_config.py`, `tests/test_cli.py` | CA8, CA10, CA18 (`--help`) | hecha |
| T5 | Estados en los tres modos y niveles: texto (reposo → pensando → reposo), `--voz` (escuchando con nivel, pensando, hablando con envolvente), `--escucha` (reposo durmiendo, escuchando tras despertar o al esperar sí/no) | `cli.py`, `voice_cli.py`, `listen.py`, `audio.py`, `tests/test_cli.py`, `test_voice_cli.py`, `test_listen.py`, `test_audio.py` | CA11, CA12, CA13 | hecha |
| T6 | Icono: `naranjos/savia-icono.svg` (Yeicob lo dio en el chat, sha256 f1e8a0fa…4979); PNG 48/128/256 con `rsvg-convert` en `naranjos/iconos/`; la receta los instala en `hicolor` | `naranjos/`, `scripts/receta_naranjos.py`, `tests/test_receta_naranjos.py`, `tests/test_naranjos_files.py` | CA1, CA13b (icono) | hecha |
| T7 | README (hoja, `--sin-logo`, las dos claves, terminales), versión 0.1.5, paquete construido y prompt para NaranjOS con ficheros nuevos, rutas `hicolor`, textos que cambiar y las pruebas manuales | `README.md`, `pyproject.toml`, `__init__.py`, `tests/test_packaging.py`, `~/naranjos-parches/asistente-v2/` | CA16, CA17, CA18 (README) | hecha salvo CA16/CA17 (manuales en NaranjOS, en PROMPT-5) |

## Comprobaciones
| Criterio | Cómo se comprueba |
|---|---|
| CA1 | test de la receta (líneas `install` de los 3 PNG y el SVG) + makepkg y `file` sobre los PNG |
| CA1b | test de empaquetado: wheel y sdist contienen `asistente/savia-hoja.svg` |
| CA2 | test: `vena-2` va de (200,262) a (115,188.2); 10 venas, 11 nodos, contorno con 2 curvas |
| CA3 | test: SVG sin `vena-3` y SVG roto → el lector devuelve `None` y la ventana no dibuja |
| CA4 | test: 16 y 20 líneas, mismo ancho visible, solo braille, espacios y `ESC[...m` |
| CA5, CA6 | test con tamaño de terminal simulado (29/35/45 líneas, columnas justas) |
| CA7 | test: sin COLORTERM, no-tty, no-UTF-8, `win32` → ventana nula; la salida es idéntica |
| CA8 | test: `--sin-logo` y `hoja = false` → ventana nula |
| CA9 | test: con `animacion=false` el número de redibujos es igual al número de cambios de estado |
| CA10 | test: `hoja = "si"`, `animacion = 3` → `ConfigError` que nombra la clave |
| CA11 | test con dobles: secuencia de estados y niveles recibidos en `--voz` |
| CA12 | test con dobles: durmiendo con voz sin frase → solo «reposo» |
| CA13 | test con dobles: texto → reposo, pensando, reposo; sin «hablando»; ningún redibujo en `>` |
| CA13b, CA13c | test: sin `<metadata`/`c2pa` en los SVG; el lector ignora elementos desconocidos |
| CA14 | test: la salida al cerrar (también tras excepción) lleva `ESC[r`, `ESC[?25h` y `ESC[0m` |
| CA15 | test: 100 fotogramas de 20 filas, media < 5 ms |
| CA16, CA17 | manual en NaranjOS (en el prompt): CPU en reposo < 2 % y aspecto en foot |
| CA18 | test de `--help` + revisión del README |

## Riesgos
- **La línea que escribes se estropea:** el hilo dibuja mientras `input()` espera. Mitigación: en
  modo texto la hoja está quieta en `>`. En `--voz`, el redibujo guarda y restaura el cursor y va
  entero en una sola escritura, con cerrojo. Si en foot se ve mal, se deja quieta también al
  esperar el Enter.
- **El cambio de tamaño a mitad de una escritura deja restos:** se recalcula en el siguiente
  fotograma y se limpia la zona de la hoja.
- **CPU en reposo:** a 8 fps con ~1,3 ms por fotograma sale por debajo del 1 %. Si se pasa, se
  baja a 4 fps o se para.
- **Python 3.11 en el CI (macOS, Windows):** nada de sintaxis nueva; en Windows la ventana es
  siempre nula.
- **`savia-icono.svg`:** llegó; T6 hecha.

## Notas de la construcción
- **CPU:** la primera medida en un pseudoterminal dio 3,7 % en reposo animado. Había dos
  causas: la hoja se construía en cada fotograma (`setdefault` con el constructor dentro) y,
  con la CPU en baja frecuencia entre fotogramas, cada uno costaba unos 4 ms. Se arregló con una
  caché por tamaño, una capa estática precalculada y recorriendo solo los puntos encendidos. Los
  fotogramas son idénticos byte a byte. Ahora: 1,5 % animado y 0,1 % quieto, medido en un
  pseudoterminal; en foot falta medirlo (CA16).
- **Nivel del micro:** `AudioIn(on_level=…)` lo da siempre. La hoja solo lo usa en
  «escuchando», así que mientras duerme en `--escucha` no reacciona (R8) sin tocar el bucle de
  grabación.
- **Icono:**
  - `naranjos/savia-icono.svg` sustituye a `naranjos/naranjos-asistente.svg`; la receta lo
    instala con el nombre de siempre;
  - los PNG de `naranjos/iconos/` se regeneraron con `rsvg-convert` 2.62.3 desde ese SVG, y los
    de un intento anterior se borraron.

## Pruebas en foot (2026-12-22, hechas por Claude con modelo y audio simulados)
- **Arreglado tras probar en foot:**
  - al encoger la ventana se borraba la conversación;
  - al volver a mostrar la hoja, el cursor quedaba en una línea vacía;
  - foot gastaba un 6–10 % de un núcleo en reposo porque cada fotograma reenviaba las 20 filas.
    Ahora solo se envían las filas que cambian.
- **CPU en reposo**, con `--voz` esperando el Enter y la hoja de 20 líneas, durante 30 s:
  Savia 1,3 % y foot 2,2 %.
- **Pendiente de Yeicob:** la ventana de Super + A sale de 700 × 500 y 24 líneas, porque la
  regla `size = "60% 70%"` no se aplica (los menús tampoco). Así, la hoja no sale nunca. Opciones
  medidas con `foot -W`:
  - `-W 90x34` → 33 líneas, hoja de 16;
  - `-o font=monospace:size=8 -W 90x36` → 36 líneas, hoja de 16;
  - `-o font=monospace:size=7 -W 100x42` → 42 líneas, hoja de 20.
- **Decidido por Yeicob:** opción 2. `asistente.lua` y el `.desktop` abren foot con
  `-o font=monospace:size=8 -W 90x36` (609 × 488, 36 líneas, hoja de 16). Medido con ese comando:
  Savia 1,0 % y foot 1,5 % en reposo.
- **Revisión de Yeicob de la captura:** la hoja se veía apagada. Solo en el terminal: contorno
  `#4A2200` → `#7A3300`, venas apagadas `#7A3300` → `#A04400` y respiración `#A84500` → `#D05800`
  (si no, se confundía con las venas apagadas). Tallo, savia y destello, igual. El SVG no cambia.
  La ventana es opaca con `-o colors-dark.alpha=1.0` (foot 1.28; `colors.alpha` ya no existe).
  CPU con ventana opaca: Savia 1,1 % y foot 1,8 %.
