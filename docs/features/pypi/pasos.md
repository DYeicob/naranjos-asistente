# Publicar una versión de naranjos-asistente: tus pasos

Sin cuentas de PyPI (decidido el 2026-12-20): la gente instala directamente desde la etiqueta de
GitHub. Publicar una versión es subirla a `publico` y etiquetarla; el workflow comprueba que pasa
los tests en Linux, Windows y macOS. Cada paso dice qué tiene que salir; si algo no sale así, para
y pégame lo que ves.

## 1. Subir la versión y etiquetarla

Con los commits ya hechos en la rama `pypi`:

```bash
bash ~/naranjos-parches/asistente-en-naranjos/publica-version.sh
```

El script lleva `pypi` a `main`, copia `main` a `publico` (también lo borrado), comprueba que
quedan iguales, sube `publico` como `main` del repo público y crea y sube la etiqueta `v0.1.1`.

**Esperado:** «Listo.» y el commit «naranjos-asistente 0.1.1…» en
https://github.com/DYeicob/naranjos-asistente. Si se para con «La etiqueta v0.1.1 ya existe» o
«pyproject.toml no está en 0.1.1», no ha subido nada.

## 2. El workflow

En https://github.com/DYeicob/naranjos-asistente/actions sale «Comprueba la versión».

**Esperado:** `pruebas` (6 combinaciones: Linux, Windows y macOS con Python 3.11 y 3.14),
`escaneres` y `construccion` en verde.

## 3. Probar la instalación

En NaranjOS (o en tu Ubuntu) y en la VM de Windows:

```bash
pipx install "naranjos-asistente @ https://github.com/DYeicob/naranjos-asistente/archive/refs/tags/v0.1.1.tar.gz"
```

```bash
naranjos-asistente --version
```

**Esperado:**
- La versión: `naranjos-asistente 0.1.1`.
- Sin `llama-server` en el PATH (en la VM de Windows, sin `config.toml`), al abrir
  `naranjos-asistente` te dice cómo conseguirlo en ese sistema.
- Con `llama-server` instalado, pregunta antes de bajar Gemma (5,0 GB) y, si dices que sí, contesta.

En NaranjOS, después quítalo para no tenerlo dos veces (ya viene el paquete del sistema):
`pipx uninstall naranjos-asistente`.

## Si algo falla

- **Un test falla solo en Windows o en macOS:** la etiqueta ya está subida pero la instalación
  funciona igual en Linux. Pégame el log del trabajo rojo; se arregla en `pypi` y se publica
  `0.1.2` (sube la versión en `pyproject.toml` y en `src/asistente/__init__.py`, y en el script).
  No muevas una etiqueta ya publicada: alguien puede haber instalado desde ella.
- **«La etiqueta … no coincide con la versión …»:** la etiqueta y `pyproject.toml` no dicen lo
  mismo; se corrige con una versión nueva, como arriba.
- **`pipx` dice que no encuentra `uv_build`:** el equipo no llega a pypi.org (lo necesita para
  preparar el paquete). Revisa la red o el proxy.

## Si algún día quieres publicar en PyPI

Crea las cuentas y el publicador de confianza, y vuelve a añadir al workflow los trabajos
`testpypi` y `pypi` (están en la historia de git, commit `2e3bdcf`). Entonces bastaría con
`pipx install naranjos-asistente`.
