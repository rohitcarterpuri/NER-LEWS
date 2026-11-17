// Shell pieces shared by the rail, the sheets, the map chrome and the palette.
import { forwardRef, useState } from 'react'
import {
  Box, Paper, Typography, IconButton, Button, Stack, Divider, Checkbox, FormControlLabel, Dialog, DialogTitle,
  DialogContent, TextField,
} from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import LayersIcon from '@mui/icons-material/LayersOutlined'
import DashboardIcon from '@mui/icons-material/SpaceDashboardOutlined'
import SensorsIcon from '@mui/icons-material/SensorsOutlined'
import StormIcon from '@mui/icons-material/ThunderstormOutlined'
import RouteIcon from '@mui/icons-material/AltRouteOutlined'
import PriorityIcon from '@mui/icons-material/FormatListNumberedOutlined'
import ReportIcon from '@mui/icons-material/AddLocationAltOutlined'
import SettingsIcon from '@mui/icons-material/SettingsOutlined'
import { api, setToken } from '../api'
import { Contours } from '../ui'
import { LEVEL_FILL, MAP, FONT_MONO } from '../theme'
import type { User } from '../App'

/** The seven sections, in the order the Guide's steps and the URL's ?tab= use. */
export const SECTIONS: { key: string; Icon: any; hint: string }[] = [
  { key: 'overview', Icon: DashboardIcon, hint: 'Risk now, districts, alerts' },
  { key: 'live', Icon: SensorsIcon, hint: 'Feeds, sensors, storm feed' },
  { key: 'simulate', Icon: StormIcon, hint: 'Rain scenarios and replays' },
  { key: 'roads', Icon: RouteIcon, hint: 'Blocked roads and detours' },
  { key: 'priority', Icon: PriorityIcon, hint: 'Settlements to reach first' },
  { key: 'report', Icon: ReportIcon, hint: 'Geo-tagged field reports' },
  { key: 'system', Icon: SettingsIcon, hint: 'Health, model, downloads' },
]

/** The ring mark (the project page's dealt mark), in the ink. */
export const Logo = ({ size = 22 }: { size?: number }) => (
  <Box component="svg" viewBox="0 0 24 24" aria-hidden="true" sx={{ width: size, height: size, flex: 'none', color: 'text.primary' }}>
    <path fill="currentColor" fillRule="evenodd" d="M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm0 5.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9z" />
  </Box>)

/** Floating surface over the map (DESIGN.md elevation 2). */
export const FloatPaper = forwardRef<HTMLElement, { children: any; sx?: any; [k: string]: any }>(function FloatPaper({ children, sx, ...rest }, ref) {
  // glass: the map stays readable through floating controls (dense panels stay opaque)
  return <Paper ref={ref as any} elevation={0} {...rest} sx={{ bgcolor: 'var(--glass)', backdropFilter: 'blur(14px) saturate(1.4)', WebkitBackdropFilter: 'blur(14px) saturate(1.4)',
    border: '1px solid', borderColor: 'divider', borderRadius: '12px', boxShadow: 'var(--edge), var(--shadow)', p: 0.5,
    '& .MuiToggleButton-root': { border: 0, borderRadius: '8px !important', px: 1.25, py: 0.5, fontSize: 13 },
    // Linear: the selected item is a surface lift with a hairline ring, not a colour fill
    '& .MuiToggleButton-root.Mui-selected': { bgcolor: 'action.selected', color: 'text.primary', boxShadow: 'inset 0 0 0 1px var(--border-strong)', '&:hover': { bgcolor: 'action.selected' } }, ...sx }}>{children}</Paper>
})

function Swatch({ kind, color }: { kind: 'dash' | 'line' | 'ring' | 'dot'; color: string }) {
  const s: any = { dash: { width: 16, borderTop: `3px dashed ${color}` }, line: { width: 16, borderTop: `3px solid ${color}` },
    ring: { width: 10, height: 10, border: `2.5px solid ${color}`, borderRadius: '50%' },
    dot: { width: 10, height: 10, bgcolor: color, border: '2px solid var(--surface)', outline: `1.5px solid ${color}`, borderRadius: '50%' } }[kind]
  return <Box aria-hidden="true" sx={{ width: 16, display: 'flex', justifyContent: 'center', flex: 'none' }}><Box sx={s} /></Box>
}

export function Legend({ mode, day, onlineBasemap, setOnlineBasemap, startOpen, showGlc, setShowGlc, nGlc, roadReports, replay, sx }: {
  mode: string; day: number; onlineBasemap: boolean; setOnlineBasemap: (b: boolean) => void; startOpen: boolean
  showGlc: boolean; setShowGlc: (b: boolean) => void; nGlc: number; roadReports?: boolean; replay?: boolean; sx?: any }) {
  const [open, setOpen] = useState(startOpen)
  if (!open) return <FloatPaper sx={{ p: 0, ...sx }}>
    <Button size="small" startIcon={<LayersIcon />} onClick={() => setOpen(true)} sx={{ color: 'text.primary', px: 1.5, minHeight: 36 }}>Legend</Button></FloatPaper>
  const items: [string, string][] = mode === 'susceptibility'
    ? MAP.susRamp.map((c, i) => [c, ['Lowest', 'Low', 'Medium', 'High', 'Highest'][i]])
    : LEVEL_FILL.map((c, i) => [c, ['Low', 'Moderate', 'High', 'Severe'][i]])
  const row = { display: 'flex', alignItems: 'center', gap: 1, fontSize: 12.5, lineHeight: '20px' }
  return (
    <FloatPaper sx={{ p: 1.25, pt: 0.75, width: 256, maxHeight: 'calc(100% - 140px)', overflow: 'auto', ...sx }} role="region" aria-label="Map legend">
      <Box sx={{ display: 'flex', alignItems: 'center' }}>
        <Typography variant="overline" sx={{ flex: 1, color: 'text.secondary' }}>{mode === 'susceptibility' ? 'Susceptibility rank' : day ? `Projected risk, +${day} d` : 'Landslide risk now'}</Typography>
        <IconButton size="small" onClick={() => setOpen(false)} aria-label="Hide legend" sx={{ mr: -0.5 }}><CloseIcon sx={{ fontSize: 16 }} /></IconButton></Box>
      <Stack direction="row" sx={{ gap: 0.5, mb: 1 }}>
        {items.map(([c, l]) => <Box key={c} sx={{ flex: 1, textAlign: 'center' }}>
          <Box aria-hidden="true" sx={{ height: 8, bgcolor: c, borderRadius: '2px', border: '1px solid', borderColor: 'divider' }} />
          <Typography sx={{ fontSize: 10.5, color: 'text.secondary', mt: 0.25, lineHeight: 1.2 }}>{l}</Typography></Box>)}
      </Stack>
      <Divider sx={{ mb: 0.75 }} />
      <Box sx={row}><Swatch kind="dash" color={MAP.blocked} />Blocked road (model)</Box>
      {roadReports && <>
        <Box sx={row}><Swatch kind="line" color={MAP.blocked} />Officer report: blocked</Box>
        <Box sx={row}><Swatch kind="line" color="#16A34A" />Officer report: open</Box></>}
      <Box sx={row}><Swatch kind="line" color={MAP.route} />Alternate route</Box>
      <Box sx={row}><Swatch kind="ring" color={MAP.village} />Priority settlement</Box>
      <Box sx={row}><Swatch kind="dot" color={MAP.sensor} />Field sensor (hollow = simulated)</Box>
      <Box sx={row}><Swatch kind="ring" color={MAP.glc} />Backtest event (NASA GLC)</Box>
      {replay && <Box sx={row}><Swatch kind="ring" color={MAP.glc} />Large ring: landslide on the replayed day</Box>}
      <Divider sx={{ my: 0.75 }} />
      <FormControlLabel sx={{ m: 0, '.MuiFormControlLabel-label': { fontSize: 12.5 } }} control={<Checkbox size="small" checked={showGlc} onChange={e => setShowGlc(e.target.checked)} sx={{ p: 0.5 }} />} label={`Past landslides 2007-16 (${nGlc})`} />
      <FormControlLabel sx={{ m: 0, '.MuiFormControlLabel-label': { fontSize: 12.5 } }} control={<Checkbox size="small" checked={onlineBasemap} onChange={e => setOnlineBasemap(e.target.checked)} sx={{ p: 0.5 }} />} label="Online street basemap" />
    </FloatPaper>
  )
}

export function LoginDialog({ open, onClose, onLogin }: { open: boolean; onClose: () => void; onLogin: (u: User) => void }) {
  const [u, setU] = useState(''); const [p, setP] = useState(''); const [err, setErr] = useState('')
  const go = async (username = u, password = p) => {
    try { const r = await api('/api/auth/login', { method: 'POST', json: { username, password } }); setToken(r.token); onLogin(r.user); setErr('') }
    catch (e: any) { setErr(e.message) }
  }
  return (
    <Dialog open={open} onClose={onClose} slotProps={{ paper: { sx: { borderRadius: 3, width: 380, overflow: 'hidden' } } }}>
      <Box sx={{ position: 'relative', px: 3, pt: 3, pb: 1.5, borderBottom: '1px solid', borderColor: 'divider', overflow: 'hidden' }}>
        <Contours sx={{ opacity: 0.9 }} />
        <Box sx={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 1.25 }}><Logo size={26} />
          <DialogTitle component="h2" sx={{ p: 0, fontSize: 19, fontWeight: 500, letterSpacing: '-0.02em' }}>Sign in to NER LEWS</DialogTitle></Box>
        <Typography variant="body2" color="text.secondary" sx={{ position: 'relative', mt: 0.75 }}>Officers run scenarios and report roads; admins resolve alerts and review reports.</Typography>
      </Box>
      <DialogContent>
        <Box component="form" onSubmit={e => { e.preventDefault(); go() }}>
          <Stack spacing={1.5} sx={{ mt: 1 }}>
            <TextField size="small" label="Username" value={u} onChange={e => setU(e.target.value)} autoComplete="username" autoFocus fullWidth />
            <TextField size="small" label="Password" type="password" value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" fullWidth
              error={!!err} helperText={err || ' '} />
            <Button type="submit" variant="contained" size="large">Sign in</Button>
          </Stack>
        </Box>
        <Divider sx={{ my: 2 }}><Typography variant="caption" color="text.secondary">Demo accounts (seeded)</Typography></Divider>
        <Stack direction="row" spacing={1}>
          {[['admin', 'admin123'], ['officer', 'officer123'], ['citizen', 'citizen123']].map(([a, b]) =>
            <Button key={a} size="small" variant="outlined" fullWidth onClick={() => go(a, b)} sx={{ fontFamily: FONT_MONO, fontSize: 12.5 }}>{a}</Button>)}
        </Stack>
      </DialogContent>
    </Dialog>
  )
}

/** Ignore single-key shortcuts while the user is typing. */
export const typing = (e: KeyboardEvent) => {
  const el = e.target as HTMLElement | null
  return !!el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.getAttribute('role') === 'combobox')
}
