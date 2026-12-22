# Plan: recordatorios
Estado: aprobado (Yeicob aprobó la spec el 2026-12-22 con «spec → plan → construir»)

## Enfoque
- `src/asistente/tools/recordatorios.py`: almacén SQLite (`recordatorios.db`), programador de
  systemd y tres herramientas (`recordar`, `recordatorios`, `cancelar_recordatorio`).
- **Linux con systemd de usuario:**
  `systemd-run --user --unit=savia-recordatorio-<id> --on-calendar=<fecha> --expand-environment=no
  --timer-property=AccuracySec=1s --collect --quiet -- notify-send --app-name=Savia -- Savia <texto>`.
  Comprobado el 2026-12-22: con `--expand-environment=no`, `$HOME`, `${USER}`, `%n`, `$(…)` y
  las comillas llegan tal cual; `notify-send -- … --help` muestra el texto y no la ayuda.
- Los temporizadores transitorios se pierden al reiniciar: al abrir Savia se vuelven a programar
  los que sigan en el futuro y no estén cargados.
- **Sin systemd (Windows, macOS u otro Linux):** se guardan y Savia los avisa por pantalla
  mientras esté abierta (comprueba cada 15 s).
- La hora la interpreta el código: `HH:MM` (si ya pasó, mañana), `AAAA-MM-DD HH:MM` o
  `en_minutos`. La respuesta la escribe el código.

**Descartado:** `schtasks` en Windows (decisión al construir). Su `/TR` es una línea de órdenes y
`/SD` depende del idioma del sistema; además no hay Windows aquí para probarlo. Queda para cuando
se pueda probar en una VM.

## Tareas
| ID | Tarea | Criterios | Estado |
|---|---|---|---|
| T1 | Hora: `HH:MM`, fecha completa, minutos, hora pasada → mañana, inválida | CA2 | hecha |
| T2 | Almacén + `recordar` con systemd (argumentos exactos) y sin él | CA1, CA3, CA5 | hecha |
| T3 | `recordatorios` y `cancelar_recordatorio` (uno, o todos con confirmación) | CA4, CA6 | hecha |
| T4 | Reprogramar al abrir y avisador en la sesión; registro en `cli` | CA5 | hecha |

## Comprobaciones
| Criterio | Cómo |
|---|---|
| CA1 | `run` falso captura la lista de argumentos de `systemd-run` |
| CA2 | `now` fijo a las 9:00; «8:00» → mañana, y la respuesta lo dice |
| CA3 | texto con comillas, `;`, `$(…)`, `--help` es un único argumento tras `--` |
| CA4 | `systemctl --user stop savia-recordatorio-<id>.timer` y la fila desaparece |
| CA5 | sin `systemd-run`: «solo te avisaré si estoy abierta»; el avisador lo imprime a su hora |
| CA6 | crear no pide confirmación; cancelar todos devuelve un `Pending` |
| Real | una unidad de prueba en este equipo que escribe un fichero en vez de avisar |

## Riesgos
- `systemd --user` sin sesión: se cae al avisador en la sesión.
- Un texto inyectado (una web) crea un recordatorio: molesto, no peligroso (spec).
