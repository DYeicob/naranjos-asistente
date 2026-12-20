# Asistente de voz — Fase 2 (pulsar Enter para hablar) — diseño

Fecha: 2026-12-15 · Estado: pendiente de aprobación · Amplía: `2026-12-15-asistente-voz-design.md` (fase 2 de 4)

## Intención
Poder hablar con el asistente de la fase 1 y oír su respuesta, sin cambiar sus reglas de seguridad. Se pulsa Enter, se habla, el programa detecta el silencio, transcribe, el agente contesta y la respuesta se dice en voz alta. Todo el audio se queda en el PC.

## Objetivos
- Mismo comportamiento en Windows y Linux (Wayland/PipeWire incluidos).
- STT y TTS locales; ningún audio sale del equipo ni se escribe en disco.
- Las confirmaciones por voz usan exactamente la misma regla cerrada de la fase 1 (`parse_answer`).
- Hardware y modelos detrás de interfaces pequeñas, para probar todo lo demás con dobles.

## No objetivos
Palabra de activación (fase 3), voz del dueño (fase 4), tecla global del escritorio, interrumpir al asistente mientras habla, TTS en streaming, GPU, varios idiomas.

## Antiobjetivos
- Que una transcripción alucinada («Subtítulos por…») llegue al agente como si fuera una orden.
- Que el asistente se oiga a sí mismo y se conteste.
- Que un modelo descargado no se haya verificado.
- Que una grabación larga o un micrófono bloqueado cuelgue el programa.

## Enfoques considerados
- **A. Enter para hablar + Whisper `small` + Piper — elegido por Dyeicob.**
- B. Igual con la voz del sistema (SAPI/espeak-ng): evita la GPL, suena robótica.
- C. Tecla global del escritorio: más cómoda, pero añade un canal local y no es igual en Windows; se aplaza a la fase 3.

## Diseño
Módulos nuevos en `src/asistente/`:
- `audio`: `AudioIn.record_utterance() -> np.ndarray` (float32, mono, 16 kHz) y `AudioOut.play(audio, sample_rate)`, con `sounddevice`. El final de la frase lo decide una clase pura, `UtteranceDetector` (energía por bloque, silencio de ~1 s tras haber oído voz, máximo 20 s, y «no se oyó nada» si no hay voz en ~5 s). Los umbrales se calibran con el micrófono real.
- `stt`: `Transcriber(model_path).transcribe(audio) -> str` con `faster-whisper` (modelo `small`, español, CPU `int8`, filtro de voz activado). Descarta transcripciones vacías o que coincidan con una lista corta de frases fantasma conocidas de Whisper en español.
- `tts`: `Voice(model_path).synthesize(text) -> tuple[np.ndarray, int]` con Piper. El texto se limita a 1500 caracteres y se quitan marcas de formato antes de sintetizar.
- `models`: descarga de modelos (Whisper y voz de Piper) a `data_dir()/models`, desde URLs/revisiones fijas, con SHA-256 o commit fijado, escritura en archivo temporal y renombrado atómico. Si no coincide, se borra y se avisa. Ningún formato de modelo usa `pickle`.
- `voice_cli`: modo `--voz`. Bucle: «Enter para hablar, q para salir» → «Escuchando…» → grabar → transcribir → mostrar «Tú: …» → `agent.reply` → mostrar y decir la respuesta. Mientras habla no escucha. Sin voz detectada o transcripción descartada: «No te he oído» y no se llama al agente.
- `config.toml` gana una tabla opcional `[voz]` (`stt_model`, `voice`, `input_device`, `output_device`).
- `NOTICE` recoge Piper (GPL-3.0-or-later; solo importa si el proyecto se publica) y la licencia/crédito de la voz elegida.

Seguridad: la transcripción entra al agente por el mismo camino que el texto escrito, así que sigue pasando por `redact` antes de salir a un modelo y por el log redactado. Las acciones con efectos siguen necesitando un «sí» exacto; la frase de confirmación la escribe el código y también se muestra en pantalla, no solo se dice.

## Pruebas
Unitarias con dobles (sin micrófono, altavoces ni modelos): detector de silencio con bloques sintéticos, filtro de alucinaciones, verificación de hash y descarga fallida, bucle de `voice_cli` con `AudioIn`/`Transcriber`/`Voice` falsos, confirmación por voz de extremo a extremo con falsos. Una prueba de humo con los modelos reales, marcada y omitida si no están descargados. Prueba manual en VM o usuario aparte con micrófono real.

## Mis decisiones por defecto (corrígelas si no te valen)
- Python 3.11+; `numpy` como dependencia directa.
- Whisper `small`; si en la prueba real va lento o falla, se baja a `base`.
- La voz de Piper se elige al construir, entre las españolas disponibles, comprobando antes su licencia; si alguna condición no encaja con uso personal, te pregunto.
- PortAudio en Linux: te pido OK antes de instalar nada en el sistema (en NaranjOS sería una receta de `zumo`).

## Se deja al constructor
Valores exactos de umbral y duración del detector, commit exacto del modelo de Whisper, URL y hash de la voz de Piper, nombres internos.
