# Asistente de voz personal — diseño

Fecha: 2026-12-15 · Estado: pendiente de aprobación · Arquitectura elegida: **A** (un proceso, por capas, sin servidor)

## Intención
Un asistente de voz para uso propio de Dyeicob, en Windows y Linux (Debian, Ubuntu, derivadas de Arch como NaranjOS con Hyprland/Wayland/PipeWire). Se escribe desde cero. `../ref-openultron` (Apache-2.0) es solo lectura: se reutilizan ideas, no código.
**Por qué:** tener un asistente que se entienda y se revise entero, con poca superficie de ataque y sin que nada con efectos ocurra sin confirmación.

## Objetivos
- Núcleo útil por texto primero; la voz se enchufa después, capa a capa.
- Poco código y pocas dependencias, todas justificadas, fijadas y con hashes (`uv lock`).
- Local por defecto: el audio nunca sale del PC; a la nube solo sale texto ya pasado por `redact()`.
- Multiplataforma sin código propio de Windows en el núcleo.

## No objetivos
- Servidor HTTP, HUD, interfaz web o bandeja (no hoy).
- Control de escritorio, correo, borrar/mover archivos, apagar: llegan más tarde, cada uno con confirmación.
- Copiar módulos de OpenUltron.

## Antiobjetivos (fracaso aunque funcione)
- Que algo con efectos se ejecute por orden del modelo, de una web o de un archivo sin un «sí» explícito.
- Que una clave, OTP o tarjeta salga a un modelo en la nube o quede en el log.
- Que la voz del dueño se use como sustituto de la confirmación.

## Restricciones (de CLAUDE.md)
Sin `shell=True`/`eval`/`exec`/`pickle`; `subprocess` solo con lista; claves en `keyring`; `redact()` antes de cualquier salida a la nube; llamadas directas con `httpx` (OpenRouter u Ollama), sin routers de terceros; `ruff`, `bandit` y `pip-audit` antes de dar algo por terminado; log de cada acción de herramienta con secretos redactados; probar en VM o usuario aparte con claves desechables; nada global sin preguntar; crédito de WeSpeaker (CC BY 4.0) en `NOTICE` si se usa.

## Enfoques considerados
- **A. Un proceso por capas, sin servidor — elegido.** Mínima superficie, poco código.
- B. Daemon + servidor 127.0.0.1 con clientes: más superficie (Origin/Host, token) para un HUD que hoy no existe.
- C. Solo texto/CLI sin plan de voz: es la fase 1 de A, no un enfoque aparte.

## Diseño
Módulos pequeños, cada uno con una sola responsabilidad:
- `redact`: oculta claves, tokens, claves privadas, JWT, etiquetas (`contraseña`, `clave`, `PIN`…, también en inglés), OTP/códigos de verificación, tarjetas (con Luhn), IBAN, y los valores de secretos guardados en `keyring`. Con pruebas de lo que oculta y de lo que **no** debe tocar.
- `log`: SQLite local; cada llamada a herramienta (nombre, argumentos, resultado) pasa por `redact` antes de escribirse.
- `llm`: cliente `httpx` con tool-calling a Ollama (por defecto) u OpenRouter. Todo mensaje saliente a la nube, incluido lo que dices tú, pasa por `redact`.
- `agent`: bucle con máximo de rondas. Resultados de herramientas marcados como datos no confiables. Sin herramienta «descargar cualquier URL». Sin interpretar llamadas escritas como texto.
- `tools`: registro explícito; cada herramienta declara si tiene efectos. Fase 1: `hora` (local), `tiempo` (Open-Meteo, proveedor fijo), `abrir_web` (lista de nombres editable; cualquier otra URL https pide confirmación).
- `confirm`: las acciones con efectos se **preparan** y el código las anuncia leyendo los datos reales (no el texto del modelo). Solo se ejecutan si la respuesta inmediata es un sí claro y exacto en español («sí», «vale, envíalo»…); «vale» a secas y frases con condiciones («sí, pero cambia…») no valen. Cualquier otra cosa descarta la acción.
- Voz (fases 2–4): `audio` con `sounddevice`; `stt` con `faster-whisper` multilingüe; `tts` con Piper local (respaldo: voz del sistema); `wake`; `voice_id`.

## Fases
1. Núcleo por texto: `redact`, `log`, `llm`, `agent`, `confirm`, herramientas inofensivas, CLI.
2. STT y TTS con pulsar-para-hablar (atajo del escritorio o tecla).
3. Palabra de activación local.
4. Voz del dueño: solo como filtro, falla **cerrado** si ya hay huella y el modelo falla, nunca autoriza acciones.

## Mis decisiones por defecto (corrígelas si no te valen)
- Idioma: español para órdenes, STT, TTS y confirmaciones.
- LLM por defecto: Ollama local; OpenRouter después, con claves desechables y solo con `redact`.
- Nombre/palabra de activación: provisional «asistente»; se fija en la fase 3.
- Python con `uv`, venv del proyecto; estructura `src/` con paquete propio.
- Tests con `pytest`; objetivo de «terminado» según CLAUDE.md.

## Se deja al constructor
Nombres internos, estructura de carpetas exacta, modelo concreto de Ollama, voz de Piper y umbrales de audio (se calibran en la fase 2–4). Antes de añadir cada dependencia se te presenta qué es, quién la mantiene y por qué hace falta.
