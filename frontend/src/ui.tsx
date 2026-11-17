// Shared building blocks for the side panels (one look everywhere).
import { useEffect, useRef, useState } from 'react'
import { Box, Typography, Chip, Card, Skeleton, Stack, Button } from '@mui/material'
import CheckCircleIcon from '@mui/icons-material/CheckCircle'
import InfoIcon from '@mui/icons-material/ReportProblem'
import WarningIcon from '@mui/icons-material/Warning'
import DangerIcon from '@mui/icons-material/Dangerous'
import ScienceIcon from '@mui/icons-material/ScienceOutlined'
import { LEVEL_CHIP, SIM_RED, FONT_MONO } from './theme'
import { LEVELS } from './api'

const LEVEL_ICON = [CheckCircleIcon, InfoIcon, WarningIcon, DangerIcon]

/** Risk level: colour + icon shape + text (never colour alone). */
export const LevelChip = ({ l, small = true, label }: { l: number; small?: boolean; label?: string }) => {
  const Icon = LEVEL_ICON[l] || CheckCircleIcon; const c = LEVEL_CHIP[l] || LEVEL_CHIP[0]
  return <Chip size={small ? 'small' : 'medium'} label={label ?? LEVELS[l]}
    icon={<Icon aria-hidden="true" sx={{ fontSize: small ? '15px !important' : '18px !important', color: `${c.fg} !important`, ml: '6px !important' }} />}
    sx={{ bgcolor: c.bg, color: c.fg, fontWeight: 600, minWidth: small ? 88 : 104, justifyContent: 'flex-start', transition: 'none' }} />   // no colour fade: word and colour must change together
}

export const SimChip = ({ label = 'SIMULATED' }: { label?: string }) =>
  <Chip size="small" label={label} icon={<ScienceIcon aria-hidden="true" sx={{ fontSize: '15px !important', color: '#fff !important' }} />}
    sx={{ bgcolor: SIM_RED, color: '#fff', fontWeight: 700, height: 22 }} />

/** The brand signature: real elevation contours of the Sikkim pilot (scripts/contours.py), teal-tinted, decorative only.
 *  Place inside a position:relative box; it fills it and ignores the pointer. */
export const Contours = ({ sx }: { sx?: any }) => <Box className="contours" aria-hidden="true" sx={sx} />

/** Card section with an overline heading and optional actions on the right. */
export const Section = ({ title, children, right, flush }: { title: string; children: any; right?: any; flush?: boolean }) => (
  <Card component="section" sx={{ mb: 1.5 }}>
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 1.75, pt: 1.25, pb: 0.75, minHeight: 40 }}>
      <Typography variant="overline" component="h2" sx={{ flex: 1, color: 'text.secondary', lineHeight: 1.3 }}>{title}</Typography>{right}
    </Box>
    <Box sx={{ px: flush ? 0 : 1.75, pb: 1.5 }}>{children}</Box>
  </Card>
)

/** Tabular numerals in the mono face (counts, mm, IDs). */
export const Num = ({ children, size, weight = 600 }: { children: any; size?: number; weight?: number }) =>
  <Box component="span" sx={{ fontFamily: FONT_MONO, fontVariantNumeric: 'tabular-nums', fontWeight: weight, fontSize: size }}>{children}</Box>

/** Compact table styling shared by the panels. */
export const tableSx = { '& td, & th': { px: 1, py: 0.6 }, '& tr:last-of-type td': { borderBottom: 0 }, '& tbody tr.MuiTableRow-hover:hover': { bgcolor: 'action.hover' } }

// ------------------------------------------------------------------ loading, empty and motion helpers
/** Skeleton shaped like the side-panel cards (replaces bare progress bars). */
export const PanelSkeleton = ({ cards = 3 }: { cards?: number }) => (
  <Stack spacing={1.5} aria-busy="true" aria-label="Loading">
    {Array.from({ length: cards }, (_, i) => (
      <Card key={i} sx={{ p: 1.75 }}>
        <Skeleton variant="text" width="40%" height={20} />
        <Stack direction="row" spacing={0.75} sx={{ mt: 1 }}>{[0, 1, 2, 3].map(k => <Skeleton key={k} variant="rounded" height={52} sx={{ flex: 1 }} />)}</Stack>
        <Skeleton variant="text" width="85%" sx={{ mt: 1 }} /><Skeleton variant="text" width="60%" />
      </Card>))}
  </Stack>)

/** Rows of a loading table. */
export const RowsSkeleton = ({ rows = 4 }: { rows?: number }) => (
  <Stack spacing={0.75} sx={{ py: 1 }} aria-busy="true">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} variant="rounded" height={36} />)}</Stack>)

/** Empty state: an icon, one plain line, and the one action that fills it (if any). */
export const EmptyState = ({ icon, text, action, onAction }: { icon: any; text: string; action?: string; onAction?: () => void }) => (
  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, py: 1.25, px: 1.5, borderRadius: 2, bgcolor: 'background.default', color: 'text.secondary' }}>
    <Box aria-hidden="true" sx={{ display: 'grid', placeItems: 'center', width: 36, height: 36, borderRadius: '50%', bgcolor: 'background.paper', border: '1px solid', borderColor: 'divider', flex: 'none' }}>{icon}</Box>
    <Typography variant="body2" sx={{ flex: 1 }}>{text}</Typography>
    {action && onAction && <Button size="small" onClick={onAction}>{action}</Button>}
  </Box>)

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** A number that eases to its new value over 450 ms when it changes (instant under reduced motion). */
export function useCountUp(value: number) {
  const [shown, setShown] = useState(value); const from = useRef(value)
  useEffect(() => {
    if (reduced() || from.current === value) { from.current = value; setShown(value); return }
    const a = from.current, t0 = performance.now(); let raf = 0
    const step = (t: number) => { const k = Math.min(1, (t - t0) / 450), e = 1 - Math.pow(1 - k, 3); setShown(Math.round(a + (value - a) * e)); if (k < 1) raf = requestAnimationFrame(step); else from.current = value }
    raf = requestAnimationFrame(step); return () => cancelAnimationFrame(raf)
  }, [value])
  return shown
}

/** Text only screen readers hear (live announcements). */
export const SrOnly = ({ children, live }: { children: any; live?: 'polite' | 'assertive' }) => (
  <Box component="span" aria-live={live} sx={{ position: 'absolute', width: 1, height: 1, p: 0, m: -1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap', border: 0 }}>{children}</Box>)
