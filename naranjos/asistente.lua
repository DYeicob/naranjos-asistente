-- SPDX-License-Identifier: GPL-3.0-or-later
-- NaranjOS · Savia, el asistente de voz (paquete naranjos-asistente)
-- /usr/share/naranjos/hypr/asistente.lua: lo carga la configuración base con pcall(dofile, ...),
-- así que si el paquete no está instalado no pasa nada. No lo edites: se actualiza con el paquete.
-- Super + A abre el asistente en modo texto (no usa el micrófono). Manos libres, a mano:
--   naranjos-asistente --escucha   (o «Manos libres» en el lanzador)

hl.bind("SUPER + A", hl.dsp.exec_cmd("foot --hold --app-id=naranjos-asistente --title=Savia -o font=monospace:size=8 -o colors-dark.alpha=1.0 -W 90x36 naranjos-asistente"))

hl.window_rule({
    name   = "asistente-naranjos",
    match  = { class = "^naranjos-asistente$" },
    float  = true,
    size   = "60% 70%",
    center = true,
})
