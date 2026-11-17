// Design tokens of the live-map app (DESIGN.md). Dark is the default: a Linear-style ops console (awesome-design-md
// linear.app: near-black canvas, four-step surface ladder, hairlines instead of shadows, Inter + a mono for numbers),
// keeping this project's own single accent, teal. Every colour used by components comes from here, in both modes.
// Risk-level colours are semantic and identical in both modes: vivid fills for the map, darker variants for chips (>= 4.5:1).
import { createContext, useContext } from 'react'
import { createTheme } from '@mui/material'
import './fonts.css'

export type Mode = 'light' | 'dark'

export const TOKENS = {
  light: {
    bg: '#ECF0F2', surface: '#FFFFFF', surface2: '#F7F9FA', surface3: '#FFFFFF', border: '#D7DEE2', borderStrong: '#B4C0C6',
    text: '#1F3038', muted: '#4F5D64', faint: '#5D6B72', primary: '#0D7480', onPrimary: '#FFFFFF',
    accent: '#1F3038', onAccent: '#FFFFFF', live: '#15803D', warnBg: '#FEF3C7', warnText: '#713F12',
    dangerBg: '#FEE2E2', dangerText: '#991B1B', okBg: '#DCFCE7', okText: '#14532D', focus: '#0D7480',
    overlay: 'rgba(255,255,255,0.95)', chartGrid: '#E2E8EB', chartAxis: '#5D6B72',
    // map
    mapBg: '#E4E9E6', land: '#F7F9FA', hillshade: 0.9, river: '#7FB3C4', district: '#8E9AA0', stateLine: '#4F5D64',
    road: '#6B767B', roadQuiet: '#7F8A8F', label: '#1F3038', labelBg: 'rgba(255,255,255,0.92)',
  },
  // Linear surface ladder: canvas #08090A -> surface #0F1011 -> surface2 #151618 -> surface3 #1B1C1E, hairline #23252A.
  // muted #8A8F98 is 6:1 on surface; the map sits on near-black so the risk fills carry all the colour.
  dark: {
    bg: '#08090A', surface: '#0F1011', surface2: '#151618', surface3: '#1B1C1E', border: '#23252A', borderStrong: '#34343A',
    text: '#F7F8F8', muted: '#8A8F98', faint: '#8A8F98', primary: '#5CC3CD', onPrimary: '#08090A',
    accent: '#F7F8F8', onAccent: '#08090A', live: '#4ADE80', warnBg: '#241C07', warnText: '#FCD34D',
    dangerBg: '#2A0F11', dangerText: '#FCA5A5', okBg: '#0B1C12', okText: '#86EFAC', focus: '#5CC3CD',
    overlay: 'rgba(15,16,17,0.95)', chartGrid: '#23252A', chartAxis: '#8A8F98',
    mapBg: '#050607', land: '#0C0D0F', hillshade: 0.55, river: '#1E5A66', district: '#3A3D44', stateLine: '#8A8F98',
    road: '#5C6068', roadQuiet: '#43464D', label: '#F7F8F8', labelBg: 'rgba(15,16,17,0.92)',
  },
} as const
export type Tokens = { [K in keyof typeof TOKENS.light]: (typeof TOKENS.light)[K] extends number ? number : string }

/** Map fills / legend (always paired with a text label). */
export const LEVEL_FILL = ['#16A34A', '#F5B301', '#F97316', '#DC2626']
/** Chips and other text-on-colour uses (white or near-black text >= 4.5:1). */
export const LEVEL_CHIP = [
  { bg: '#15803D', fg: '#FFFFFF' }, { bg: '#F5B301', fg: '#111827' }, { bg: '#C2410C', fg: '#FFFFFF' }, { bg: '#B91C1C', fg: '#FFFFFF' },
]
export const SIM_RED = '#B91C1C'
/** Elevation (DESIGN.md section 6). 0 flat; 1 cards: hairline only; 2 floating map controls; 3 menus, dialogs, toasts.
 *  Dark mode lifts with the surface ladder (surface -> surface2 -> surface3) and keeps shadows faint. */
export const ELEVATION = {
  light: { 2: '0 1px 2px rgba(31,48,56,.06), 0 4px 14px rgba(31,48,56,.08)', 3: '0 2px 6px rgba(31,48,56,.08), 0 12px 32px rgba(31,48,56,.14)' },
  dark: { 2: '0 0 0 1px rgba(0,0,0,.35), 0 8px 24px rgba(0,0,0,.45)', 3: '0 0 0 1px rgba(0,0,0,.45), 0 16px 48px rgba(0,0,0,.55)' },
}
/** Map overlay marks (each also has a distinct shape / line style in the legend). */
export const MAP = { blocked: '#DC2626', route: '#0D7480', glc: '#BE185D', sensor: '#2563EB', report: '#BE185D', village: '#C2410C',
  susRamp: ['#EEF6F7', '#A6D3D8', '#4FA3AD', '#0D7480', '#0B3F46'] }
export const FONT_SANS = '"Inter Variable", "Inter", system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "Noto Sans Devanagari", "Noto Sans Bengali", sans-serif'
export const FONT_MONO = '"JetBrains Mono Variable", ui-monospace, "SFMono-Regular", Consolas, monospace'
/** Linear's faint white edge on the top of lifted dark panels (none in light mode). */
export const EDGE = { light: 'inset 0 0 0 0 transparent', dark: 'inset 0 1px 0 rgba(255,255,255,0.04)' }

export const TokensContext = createContext<{ mode: Mode; t: Tokens }>({ mode: 'light', t: TOKENS.light as Tokens })
/** Current design tokens (for charts, map styles and other places MUI's sx cannot reach). */
export const useTokens = () => useContext(TokensContext)

export function makeTheme(mode: Mode) {
  const t = TOKENS[mode], E = ELEVATION[mode], dark = mode === 'dark'
  const floating = { backgroundColor: t.surface3, border: `1px solid ${dark ? t.borderStrong : t.border}`, boxShadow: `${EDGE[mode]}, ${E[3]}`, backgroundImage: 'none' }
  return createTheme({
    palette: {
      mode,
      primary: { main: t.primary, contrastText: t.onPrimary },
      secondary: { main: t.accent, contrastText: t.onAccent },
      success: { main: mode === 'light' ? '#15803D' : '#4ADE80' },
      warning: { main: mode === 'light' ? '#B45309' : '#FBBF24' },
      error: { main: mode === 'light' ? '#B91C1C' : '#F87171' },
      background: { default: t.bg, paper: t.surface },
      text: { primary: t.text, secondary: t.muted },
      divider: t.border,
      // Linear: selection is a surface lift, not a colour fill
      ...(dark ? { action: { hover: 'rgba(255,255,255,0.04)', selected: 'rgba(255,255,255,0.07)', focus: 'rgba(255,255,255,0.10)' } } : {}),
    },
    shape: { borderRadius: 8 },
    typography: {
      fontFamily: FONT_SANS, fontSize: 14,
      // Inter is wide: Linear-style negative tracking on titles, near zero on body text
      h6: { fontWeight: 500, letterSpacing: '-0.022em' },
      subtitle1: { fontWeight: 500, letterSpacing: '-0.014em' }, subtitle2: { fontWeight: 500, letterSpacing: '-0.01em' },
      body1: { letterSpacing: '-0.006em' }, body2: { lineHeight: 1.5, letterSpacing: '-0.003em' },
      button: { textTransform: 'none', fontWeight: 500, letterSpacing: 0 },
      caption: { fontSize: '0.75rem', lineHeight: 1.45 },
      overline: { fontSize: '0.8125rem', fontWeight: 500, letterSpacing: 0, lineHeight: 1.5, textTransform: 'none' },
    },
    components: {
      MuiCssBaseline: { styleOverrides: { body: { backgroundColor: t.bg, fontOpticalSizing: 'auto' } } },
      MuiButton: { defaultProps: { disableElevation: true }, styleOverrides: {
        root: { borderRadius: 8, padding: '6px 14px', transition: 'background-color 160ms, border-color 160ms, color 160ms',
          '&.MuiButton-sizeSmall': { padding: '4px 10px' },
          // the one primary action stays teal; secondary buttons are Linear's charcoal button (surface + hairline + ink)
          '&.MuiButton-outlined.MuiButton-colorPrimary:not(.Mui-disabled)': { color: t.text, borderColor: dark ? t.borderStrong : t.border, backgroundColor: dark ? t.surface2 : t.surface,
            '&:hover': { borderColor: t.borderStrong, backgroundColor: dark ? t.surface3 : t.surface2 } } },
      } },
      MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
      MuiCard: { defaultProps: { variant: 'outlined' }, styleOverrides: { root: { borderRadius: 12, borderColor: t.border, backgroundColor: t.surface, boxShadow: EDGE[mode] } } },
      MuiOutlinedInput: { styleOverrides: {
        root: { borderRadius: 8, backgroundColor: dark ? t.surface2 : t.surface,
          '& .MuiOutlinedInput-notchedOutline': { borderColor: dark ? t.borderStrong : t.border },
          '&:hover .MuiOutlinedInput-notchedOutline': { borderColor: dark ? '#4A4B52' : t.borderStrong },
          '&.Mui-focused .MuiOutlinedInput-notchedOutline': { borderColor: t.primary, borderWidth: 1 },
          '&.Mui-focused': { boxShadow: `0 0 0 3px ${dark ? 'rgba(92,195,205,0.18)' : 'rgba(13,116,128,0.14)'}` } } } },
      MuiChip: { styleOverrides: { root: { fontWeight: 600, borderRadius: 6 }, sizeSmall: { height: 24 } } },
      MuiTableCell: { styleOverrides: { root: { borderColor: t.border }, head: { fontWeight: 500, color: t.muted, fontSize: '0.8125rem' } } },
      MuiTab: { styleOverrides: { root: { textTransform: 'none', fontWeight: 500, minHeight: 56, minWidth: 64, padding: '6px 10px', fontSize: '0.75rem', color: t.muted } } },
      MuiTooltip: { styleOverrides: { tooltip: dark
        ? { fontSize: '0.75rem', backgroundColor: t.surface3, color: t.text, border: `1px solid ${t.borderStrong}`, boxShadow: E[2] }
        : { fontSize: '0.75rem', backgroundColor: '#1F3038', color: '#F7F9FA' } } },
      MuiAlert: { styleOverrides: { root: { borderRadius: 10 } } },
      MuiDivider: { styleOverrides: { root: { borderColor: t.border } } },
      MuiToggleButton: { styleOverrides: { root: { textTransform: 'none', fontWeight: 500 } } },
      MuiDialog: { styleOverrides: { paper: floating } },
      MuiPopover: { styleOverrides: { paper: floating } },
      MuiMenu: { styleOverrides: { paper: floating } },
      MuiDrawer: { styleOverrides: { paper: { backgroundImage: 'none', borderLeft: `1px solid ${t.border}` } } },
      MuiSnackbarContent: { styleOverrides: { root: { boxShadow: E[3] } } },
    },
  })
}
