# Pruebas finales (las haces tú)

Todo lo de esta lista está implementado y cubierto por tests automáticos con dispositivos falsos,
pero no se ha probado con tu voz, tu micrófono ni un Windows real. Hazlas en orden: cada una
supone que la anterior funcionó.

Rama: `fase-3`. En la carpeta del proyecto: `git switch fase-3 && uv sync`.

Como siempre: en un usuario aparte o una VM, con claves desechables. Para no tocar tus datos de
siempre puedes usar una carpeta de datos de prueba: `export ASISTENTE_HOME=~/asistente-prueba`
(Linux) o `$env:ASISTENTE_HOME = "$HOME\asistente-prueba"` (Windows). Con ella hay que copiar ahí
un `config.toml`.

Si algo falla, apunta: el número de la prueba, lo que salió en pantalla (copiado tal cual) y, si
hay, las últimas 20 líneas de `llama-server.log` (en la carpeta de datos).

---

## Linux (NaranjOS)

### 1. Los tests y los escáneres

```bash
uv run pytest && uv run ruff check . && uv run bandit -q -r src && uv run pip-audit
```

**Debe pasar:** `375 passed, 1 skipped`, «All checks passed!», bandit sin salida y «No known
vulnerabilities found».

### 2. El asistente arranca y para el servidor solo

En tu `config.toml` añade (con tu ruta real):

```toml
backend = "local"
[servidor]
model_path = "~/.local/share/asistente/models/llm/gemma-4-E4B-it-Q4_K_M.gguf"
```

y quita la línea `base_url` si la tienes. Comprueba que no hay ningún servidor:
`pgrep -a llama-server` no debe mostrar nada. Luego:

```bash
PYTHONPATH=src uv run python -m asistente
```

**Debe pasar:** «Comprobando el modelo local…» y, a los pocos segundos, «Asistente listo». Escribe
`qué hora es` → contesta la hora. Escribe `salir`; después `pgrep -a llama-server` no muestra
nada (lo ha parado).
**Si falla, apunta:** el mensaje de error y `llama-server.log`.

### 3. Reutiliza un servidor que ya estaba en marcha

```bash
bash scripts/arranca-llm.sh
```

En otra terminal, `PYTHONPATH=src uv run python -m asistente`, pregunta algo y escribe `salir`.
**Debe pasar:** contesta y, al salir, el servidor de la primera terminal **sigue** encendido.
Páralo con Ctrl+C.

### 4. Mensaje claro si falta el modelo

Cambia temporalmente `model_path` a una ruta que no exista y arranca el asistente.
**Debe pasar:** «No encuentro el modelo … Revisa [servidor] model_path en config.toml.» y termina
sin quedarse colgado. Deja la ruta como estaba.

### 5. Modo Enter con voz (lo de siempre)

```bash
PYTHONPATH=src uv run python -m asistente --voz
```

**Debe pasar:** avisa una vez de que aún no conoce tu voz. Enter, «¿Qué hora es?» → la dice.
Enter, «Abre Campus» → abre `campus.example` (está en tu lista, no pide confirmación).
**Si falla, apunta:** lo que salió tras «Tú:».

### 6. Sin alta de voz, por voz no hace acciones con efectos

Sigue en `--voz`. Enter, «Abre example punto org». Te pregunta si lo hace; di «sí».
**Debe pasar:** «Para hacer acciones por voz primero tengo que conocer tu voz…» y **no** abre nada.

### 7. Manos libres

```bash
PYTHONPATH=src uv run python -m asistente --escucha
```

**Debe pasar:**
- Sale `[durmiendo] Di «Oye Savia» para hablarme.`
- Di «¿Qué hora es?» sin la palabra → no hace nada.
- Di «Oye Savia, ¿qué hora es?» → `Tú: ¿qué hora es?`, `[pensando]` y la hora en voz alta.
- Di solo «Oye Savia», espera al «¿Sí?» y di «¿Qué tiempo hace en Vigo?» → contesta.
- Cada una de las 8 frases despierta (dila sola y espera el «¿Sí?»): «Oye Savia», «Despierta,
  Savia», «Hey Savia», «Wake up, Savia» y las mismas con «naranjos». Las inglesas pueden tardar
  algo más (segunda pasada). «Fue una decisión sabia», «Savia» y «naranjos» sueltos **no** despiertan.
- Di «Oye Savia, abre example punto org»; cuando pregunte, no contestes. **Debe** decir a los
  ~10 s «No me has contestado; lo cancelo.»
- Repite la petición y contesta «¿y mañana qué hacemos?». **Debe** decir «Cancelado.» sin
  contestar a la pregunta.
- Ctrl+C sale.
- Déjalo 2 minutos en silencio y mira el consumo con `top`: el proceso de Python debe estar casi
  a 0 % de CPU.

**Si falla, apunta:** lo que salió tras «Tú:» (o si no salió nada) y el ruido que había.
Para cambiar la palabra: `[voz] palabra_activacion = "oye zumo"` en `config.toml`.

### 8. Alta de tu voz

```bash
PYTHONPATH=src uv run python -m asistente --alta-voz
```

**Debe pasar:** pregunta antes de descargar el modelo (26 MB, CC BY 4.0); di `s`. Lee las 5 frases
(Enter antes de cada una). Al final muestra «Parecido de cada frase con la huella de las demás: …» y un
«Umbral recomendado». Contesta `s` y dice «Voz guardada en …/voz-dueno.npy».
**Apunta siempre** (funcione o no): los 5 números de parecido y el umbral recomendado.

### 9. Tu voz abre, otra voz no

Pon en `config.toml` el umbral recomendado de la prueba 8 (`[voz] umbral_dueno = …`). Luego
`--voz` (o `--escucha`):

1. Tú: «Abre example punto org» → «sí, confirmo». **Debe** abrir
   `https://example.org`.
2. Otra persona (o un vídeo de YouTube con alguien hablando) pide lo mismo y dice «sí».
   **No debe** abrirlo: «No reconozco tu voz, así que no lo hago.»
3. Tú pides y otra persona dice «sí» → tampoco debe abrirlo.

**Apunta:** cuántas veces de 5 te reconoce a ti en el paso 1, y si alguna vez aceptó a otra
persona. Si te rechaza mucho, prueba con el umbral 0.05 más bajo y dilo.

### 10. Acciones canceladas sin voz

En `--escucha`, pide «Oye Savia, abre example punto org» y contesta «no».
**Debe pasar:** «Cancelado.» (cancelar nunca pide tu voz).

### 11. Web que no existe o navegador cerrado

Cierra Firefox. En modo texto: `abre example.org` → `sí`.
**Debe pasar:** Firefox se abre y la respuesta llega en menos de 2 s («Abierto.»).

---

## Windows 10/11

Sigue el apartado «Windows 10/11» del README para instalar. Todo en PowerShell, en la carpeta del
proyecto, después de `$env:PYTHONPATH = "src"`.

### 12. Instalación y tests

```powershell
uv sync
uv run pytest
```

**Debe pasar:** `375 passed` (algún test más puede salir como `skipped`).
**Si falla, apunta:** el nombre del test que falla y su error.

### 13. Arranque del servidor desde el asistente

Con el `config.toml` del README (rutas de `llama-server.exe` y del `.gguf`):

```powershell
uv run python -m asistente
```

**Debe pasar:** «Comprobando el modelo local…», «Asistente listo»; `qué hora es` contesta; al
`salir`, en el Administrador de tareas ya no aparece `llama-server.exe`. Si el firewall pregunta,
permite solo redes privadas.
**Si falla, apunta:** el mensaje y `%APPDATA%\asistente\llama-server.log`.

### 14. El script PowerShell

Pon `autostart = false` en `[servidor]` y:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\arranca-llm.ps1 -Server C:\llama.cpp\llama-server.exe
```

**Debe pasar:** «Servidor en http://127.0.0.1:8080». En otra ventana, el asistente contesta.
Ejecuta el script otra vez mientras el primero sigue abierto → «El puerto 8080 ya esta en uso».

### 15. Navegador

En modo texto: `abre example.org` → `sí`.
**Debe pasar:** se abre en tu navegador predeterminado y dice «Abierto.».

### 16. Voz en Windows

Repite las pruebas 5, 7, 8 y 9 con `uv run python -m asistente --voz`, `--escucha` y `--alta-voz`.
**Apunta además:** qué micrófono usa (si no es el bueno, `[voz] input_device = "nombre"`).

### 17. Clave de OpenRouter (solo si la usas)

```powershell
uv run keyring set asistente openrouter
```

**Debe pasar:** la guarda en el Administrador de credenciales (la verás en «Credenciales de
Windows»). Con `backend = "openrouter"`, el asistente contesta sin pedirla.
