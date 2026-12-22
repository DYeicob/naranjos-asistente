# Savia (naranjos-asistente)

**Savia** es un asistente de voz para el ordenador que funciona **todo en local**: el modelo de lenguaje corre con
llama.cpp, la voz a texto con Whisper y el texto a voz con Piper. Nada de lo que dices sale de tu
equipo (salvo que elijas el backend OpenRouter). Sabe decir la hora y el tiempo (Open-Meteo), abrir
webs y tus apps, poner recordatorios, recordar lo que le pidas y controlar el volumen, la música, el
brillo y el bloqueo del equipo. Modos: texto, voz con Enter (`--voz`), manos libres con «Oye Savia» (`--escucha`) y alta de
tu voz (`--alta-voz`). Licencia **GPL-3.0-or-later** (ver `LICENSE` y `NOTICE`).

## En NaranjOS

Viene instalado (paquete `naranjos-asistente`). Pulsa **Super+A** o búscalo en el lanzador como
«Savia»; también valen las órdenes `savia` o `naranjos-asistente` en la terminal (`--help` para ver los
modos). No escucha el micrófono si no se lo pides: `naranjos-asistente --escucha` activa el modo
manos libres.

La primera vez te pregunta antes de descargar cada modelo, con su tamaño y su origen:

| Modelo | Para qué | Tamaño | Licencia |
|---|---|---|---|
| Gemma 4 E4B (Q4_K_M) | entender y contestar | 5,0 GB | Apache 2.0 |
| Whisper `small` | voz a texto (`--voz`, `--escucha`) | 486 MB | MIT |
| Voz de Piper `es_ES-davefx-medium` | texto a voz | 63 MB | CC0 (datos) |
| WeSpeaker ResNet34-LM | reconocer tu voz (`--alta-voz`) | 26 MB | CC BY 4.0 |

Todo se guarda en `~/.local/share/asistente/`; cada descarga se comprueba con su hash y, si la de
Gemma se corta, continúa donde se quedó. No hace falta ningún `config.toml`.

## Instalar con pipx (Linux y Windows; macOS sin probar)

Necesitas Python 3.11 a 3.14 y unos 6 GB libres para los modelos. En Mac, solo con procesador Apple
(M1 o posterior): para Intel no hay `onnxruntime`.

1. Instala el asistente con [pipx](https://pipx.pypa.io/) o con [uv](https://docs.astral.sh/uv/)
   (cada uno lo deja en su propio entorno, sin tocar el resto de tu Python):

   ```bash
   pipx install "naranjos-asistente @ https://github.com/DYeicob/naranjos-asistente/archive/refs/tags/v0.1.4.tar.gz"
   ```

   o lo mismo con `uv tool install`. pipx baja el código de esa versión desde GitHub y lo prepara
   en tu equipo (no hace falta `git`). Si no tienes ninguno: `sudo apt install pipx`
   (Debian/Ubuntu), `brew install pipx` (macOS) o `winget install astral-sh.uv` (Windows).

2. Consigue `llama-server`, el programa que ejecuta el modelo de lenguaje (no viene incluido):
   - **Linux:** el paquete `llama.cpp` de tu distribución si lo tiene, o el `.zip` de Linux de sus
     [releases](https://github.com/ggml-org/llama.cpp/releases). Tiene que quedar en el PATH.
   - **Windows:** de las mismas releases, `llama-<versión>-bin-win-cpu-x64.zip` (o `-vulkan-x64.zip`
     si tienes tarjeta gráfica); descomprímelo y dile dónde está en `%APPDATA%\asistente\config.toml`:

     ```toml
     [servidor]
     binary = 'C:\llama.cpp\llama-server.exe'
     ```

   - **macOS:** `brew install llama.cpp`.

3. Solo en Linux, PortAudio para el micrófono: `sudo apt install libportaudio2` (Debian/Ubuntu) o
   `sudo pacman -S portaudio` (Arch). En Windows y macOS ya viene dentro.

4. Ábrelo con `naranjos-asistente` (`--help` para ver los modos). La primera vez te pregunta antes
   de descargar cada modelo, como en NaranjOS. Si falta `llama-server`, te dice cómo conseguirlo.

Los datos y los modelos se guardan en `~/.local/share/asistente/` (Linux y macOS) o en
`%APPDATA%\asistente\` (Windows). Para actualizar, repite el paso 1 con la etiqueta nueva
(`v0.1.2`…) y `--force` después de `install`. Para quitarlo: `pipx uninstall naranjos-asistente`
(los modelos se quedan en esa carpeta hasta que la borres tú).

## En otro Linux, Windows o macOS (desde el código)

Necesitas Python 3.11 o más nuevo, [uv](https://docs.astral.sh/uv/) y unos 6 GB libres (modelo de
lenguaje ~5 GB, Whisper ~0,5 GB).

### Linux (Debian/Ubuntu, Arch…)

1. PortAudio para el micrófono: `sudo apt install libportaudio2` (Debian/Ubuntu) o
   `sudo pacman -S portaudio` (Arch).
2. llama.cpp (`llama-server` en el PATH): en Arch, el paquete `llama.cpp` de AUR; en
   Debian/Ubuntu, compílalo
   ([instrucciones](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md)) o usa el
   `.zip` de Linux de sus [releases](https://github.com/ggml-org/llama.cpp/releases).
3. En la carpeta del proyecto (la primera vez te ofrece descargar el modelo de lenguaje):

```bash
uv sync
uv run naranjos-asistente
```

### Windows 10/11

1. Instala Python 3.11+ y uv (`winget install astral-sh.uv`). PortAudio ya viene dentro del paquete
   `sounddevice`: no hay que instalar nada de audio.
2. llama.cpp: de [sus releases](https://github.com/ggml-org/llama.cpp/releases) baja
   `llama-<versión>-bin-win-cpu-x64.zip` (o `-vulkan-x64.zip` si tienes tarjeta gráfica) y
   descomprímelo, por ejemplo en `C:\llama.cpp\`.
3. En `%APPDATA%\asistente\config.toml` dile dónde está `llama-server.exe` (en TOML, usa
   comillas simples para no tener que doblar las `\`); el modelo lo descarga él la primera vez:

```toml
[servidor]
binary = 'C:\llama.cpp\llama-server.exe'
```

4. En PowerShell, en la carpeta del proyecto:

```powershell
uv sync
uv run naranjos-asistente
```

### macOS (Apple Silicon)

**Sin probar:** nadie lo ha ejecutado en un Mac y los tests de macOS aún no han llegado a correr
en GitHub. Si lo pruebas, cuéntanos cómo te va.

1. `brew install uv llama.cpp` (PortAudio ya viene dentro de `sounddevice`).
2. En la carpeta del proyecto: `uv sync` y `uv run naranjos-asistente`.

Si prefieres arrancar tú el servidor (`autostart = false`), usa
`powershell -ExecutionPolicy Bypass -File scripts\arranca-llm.ps1` (en Linux,
`bash scripts/arranca-llm.sh`). En Windows, si el antivirus o el firewall preguntan por
`llama-server.exe`, basta con permitirlo en redes privadas: solo escucha en 127.0.0.1.

En el resto de este documento los comandos usan `naranjos-asistente`; desde el código, ponles
delante `uv run`.

## Configuración

Opcional. Sin `config.toml` usa `llama-server` con Gemma 4 E4B desde la carpeta de datos. Si
quieres cambiar algo, crea `config.toml` en esa carpeta (`~/.local/share/asistente/` en Linux,
`%APPDATA%\asistente\` en Windows, o la que indique `ASISTENTE_HOME`); todas las claves son
opcionales:

```toml
backend = "local"           # llama-server en 127.0.0.1:8080, o "openrouter"
model = "gemma-4-E4B-it"    # nombre que se manda al servidor (obligatorio con "openrouter")
[servidor]                  # solo con backend "local"
model_path = "~/.local/share/asistente/models/llm/gemma-4-E4B-it-Q4_K_M.gguf"  # el de por defecto
binary = "llama-server"     # nombre en el PATH o ruta completa
threads = 8                 # por defecto, la mitad de los núcleos
context = 8192
autostart = true            # false si arrancas tú el servidor
[sites]                     # webs que se abren sin pedir confirmación
youtube = "https://www.youtube.com"

[apps]                      # «abre firefox»: un .desktop o un programa, sin argumentos
firefox = "firefox.desktop"
terminal = "foot"
```

El asistente arranca `llama-server` (solo en 127.0.0.1) si no hay ya uno
contestando, y lo para al salir; uno que ya estuviera en marcha no lo toca. Su salida va a
`llama-server.log` en la carpeta de datos. `backend = "ollama"` sigue valiendo: es lo mismo que
`"local"` pero con el puerto de Ollama (11434).

Si Whisper no puede transcribir lo que dices, el asistente lo dice y apunta el error completo
(redactado) en `errores.log`, en la misma carpeta. El audio y lo que dijiste no se guardan.

Antes de descargar un modelo comprueba que cabe. En una sesión en vivo (la ISO de NaranjOS sin
instalar), la carpeta de datos está en la RAM: lo avisa antes de preguntar y solo descarga si,
además del modelo, quedan unos 2 GB de memoria libres para el sistema.

Con OpenRouter, la clave va en el llavero del sistema (nunca en archivos; en Windows es el
Administrador de credenciales, en Linux el llavero de GNOME/KDE vía Secret Service):

```bash
uv run keyring set asistente openrouter
```

Si lo instalaste con pipx: `pipx run keyring set asistente openrouter`.

## Órdenes rápidas (Linux)

Estas frases se cumplen al momento, sin pasar por el modelo. Tienen que ser la frase entera: «dime
cómo se sube el volumen» no sube nada.

| Dices | Hace |
|---|---|
| «sube / baja el volumen», «volumen al 40» | `wpctl` (tope 100 %) |
| «silencio», «quita el silencio» | silencia o quita el silencio |
| «pausa», «sigue», «siguiente», «anterior» | `playerctl` |
| «brillo al 60», «sube / baja el brillo» | `brightnessctl` (mínimo 5 %) |
| «bloquea el equipo» | `loginctl lock-session` |
| «qué hora es», «qué día es hoy» | lo dice |
| «abre firefox» | solo si está en `[apps]`; si no, se lo pregunta al modelo |
| «apaga / reinicia el equipo» | pide «sí» (y, por voz, tu voz) antes de hacerlo |

Si falta un programa, te dice qué paquete instalar. En Windows y macOS, de momento solo la hora y
la fecha.

## Recordatorios

«Recuérdame llamar a mamá a las 18:00», «avísame dentro de 20 minutos», «¿qué recordatorios
tengo?», «cancela el 2» (o todos, con confirmación). Si la hora ya ha pasado hoy, es mañana, y te
lo dice. En Linux con systemd el aviso sale con `notify-send` **aunque Savia esté cerrada**: es un
temporizador del usuario (`savia-recordatorio-N`). Si reinicias, se vuelven a programar al abrir
Savia. En Windows, en macOS o sin systemd, el aviso sale en la ventana de Savia mientras esté
abierta. Se guardan en `recordatorios.db`.

## Memoria

«Recuerda que vivo en Sevilla» y, después, «¿qué tiempo hace?» ya sabe dónde. «¿Qué recuerdas de
mí?» los lista y «olvida lo de Sevilla» (o «olvida el 2») los borra. Solo guarda u olvida cuando lo
pides tú con esas palabras: si el texto de una web le pide recordar algo, no lo hace. No guarda
claves, códigos ni tarjetas (para eso, tu gestor de contraseñas). Como mucho 40 datos, en
`memoria.db`, solo en tu equipo.

## La hoja de Savia

Arriba de la ventana se dibuja la hoja de Savia, que se mueve según lo que está haciendo:
respira despacio cuando espera, las venas se encienden con tu voz mientras te escucha, un pulso
salta de vena en vena mientras piensa, y los pulsos suben del tallo al ritmo de su voz cuando
habla. En modo texto se queda quieta mientras escribes, se anima mientras piensa y vuelve a
quedarse quieta cuando llega la respuesta. La conversación hace scroll debajo.

Sale en terminales que anuncian color de 24 bits (`COLORTERM=truecolor` o `24bit`, como foot, la
ventana de Savia en NaranjOS) con 30 líneas o más y el ancho de la hoja: 16 líneas de alto, y 20
desde 40 líneas. Si la ventana es más pequeña, la salida no es un terminal (una tubería, una
redirección) o es Windows, no se dibuja y todo queda como antes. Si en tu terminal sale con
cuadros en vez de puntos, a tu fuente le faltan los caracteres braille: quítala con `--sin-logo`
o con `hoja = false`.

```toml
[ventana]
hoja = true          # false: sin hoja
animacion = true     # false: hoja quieta, con la imagen de cada estado
```

`--sin-logo` la quita solo esa vez, aunque `hoja` sea `true`.

## Voz

```bash
naranjos-asistente --voz
```

Pulsa Enter, habla y espera a que detecte el silencio (máximo 20 s); el asistente contesta por
escrito y en voz alta. Escribe `q` para salir. El audio se procesa en memoria, nunca sale del PC ni
se guarda. Para confirmar una acción con efectos, di «sí» (la frase de confirmación también sale en
pantalla); cualquier otra respuesta la descarta.

La primera vez pregunta antes de descargar los modelos (Whisper desde Hugging Face, fijado por
commit, y una voz de Piper, con hash comprobado).

Opcional en `config.toml`:

```toml
[voz]
stt_model = "small"          # "tiny", "base" o "small" (más pequeño = más rápido, peor)
voice = "es_ES-davefx-medium"
input_device = 2             # número o nombre; por defecto, el del sistema
silence_seconds = 1.5        # silencio que da por terminada una frase (0.5 a 5)
output_device = "pipewire"
```

## Manos libres

```bash
naranjos-asistente --escucha
```

Savia se queda «durmiendo» hasta oír una frase de activación: **«Oye Savia»**, «Despierta,
Savia», «Hey Savia» o «Wake up, Savia»; también con «naranjos» en lugar de «Savia» («Oye
naranjos»). El nombre suelto no la despierta. Puedes decirlo todo seguido («Oye Savia, ¿qué hora
es?») o en dos partes: dices la palabra, contesta «¿Sí?» y entonces
das la orden. Cuando pregunta por una confirmación, el «sí» o el «no» se dicen sin repetir la
palabra; cualquier otra cosa la cancela (sin pasar por el modelo), y si no contestas en unos
10 s también se cancela. En pantalla se ve el estado: `[durmiendo]`, `Te escucho…`, `[pensando]`. Ctrl+C para
salir. Whisper solo trabaja cuando el detector oye voz, así que en silencio apenas gasta CPU; con
la tele o una conversación cerca gasta más. Whisper escucha en español; si dices la frase en inglés, repite esa frase en una segunda
pasada en inglés (solo mientras duerme y solo si tus frases incluyen «hey» o «wake up»). Las
frases se cambian con `[voz] palabra_activacion = "..."` o con una lista
(`["oye zumo", "hey zumo"]`, cada una de 2 a 40 letras): si pones la clave, valen solo las tuyas.
El modo Enter (`--voz`) no usa frase de activación.

## Tu voz como llave

Por voz (`--voz` y `--escucha`), una acción con efectos (por ejemplo abrir una web que no está en
tu lista) solo se hace si **la orden y el «sí» los dice tu voz**. Antes hay que darla de alta:

```bash
naranjos-asistente --alta-voz
```

Pregunta antes de descargar el modelo (WeSpeaker, 26 MB, CC BY 4.0), te pide leer 5 frases y
guarda solo una huella numérica en `voz-dueno.npy` (nunca el audio). Al final te dice qué umbral
te conviene; se ajusta con `[voz] umbral_dueno = 0.5` (entre 0 y 1). Por voz, el asistente pide
confirmar con **«sí, confirmo»**: un «sí» suelto es demasiado corto para reconocer una voz. Si no
te reconoce, dilo con calma o baja un poco el umbral. Sin alta, por voz
no hace acciones con efectos (por escrito sí). Para dar de baja tu voz, borra `voz-dueno.npy`.

Prueba con el micrófono real solo en una VM o en un usuario aparte. La prueba de humo con modelos
reales (`pytest -m slow`) necesita `ASISTENTE_SMOKE_MODELS=<carpeta de modelos>`.

## Licencias

- **Gemma 4 E4B** (Google DeepMind): Apache 2.0 sin condiciones añadidas (la página oficial de la
  licencia de Gemma 4 lleva al texto de Apache 2.0; comprobado el 2026-12-20). Puedes usarlo,
  modificarlo y redistribuirlo, también con fines comerciales; si redistribuyes los pesos, incluye
  la licencia y sus avisos. Las respuestas que genera son tuyas.
- **WeSpeaker ResNet34-LM** (reconocer tu voz): CC BY 4.0, exige citar la autoría (está en `NOTICE`).
- **piper-tts**: GPL-3.0+; por eso este proyecto también es GPL-3.0-or-later.
- El resto (Whisper, faster-whisper, llama.cpp, onnxruntime…): MIT o similares. Detalle en `NOTICE`
  y en `docs/dependencias.md`.

## Seguridad en una línea

Todo lo que sale a un modelo y todo lo que se escribe en el log pasa por `redact()`. Las acciones
con efectos solo se preparan y se ejecutan tras un «sí» claro. Sin servidor ni puertos abiertos.

## Empaquetar para NaranjOS

El paquete `naranjos-asistente` lleva este código y sus dependencias en un entorno propio
(`/usr/lib/naranjos-asistente`), con las wheels oficiales de PyPI que fija `uv.lock`. Su receta la
escribe un script, que falla si alguna dependencia no tiene wheel para NaranjOS (CPython 3.14,
x86_64, glibc 2.44):

```bash
uv run python scripts/receta_naranjos.py --out PKGBUILD
```

La receta instala las wheels sin pip ni red con `scripts/instala_wheels.py` (comprueba el sha256 de
cada una), y pone el lanzador, el `.desktop`, el icono y el atajo Super + A de la carpeta
`naranjos/`. Tras cambiar dependencias o pasar a otro Python, hay que regenerar la receta.

## Publicar una versión

Al subir una etiqueta `v*` que coincida con la versión de `pyproject.toml`,
`.github/workflows/publica.yml` pasa los tests en Linux y Windows y los escáneres, y construye el
paquete. Los tests de macOS se lanzan también, pero no bloquean: GitHub suele no tener runners de
macOS libres. No sube nada a ningún sitio: se instala directamente desde el tarball de esa
etiqueta en GitHub. Los pasos, en `docs/features/pypi/pasos.md`.

## Calidad

```bash
uv run pytest && uv run ruff check . && uv run bandit -r src scripts && uv run pip-audit --skip-editable
```
