# Spec: publicar naranjos-asistente en PyPI
Estado: aprobada (2026-12-20)

## Cambio del 2026-12-20: sin cuentas de PyPI (opción A)
Yeicob prefiere no crear cuentas en PyPI ni en TestPyPI. Lo que cambia respecto a lo de abajo:
- **Se instala desde la etiqueta de GitHub:**
  `pipx install "naranjos-asistente @ https://github.com/DYeicob/naranjos-asistente/archive/refs/tags/vX.Y.Z.tar.gz"`
  (o con `uv tool install`). pipx construye el paquete en el equipo con `uv_build`, que baja de PyPI
  sin cuenta.
- **El workflow ya no sube nada (sustituye a R9):** al subir una etiqueta `v*` pasa las pruebas en
  Linux, Windows y macOS y los escáneres, comprueba que la etiqueta coincide con la versión y
  construye. No tiene `id-token` ni entornos; los entornos `testpypi` y `pypi` se borran.
- **Criterios que cambian:**
  - **CA10:** sigue igual, pero «no sube nada» pasa a ser «construccion falla».
  - **CA11:** pasa a ser «con todo en verde, el workflow termina en verde y la etiqueta existe en GitHub».
  - **CA12:** pasa a ser `pipx install` desde la URL de la etiqueta, en Linux y en la VM de Windows.
- **R8 y R11:** el README y `pasos.md` usan la orden nueva. `pipx upgrade` no sirve: para
  actualizar se reinstala con la etiqueta nueva (`pipx install --force …`).
- **Lo que no cambia:** T1 y T2 (paquete, nombre, versiones exactas, mensajes). Si algún día se crean
  las cuentas, publicar en PyPI es volver a añadir los dos trabajos de subida.

## Contexto
Hoy el asistente solo se instala de dos formas:
- **En NaranjOS:** paquete `naranjos-asistente` 0.1.0-1. Su receta la escribe `scripts/receta_naranjos.py` a partir de `uv.lock`.
- **En otro sistema:** clonar el repo y ejecutar `uv sync` y luego `PYTHONPATH=src uv run python -m asistente`.

`pyproject.toml` no sirve para publicar:
- el proyecto se llama `asistente` y tiene `[tool.uv] package = false`;
- no tiene sistema de construcción ni orden de consola;
- las dependencias van con versión mínima (`>=`).

Las versiones exactas solo están en `uv.lock`, que tiene dos versiones de `numpy` y dos de `av` según la versión de Python (la frontera es 3.12).

Otros puntos de partida:
- **Repo público:** `DYeicob/naranjos-asistente`, publicado sin historial (rama local `publico`) y con la etiqueta `v0.1.0`. No tiene `.github/`.
- **Lo que se reutiliza:**
  - `server.py` ya da un error si no encuentra `llama-server`.
  - `audio.portaudio_hint` da un consejo según el sistema, pero solo distingue Windows y Linux, y en Windows dice «uv sync».
  - Los datos van a `%APPDATA%\asistente` en Windows y a `~/.local/share/asistente` en el resto.
  - `abrir_web` en macOS usa `webbrowser.open`, porque allí no existe `xdg-open`.

Qué hay en `uv.lock` para cada sistema (comprobado):
- Hay wheels de Windows y de macOS Apple Silicon para todas las dependencias binarias.
- `onnxruntime` 1.32.0 **no tiene wheel para macOS Intel**.

## Objetivo
Que cualquiera con Python instale el asistente con una sola orden:
- `pipx install naranjos-asistente`, o
- `uv tool install naranjos-asistente`.

Después lo abre con `naranjos-asistente`, en Linux, Windows o macOS (Apple Silicon).

La publicación sale de GitHub, sin guardar claves en ningún sitio, y solo si los tests y los escáneres pasan.

## Alcance
**Entra:**
- `pyproject.toml` publicable:
  - nombre `naranjos-asistente`, versión 0.1.1;
  - orden `naranjos-asistente`;
  - dependencias directas exactas (las indirectas las elige pip);
  - metadatos para PyPI.
- Mensajes claros, según el sistema, cuando falte `llama-server` o PortAudio.
- Un workflow de GitHub Actions:
  - tests en Linux, Windows y macOS;
  - escáneres;
  - construcción;
  - subida a TestPyPI;
  - subida a PyPI tras tu aprobación.
- README: instalación desde PyPI y `llama-server` en cada sistema.
- Que `scripts/receta_naranjos.py` siga funcionando con el nombre nuevo.
- Los pasos que haces tú: cuentas de PyPI y TestPyPI, publicador de confianza, entornos de GitHub y etiqueta `v0.1.1`.

**Fuera:**
- Descargar o instalar `llama-server` desde el asistente (decidido: opción A).
- Instaladores (`.exe`, `.msi`, `.dmg`) y paquetes de Homebrew, AUR o Flatpak.
- macOS con procesador Intel (no hay `onnxruntime` para él).
- Cambiar el nombre interno del paquete de Python (sigue siendo `asistente`).
- Subir el paquete de NaranjOS a 0.1.1: es otra tanda, más adelante.
- Probarlo yo en un Mac real o en Windows real: los pruebas tú o los runners de GitHub.

## Restricciones
- Las reglas de seguridad de `CLAUDE.md` siguen igual.
- **Ninguna clave ni token** de PyPI en el repo, en GitHub Secrets ni en ficheros: se usa *Trusted Publishing* (OIDC).
- Las acciones de GitHub van fijadas por hash de commit, no por etiqueta.
- **Nueva dependencia, pendiente de tu visto bueno:** `uv_build` como sistema de construcción. Es de Astral, los mismos que mantienen `uv`, y solo se usa al construir; no se instala con el asistente.
- Nada de commits, push ni etiquetas por mi parte: los haces tú.
- El código de NaranjOS (receta, instalador de wheels) no cambia de comportamiento.
- Sin dependencias nuevas en tiempo de ejecución.

## Requisitos
- **R1:** el proyecto se llama `naranjos-asistente` y su versión es 0.1.1, la misma que `asistente.__version__`.
- **R2:** existe la orden de consola `naranjos-asistente = "asistente.cli:main"`, y `python -m asistente` sigue funcionando.
- **R3:** las 8 dependencias **directas** van con versión exacta (`==`), las mismas de `uv.lock`, con el marcador de Python de `numpy` (dos versiones, frontera 3.12). Las indirectas (`av`, `ctranslate2`…) las elige pip dentro de los rangos que declara cada paquete (decidido el 2026-12-20). Un test falla si `pyproject.toml` y `uv.lock` se desincronizan.
- **R4:** el wheel solo contiene el paquete `asistente`. El sdist contiene `src/`, `tests/`, `LICENSE`, `NOTICE`, `README.md` y `pyproject.toml`. Ninguno de los dos lleva `pruebas/`, `docs/`, `naranjos/`, `CLAUDE.md` ni `.local-context/`.
- **R5:** los metadatos incluyen:
  - descripción, README como texto largo y licencia GPL-3.0-or-later con `LICENSE` y `NOTICE`;
  - `requires-python >=3.11`;
  - URL del repo;
  - clasificadores de sistema (Linux, Windows, macOS) y de Python 3.11–3.14.
- **R6:** si no encuentra `llama-server`, el mensaje dice cómo conseguirlo en ese sistema, con el enlace a las releases de llama.cpp:
  - **Linux:** el gestor de paquetes o las releases;
  - **Windows:** el `.zip` y `[servidor] binary` en `config.toml`;
  - **macOS:** `brew install llama.cpp`.
- **R7:** si PortAudio no carga:
  - **Windows y macOS:** el wheel ya lo trae, así que el consejo es reinstalar (`pipx reinstall naranjos-asistente`);
  - **Linux:** se mantiene el consejo de instalar el paquete del sistema.
- **R8:** el README tiene un apartado «Instalar desde PyPI»: `pipx`/`uv tool`, `llama-server` en cada sistema, solo Apple Silicon en Mac, y dónde guarda los datos. El apartado «desde el código» se queda.
- **R9:** existe `.github/workflows/publica.yml`, que se dispara al subir una etiqueta `v*`, con estos trabajos:
  - **pruebas:** `pytest` en ubuntu, windows y macos (arm64), con Python 3.11 y 3.14;
  - **escáneres:** `ruff check`, `ruff format --check`, `bandit -r src scripts` y `pip-audit`;
  - **construcción:** `uv build`, y comprueba que la etiqueta coincide con la versión;
  - **TestPyPI:** sube el paquete;
  - **PyPI:** sube el paquete en el entorno `pypi`, que exige tu aprobación manual.

  Cada trabajo depende del anterior. Si uno falla, no se sube nada. Los permisos son mínimos: `id-token: write` solo en los trabajos de subida.
- **R10:** `scripts/receta_naranjos.py` encuentra la raíz en `uv.lock` con el nombre nuevo y sigue sacando las mismas 39 dependencias.
- **R11:** los pasos manuales están escritos en un documento, en orden y con el resultado esperado de cada uno:
  - crear las cuentas con 2FA;
  - registrar el publicador de confianza;
  - crear los entornos `testpypi` y `pypi`;
  - etiquetar;
  - probar la instalación desde TestPyPI;
  - aprobar la subida a PyPI.

## Criterios de aceptación
| ID | Cuando… | el resultado… | Cómo se comprueba |
|---|---|---|---|
| CA1 | `uv build` | da `naranjos_asistente-0.1.1-py3-none-any.whl` y `naranjos_asistente-0.1.1.tar.gz` | ejecución |
| CA2 | listar el wheel y el sdist | solo lo de R4, sin `pruebas/`, `docs/`, `naranjos/` ni `CLAUDE.md` | test sobre los ficheros construidos |
| CA3 | instalar el wheel en un venv limpio y ejecutar `naranjos-asistente --version` y `python -m asistente --version` | las dos dicen `naranjos-asistente 0.1.1` | ejecución (Linux, aquí) |
| CA4 | una dependencia de `pyproject.toml` no coincide con `uv.lock` | falla un test que nombra el paquete | test |
| CA5 | `__version__` distinto de la versión de `pyproject.toml` | falla un test | test |
| CA6 | falta `llama-server` en `linux`, `win32` o `darwin` | el mensaje lleva la instrucción de ese sistema (R6) | test con `which` y la plataforma simulados |
| CA7 | PortAudio no carga en `win32`, `darwin` o `linux` | el consejo es el de R7 | test |
| CA8 | `receta_naranjos.py` con el `uv.lock` nuevo | las mismas 39 dependencias que hoy | test |
| CA9 | un `uses:` del workflow no está fijado a un hash de 40 caracteres, o un trabajo de subida no depende de pruebas y escáneres | falla un test | test que lee el YAML |
| CA10 | etiqueta `v0.1.2` con `pyproject` en 0.1.1 | el workflow para antes de subir nada | ejecución en GitHub (tú) |
| CA11 | etiqueta `v0.1.1` con todo en verde | aparece en TestPyPI, y PyPI espera tu aprobación | ejecución en GitHub (tú) |
| CA12 | `pipx install` desde TestPyPI en Linux y en una VM de Windows | `naranjos-asistente --version` dice 0.1.1 y, sin `llama-server`, sale el mensaje de R6 | ejecución (tú) |
| CA13 | al terminar | `pytest`, `ruff`, `bandit` y `pip-audit` en verde, y `uv lock --check` al día | ejecución |

## Casos límite
- **Python 3.10 o anterior:** pip se niega por `requires-python` y no instala nada a medias.
- **Python 3.15:** no hay wheels de `numpy` ni `onnxruntime` y pip intentaría compilar. El README dice que se admite de 3.11 a 3.14, y los clasificadores también.
- **Mac con Intel:** pip no encuentra `onnxruntime` y falla al instalar. El README lo dice antes de que lo intente.
- **Repetir una versión ya publicada:** PyPI la rechaza, porque las versiones no se pueden reemplazar. Hay que subir el número. El documento de pasos lo avisa.
- **Nombre ocupado en TestPyPI por otra persona:** la subida falla. Ver preguntas abiertas.
- **Datos de una instalación anterior desde el código o desde NaranjOS:** se reutilizan, porque es la misma carpeta de datos y el mismo `config.toml`.
- **`llama-server` instalado pero no en el PATH:** sale el mensaje de R6, que también menciona `[servidor] binary`.
- **Sin `pipx` ni `uv`:** el README da la orden para instalarlos.
- **Fallo de red a mitad del workflow:** como cada trabajo depende del anterior, el reintento es volver a lanzar el workflow.

## Preguntas abiertas
- ¿Apruebas `uv_build` como sistema de construcción? Alternativa: `hatchling`, de PyPA. **desconocido — confirmar**
- ¿Quién prueba en un Mac real? Sin eso, macOS queda como «probado solo en el runner de GitHub». **desconocido — confirmar**
- ¿El nombre `naranjos-asistente` está libre también en TestPyPI? En PyPI sí lo está (consultado el 2026-12-20). **desconocido — confirmar al registrar el publicador**
- El workflow tiene que estar en la rama `publico`. Hoy pasas los cambios de `main` a `publico` a mano. ¿Lo dejamos así o escribo un script que lo haga? **desconocido — confirmar**
