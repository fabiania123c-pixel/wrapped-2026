# Wrapped 2026 · Tu Temporada (Superdeporte + Fibran)

Un solo link para todos. Cada colaborador entra con su cédula y ve su recap personal.

```
Excel consolidado + compras ─► pipeline (Python) ─► Supabase (schema "wrapped") ─► web (Vercel)
```

## Carpetas
| Carpeta | Qué tiene |
|---|---|
| `pipeline/` | `build_recap.py`: calcula el recap de cada persona y lo carga en Supabase |
| `supabase/` | `01_setup.sql` (tablas, seguridad y funciones) y `02_reportes.sql` (métricas para ti) |
| `web/` | La página: ingreso con cédula + recap. `config.js` es lo único que se edita |

---

## Paso 1 · Supabase (una sola vez)
1. Usa el proyecto **SOP_Marathon** (no hace falta crear uno nuevo). Todo queda en un schema
   propio llamado `wrapped`, separado de las tablas del SOP.
2. Supabase > **SQL Editor** > New query > pega todo `supabase/01_setup.sql` > **Run**.
3. Supabase > **Project Settings > API**: copia **Project URL** y la key **anon public**.
4. Supabase > **Project Settings > Database > Connection string > URI** (Session pooler):
   copia la cadena; es tu `DATABASE_URL` (no la compartas con nadie).

Seguridad incluida:
- La cédula **nunca se guarda**: se guarda cifrada (SHA-256 con una sal secreta).
- Las tablas no se pueden leer desde internet. Solo existen 3 funciones públicas:
  ingresar con cédula, registrar uso y guardar la respuesta de permanencia.
- Límite de intentos: 30 fallos en 15 minutos por red, luego se bloquea 15 minutos.
- No se muestran montos de dinero, solo cantidades.

## Paso 2 · Cargar los datos
En VS Code, abre una terminal en `pipeline/`:
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac: source .venv/bin/activate)
pip install -r requirements.txt

python build_recap.py --base "Wrapped 2026 - Ecuador consolidado.xlsx" --compras "Spotify_recap.xlsx"
```
Esto crea `salida/recap_data.json` y **`salida/control_calidad.xlsx`**: revísalo antes de cargar
(qué historias ve cada persona y observaciones como cédulas repetidas o más de 100 compras).

Para cargar a Supabase, elige una opción:
- **A. Directo** (recomendado):
  ```bash
  set DATABASE_URL=postgresql://...      # Windows   (Mac: export DATABASE_URL=...)
  python build_recap.py --base "..." --compras "..." --load
  ```
- **B. Por el editor SQL**: agrega `--sql`, y pega uno por uno los archivos `salida/carga_XX.sql`
  en el SQL Editor de Supabase.

Si después llegan datos nuevos, corre lo mismo otra vez: actualiza a cada persona sin perder
sus respuestas ni sus estadísticas.

⚠️ `salida/` tiene cédulas. No la subas a GitHub (ya está en `.gitignore`) y bórrala al terminar.

## Paso 3 · Probar la página en tu computadora
1. Edita `web/config.js` con tu Project URL y anon key.
   (Video del CEO: pon el link .mp4 en `VIDEO_URL`; vacío = no aparece esa pantalla.)
2. En una terminal dentro de `web/`:  `python -m http.server 8000`
3. Abre `http://localhost:8000` e ingresa una cédula real.
   `http://localhost:8000/#demo` abre el modo demo con datos de ejemplo, sin Supabase.

## Paso 4 · Publicar en Vercel
- Sube el proyecto a un repositorio **privado** de GitHub e impórtalo en Vercel con
  **Root Directory = `web`**, Framework = **Other**, sin build command.
- O desde la terminal en `web/`:  `npx vercel --prod`

## Paso 5 · Antes de lanzar
- Probar con 15–20 cédulas reales (distintas empresas, con y sin compras, reingresos).
- El plan gratis de Supabase **pausa el proyecto tras 7 días sin uso**: entra al panel el día
  anterior al lanzamiento para confirmar que está activo.
- Enviar el link (correo, WhatsApp o banner en SportsNet).

## Métricas (para People Analytics)
Corre `supabase/02_reportes.sql`: cuántos entraron, cuántos llegaron al final, quiénes
guardaron la camiseta y la **base de reingresos/traslados** que reportaron los colaboradores.

## Reglas de las historias
Cada persona ve solo lo que le favorece:
| Historia | Aparece si… |
|---|---|
| Pregunta de permanencia | hay fecha de ingreso |
| Formación | tiene horas > 0 |
| Game Changers | recibió al menos 1 |
| Compras, marca, estilo, arquetipo | tiene al menos 1 compra |
| Top fan | está en el top 25% de una marca donde compró 3+ veces |
| Rareza | compró en una marca con 25 compradores o menos |
| Tienda favorita | compró en al menos una tienda física |
| 0 devoluciones | no tuvo notas de crédito |
| Cumpleaños | comparte fecha con alguien de su misma empresa |
Todas las comparaciones son **dentro de su propia empresa**.
