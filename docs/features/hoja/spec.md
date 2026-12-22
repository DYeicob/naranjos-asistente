# Spec: la hoja animada de Savia en la ventana
Estado: aprobada (Yeicob, 2026-12-22, con 3 cambios: SVG sin metadatos, icono aparte, sin «hablando» en modo texto)

## Contexto
- La ventana de Savia es un terminal: Super + A (y el lanzador) abren `foot` con
  `naranjos-asistente` dentro. Hoy solo escribe texto; no hay GTK, Qt, PyGObject ni WebKit.
- Los tres modos y dónde cambia lo que hace Savia:
  - texto (`cli.py`): espera lo que escribes en `>` → contesta;
  - `--voz` (`voice_cli.py`): «Enter para hablar» → `Escuchando…` (graba) → transcribe y piensa →
    escribe la respuesta y la dice;
  - `--escucha` (`listen.py`): `[durmiendo]` → frase de activación → `Te escucho…` → `[pensando]` →
    responde y la dice.
- Nivel del micrófono: ya se calcula el RMS de cada bloque de ~30 ms en `utterance.py`
  (`UtteranceDetector.feed`), pero no se muestra.
- Nivel de salida: la voz de Piper se sintetiza entera antes de sonar (`AudioOut.play` recibe el
  array), así que se puede calcular su volumen tramo a tramo.
- El logo: `naranjos/naranjos-asistente.svg` es ya la hoja `savia-hoja.svg` de Yeicob (viewBox
  0 0 400 420; ids `contorno`, `tallo`, `nervio`, `nodo-nervio`, `vena-0…9`, `nodo-0…9`), sin el
  bloque de metadatos C2PA. Hoy solo se instala como icono SVG.
- Ficheros de Yeicob, en `~/Descargas/`:
  - `savia-hoja.svg`: el original, con metadatos C2PA;
  - `savia-braille-demo.py`: la demo de la referencia (braille con color de 24 bits, los 4
    estados, 20 × 35, ~1,3 ms por fotograma, probada en foot). Sus coordenadas están copiadas a
    mano del SVG; la implementación real las lee del SVG.
- Quedan restos de un intento descartado (`naranjos/iconos/*.png`): se regeneran, no se dan por
  buenos.

## Objetivo
Que Savia tenga cara: el logo de la hoja arriba de su ventana, animado según lo que está haciendo
(esperando, escuchándote, pensando, hablando), para que se vea de un vistazo en qué estado está.
Y que el logo se instale como icono del sistema en todos los tamaños.

## Alcance
**Entra:**
- A. Icono estático: el SVG y PNG de 48, 128 y 256 px en `hicolor`.
- B. La hoja animada en el terminal, con caracteres braille y color de 24 bits, partiendo de la demo.
- Estados reales en los tres modos, con nivel de micro y de salida.
- `--sin-logo`, `[ventana] hoja` y `[ventana] animacion` en `config.toml`, documentadas en
  `--help` y en el README (el manual del asistente).
- Versión 0.1.5 y el prompt para NaranjOS con los ficheros nuevos y los textos que cambiar.

**Fuera:**
- Windows (allí no se dibuja nada).
- Ventana gráfica propia (GTK, navegador), sixel o imágenes en el terminal.
- Reaccionar al sonido mientras duerme en `--escucha` (ver R8).
- Animar el icono de Waybar o del lanzador.
- Detectar si la fuente tiene los caracteres braille (ver casos límite).
- Cambios en el aviso de modelos, en el sustituto de `av` o en licencias.

## Restricciones
- Sin dependencias nuevas: solo la biblioteca estándar (xml.etree para leer el SVG) y numpy, que
  ya está.
- La geometría se lee del SVG (mismos paths e ids), sin copiar números de la demo.
- El SVG de la animación es un fichero de datos del paquete Python: `src/asistente/savia-hoja.svg`,
  generado limpio a partir de `~/Descargas/savia-hoja.svg` **sin ningún `<metadata>` ni C2PA**. Va
  dentro de la wheel, así que también funciona con pipx o uv, y se lee con `importlib.resources`.
  No es una cadena en el código.
- `savia-hoja.svg` es solo para la animación. El icono es otro fichero, `savia-icono.svg` de Yeicob
  (mismos ids, trazos gruesos, colores encendidos, fondo #121212 redondeado), también sin metadatos:
  está en `naranjos/savia-icono.svg`, y de él salen el icono de la receta y los PNG.
- Los PNG se generan una vez con `rsvg-convert` y se guardan en el repo: la receta no gana
  dependencias de compilación.
- En reposo, casi parado: sin subir la CPU de forma apreciable.
- La salida normal del asistente (lo que escribe y lo que lees) no cambia; con la hoja oculta,
  todo es exactamente como hoy.
- Paquete y orden siguen siendo `naranjos-asistente` (alias `savia`).

## Requisitos
- R1. **Icono:**
  - se instalan `/usr/share/icons/hicolor/scalable/apps/naranjos-asistente.svg` (de
    `savia-icono.svg`) y `/usr/share/icons/hicolor/{48x48,128x128,256x256}/apps/naranjos-asistente.png`,
    renderizados de ese mismo icono;
  - ni el icono ni `savia-hoja.svg` llevan `<metadata` ni `c2pa`, y un test falla si aparecen.
- R2. **Geometría del SVG:**
  - un módulo lee del fichero de datos `savia-hoja.svg` del paquete: `contorno` (curvas C),
    `tallo`, `nervio`, `vena-0…9` (polilíneas M/L) y los nodos (`circle`);
  - ignora cualquier elemento o atributo que no conozca (metadatos, títulos, grupos…);
  - el wheel y el sdist incluyen ese fichero;
  - si falta un id o el SVG no se puede leer, la hoja no se dibuja (sin error ni traza) y el
    asistente sigue normal.
- R3. **Dibujo:**
  - braille con color de 24 bits, con los colores del SVG y la paleta de la demo: reposo #7A3300,
    savia #FF6B00, destello #FFB347, tallo #5BBF4A, contorno #4A2200;
  - 20 líneas de alto si la ventana tiene 40 o más; 16 si tiene de 30 a 39;
  - el ancho sale del alto (unas 35 columnas con 20 líneas).
- R4. **Cuándo se dibuja.** Solo si se cumple todo:
  - la salida es un terminal;
  - `COLORTERM` es `truecolor` o `24bit`;
  - la codificación de la salida es UTF-8;
  - no es Windows;
  - la ventana tiene al menos 30 líneas y el ancho de la hoja;
  - no se pasó `--sin-logo` y `[ventana] hoja` no es `false`.

  Si no, no se dibuja nada y todo sigue como hoy.
- R5. **Prioridad:** `--sin-logo` gana sobre todo. `[ventana] hoja = false` no dibuja nada.
  `[ventana] animacion = false` dibuja la hoja fija con la imagen del estado (como `--fijo` en la
  demo) y solo la redibuja al cambiar de estado. Las dos claves valen `true` por defecto; un valor
  que no sea booleano da error de configuración, como las demás claves.
- R6. **Disposición:** la hoja va arriba y fija; la conversación hace scroll debajo, en su propia
  zona. Al salir, aunque sea por Ctrl+C o por un error, el terminal vuelve a su estado normal:
  zona de scroll completa, cursor visible y sin colores pegados.
- R7. **Estados en cada modo:**
  - **texto:** «reposo» fijo mientras esperas en `>` (no se redibuja bajo lo que tecleas);
    «pensando» desde que pulsas Enter hasta tener la respuesta; al llegar la respuesta, vuelta a
    «reposo» y el `>` sale enseguida. En modo texto **no** hay «hablando»;
  - **`--voz`:** «reposo» esperando el Enter; «escuchando» mientras graba, con el nivel de cada
    bloque del micro; «pensando» mientras transcribe y genera; «hablando» mientras suena la voz,
    con su nivel tramo a tramo;
  - **`--escucha`:** «reposo» mientras duerme; «escuchando» al grabar la orden tras «Te escucho…»
    o mientras espera un «sí» o «no»; «pensando» y «hablando», como en `--voz`.
- R8. **Mientras duerme** en `--escucha`, la hoja no reacciona al sonido. Solo se anima al
  despertar: así se ve cuándo te está escuchando de verdad.
- R9. **Animación** (como la demo):
  - reposo: el nervio respira y cada ~3 s sube un pulso suave;
  - escuchando: las venas se llenan desde la punta según el nivel, con un desfase por vena, y los
    nodos se encienden;
  - hablando: pulsos del tallo a los nodos, más seguidos y gruesos cuanto más volumen;
  - pensando: un pulso que salta de vena en vena en el orden (n·3) mod 10.
- R10. **Ritmo:**
  - 30 fps con actividad;
  - en reposo, como mucho 8 fps, y parada del todo en modo texto y con `animacion = false`;
  - dibujar un fotograma de 20 líneas cuesta menos de 5 ms.
- R11. **Tamaño de la ventana:** si cambia mientras corre, se recalcula (ocultar, 16 o 20 líneas)
  sin dejar restos.
- R12. **Documentación:** `--help` explica `--sin-logo`. El README explica la hoja, `--sin-logo`,
  `[ventana] hoja` y `[ventana] animacion`, y en qué terminales sale.
- R13. **Versión 0.1.5:** al terminar, el prompt para NaranjOS lista los ficheros nuevos (SVG, PNG,
  rutas hicolor) y los textos que actualizar (manual ES/EN, README, LICENCIAS, web).

## Criterios de aceptación
| ID | Cuando… | el resultado… | Cómo se comprueba |
|---|---|---|---|
| CA1 | se construye el paquete | trae el SVG en `scalable` y PNG de 48, 128 y 256 px en sus carpetas `hicolor` | test de la receta + makepkg y `file` |
| CA1b | se construyen el wheel y el sdist | contienen `asistente/savia-hoja.svg` | test de empaquetado |
| CA2 | se lee `savia-hoja.svg` del paquete | se obtienen el contorno, el tallo, el nervio, 10 venas y 11 nodos con las coordenadas del SVG (p. ej. `vena-2` empieza en 200,262 y acaba en 115,188.2) | test |
| CA3 | al SVG le falta `vena-3` o no se puede leer | la hoja no se dibuja y el asistente funciona igual | test |
| CA4 | se dibuja un fotograma con 20 y con 16 líneas | sale exactamente ese número de líneas, cada una del ancho esperado, solo con braille, espacios y códigos de color | test |
| CA5 | la ventana tiene 29 líneas, o menos columnas que la hoja | no se dibuja nada | test con tamaño simulado |
| CA6 | la ventana tiene 35 líneas / 45 líneas | se dibuja con 16 / 20 líneas | test |
| CA7 | `COLORTERM` falta, la salida no es un terminal (pipe), la codificación no es UTF-8 o es Windows | no se dibuja nada y lo que escribe el asistente es idéntico a hoy | test |
| CA8 | `--sin-logo`, o `[ventana] hoja = false` | no se dibuja nada | test |
| CA9 | `[ventana] animacion = false` | la hoja sale fija y solo se redibuja al cambiar de estado | test (cuenta redibujos) |
| CA10 | `[ventana] hoja = "si"` o `animacion = 3` | error de configuración que nombra la clave | test |
| CA11 | `--voz` con un micro simulado que da niveles | estados reposo → escuchando (recibe los niveles) → pensando → hablando → reposo, en ese orden | test con dobles |
| CA12 | `--escucha` durmiendo y oyendo voz sin frase | la hoja sigue en reposo | test con dobles |
| CA13 | modo texto | reposo (sin redibujos mientras espera en `>`) → pensando → reposo, sin «hablando», y el `>` sale sin espera | test con dobles |
| CA13b | se leen `savia-hoja.svg` del paquete y el icono `naranjos/naranjos-asistente.svg` | ninguno contiene `<metadata` ni `c2pa` | test |
| CA13c | el SVG trae elementos que el lector no conoce (p. ej. `<metadata>`, `<desc>`) | los ignora y lee igual la geometría | test |
| CA14 | el programa sale por Ctrl+C o por una excepción | se envía la restauración del terminal (zona de scroll, cursor, color) | test sobre la salida escrita |
| CA15 | dibujar 100 fotogramas de 20 líneas | media por debajo de 5 ms | test (marca lenta si hace falta) |
| CA16 | reposo en `--voz` 30 s en foot | uso de CPU del proceso por debajo del 2 % de un núcleo | ejecución manual en NaranjOS (`ps`/`top`) |
| CA17 | se abre en foot con 40+ líneas y se usa cada modo | la hoja se ve arriba, anima los 4 estados y la conversación hace scroll debajo sin estropearse; al cambiar el tamaño se adapta | ejecución manual (Yeicob / NaranjOS) |
| CA18 | `naranjos-asistente --help` y README | explican `--sin-logo`, `[ventana] hoja` y `[ventana] animacion` | revisión + test de `--help` |

## Casos límite
- Ventana muy estrecha pero alta, o al revés: se oculta (R4).
- Cambiar el tamaño a menos de 30 líneas con la hoja visible: se borra y la conversación recupera
  todo el alto.
- Terminal que anuncia truecolor pero cuya fuente no tiene braille: se verán cuadros. No se puede
  detectar desde el programa. Se documenta, y la solución es `--sin-logo` o `hoja = false`.
- Errores al dibujar, por ejemplo al escribir en el terminal: se apaga la hoja y se sigue sin
  ella. Nunca tumba el asistente.
- Salida muy rápida, como una respuesta larga mientras se anima: el texto no se mezcla con la hoja.
  Todo lo que se escribe pasa por el mismo sitio.
- Modo texto: no hay «hablando»; el ritmo fijo de la demo solo se usaría en voz si no hubiera
  nivel de salida.
- `[ventana]` ausente: valores por defecto (`hoja = true`, `animacion = true`).

## Preguntas abiertas
Ninguna. `savia-icono.svg` lo dio Yeicob en el chat el 2026-12-22 y está en `naranjos/savia-icono.svg`.
