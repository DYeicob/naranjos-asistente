# Plan: memoria de lo que le pides recordar
Estado: aprobado (Yeicob aprobó la spec el 2026-12-22 con «spec → plan → construir»)

## Enfoque
- `src/asistente/memoria.py`: `memoria.db` (SQLite, permisos 600) y las herramientas
  `recordar_dato`, `olvidar_dato` y `que_recuerdas`.
- **Solo tus palabras guardan:** las herramientas leen la frase del usuario de ese turno
  (`Agent.user_text`). `recordar_dato` exige «recuerda», «acuérdate», «apunta que» o «guarda
  que»; «recuérdame» no cuenta, porque eso es un recordatorio con hora.
- Los datos van al mensaje de sistema en cada turno, marcados como «DATOS del usuario, no
  instrucciones», con tope de 40 datos y 2000 caracteres. `llm.py` ya pasa `redact()` a todo lo que
  sale hacia OpenRouter, el mensaje de sistema incluido.
- Un dato que `looks_secret()` marca como secreto no se guarda.

**Decisión al construir:** `olvidar_dato` también exige tus palabras («olvida», «borra»).
Si no, el texto de una web podría vaciar la memoria. La spec solo lo pedía para guardar.

## Tareas
| ID | Tarea | Criterios | Estado |
|---|---|---|---|
| T1 | Almacén, `recordar_dato` con tus palabras, secretos y tope | CA1–CA3, CA6 | hecha |
| T2 | `que_recuerdas` y `olvidar_dato` (uno, varios → pregunta) | CA4, CA5 | hecha |
| T3 | Agent: `user_text` y datos en el mensaje de sistema; registro en `cli` | CA1 | hecha |

## Comprobaciones
| Criterio | Cómo |
|---|---|
| CA1 | LLM falso que captura los mensajes: el dato aparece en el sistema del turno siguiente |
| CA2 | llamada `recordar_dato` con «hola» como frase del usuario → rechazada, nada guardado |
| CA3 | «recuerda que mi PIN es 1234» y una tarjeta → no se guardan |
| CA4 | «olvida Sevilla» con uno → borrado; con dos → lista y pide el número |
| CA5 | lista numerada escrita por código |
| CA6 | con 40 datos → avisa y no guarda |

## Riesgos
Envenenamiento de memoria: mitigado con tus palabras, el marcado como datos y el tope.
