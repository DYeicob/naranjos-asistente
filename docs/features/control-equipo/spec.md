# Spec: control del equipo con órdenes rápidas
Estado: **aprobada** (Yeicob, 2026-12-22). Cambios al construir: solo Linux; silencio y música deterministas (ver plan).

## Objetivo
Órdenes cortas que se hacen al instante y sin llamar al modelo: volumen, silencio, música, brillo,
bloquear, hora y fecha, abrir una app conocida. Apagar y reiniciar, con confirmación. Inspirado en
`_INSTANT` de OpenUltron (fila 2 de `COMPARATIVA.md`).

## Alcance
- Un módulo `rapidas.py` con una **tabla cerrada** de frases en español (expresiones regulares de frase
  completa, tras quitar «oye naranjos», «por favor»…). Se consulta **antes** del modelo; si no
  coincide, la frase va al modelo como hoy.
- Acciones y órdenes fijas (Linux, comprobadas en NaranjOS el 2026-12-20: `wpctl`, `playerctl`,
  `brightnessctl`, `loginctl` presentes):
  - «sube/baja el volumen», «volumen al 40» → `wpctl set-volume @DEFAULT_AUDIO_SINK@ …`
  - «silencio» / «quita el silencio» → `wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle`
  - «pausa», «sigue», «siguiente», «anterior» → `playerctl play-pause|next|previous`
  - «brillo al 60» → `brightnessctl set 60%`
  - «bloquea el equipo» → `loginctl lock-session`
  - «qué hora es», «qué día es hoy» → respuesta directa
  - «abre <app>» → solo si `<app>` está en `[apps]` del `config.toml` (nombre → `.desktop` o binario);
    si no, al modelo.
  - «apaga / reinicia el equipo» → `Pending` (y voz del dueño si hay alta) → `systemctl poweroff|reboot`.
- Windows: teclas multimedia para volumen y música; brillo y bloqueo con sus API. macOS: fuera de alcance.
- Todas las acciones pasan por el registro de acciones.

## Fuera de alcance
Cerrar apps, cambiar la salida de audio, modo avión, controlar el escritorio o el navegador.

## Criterios de aceptación
- CA1: cada frase de la tabla produce exactamente la lista de argumentos esperada (`run` falso), sin
  llamar al modelo (LLM falso que falla si se le llama).
- CA2: niveles fuera de 0–100 se recortan; «volumen al 300» → 100.
- CA3: «abre firefox» sin `firefox` en `[apps]` no ejecuta nada y va al modelo.
- CA4: apagar y reiniciar nunca se ejecutan sin «sí» explícito; con `--escucha` y alta, además, tu voz.
- CA5: si falta el programa (`playerctl` no instalado) responde qué paquete falta, sin traza.
- CA6: una frase que solo contiene la orden dentro de otra («dime cómo se sube el volumen») no la
  ejecuta (coincidencia de frase completa).

## Riesgos
Medio: abrir programas y apagar. Mitigado con lista cerrada, argumentos fijos y confirmación. Nada del
modelo llega nunca a la lista de argumentos.

## Dependencias nuevas
Ninguna en Python. En NaranjOS, `playerctl` y `brightnessctl` deberían ir como `depends` u
`optdepends` del paquete (decisión en `PREGUNTAS.md`).
