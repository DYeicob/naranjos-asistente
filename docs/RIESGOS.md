# Informe de riesgos (fase 3, 2026-12-20)

Lo que sigue siendo posible o no se ha podido comprobar, de más a menos importante.

## Seguridad

1. **Suplantar tu voz.** La llave de voz (WeSpeaker, umbral 0.5) frena a otra persona en la
   habitación, pero no a una grabación o a un clon de tu voz: no hay detección de voz sintética.
   Por eso solo protege acciones con efectos *de bajo impacto* (hoy, abrir webs fuera de tu lista).
   No añadas herramientas peligrosas (correo, borrar archivos) confiando solo en la voz.
2. **Llave de voz medida solo con voces sintéticas.** Con el modelo real y voces de Piper separa
   bien (dueño 0,53–0,83, voz cambiada ≤ 0,25), pero una voz humana parecida a la tuya, el
   micrófono real o el ruido de la habitación pueden acercar los números. Las bandas mel siguen
   sin compararse con torchaudio. Se mide de verdad en las pruebas 8 y 9.
3. **Webs de tu lista sin confirmar.** Cualquiera que diga «Oye asistente, abre campus» la abre.
   Es una decisión de la fase 1 (tú las aprobaste al ponerlas en `[sites]`); el daño posible es
   abrir una pestaña.
4. **El modelo puede inventar o ser manipulado** por texto de una web o del tiempo. Las barreras
   están en código: resultados marcados como no confiables, acciones solo preparadas y con «sí»,
   URL construida por el código. Un modelo engañado puede *proponer* abrir una web rara, pero no
   abrirla sin tu «sí» (y tu voz).
5. **`llama-server` escucha en 127.0.0.1 sin contraseña.** Cualquier programa de tu usuario puede
   usarlo mientras está encendido. No ve tus datos; solo gasta CPU. Su registro
   (`llama-server.log`) no guarda el texto de las preguntas con la configuración por defecto
   (comprobado en una prueba real: solo tiempos y estados); si algún día subes su verbosidad, sí lo
   haría, y ese texto no pasa por `redact()`.
   `errores.log` (fallos de Whisper) solo guarda la traza del error, pasada por `redact()`, nunca el
   audio ni lo transcrito; pasado 1 MB empieza de nuevo.
6. **El llavero en NaranjOS.** Sin Secret Service (GNOME Keyring o KWallet), `keyring` no puede
   guardar la clave de OpenRouter. Con el backend local no hace falta.

## Funcionamiento

7. **Falsos disparos de la palabra de activación** con la tele o conversaciones cerca, y más CPU en
   esos casos (Whisper transcribe cada frase que oye). En silencio apenas gasta.
8. **Micrófono interno del portátil** (DMIC SOF): daba señal plana en las pruebas de la fase 2.
   Con los auriculares Bluetooth funcionaba. Sin resolver.
9. **Nombres raros mal escritos por Whisper** («Campus» → «canpus»). Un nombre de tu lista con una
   letra de diferencia ya se abre, y el modelo ve tu lista; aun así, en la simulación del
   2026-12-20 «Abre canpus» solo funcionó 2 de 3 veces en `--escucha` (el modelo a veces contesta
   que no entiende en vez de usar la herramienta). Nombres más distintos (p. ej. «Mubi») fallan.
10. **Si el asistente se cierra de golpe** (kill -9, corte de luz), `llama-server` puede quedar
    encendido. La siguiente vez el asistente lo reutiliza en lugar de abrir otro; para pararlo,
    ciérralo a mano.
11. **Windows sin probar en una máquina real.** Rutas, navegador, audio y arranque del servidor
    están cubiertos con tests simulados; el `.ps1` no se ha ejecutado nunca.
12. **Velocidad.** Solo con CPU, unos 12 tokens por segundo: respuestas largas tardan hasta
    ~20 s. Vulkan en NaranjOS está bloqueado por la falta de `shaderc`.
13. **Con `--voz` o `--escucha`, el servidor carga antes de comprobar el micrófono.** Si falta
    PortAudio, esperas la carga del modelo (hasta un par de minutos) para luego ver el error.
    Molesto, no peligroso; queda para más adelante.
