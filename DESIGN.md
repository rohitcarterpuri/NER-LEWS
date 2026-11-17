# DESIGN.md: NER LEWS

The design system of NER LEWS (landslide early warning for North-East India), in the
[DESIGN.md format](https://stitch.withgoogle.com/docs/design-md/overview/) used by awesome-design-md. Any person or AI agent
changing the UI reads this first. It describes what is in the code; when the two disagree, fix one of them.

Two surfaces share one system:

| Surface | Path | Built with | Tokens live in |
|---|---|---|---|
| Project page | `/` (`frontend/index.html`) | taste-skill kit in `frontend/public/assets` | the `:root` block in `frontend/index.html` |
| Live map (PWA) | `/app/` (`frontend/app/index.html`, `frontend/src`) | React + MUI + MapLibre | `frontend/src/theme.ts`, `frontend/src/index.css` |

## 1. Visual theme and atmosphere

A field instrument, not a portal. Cool off-white and slate, one teal accent, and the data in colour:
the risk scale and the map carry the colour, the chrome stays 90 to 95 % neutral. Dense where people
work (the side panel reads like a log: 14 px, line height 1.5), airy where people read (the project
page: one section per screen). Every number shown is real or labelled SIMULATED.

- **Mood:** calm, exact, trustworthy under stress. Nothing decorative competes with a Severe level.
- **Density:** product UI dense (8 px rhythm, 48 px table rows); project page spacious (120 px section tops).
- **Two polarities:** the live map app is **dark by default**, a Linear-style ops console (awesome-design-md `linear.app`:
  near-black canvas, four-step surface ladder, hairlines instead of shadows, Inter); the theme toggle switches to light and is
  remembered per device. Only the structure is borrowed: the accent stays this project's teal (Linear's lavender is its
  brand colour and is in the banned violet range). The project page shares the same dark identity (D47).
- **Identity: "Contour".** The signature is the real terrain: elevation contours of the Sikkim pilot traced from the
  Copernicus DEM (`scripts/contours.py` -> `/landing/contours-sikkim.svg`), drawn as a CSS mask and tinted with a teal
  gradient that fades at the edges. Used sparingly, only where there is room to breathe: the project page hero and closing
  call, the sign-in dialog header, the guide header, and the map's loading veil. Never behind data, never animated.
- **Honesty is part of the look:** freshness chips, SIMULATED badges and the "Peak" chip are design elements, not afterthoughts.

## 2. Colour palette and roles

### Brand and surfaces (light / dark)

| Role | Light | Dark | Use |
|---|---|---|---|
| `bg` canvas | `#ECF0F2` | `#08090A` | app canvas, side sheet, rail |
| `surface` | `#FFFFFF` | `#0F1011` | cards, header strip, floating controls |
| `surface2` | `#F7F9FA` | `#151618` | inputs, secondary buttons, tiles inside a card |
| `surface3` | `#FFFFFF` | `#1B1C1E` | menus, dialogs, popovers, tooltips (the top of the ladder) |
| `border` hairline | `#D7DEE2` | `#23252A` | every 1 px line, card outlines, table rules |
| `borderStrong` | `#B4C0C6` | `#34343A` | inputs, secondary buttons, the selected-toggle ring, floating panels in dark |
| `text` ink | `#1F3038` | `#F7F8F8` | all reading text (never `#000`) |
| `muted` | `#4F5D64` | `#8A8F98` | labels, meta, table heads only (4.5:1 or more; dark muted is 6:1 on surface) |
| `primary` (the one accent) | `#0D7480` | `#5CC3CD` | primary button, focus ring, selected tab, links, the live route |
| project page `--p-*` | (none) | `#08090A` | the page ground; `--p-surface #0F1011`, `--p-ink #F7F8F8`, `--p-muted #8A8F98`, `--p-accent #5CC3CD`; inverse band = a lift (`#0C1213`), its button the white inverse; lit ground behind product windows `#0D1618` |
| `--glass` | `rgba(255,255,255,.84)` | `rgba(15,16,17,.78)` | floating map chrome (`FloatPaper`) with `backdrop-filter: blur(14px) saturate(1.4)` |

There is **one chromatic accent**: teal. There is no secondary brand colour (the MUI `secondary` palette is the ink).

### Risk scale (semantic, identical in both modes)

| Level | Map fill (`LEVEL_FILL`) | Chip ground / text (`LEVEL_CHIP`) | Icon |
|---|---|---|---|
| Low | `#16A34A` | `#15803D` / white | check circle |
| Moderate | `#F5B301` | `#F5B301` / `#111827` | report-problem |
| High | `#F97316` | `#C2410C` / white | warning |
| Severe | `#DC2626` | `#B91C1C` / white | dangerous |

Map fills are vivid for small cells at low opacity; chips use the darker variant so the label reads at 4.5:1. Every level
is colour + icon + word.

### Status and data marks

| Token | Value | Use |
|---|---|---|
| `SIM_RED` | `#B91C1C` | the SIMULATED badge and chip (always with the flask icon and the word) |
| live dot | `#16A34A` (stale `#D97706`) | the freshness chip's pulsing dot |
| `MAP.blocked` | `#DC2626` dashed | blocked road segments |
| `MAP.route` | `#0D7480` solid | alternate route |
| `MAP.sensor` | `#2563EB` (hollow = simulated) | field sensors |
| `MAP.glc`, `MAP.report` | `#BE185D` | NASA GLC events, approved field reports |
| `MAP.village` | `#C2410C` ring | priority settlements |
| `MAP.susRamp` | `#EEF6F7 → #A6D3D8 → #4FA3AD → #0D7480 → #0B3F46` | susceptibility layer |

Never violet or lavender (OKLCH hue 270 to 330) anywhere in the design.

## 3. Typography rules

- **Families (live map app):** Inter with the optical-size axis for everything (Linear's documented open substitute; large
  sizes get the tighter display cut automatically); JetBrains Mono for numbers that line up (counts, mm, scores, cell ids,
  times). Declared in `frontend/src/fonts.css`, self-hosted, Latin subset only (two woff2 files in the precache): the CSP
  allows no remote fonts and the app works offline. Indic scripts fall back to Noto Sans Devanagari / Bengali.
  **Project page:** the same Inter + JetBrains Mono, self-hosted in `public/landing/fonts` (`landing/fonts.css`).
- **Tracking:** Linear-style negative tracking on titles (`h6` -0.022em, `subtitle1` -0.014em), near zero on body.
- **Case:** sentence case everywhere, including section titles, table heads and buttons. No tracked capitals.
- **Weights:** 400 text, 500 headings, labels, buttons and tabs; 600 only inside risk chips.

| Token | Size / line height | Weight | Tracking | Use |
|---|---|---|---|---|
| project h1 | 72 / 1.02 (40 on a phone) | 400 | -0.04em | the project page hero only |
| project h2 | 48 / 1.1 (30) | 400 | -0.03em | section openers on the project page |
| app brand | 18 | 500 | -0.02em | "NER LEWS" in the header |
| `h6` | 17 to 20 | 500 | -0.02em | drawer titles |
| `subtitle1/2` | 16 / 14 | 500 | -0.01em | card titles ("Is my location at risk?") |
| `body2` | 14 / 1.5 | 400 | 0 | panel text, table cells |
| `overline` (section title) | 13 / 1.5 | 500 | 0 | the heading of every side-panel card, in `muted` |
| table head | 13 | 500 | 0 | `muted` |
| `caption` | 12 / 1.45 | 400 | 0 | sources, notes; never under 12 px |
| numbers (`Num`) | inherits | 500 to 600 | tabular | DM Mono |

## 4. Component stylings

- **Buttons:** 8 px radius, 6/14 px padding, no elevation, label 500. Exactly one contained (primary teal) button per view.
  Secondary = Linear's charcoal button: outlined primary renders as `surface2` + `borderStrong` + ink text (not teal).
  Text buttons stay teal (link emphasis). Touch screens: 44 px minimum height.
- **Inputs:** `surface2` ground, `borderStrong` outline, focus = teal 1 px outline plus a 3 px teal halo at low opacity.
- **Selected toggles** (map controls, scrubber): a surface lift (`action.selected`) with a 1 px `borderStrong` ring and ink
  text, never a colour fill.
- **Section card** (`ui.tsx` `Section`): `surface`, 1 px hairline, radius 12, overline title 13/500 `muted`, 14 px padding,
  12 px gap between cards. Flat (elevation 1); in dark a 1 px white top edge at 4 % (`EDGE`, CSS `--edge`).
- **Risk chip** (`LevelChip`): risk icon + word on the `LEVEL_CHIP` ground, radius 6, height 24, min width 88. Also used
  for road status (Connected = Low, Detour = Moderate, Cut off = Severe colours) so one shape means "a level".
- **SIMULATED chip** (`SimChip`): `SIM_RED`, white flask icon and the word; next to anything a simulation touched.
- **KPI tile:** `bg` ground inside its card, hairline, radius 16, a 4 px left bar in the level fill, DM Mono value at 20 px.
  A thin stacked bar under a tile row shows the distribution.
- **Alert card:** `bg` ground, 4 px left border in the level fill, chips row (level, kind, SIMULATED), DM Mono timestamp,
  message 14/1.5, actions (Acknowledge, Resolve) as text buttons.
- **Tables:** 13/500 `muted` heads, 48 px rows closed by a hairline, last row without a rule, hover on `action.hover`,
  clickable rows keyboard-focusable (Enter flies the map).
- **Header:** `surface`, 1 px hairline below, 56 px. Ring mark + "NER LEWS" (links to `/`), the localised title in `muted`,
  then the freshness chip (status role), language select, theme toggle, guide, sign in.
- **Tabs:** icon over a 12 px label, `fullWidth` on desktop, scrollable on a phone, 3 px indicator in `primary`.
- **Map controls** (`FloatPaper`): glass (`--glass` + blur), hairline, radius 12, elevation 2 + top edge; the selected toggle is a
  surface lift with a `borderStrong` ring. Dense panels (the side sheet, cards) stay opaque.
- **Map loading veil:** until the map style loads, the map area shows the contour signature and "Loading terrain and risk
  layers" with a pulsing teal dot; it fades out (500 ms) when the layers are ready.
- **Rail:** the active section has a 3 px teal bar on its left edge that grows in (`scaleY`, 220 ms).
- **Motion** (all purposeful, all off under `prefers-reduced-motion`): section and cell content ease in once on open
  (`panel-in`, 220 ms, 6 px rise); new alert cards slide in (`alert-in`, 260 ms, short stagger); buttons press to 97 %;
  numbers count up (`useCountUp`). Risk chips never animate their colour: word and colour change together.
- **Legend:** a floating card (elevation 2), 5-step swatch row with words under each, then one row per mark with its own
  shape (dash, line, ring, dot), then the layer checkboxes. Collapses to a "Legend" button on phones.
- **Forms:** MUI outlined fields, visible labels, `autocomplete` set (username, current-password), errors under the field.
- **Toasts:** filled alert, elevation 3, max 640 px, bottom centre, 4.5 s.

## 5. Layout principles

- **Spacing:** 4 px base, 8 px rhythm (MUI spacing 1 = 8 px). Card padding 14 px, card gap 12 px.
- **App shell:** header 56 px; the map fills the rest; the side panel 460 px on the right (desktop). Under 900 px: the map
  takes the top 48 vh, the panel below; tabs become scrollable.
- **Floating map UI:** 10 px from the map edges; layer toggles top left, zoom top right, legend bottom right.
- **Project page:** the taste-skill system: 1280 px `.wrap`, 12 columns with a 24 px gutter, every section exactly one or two
  screens tall, text left and picture right on the 5/7 split line, never centred blocks outside the hero. Its look now
  comes from the "Contour" tokens in the `:root` block of `frontend/index.html` and the end of `landing/page.css`.

## 6. Depth and elevation

| Level | Light | Dark | Use |
|---|---|---|---|
| 0 | flat | flat | canvas, text, map |
| 1 | `surface` + 1 px hairline, no shadow | `surface` + hairline + top edge | cards, tables, header |
| 2 | `ELEVATION.light[2]` (soft 2-layer shadow) | `surface` + top edge + `ELEVATION.dark[2]` (needed to lift off the map) | floating map controls, legend, side sheet |
| 3 | `surface3` + hairline + `ELEVATION.light[3]` | `surface3` (`#1B1C1E`) + `borderStrong` + top edge + shadow | menus, dialogs, popovers, tooltips, toasts |
| focus | 2 px `focus` outline, 2 px offset | same | every keyboard focus, never animated |

In dark mode depth comes from the surface ladder (`bg → surface → surface2 → surface3`), not from heavy shadows.

## 7. Do's and don'ts

### Do
- Pair every risk colour with its icon and word; keep the four levels' colours for risk only.
- Show where every number came from and how old it is (freshness chip, "as of", source lines).
- Label anything simulated with `SimChip` or the SIMULATED badge, in the UI, alerts, SMS and exports.
- Use DM Mono for numbers that are compared down a column.
- Keep one primary action per view, in teal.
- Test both themes and a 390 px phone before shipping a UI change.

### Don't
- Don't add a second accent colour (orange buttons, purple links) or any violet.
- Don't invent data, testimonials or metrics for a mock or a screenshot; mocks use real replays (`scripts/landing_assets.py`).
- Don't use tracked uppercase labels, 700+ weights, or text under 12 px.
- Don't put shadows on resting cards, or a box inside a box inside a box.
- Don't load fonts, scripts or styles from a CDN (CSP and offline mode).
- Don't use colour alone for state (roads, sensors, levels, feeds).

## 8. Responsive behaviour

| Breakpoint | Width | Changes |
|---|---|---|
| Phone | < 640 px | header in two rows (brand + actions; status + language); legend collapsed; project page: one column, phone action bar |
| Tablet | 640 to 900 px | map on top (48 vh), panel below |
| Desktop | > 900 px | map left, 460 px panel right, tabs full width |
| Project page | 1440 / 1024 / 820 / 768 / 390 | checked by the taste-skill gate at each |

- Touch targets 44 px (`@media (pointer: coarse)` in `index.css`).
- `prefers-reduced-motion`: no pulse, no map fly animation, no loops.

## 9. Agent prompt guide

Quick reference (app, dark default): canvas `#08090A`, card `#0F1011`, `surface2` `#151618`, `surface3` `#1B1C1E`,
hairline `#23252A` / `#34343A`, ink `#F7F8F8`, muted `#8A8F98`, accent `#5CC3CD`. Light: canvas `#ECF0F2`, card `#FFFFFF`,
ink `#1F3038`, muted `#4F5D64`, hairline `#D7DEE2`, accent `#0D7480`. Risk fills `#16A34A #F5B301 #F97316 #DC2626`.
Inter 400/500 (negative tracking on titles), JetBrains Mono for numbers, sentence case, radius 8 (controls) / 12 (cards),
1 px hairlines, selection = surface lift.

Prompts that fit this system:
- "Add a side-panel card for X using `Section` from `ui.tsx`: overline title, body2 text, a 48 px-row table with `tableSx`, numbers in `Num`."
- "Show a district's level with `LevelChip`, never a coloured dot alone; add `SimChip` if the data includes a simulation."
- "Make a floating map control with `FloatPaper` (elevation 2), placed 10 px from the map edge."
- "Add a project-page section with the taste-skill kit: one screen, h2 first, text on span-5, the product's own UI on span-6 start-7, real numbers only; then run the gate."
