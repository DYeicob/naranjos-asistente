# Spec: recordatorios y alarmas
Estado: **aprobada** (Yeicob, 2026-12-22). Cambio al construir: Windows avisa solo con Savia abierta, como macOS (ver plan).

## Objetivo
Decir «recuérdame llamar a mamá a las 18:00» o «avísame dentro de 20 minutos» y recibir el aviso a esa
hora, **aunque el asistente esté cerrado**. Inspirado en los recordatorios de OpenUltron (fila 1 de
`COMPARATIVA.md`), pero sin hilo propio: el aviso lo programa el sistema.

## Alcance
- Tres herramientas: `recordar` (texto + hora absoluta `HH:MM` o `AAAA-MM-DD HH:MM`, o `en_minutos`),
  `recordatorios` (lista los pendientes) y `cancelar_recordatorio` (por número de la lista).
- Se guardan en `recordatorios.db` (SQLite) en la carpeta de datos.
- **Linux:** se programa con `systemd-run --user --on-calendar=… --unit=asistente-rec-<id>
  notify-send "Asistente" "<texto>"` (lista de argumentos, sin shell). En NaranjOS el aviso sale por mako.
- **Windows:** `schtasks /Create /SC ONCE …` con un aviso de PowerShell. **macOS:** fuera de alcance
  en esta versión (se guarda y se avisa si el asistente está abierto).
- La respuesta repite qué y cuándo lo entendió («Te aviso hoy a las 18:00: llamar a mamá»), escrita por
  código, no por el modelo.

## Fuera de alcance
Repetición (cada día, cada lunes), sincronizar con calendarios, sonido de alarma, avisar por el móvil.

## Criterios de aceptación
- CA1: `recordar(texto, en_minutos=20)` guarda una fila y lanza `systemd-run` con la hora correcta
  (probado con un `run` falso que captura la lista de argumentos).
- CA2: una hora pasada («a las 8:00» cuando son las 9:00) se entiende como mañana y se dice así.
- CA3: el texto del recordatorio nunca forma parte de una orden de shell; con comillas, `;` o `$(…)`
  se pasa tal cual como un único argumento.
- CA4: `cancelar_recordatorio` para la unidad (`systemctl --user stop …`) y borra la fila.
- CA5: sin `systemd-run` (o en macOS) responde «lo apunto, pero solo te avisaré si estoy abierto».
- CA6: no pide confirmación al crear (no tiene efectos fuera del usuario); sí al cancelar todos.

## Casos límite
Texto vacío; más de 500 caracteres (se recorta); fecha inválida; zona horaria (se usa la local);
`systemd --user` sin sesión (greetd sí la da); el texto puede contener secretos → `redact()` antes de
guardar en el log de acciones.

## Riesgos
Bajo. Un texto inyectado (de una web) podría crear un recordatorio: molesto, no peligroso. Se puede
exigir, como en OpenUltron, que la petición venga de las palabras del usuario.

## Dependencias nuevas
Ninguna (stdlib + `systemd-run`, `notify-send`, `schtasks`).
