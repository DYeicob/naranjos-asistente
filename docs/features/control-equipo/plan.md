# Plan: control del equipo con órdenes rápidas
Estado: aprobado (Yeicob aprobó la spec el 2026-12-22 con «spec → plan → construir»)

## Enfoque
- `src/asistente/rapidas.py`: una tabla cerrada de frases completas (normalizadas: minúsculas, sin
  tildes ni signos, sin «por favor») → lista de argumentos fija. Devuelve un texto, un `Pending`
  (apagar y reiniciar) o `None` (la frase va al modelo como hoy).
- `Agent` la consulta **antes** del modelo y después de resolver una confirmación pendiente; lo
  registra en el log como `rapida:<nombre>`. Apagar y reiniciar usan la confirmación y la voz del
  dueño que ya existen.
- `config.toml` gana `[apps]`: `nombre = "firefox.desktop"` (con `gtk-launch`) o
  `nombre = "foot"` (un programa del PATH, sin argumentos). Solo se abre lo que esté ahí.

**Decisiones al construir** (cambian algo de la spec):
- **Solo Linux.** En Windows y macOS, las órdenes con efectos contestan «de momento solo en
  Linux»; la hora y la fecha sí van. Las teclas multimedia y las APIs de Windows no se pueden
  probar aquí.
- **Sin alternar:** «silencio» silencia y «quita el silencio» lo quita, en vez de un
  `toggle` para las dos (así repetirlo no deshace lo anterior). «Pausa» → `playerctl pause`,
  «sigue» → `playerctl play`.
- **Brillo mínimo 5 %:** «brillo al 0» dejaría la pantalla negra.
- **Volumen tope 100 %:** `wpctl set-volume -l 1.0`.

## Tareas
| ID | Tarea | Criterios | Estado |
|---|---|---|---|
| T1 | Tabla de frases → argv, con recorte de niveles y frase completa | CA1, CA2, CA6 | hecha |
| T2 | Ejecutar: programa que falta, error, sin reproductor | CA5 | hecha |
| T3 | `[apps]` en config y «abre <app>» | CA3 | hecha |
| T4 | Agent: antes del modelo, log, apagar/reiniciar con confirmación y voz | CA1, CA4 | hecha |

## Comprobaciones
| Criterio | Cómo |
|---|---|
| CA1 | cada frase → argv exacto con `run` falso; LLM falso que falla si se le llama |
| CA2 | «volumen al 300» → 100 %; «brillo al 0» → 5 % |
| CA3 | «abre firefox» sin `[apps]` → `None` (al modelo) y nada ejecutado |
| CA4 | apagar → `Pending`; sin «sí» no corre; por voz, sin voz del dueño no corre |
| CA5 | `which` devuelve `None` → «Me falta playerctl…», sin traza |
| CA6 | «dime cómo se sube el volumen» → `None` |
| Real | volumen arriba y abajo en este equipo (vuelve al nivel de antes) y `playerctl status` |

## Riesgos
- Que una frase normal coincida con una orden: frase completa y lista cerrada.
- Nada del modelo llega a los argumentos: la tabla solo lee las palabras del usuario.
