# Dependencias directas

Fijadas con hash en `uv.lock`. Solo las que el código importa.

| Paquete | Qué es | Quién lo mantiene | Licencia | Por qué hace falta |
|---|---|---|---|---|
| httpx | Cliente HTTP | Encode | BSD-3 | Hablar con el modelo (llama-server / OpenRouter) y descargar modelos |
| keyring | Acceso al llavero del sistema | jaraco y colaboradores | MIT | Guardar la clave de OpenRouter fuera de los archivos |
| numpy | Cálculo con vectores | Comunidad NumPy | BSD-3 | Audio en memoria y huellas de voz |
| sounddevice | Micrófono y altavoz (sobre PortAudio) | Matthias Geier | MIT | Grabar y reproducir |
| faster-whisper | Reconocimiento de voz (Whisper) | SYSTRAN | MIT | Pasar la voz a texto y detectar la palabra de activación |
| piper-tts | Síntesis de voz | OHF-Voice (Home Assistant) | GPL-3.0+ | Leer las respuestas en voz alta |
| huggingface-hub | Descarga de modelos de Hugging Face | Hugging Face | Apache-2.0 | Bajar Whisper fijado a un commit |
| onnxruntime | Motor para modelos ONNX | Microsoft | MIT | Calcular la huella de voz con WeSpeaker. **Añadida en la fase 4 como directa**; ya venía instalada a través de piper-tts y faster-whisper, así que no entra ningún paquete nuevo. Tiene wheels para Linux x86_64 y Windows |

Herramientas de desarrollo (no se instalan para usar el asistente): pytest, ruff, bandit,
pip-audit.

Sin dependencias de Python nuevas en la fase 3 ni en la parte de Windows.
