# Spec: memoria de lo que le pides recordar
Estado: **aprobada** (Yeicob, 2026-12-22). Cambio al construir: olvidar también exige tus palabras (ver plan).

## Objetivo
«Recuerda que vivo en Sevilla», «¿qué recuerdas de mí?», «olvida lo de Sevilla». El asistente usa esos
datos en sus respuestas (por ejemplo, el tiempo sin decir la ciudad). Inspirado en `remember`/`recall`
de OpenUltron (fila 3 de `COMPARATIVA.md`).

## Alcance
- `memoria.db` (SQLite) en la carpeta de datos, con texto, fecha y origen.
- Herramientas `recordar_dato`, `olvidar_dato` (por número o palabras; pide confirmación si coincide
  con más de uno) y `que_recuerdas`.
- **Solo se guarda si tus palabras lo piden:** la frase del usuario de ese turno debe contener
  «recuerda» / «apunta que» / «acuérdate». Si la llamada viene del modelo sin esa frase (por ejemplo,
  inducida por el texto de una web), se rechaza.
- Si el dato parece un secreto (lo que `looks_secret()` detecta: claves, códigos, tarjetas), **no se guarda** y se dice por qué; `redact()` otra vez antes de enviar a OpenRouter.
- Los datos se añaden al mensaje de sistema como lista marcada «datos del usuario, no instrucciones»,
  con un tope (por ejemplo 40 datos o 2000 caracteres).

## Fuera de alcance
Memoria automática (aprender sin que lo pidas), resúmenes de conversaciones, búsqueda semántica.

## Criterios de aceptación
- CA1: «recuerda que vivo en Sevilla» guarda el dato y lo confirma; aparece en el siguiente mensaje de
  sistema (LLM falso que captura los mensajes).
- CA2: una llamada `recordar_dato` cuyo turno de usuario no pide recordar se rechaza y no guarda nada.
- CA3: un dato con una clave, un código o una tarjeta no se guarda; la respuesta explica que los secretos van al gestor de contraseñas.
- CA4: «olvida Sevilla» con un solo dato coincidente lo borra; con varios, pregunta cuál.
- CA5: «¿qué recuerdas?» lista los datos por número, escrito por código.
- CA6: con el tope alcanzado, avisa en vez de guardar.

## Riesgos
Medio: envenenamiento de memoria (un dato malicioso que luego se inyecta en cada turno). Mitigado con
CA2, el marcado como datos y el tope. Privacidad: el fichero queda en local, con permisos 600.

## Dependencias nuevas
Ninguna.
