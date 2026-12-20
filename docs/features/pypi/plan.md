# Plan: publicar naranjos-asistente en PyPI
Estado: aprobado (2026-12-20)
Spec: `docs/features/pypi/spec.md` (aprobada)

## Enfoque
> **Cambio del 2026-12-20:** sin cuentas de PyPI. Se instala desde la etiqueta de GitHub (ver la spec y T6). Lo de TestPyPI y PyPI de abajo queda como historia.

El paquete se construye con `uv_build` desde el `src/` que ya existe. Las versiones exactas no se
escriben a mano: las saco de `uv.lock`, y un test comprueba que `pyproject.toml` y `uv.lock`
coinciden. Así `uv.lock` sigue siendo la fuente de verdad, igual que para la receta de NaranjOS.

Publica un único workflow en GitHub Actions, con *Trusted Publishing*. Sube primero a TestPyPI y
luego a PyPI, pero solo tras tu aprobación en el entorno `pypi`.

**Descartadas:**
- **Subir a mano con `uv publish` y un token en el llavero.** Habría una clave que guardar y que
  puede filtrarse, y no hay tests en Windows ni en macOS antes de subir.
- **`hatchling`.** Valdría igual, pero es una herramienta más; `uv_build` es de los mismos que `uv`.
  Es la pregunta abierta 1: si prefieres `hatchling`, solo cambia T1.
- **Generar el `pyproject.toml` con un script.** Es más código. Un test que compara con `uv.lock`
  basta para que no se desincronicen.

Ya está hecho y no se toca:
- `scripts/receta_naranjos.py` lee el nombre del proyecto desde `pyproject.toml`, así que se adapta
  solo. Solo hay que cambiar los tests que tienen escrito `"asistente"`.
- La carpeta de datos y el `config.toml` no cambian.

## Tareas
| ID | Tarea | Archivos o partes | Criterios que cubre | Estado |
|---|---|---|---|---|
| T1 | **Paquete instalable.** En `pyproject.toml`: nombre `naranjos-asistente`, versión 0.1.1, `[build-system]` con `uv_build`, `[project.scripts] naranjos-asistente = "asistente.cli:main"`. También las 8 dependencias directas con `==` (y el marcador de Python de `numpy`) sacadas de `uv.lock`, metadatos (README, URLs, clasificadores) y la lista del sdist (R4). Quitar `package = false`. `__version__` pasa a 0.1.1 y se regenera `uv.lock`. Tests nuevos en `tests/test_packaging.py`: que las versiones coinciden con `uv.lock`, que la versión coincide con `__version__`, y que el wheel y el sdist construidos con `uv build` en una carpeta temporal solo llevan lo de R4. Actualizar `tests/test_receta_naranjos.py` (raíz `naranjos-asistente`, las mismas 39 dependencias) y los tests que esperan 0.1.0 | `pyproject.toml`, `uv.lock`, `src/asistente/__init__.py`, `tests/test_packaging.py`, `tests/test_receta_naranjos.py`, `tests/test_cli.py` | CA1, CA2, CA3, CA4, CA5, CA8, CA13 | hecha |
| T2 | **Mensajes según el sistema.** Al faltar `llama-server`, cada sistema da su instrucción (R6): una función `llama_hint(platform)` en `server.py`, usada en el `ServerError`. En `portaudio_hint` (R7): `darwin` y `win32` dicen que se reinstale con `pipx reinstall naranjos-asistente`, y `linux` se queda igual. Tests primero | `src/asistente/server.py`, `src/asistente/audio.py`, `tests/test_server.py`, `tests/test_audio.py` | CA6, CA7, CA13 | hecha |
| T3 | **Workflow de publicación.** `.github/workflows/publica.yml` según R9, con las acciones fijadas por hash (los busco con `gh api` al hacerlo). Más `tests/test_workflow.py`, que lee el YAML con `pyyaml` (ya está en el entorno, viene con `huggingface-hub`) y comprueba que cada `uses:` lleva un hash de 40 caracteres, que las subidas dependen de las pruebas, los escáneres y la construcción, y que `id-token: write` solo aparece en las subidas. El paso que compara la etiqueta con la versión va dentro del workflow | `.github/workflows/publica.yml`, `tests/test_workflow.py` | CA9, CA10 (preparado), CA13 | hecha |
| T4 | **Documentación.** En el README, un apartado «Instalar desde PyPI» (R8). Además, `docs/features/pypi/pasos.md` con tus pasos en orden y el resultado esperado de cada uno (R11): cuentas con 2FA, publicador de confianza pendiente en TestPyPI y en PyPI, entornos `testpypi` y `pypi` (este con revisor obligatorio), commits, pasar a `publico`, etiqueta `v0.1.1`, instalar desde TestPyPI en Linux y en la VM de Windows, y aprobar la subida | `README.md`, `docs/features/pypi/pasos.md` | CA11, CA12 (preparados) | hecha |
| T6 | **Sin cuentas (opción A).** En el workflow, quitar `testpypi` y `pypi`, y que `construccion` solo compare la etiqueta y construya; `tests/test_workflow.py` comprueba que no hay subidas ni `id-token`. README y `pasos.md` con la instalación desde la URL de la etiqueta. Script de publicación sin la pregunta del publicador. Borrar los entornos `testpypi` y `pypi` de GitHub | `.github/workflows/publica.yml`, `tests/test_workflow.py`, `README.md`, `docs/features/pypi/pasos.md` | CA9, CA10, CA11, CA12 (preparados), CA13 | hecha |
| T5 | **Tú:** seguir `pasos.md` hasta tener `v0.1.1` en GitHub y probar la instalación | GitHub | CA10, CA11, CA12 | pendiente |

Orden: T1 → T2 → T3 → T4 → T5. T2 y T3 no dependen entre sí, pero las hago una detrás de otra.
Cada tarea termina con `pytest`, `ruff check`, `ruff format --check`, `bandit -r src scripts`,
`pip-audit` y `uv lock --check` en verde. No hago commits: en cada tarea te dejo el `git add` y el
mensaje propuestos.

## Comprobaciones
| Criterio | Cómo se comprueba (test, ejecución, revisión) |
|---|---|
| CA1 | Ejecución: `uv build`, y `ls dist/` muestra los dos ficheros 0.1.1 |
| CA2 | Test `test_packaging.py`, que construye en una carpeta temporal y lista el contenido |
| CA3 | Ejecución: venv limpio en el scratchpad, `pip install dist/*.whl`, y luego `naranjos-asistente --version` y `python -m asistente --version` |
| CA4 | Test `test_packaging.py`, que compara `pyproject.toml` con `uv.lock` |
| CA5 | Test `test_packaging.py`, que compara `__version__` con `pyproject.toml` |
| CA6 | Test `test_server.py`, con `which` y la plataforma simulados para `linux`, `win32` y `darwin` |
| CA7 | Test `test_audio.py`, con `portaudio_hint` para las tres plataformas |
| CA8 | Test `test_receta_naranjos.py` (las mismas 39 dependencias) y ejecución de `scripts/receta_naranjos.py` comparando con la receta 0.1.0 |
| CA9 | Test `test_workflow.py` |
| CA10 | Ejecución en GitHub (tú): etiqueta de prueba con una versión que no coincide. El workflow falla en «construcción» y no sube nada |
| CA11 | Ejecución en GitHub (tú): la versión aparece en TestPyPI y la subida a PyPI queda esperando tu aprobación |
| CA12 | Ejecución (tú): `pipx install` desde TestPyPI en Linux y en la VM de Windows |
| CA13 | Ejecución al final de cada tarea; te paso la última línea de cada herramienta |

## Riesgos
- **`pip-audit` y el propio paquete:** ahora el proyecto se instala en el entorno y `pip-audit` no
  lo encuentra en PyPI. Se usa `pip-audit --skip-editable` (en local y en el workflow de T3).
- **Las 40 dependencias indirectas no van fijadas** (decidido: solo las 8 directas). Quien instale
  más tarde puede recibir versiones nuevas de `av`, `ctranslate2`, `httpcore`… sin probar con el
  asistente. Si una rompe algo, se publica una versión nueva que acote esa dependencia.
- **Las dependencias de `uv_build` tienen un rango de versión.** Si una versión nueva cambia cómo
  construye, el test de CA2 lo detecta. Fijo el rango a la versión que esté usando.
- **La raíz de `uv.lock` cambia** al pasar de proyecto virtual a paquete (deja de tener
  `source = { virtual }`), y la receta de NaranjOS podría elegir mal la raíz. CA8 lo cubre; si
  falla, se ajusta `runtime_packages`, no la receta.
- **Tests que solo fallan en Windows o en macOS** (rutas, permisos `chmod`, `os.startfile`). Si
  pasa en el runner, se arregla en el código o se marca el test con un motivo, nunca se quita sin
  más. Es posible que el primer workflow necesite una vuelta.
- **TestPyPI sin las dependencias.** Para instalar desde TestPyPI hace falta
  `--pip-args="--extra-index-url https://pypi.org/simple"`. Lo explica `pasos.md`.
- **El nombre está ocupado en TestPyPI.** Se publica allí con otro nombre de prueba o se salta
  TestPyPI y se confía en la aprobación manual. Lo decides tú si pasa.
- **El workflow tiene que estar en `publico`** (pregunta abierta 4). Mientras tanto, `pasos.md`
  explica cómo pasar los cambios a mano.
- **macOS solo se prueba en el runner de GitHub** (pregunta abierta 2). El README lo dice.
