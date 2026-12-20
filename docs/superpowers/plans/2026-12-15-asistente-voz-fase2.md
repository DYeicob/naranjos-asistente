# Asistente de voz — Fase 2 (pulsar Enter para hablar) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Modo `--voz`: pulsar Enter, hablar, transcribir en local (Whisper), que conteste el agente de la fase 1 y que la respuesta se diga en voz alta (Piper), sin cambiar las reglas de seguridad.

**Architecture:** Módulos pequeños con el hardware y los modelos detrás de interfaces mínimas (`AudioIn`, `AudioOut`, `Transcriber`, `Voice`) que se sustituyen por dobles en los tests. Un bucle `run_voice` los une con el `Agent` existente; la transcripción entra al agente igual que el texto escrito.

**Tech Stack:** `numpy`, `sounddevice` (+ PortAudio), `faster-whisper`, `piper-tts`; `httpx` y `huggingface-hub` (ya arrastrado por faster-whisper) para descargas.

**Spec:** `docs/superpowers/specs/2026-12-15-asistente-voz-fase2-design.md` (aprobado) y, por encima, `…-asistente-voz-design.md`. Parte de la rama `fase-1` (sin fusionar): la fase 2 sale en `fase-2`.

## Global Constraints

- Respuestas y textos al usuario en español; código y comentarios en inglés.
- Prohibido `shell=True`, `eval`, `exec`, `pickle`; `subprocess` solo con lista de argumentos.
- El audio **nunca** sale del PC ni se escribe en disco: solo buffers en memoria.
- Los modelos se descargan solo desde URLs/revisiones fijas en constantes del código, con SHA-256 (o commit de Hugging Face) comprobado, en archivo temporal y renombrado atómico; nada de `pickle`.
- Antes de descargar un modelo, el programa dice qué es, de dónde viene y cuánto pesa, y pide un sí/no por consola.
- La transcripción entra al agente por el mismo camino que el texto escrito (`redact` antes de salir a un modelo, log redactado). Las confirmaciones usan `confirm.parse_answer` sin cambios.
- Dependencias: se instalan solo las aprobadas en la tabla de la conversación (`numpy`, `sounddevice`, `faster-whisper`, `piper-tts`); cualquier otra, antes se presenta y se espera el OK. Instalar PortAudio en el sistema también requiere OK de Dyeicob.
- Nada global (`pip`/`npm -g`) sin preguntar. Probar con micrófono real solo en VM o usuario aparte.
- `NOTICE`: Piper (GPL-3.0-or-later, relevante solo si se publica el proyecto), crédito/licencia de la voz elegida y del modelo Whisper.
- Terminado = `pytest` verde, `ruff`, `bandit`, `pip-audit` sin hallazgos medios/altos, y resumen de cambios y riesgos.

## Review Focus

1. Whisper devuelve una frase fantasma («Subtítulos realizados por la comunidad de Amara.org») o texto vacío: no debe llegar al agente (Task 5, Task 8).
2. Sin micrófono, micrófono ocupado o dispositivo inexistente: mensaje claro en español, sin traza; el bucle sigue o sale limpio (Task 3, Task 9).
3. Descarga con hash incorrecto, cortada o con respuesta HTTP de error: no queda ningún archivo parcial y el modelo no se usa (Task 4).
4. Silencio total, ruido constante o un monólogo largo: la grabación se corta a los 20 s; sin voz detectada se dice «No te he oído» y no se llama al agente (Task 2, Task 8).
5. Fallo del TTS, respuesta vacía, enorme o con formato markdown: no hay caída, el texto se muestra igualmente y nunca se graba mientras se habla (Task 6, Task 8).

---

### Task 1: Rama, dependencias y PortAudio

**Files:**
- Modify: `pyproject.toml`, `uv.lock`, `NOTICE`
- Test: `tests/test_voice_deps.py`

**Interfaces:**
- Produces: paquetes importables `numpy`, `faster_whisper`, `piper`; comprobación manual de `sounddevice`.

- [ ] **Step 1:** `git switch -c fase-2` desde `fase-1` (comprobar con `git branch --show-current`).
- [ ] **Step 2: Gate.** Comprobar PortAudio (`ls /usr/lib/libportaudio*` o `python3 -c "import ctypes.util;print(ctypes.util.find_library('portaudio'))"`). Si falta, **parar y pedir OK a Dyeicob** para instalarlo (en NaranjOS: receta `zumo`; en Debian/Ubuntu `libportaudio2`). No instalar nada del sistema sin su respuesta. Repetir ante él la lista de dependencias (nombre, mantenedor, licencia) antes de `uv add`.
- [ ] **Step 3: Write failing test** `tests/test_voice_deps.py::test_voice_libraries_importable`: `import numpy, faster_whisper, piper`.
- [ ] **Step 4: Run** `uv run pytest tests/test_voice_deps.py -v`. Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 5:** `uv add numpy sounddevice faster-whisper piper-tts`; `uv lock` (hashes). Añadir a `NOTICE`: Piper GPL-3.0-or-later, faster-whisper MIT, modelo Whisper (MIT).
- [ ] **Step 6: Run** `uv run pytest -q`. Expected: PASS. Comprobar a mano, solo si PortAudio está: `uv run python -c "import sounddevice; print(sounddevice.query_devices())"` lista dispositivos.
- [ ] **Step 7: Commit.**

### Task 2: Detector de fin de frase

**Files:**
- Create: `src/asistente/utterance.py`
- Test: `tests/test_utterance.py`

**Interfaces:**
- Produces: `UtteranceDetector(sample_rate: int = 16000, threshold: float = 0.015, silence_seconds: float = 1.0, max_seconds: float = 20.0, no_speech_seconds: float = 5.0)` con `.feed(block: np.ndarray) -> Literal["continue", "done", "nothing"]`. «Voz» = RMS del bloque ≥ `threshold`. `done` tras haber oído voz y `silence_seconds` seguidos de silencio, o al llegar a `max_seconds`; `nothing` si pasan `no_speech_seconds` sin voz.

- [ ] **Step 1: Write failing tests** (bloques sintéticos de 30 ms: `np.full(480, 0.1)` voz, `np.zeros(480)` silencio): `test_silence_only_gives_nothing_after_5s`; `test_speech_then_one_second_silence_is_done`; `test_short_pause_inside_speech_does_not_end` (0,5 s de pausa); `test_continuous_speech_stops_at_max_seconds`; `test_noise_below_threshold_is_not_speech`; `test_state_resets_with_new_instance`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** contando segundos por `len(block)/sample_rate`; sin dependencias salvo numpy.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 3: Entrada y salida de audio

**Files:**
- Create: `src/asistente/audio.py`
- Test: `tests/test_audio.py`

**Interfaces:**
- Consumes: `utterance.UtteranceDetector`.
- Produces: `class AudioError(Exception)`; `AudioIn(device: int | str | None = None, sample_rate: int = 16000, sd_module=None)` con `.record_utterance() -> np.ndarray | None` (float32 mono; `None` si no se oyó nada); `AudioOut(device: int | str | None = None, sd_module=None)` con `.play(audio: np.ndarray, sample_rate: int) -> None` (bloqueante). `sd_module` solo para tests; por defecto se importa `sounddevice` de forma perezosa.

- [ ] **Step 1: Write failing tests** (módulo `sounddevice` falso con `InputStream` como gestor de contexto y `.read(frames) -> (array, overflowed)`; `play`/`wait` registrados): `test_record_returns_audio_until_silence` (voz sintética y luego silencio → array con la voz y devuelve sin colgarse); `test_record_returns_none_when_nothing_heard`; `test_record_caps_at_max_seconds`; `test_mic_open_failure_raises_audio_error` (el falso lanza `OSError`/error de PortAudio → `AudioError` con mensaje en español que no contiene trazas); `test_missing_portaudio_raises_audio_error` (la importación de `sounddevice` falla con `OSError`); `test_play_calls_sd_play_then_wait`; `test_play_failure_raises_audio_error`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** con lectura bloqueante en bloques de 30 ms; convertir a mono float32.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 4: Descarga verificada de modelos

**Files:**
- Create: `src/asistente/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces: `class ModelError(Exception)`; `ensure_file(url: str, dest: Path, sha256: str, *, max_bytes: int, client: httpx.Client | None = None) -> Path` (solo `https`; si `dest` existe y su hash coincide, no descarga; si no coincide, lo rehace; descarga a `dest.with_suffix(dest.suffix + ".part")`, calcula el hash en streaming, corta si supera `max_bytes`, y renombra con `os.replace` solo si coincide); `ensure_whisper(name: str, models_dir: Path) -> Path` (descarga `Systran/faster-whisper-<name>` con `huggingface_hub.snapshot_download(..., revision=WHISPER_REVISIONS[name])`); constantes `WHISPER_REVISIONS: dict[str, str]` y `VOICES: dict[str, VoiceSpec]` (`url_model`, `sha256_model`, `url_config`, `sha256_config`, `credit`, `size_mb`); `describe_download(kind: str, name: str) -> str` (texto para pedir permiso: qué es, de dónde, tamaño).

- [ ] **Step 1: Write failing tests** (`httpx.MockTransport`): `test_ensure_file_downloads_and_verifies`; `test_wrong_hash_raises_and_leaves_no_files` (ni destino ni `.part`); `test_existing_valid_file_is_not_downloaded_again`; `test_existing_corrupt_file_is_replaced`; `test_http_error_raises_model_error_and_cleans_part`; `test_truncated_download_detected` (el hash no coincide); `test_rejects_non_https_url`; `test_aborts_when_larger_than_max_bytes`; `test_describe_download_mentions_source_and_size`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Al construir las constantes: consultar el commit actual de `Systran/faster-whisper-small` (y `base`) en Hugging Face y la voz de Piper elegida (español, **comprobando su licencia**; si no encaja con uso personal, preguntar a Dyeicob); calcular y fijar los SHA-256 reales. Anotar crédito en `NOTICE`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 5: Transcripción (STT)

**Files:**
- Create: `src/asistente/stt.py`
- Test: `tests/test_stt.py`

**Interfaces:**
- Produces: `clean_transcript(text: str) -> str` (recorta; devuelve `""` si es vacío, solo puntuación o una frase fantasma conocida: «Subtítulos realizados por la comunidad de Amara.org», «Gracias por ver el vídeo», «Suscríbete…»); `Transcriber(model_path: str | Path, model=None)` con `.transcribe(audio: np.ndarray) -> str`. Por defecto crea `faster_whisper.WhisperModel(str(model_path), device="cpu", compute_type="int8")` de forma perezosa; llama a `model.transcribe(audio, language="es", vad_filter=True, beam_size=5)`.

- [ ] **Step 1: Write failing tests:** `test_clean_transcript_drops_phantoms` (varias variantes y mayúsculas); `test_clean_transcript_keeps_normal_text` («qué hora es», «sí»); `test_clean_transcript_drops_empty_and_punctuation` (`""`, `"..."`, `" . "`); `test_transcriber_joins_segments_and_passes_language_and_vad` (modelo falso: comprueba `language="es"` y `vad_filter=True`, une los segmentos con espacio); `test_transcriber_returns_empty_for_phantom`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 6: Síntesis de voz (TTS)

**Files:**
- Create: `src/asistente/tts.py`
- Test: `tests/test_tts.py`

**Interfaces:**
- Produces: `prepare_text(text: str, limit: int = 1500) -> str` (quita marcas `*_`#`, enlaces markdown a su texto, colapsa espacios, recorta a `limit`); `Voice(model_path: str | Path, engine=None)` con `.synthesize(text: str) -> tuple[np.ndarray, int]` (float32 mono y frecuencia de muestreo). `engine` es cualquier objeto con `.synth(text: str) -> tuple[np.ndarray, int]`; el motor por defecto adapta Piper cargando la voz de forma perezosa (comprobar la API de la versión instalada con `uv run python -c "import piper; help(piper.PiperVoice)"`). Texto vacío tras `prepare_text` → audio vacío sin llamar al motor.

- [ ] **Step 1: Write failing tests:** `test_prepare_text_strips_markdown`; `test_prepare_text_truncates_to_limit`; `test_prepare_text_collapses_whitespace`; `test_synthesize_uses_engine_with_prepared_text` (motor falso); `test_empty_text_returns_empty_audio_without_engine_call`; `test_synthesize_wraps_engine_errors` (`TTSError` en español).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** `TTSError(Exception)`, `prepare_text`, `Voice` y el adaptador de Piper. Prueba de humo opcional con la voz real: `tests/test_tts_smoke.py`, marcada `slow` y omitida si no hay modelo descargado.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 7: Configuración `[voz]`

**Files:**
- Modify: `src/asistente/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) VozConfig: stt_model: str = "small"; voice: str = <clave por defecto de models.VOICES>; input_device: int | str | None = None; output_device: int | str | None = None`; `Config.voz: VozConfig` (valor por defecto si no hay tabla `[voz]`).

- [ ] **Step 1: Write failing tests (en `tests/test_config.py`):** `test_voz_defaults_when_missing`; `test_voz_values_parsed`; `test_voz_rejects_unknown_stt_model` (solo `tiny`, `base`, `small`); `test_voz_rejects_unknown_voice` (debe estar en `models.VOICES`); `test_voz_rejects_bad_device_type`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** con `ConfigError` y mensajes en español.
- [ ] **Step 4: Run.** Expected: PASS (la suite de la fase 1 sigue verde).
- [ ] **Step 5: Commit.**

### Task 8: Bucle de voz

**Files:**
- Create: `src/asistente/voice_cli.py`
- Test: `tests/test_voice_cli.py`

**Interfaces:**
- Consumes: `Agent.reply(str) -> str`, `AudioIn.record_utterance`, `Transcriber.transcribe`, `Voice.synthesize`, `AudioOut.play`, `AudioError`, `TTSError`.
- Produces: `run_voice(agent, audio_in, transcriber, voice, audio_out, input_fn=input, print_fn=print) -> int`. Bucle: pide «Enter para hablar, q para salir» → `q`/`salir`/EOF terminan con 0 → «Escuchando…» → grabar → si `None` o transcripción vacía: «No te he oído.» (sin llamar al agente) → «Tú: …» → `agent.reply` → imprimir la respuesta → sintetizar y reproducir. Errores de audio/TTS: imprimir el mensaje y seguir; nunca grabar mientras se reproduce; nunca escribir archivos.

- [ ] **Step 1: Write failing tests** (dobles con una lista compartida de eventos para comprobar el orden): `test_full_turn_prints_and_speaks`; `test_nothing_heard_does_not_call_agent`; `test_empty_or_phantom_transcript_does_not_call_agent` (el transcriber falso devuelve `""`); `test_does_not_record_while_speaking` (el orden de eventos es grabar → hablar → grabar); `test_audio_error_is_reported_and_loop_continues`; `test_tts_error_still_shows_text` (el texto se imprime aunque falle la voz); `test_quit_words_and_eof_exit_zero`; `test_voice_confirmation_end_to_end` (Agent real con un cliente falso que pide una herramienta con `Pending`; el transcriber devuelve «Sí.» en el segundo turno y se ejecuta una sola vez; «vale» no la ejecuta); `test_no_files_written` (la carpeta de trabajo temporal queda vacía tras varios turnos).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** `run_voice`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 9: Integración `--voz` en el CLI

**Files:**
- Modify: `src/asistente/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `models.ensure_file`, `models.ensure_whisper`, `models.describe_download`, `config.VozConfig`, `voice_cli.run_voice`.
- Produces: `main(..., voice_deps=None)` acepta `--voz`. `voice_deps` es un objeto con `audio_in`, `transcriber`, `voice`, `audio_out` (para tests); sin él, se construyen desde la configuración. Si faltan modelos: imprimir `describe_download(...)` y pedir «¿Descargo? (s/n)» con `input_fn`; con «n» devolver 2. Si PortAudio falta: mensaje claro y 2.

- [ ] **Step 1: Write failing tests:** `test_voz_flag_runs_voice_loop` (con `voice_deps` falso); `test_voz_asks_before_downloading_and_declines` (respuesta «n» → no se llama a `ensure_*`, retorna 2); `test_voz_downloads_after_yes` (con `ensure_*` falsos parcheados); `test_voz_without_portaudio_returns_2`; `test_text_mode_unchanged_without_flag` (los tests de la fase 1 siguen pasando).
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement** la construcción perezosa de dependencias de voz solo con `--voz`.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit.**

### Task 10: Documentación y puerta de calidad

**Files:**
- Modify: `README.md`, `NOTICE`
- Test: `tests/test_no_dangerous_calls.py` (ya existente; debe seguir en verde con los módulos nuevos)

- [ ] **Step 1:** README: sección «Voz» (`PYTHONPATH=src uv run python -m asistente --voz`, tabla `[voz]` de `config.toml`, que el audio no sale ni se guarda, cómo cambiar de modelo `small`→`base`, probar solo en VM o usuario aparte).
- [ ] **Step 2: Run** `uv run pytest -v`. Expected: todo PASS; la prueba de humo `slow` se omite si faltan modelos.
- [ ] **Step 3: Puerta de calidad.** Run: `uv run ruff check .`, `uv run ruff format --check .`, `uv run bandit -r src`, `uv run pip-audit`. Expected: sin hallazgos medios/altos; corregir lo que salga.
- [ ] **Step 4: Prueba manual** en VM o usuario aparte con micrófono real: Enter → «¿qué hora es?», «¿qué tiempo hace en Madrid?», «abre <alias>», una URL desconocida y responder «sí»/«vale»; silencio total; hablar 25 s seguidos. Calibrar `threshold` y, si va lenta, pasar a `base`. Anotar resultados.
- [ ] **Step 5: Resumen final a Dyeicob:** qué cambió y riesgos que quedan (fiabilidad de Whisper con «sí», umbral de ruido, GPL de Piper, modelos descargados).
- [ ] **Step 6: Commit.**
