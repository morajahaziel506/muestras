# Cómo subir Kaboom Total a CrazyGames

## Archivos para subir

| Archivo | Para qué es |
|---|---|
| `kaboom-total-crazygames.zip` | El juego. Es la versión con el sistema de CrazyGames ya conectado. |
| `portada-1920x1080.png` | Portada horizontal (16:9) |
| `portada-800x1200.png` | Portada vertical (2:3) |
| `portada-800x800.png` | Portada cuadrada (1:1) |
| `video-1920x1080.mp4` | Video de muestra horizontal (19,8 s, sin sonido) |
| `video-1080x1620.mp4` | Video de muestra vertical (19,8 s, sin sonido) |

## Pasos

1. Entrá a https://developer.crazygames.com/ y creá tu cuenta de desarrollador.
2. Tocá **Submit a game** (enviar un juego).
3. Elegí que es un juego **HTML5** y subí `kaboom-total-crazygames.zip`.
4. Probalo con la herramienta **Preview**, que viene dentro del envío.
5. En las opciones del envío:
   - Marcá **Progress Save**. Sin esa opción, el progreso de los jugadores no se guarda en CrazyGames.
   - Orientación: el juego funciona en horizontal y en vertical. En computadora elegí horizontal y marcá que funciona en celulares.
6. Subí las 3 portadas y los 2 videos.
7. Copiá los textos de abajo en los campos del formulario.
8. Enviá el juego a revisión.

## Textos para copiar (en inglés, como pide CrazyGames)

**Title:** Kaboom Total

**Short description:**
You are a bomb with a face. Blow up 60 crazy levels across 12 worlds where everything explodes!

**Description:**
Kaboom Total is a non-stop explosion arcade game. You are a little bomb that shoots on its own: just move and watch everything pop. Chain combos, fill the CHAOS bar and the whole screen goes OUT OF CONTROL in 3D mode with double points.

- 60 levels in 12 worlds, each crazier than the last: TNT crates, a grumpy lightning cloud, cursed gifts, jelly rain, neon rings, a sneezing cherry tree, a sea of eyes, an infinite fractal, a laser maze, a pixel world, a total rainbow and the 3D dimension.
- A boss at the end of every world and a bonus level full of coins.
- Pick a new power after every level: multi-shot, explosive bullets, orbiting saws, chain lightning and more.
- Your bomb evolves as you advance, from a happy little bomb to the furious MEGA RED BOMB.
- Spend coins in the workshop on permanent upgrades and unlock accessories for your bomb.

**Controls:**
- Computer: WASD or arrow keys to move. SPACE or E for the shockwave. P to pause.
- Mobile: drag anywhere on the screen to move. Tap the SHOCK button for the shockwave.
- You shoot automatically.

**Category:** Action / Arcade
**Tags:** explosion, arcade, bullet hell, roguelite, casual, mobile

## Cómo funciona el lanzamiento y el dinero

1. **Lanzamiento básico** (Basic Launch), de 7 a 21 días: CrazyGames muestra el juego a pocos jugadores para medir cuánto juegan y si vuelven. En esta etapa **no hay anuncios ni pago**. El juego lo detecta y esconde solo los botones de anuncio.
2. **Lanzamiento completo** (Full Launch): si al juego le va bien, lo revisan otra vez y se activan los anuncios. Desde ahí empezás a cobrar tu parte de lo que ganan los anuncios.

No hace falta cambiar nada en el juego entre una etapa y otra.

## Lo que ya cumple el juego

- Inglés y español: toma el idioma del jugador desde CrazyGames.
- Guarda el progreso con el sistema de CrazyGames.
- Anuncios solo desde el sistema de CrazyGames:
  - entre niveles, como máximo uno cada 3 minutos;
  - con premio (revivir, duplicar monedas, monedas gratis), solo si el jugador toca el botón.
- Nunca muestra un anuncio entre niveles después de uno con premio.
- Silencia el juego mientras se ve un anuncio y respeta el botón de silencio de CrazyGames.
- Si no hay anuncios (bloqueador, lanzamiento básico, sin anuncios disponibles), esconde los botones y avisa con un mensaje. El juego sigue funcionando igual.
- Avisa a CrazyGames cuándo empieza y cuándo termina cada partida. Marca los momentos especiales (evolución de la bomba y final del juego) y el porcentaje del juego completado.
- Funciona sin internet extra: la tipografía va dentro del archivo.
- Se ve bien desde 800×450 (la ventana más chica de CrazyGames) hasta pantalla completa y en celular.
- No usa la tecla Escape ni tiene botón propio de pantalla completa (lo pone CrazyGames).

Requisitos oficiales: https://docs.crazygames.com/requirements/intro/
