-- SPDX-License-Identifier: GPL-3.0-or-later
-- NaranjOS · Savia, el asistente de voz (paquete naranjos-asistente)
-- /usr/share/naranjos/hypr/asistente.lua: lo carga la configuración base con pcall(dofile, ...),
-- así que si el paquete no está instalado no pasa nada. No lo edites: se actualiza con el paquete.
-- Super + A abre el asistente en modo texto (no usa el micrófono). Manos libres, a mano:
--   naranjos-asistente --escucha   (o «Manos libres» en el lanzador)

hl.bind("SUPER + A", hl.dsp.exec_cmd("foot --hold --app-id=naranjos-asistente --title=Savia -o font=monospace:size=8 -o colors-dark.alpha=1.0 -W 90x36 naranjos-asistente"))

-- The window size comes from foot's -W 90x36 above (36 lines, room for the leaf), not from
-- this rule. Hyprland 0.57 ignores percentages here; it takes "monitor_w*0.6 monitor_h*0.7".
hl.window_rule({
    name   = "asistente-naranjos",
    match  = { class = "^naranjos-asistente$" },
    float  = true,
    center = true,
})
