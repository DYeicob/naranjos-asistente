# Decisiones tomadas en tu nombre (para revisar)

Durante el `/goal` de la fase 3 decidí yo donde `CLAUDE.md` pide proponer opciones. Cada entrada
dice las opciones, la elegida y qué cambiar si no te convence. Nada de esto es irreversible.

## 1. Cómo arranca el servidor del modelo

- **A (elegida):** el propio asistente lanza `llama-server` como proceso hijo si no hay uno
  contestando en el puerto, y lo para al salir. Uno que ya estuviera en marcha no lo toca.
- B: un servicio de usuario (systemd en Linux, tarea programada en Windows) que lo deja siempre
  encendido. Más rápido al empezar, pero ocupa ~5 GB de RAM todo el rato y es distinto en cada
  sistema.
- C: dejarlo a mano con `scripts/arranca-llm.sh`. Es lo que había.

Por qué A: funciona igual en Linux y en Windows, no deja nada encendido y el script sigue valiendo
para quien prefiera C (`autostart = false`).

## 2. Nombre del backend local

`"ollama"` pasa a llamarse `"local"` (cualquier servidor compatible con OpenAI en 127.0.0.1, sin
clave). `"ollama"` sigue aceptándose y conserva su puerto (11434); `"local"` usa el de
`llama-server` (8080). Tu `config.toml` actual sigue funcionando sin tocarlo, porque fija
`base_url` a mano.

## 3. Motor de la palabra de activación

- **A (elegida):** reutilizar Whisper, que ya está cargado. El detector de voz por energía
  despierta a Whisper solo cuando alguien habla; si la frase empieza por la palabra de activación,
  lo que va detrás es la orden («Oye naranjos, ¿qué hora es?» en una sola frase).
- B: openWakeWord. Detector dedicado, muy ligero, pero sus modelos preentrenados son CC BY-NC-SA
  (no comercial), no trae ninguno en español y entrenar uno propio exige generar miles de muestras.
- C: Vosk con gramática cerrada. Ligero y en español, pero es otra dependencia más un modelo de
  ~40 MB solo para esto.
- Descartado: Porcupine (privativo y con clave de una cuenta en la nube).

Por qué A: cero dependencias y cero modelos nuevos, todo local y en español. Coste: con ruido de
conversación o la tele cerca, Whisper trabaja más (más CPU) y puede haber algún falso disparo. Si
molesta, B o C se pueden añadir detrás de la misma función `split_wake`.

## 4. Palabra de activación por defecto: «oye naranjos» (elegida por ti)

Al principio propuse «oye asistente»; el 2026-12-20 elegiste «oye naranjos», a juego con NaranjOS.
**Actualizado el 2026-12-22:** el asistente se llama **Savia**. Por defecto valen 8 frases (prefijo
«oye», «despierta», «hey» o «wake up» + «savia» o «naranjos»); «oye naranjos» sigue entre ellas.
Whisper la recibe como pista de vocabulario para escribirla bien. La comparación tolera comas,
tildes y una letra de diferencia («oye naranjo» vale; «oye naranja», con dos, no). Se cambia en
`config.toml` con `[voz] palabra_activacion = "..."`.

## 5. Modelo para reconocer tu voz

- **A (elegida):** WeSpeaker ResNet34-LM en ONNX (CC BY 4.0, 26 MB), ejecutado con
  `onnxruntime`, que ya estaba instalado. Las bandas mel tipo Kaldi que pide el modelo las calcula
  nuestro propio código con numpy (unas 30 líneas), sin torch ni torchaudio.
- B: SpeechBrain ECAPA o Resemblyzer. Buenos, pero necesitan PyTorch (cientos de MB).
- C: sin red neuronal (estadísticas MFCC). No basta como llave de seguridad.

Riesgo: no he podido comparar mis bandas mel con las de torchaudio (no está instalado, y el
modelo no se descarga durante este trabajo). El alta y la comprobación usan el mismo código, así
que una pequeña diferencia afecta a los dos lados igual, pero la calidad real solo se sabrá en tu
prueba con el micrófono (ver `docs/PRUEBAS-FINALES.md`).

## 6. Qué se verifica con tu voz

- **Elegida:** por voz, la acción solo se hace si la frase que la pidió **y** el «sí» superan el
  umbral. Cancelar («no») nunca pide voz. Por escrito no se pide (el teclado ya es tuyo).
- Alternativa más cómoda: verificar solo el «sí». La descarté porque otra persona podría pedir
  la acción y esperar a que tú dijeras «sí» a otra cosa.
- Sin alta de voz, por voz no se hace ninguna acción con efectos; las webs de tu lista `[sites]`
  se siguen abriendo (no son «acciones con efectos» porque ya las aprobaste tú en la config).

Un «sí» suelto (0,3 s) es demasiado corto para reconocer una voz, así que por voz el asistente
pide «sí, confirmo» (que ahora también vale como sí en cualquier modo).

## 7. Umbral por defecto: 0.5

Medido el 2026-12-20 con voces sintéticas (Piper) y el modelo real: la misma voz puntúa 0,53–0,83
(«sí, confirmo» es lo más bajo), la misma voz cambiada de tono 0,11–0,25 y el ruido 0,05. El alta
recomienda un umbral comparando cada frase con la huella de las otras cuatro, con 0,3 de margen y
como mucho 0,5 (con la voz sintética recomendó 0,44–0,47). La primera versión recomendaba 0,71 y
te habría rechazado al decir «sí, confirmo»; lo encontró esta prueba. Se cambia con
`[voz] umbral_dueno`. Con tu voz real los números serán otros: por eso la prueba 8 pide apuntarlos.

## 8. Abrir el navegador en Windows

- **Elegida:** `os.startfile(url)`, que usa el programa que Windows tiene asociado a `https` (tu
  navegador predeterminado) y da error si no puede. La URL ya llega validada por el código (solo
  `https`, sin espacios ni credenciales), así que no se puede usar para lanzar otra cosa.
- Alternativa: `webbrowser.open`, que en Windows hace lo mismo por dentro pero no distingue bien
  el fallo. Se mantiene como respaldo en Linux cuando no hay `xdg-open`.

## 9. llama-server en Windows

No lo empaqueto: el README explica bajar el `.zip` oficial de las releases de llama.cpp (CPU o
Vulkan) y poner su ruta en `[servidor] binary`. El asistente lo arranca igual que en Linux.
`scripts/arranca-llm.ps1` es el equivalente de `arranca-llm.sh` para quien lo arranque a mano. No
he podido ejecutar el `.ps1` (aquí no hay PowerShell): está en la lista de pruebas.

## 10. Confirmaciones pendientes en manos libres

Mientras una acción espera tu respuesta en `--escucha`, solo cuenta un sí o un no (puede ir
precedido de «Oye naranjos»). Cualquier otra frase la cancela sin llegar al modelo, y dos ratos de
silencio seguidos (unos 10 s) también. Antes, la tele podía colarle una frase al modelo sin
palabra de activación, y un «sí» dicho una hora después seguía valiendo (lo encontró la revisión
final).
