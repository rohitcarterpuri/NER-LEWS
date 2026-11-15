import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AppBar, Toolbar, Typography, Box, Tabs, Tab, Chip, Select, MenuItem, Button, IconButton, Dialog, DialogTitle,
  DialogContent, TextField, Stack, ToggleButtonGroup, ToggleButton, Drawer, Alert as MuiAlert, Snackbar, useMediaQuery, Tooltip,
} from '@mui/material'
import { createTheme, ThemeProvider, CssBaseline } from '@mui/material'
import MenuBookIcon from '@mui/icons-material/MenuBook'
import CloseIcon from '@mui/icons-material/Close'
import MapView from './MapView'
import type { RiskArr, Hub } from './MapView'
import { api, setToken, getToken, syncQueue } from './api'
import { LANG_LABELS, t } from './i18n'
import type { Lang } from './i18n'
import { OverviewPanel, SimulatePanel, RoadsPanel, PriorityPanel, ReportPanel, SystemPanel } from './panels'
import CellDetail from './CellDetail'
import Guide from './Guide'

const theme = createTheme({
  palette: { primary: { main: '#184f95' }, secondary: { main: '#eb6834' }, background: { default: '#f9f9f7', paper: '#fcfcfb' },
    text: { primary: '#0b0b0b', secondary: '#52514e' } },
  shape: { borderRadius: 8 },
  typography: { fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "Noto Sans Devanagari", "Noto Sans Bengali", sans-serif', fontSize: 13 },
})

export type User = { username: string; role: string; full_name: string; district: string; lang: string } | null
export type Ctx = {
  lang: Lang; user: User; meta: any; districts: any[]; alerts: any[]; conn: any; priority: any; reports: any[]; health: any
  refresh: () => Promise<void>; notify: (m: string, sev?: 'success' | 'info' | 'warning' | 'error') => void
  fly: (center: [number, number], zoom: number) => void; selectCell: (id: string) => void
  startPick: (cb: (lon: number, lat: number) => void) => void; forceOffline: boolean; setForceOffline: (b: boolean) => void
  queueVersion: number; bumpQueue: () => void; events: any[]
}

export default function App() {
  const mobile = useMediaQuery('(max-width:900px)')
  const qs = useMemo(() => new URLSearchParams(window.location.search), [])
  const [lang, setLang] = useState<Lang>(() => { const q = qs.get('lang') as Lang | null; if (q) return q; try { return (localStorage.getItem('lews_lang') as Lang) || 'en' } catch { return 'en' } })
  const [user, setUser] = useState<User>(null)
  const [tab, setTab] = useState(() => Number(qs.get('tab') || 0))
  const [meta, setMeta] = useState<any>(null)
  const [riskN, setRiskN] = useState<RiskArr>(null)
  const [riskS, setRiskS] = useState<RiskArr>(null)
  const [districts, setDistricts] = useState<any[]>([])
  const [alerts, setAlerts] = useState<any[]>([])
  const [roads, setRoads] = useState<any>(null)
  const [conn, setConn] = useState<any>(null)
  const [priority, setPriority] = useState<any>(null)
  const [reports, setReports] = useState<any[]>([])
  const [health, setHealth] = useState<any>(null)
  const [events, setEvents] = useState<any[]>([])
  const [glc, setGlc] = useState<any[]>([])
  const [showGlc, setShowGlc] = useState(false)
  const [mode, setMode] = useState<'risk' | 'susceptibility' | 'forecast'>((qs.get('mode') as any) || 'risk')
  const [flyTo, setFlyTo] = useState<{ center: [number, number]; zoom: number; key: number } | null>(null)
  const [cell, setCell] = useState<string | null>(qs.get('cell'))
  const [loginOpen, setLoginOpen] = useState(false)
  const [guideOpen, setGuideOpen] = useState(false)
  const [snack, setSnack] = useState<{ m: string; sev: any } | null>(null)
  const [online, setOnline] = useState(true)
  const [onlineBasemap, setOnlineBasemap] = useState(false)
  const [pick, setPick] = useState<null | ((lon: number, lat: number) => void)>(null)
  const [forceOffline, setForceOffline] = useState(false)
  const [queueVersion, setQueueVersion] = useState(0)
  const [offlineData, setOfflineData] = useState(false)

  const notify = useCallback((m: string, sev: any = 'info') => setSnack({ m, sev }), [])

  const refresh = useCallback(async () => {
    const safe = async <T,>(p: Promise<T>, set: (v: T) => void) => { try { set(await p) } catch { setOfflineData(true) } }
    setOfflineData(false)
    await Promise.all([
      safe(api('/api/meta'), setMeta), safe(api('/api/risk/N'), setRiskN), safe(api('/api/risk/S'), setRiskS),
      safe(api('/api/districts'), (d: any) => setDistricts(d.rows)), safe(api('/api/alerts?limit=40'), setAlerts),
      safe(api('/api/roads'), setRoads), safe(api('/api/connectivity'), setConn),
      safe(api('/api/villages/priority?limit=40'), setPriority), safe(api('/api/reports'), setReports),
      safe(api('/api/health'), setHealth),
    ])
  }, [])

  useEffect(() => {
    if (getToken()) api('/api/auth/me').then(u => u.username ? setUser(u) : setToken(null)).catch(() => { })
    refresh()
    api('/api/backtest-events').then(setEvents).catch(() => { })
    api('/api/events').then(r => setGlc(r.events)).catch(() => { })
    const iv = setInterval(refresh, 20000)
    const on = () => { setOnline(navigator.onLine); if (navigator.onLine) syncQueue().then(r => { if (r.sent) { notify(`Synced ${r.sent} queued report(s)`, 'success'); setQueueVersion(v => v + 1); refresh() } }) }
    window.addEventListener('online', on); window.addEventListener('offline', on); on()
    return () => { clearInterval(iv); window.removeEventListener('online', on); window.removeEventListener('offline', on) }
  }, [refresh, notify])

  useEffect(() => { try { localStorage.setItem('lews_lang', lang) } catch { /* ignore */ } }, [lang])

  // Instant alert push (Server-Sent Events). EventSource reconnects by itself; 20 s polling stays as fallback.
  const langRef = useRef(lang); langRef.current = lang
  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const es = new EventSource('/api/alerts/stream')
    es.addEventListener('alert', (ev: MessageEvent) => {
      try {
        const a = JSON.parse(ev.data)
        setAlerts(prev => prev.some(x => x.id === a.id) ? prev : [a, ...prev].slice(0, 60))
        const msg = a.messages?.[langRef.current] || a.messages?.en || ''
        setSnack({ m: (a.simulated ? '[SIMULATED] ' : '') + msg, sev: a.kind === 'clear' ? 'success' : a.level >= 3 ? 'error' : 'warning' })
        if ('Notification' in window && Notification.permission === 'granted' && a.kind !== 'clear')
          new Notification(`Landslide ${a.level_name} - ${a.district}`, { body: msg, tag: `lews-${a.id}` })
        refresh()
      } catch { /* malformed event */ }
    })
    return () => es.close()
  }, [refresh])

  const ctx: Ctx = {
    lang, user, meta, districts, alerts, conn, priority, reports, health, refresh, notify, events,
    fly: (center, zoom) => setFlyTo({ center, zoom, key: Date.now() }),
    selectCell: (id) => setCell(id),
    startPick: (cb) => { setPick(() => cb); notify('Click on the map to choose a location', 'info') },
    forceOffline, setForceOffline, queueVersion, bumpQueue: () => setQueueVersion(v => v + 1),
  }

  const scen = meta?.summary?.scenario
  const simulated = meta?.summary?.simulated
  const hubs: Hub[] = conn?.hubs || []
  const approved = useMemo(() => reports.filter(r => r.status === 'approved' || r.username === user?.username), [reports, user])

  const panels = [
    <OverviewPanel key="o" ctx={ctx} />, <SimulatePanel key="s" ctx={ctx} />, <RoadsPanel key="r" ctx={ctx} />,
    <PriorityPanel key="p" ctx={ctx} />, <ReportPanel key="f" ctx={ctx} />, <SystemPanel key="y" ctx={ctx} />,
  ]

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Box sx={{ height: '100dvh', display: 'flex', flexDirection: 'column' }}>
        <AppBar position="static" elevation={0} sx={{ bgcolor: '#184f95' }}>
          <Toolbar variant="dense" sx={{ gap: 1, flexWrap: 'wrap', py: 0.5 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 700, flexGrow: 1, minWidth: 160 }}>{t('title', lang)}</Typography>
            {simulated && <Chip size="small" label={t('simulated', lang) + ' DATA'} sx={{ bgcolor: '#d03b3b', color: '#fff', fontWeight: 700 }} />}
            {scen && <Tooltip title={`${scen.rain_source}${scen.as_of ? ' · data up to ' + scen.as_of : ''}`}><Chip size="small" label={dataChip(scen)}
              sx={{ bgcolor: scen.stale && scen.mode !== 'replay' ? '#fab219' : '#fcfcfb', color: scen.stale && scen.mode !== 'replay' ? '#0b0b0b' : '#184f95', fontWeight: 600 }} /></Tooltip>}
            {(!online || forceOffline || offlineData) && <Chip size="small" label="OFFLINE" sx={{ bgcolor: '#fab219', color: '#0b0b0b', fontWeight: 700 }} />}
            <Select size="small" value={lang} onChange={e => setLang(e.target.value as Lang)} sx={{ bgcolor: '#fcfcfb', height: 30, minWidth: 100 }}>
              {(Object.keys(LANG_LABELS) as Lang[]).map(l => <MenuItem key={l} value={l}>{LANG_LABELS[l]}</MenuItem>)}
            </Select>
            <IconButton size="small" color="inherit" onClick={() => setGuideOpen(true)} aria-label={t('guide', lang)}><MenuBookIcon fontSize="small" /></IconButton>
            {user ? <Button size="small" color="inherit" onClick={() => { setToken(null); setUser(null) }}>{user.username} ({user.role}) · {t('logout', lang)}</Button>
              : <Button size="small" variant="outlined" color="inherit" onClick={() => setLoginOpen(true)}>{t('login', lang)}</Button>}
          </Toolbar>
        </AppBar>

        <Box sx={{ flex: 1, display: 'flex', flexDirection: mobile ? 'column' : 'row', minHeight: 0 }}>
          <Box sx={{ position: 'relative', flex: mobile ? '0 0 48vh' : 1, minHeight: 0 }}>
            <MapView riskN={riskN} riskS={riskS} mode={mode} roads={roads} hubs={hubs} reports={approved} events={events} villages={priority?.rows || []} glc={showGlc ? glc : []}
              onCellClick={(id) => setCell(id)} flyTo={flyTo} onlineBasemap={onlineBasemap} selectedCell={cell}
              pickMode={!!pick} onPick={(lo, la) => { pick?.(lo, la); setPick(null) }} />
            <Box sx={{ position: 'absolute', top: 8, left: 8, display: 'flex', gap: 1, flexWrap: 'wrap', maxWidth: 'calc(100% - 60px)' }}>
              <ToggleButtonGroup size="small" exclusive value={mode} onChange={(_, v) => v && setMode(v)} sx={{ bgcolor: '#fcfcfb' }}>
                <ToggleButton value="risk">Risk now</ToggleButton>
                <ToggleButton value="forecast" disabled={!meta?.summary?.forecast_available}>+3 day forecast</ToggleButton>
                <ToggleButton value="susceptibility">Susceptibility</ToggleButton>
              </ToggleButtonGroup>
              <Button size="small" variant="contained" onClick={() => ctx.fly([92.9, 26.2], 5.4)}>{t('ner', lang)}</Button>
              <Button size="small" variant="contained" onClick={() => ctx.fly([88.5, 27.4], 8.6)}>{t('sikkim', lang)}</Button>
            </Box>
            <Legend mode={mode} onlineBasemap={onlineBasemap} setOnlineBasemap={setOnlineBasemap} mobile={mobile} showGlc={showGlc} setShowGlc={setShowGlc} nGlc={glc.length} />
          </Box>

          <Box sx={{ width: mobile ? '100%' : 440, flex: mobile ? 1 : 'none', display: 'flex', flexDirection: 'column', minHeight: 0, borderLeft: mobile ? 0 : '1px solid #e1e0d9', bgcolor: 'background.paper' }}>
            <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto" sx={{ borderBottom: '1px solid #e1e0d9', minHeight: 40 }}>
              {['overview', 'simulate', 'roads', 'priority', 'report', 'system'].map(k => <Tab key={k} label={t(k, lang)} sx={{ minHeight: 40, textTransform: 'none' }} />)}
            </Tabs>
            <Box sx={{ flex: 1, overflow: 'auto', p: 1.5 }}>
              {cell && <CellDetail cellId={cell} lang={lang} onClose={() => setCell(null)} />}
              {panels[tab]}
            </Box>
          </Box>
        </Box>
      </Box>

      <LoginDialog open={loginOpen} onClose={() => setLoginOpen(false)} onLogin={(u) => { setUser(u); setLoginOpen(false); notify(`Logged in as ${u!.username}`, 'success'); refresh() }} />
      <Drawer anchor="right" open={guideOpen} onClose={() => setGuideOpen(false)} slotProps={{ paper: { sx: { width: mobile ? '100%' : 400 } } }}>
        <Box sx={{ display: 'flex', alignItems: 'center', p: 1 }}><Typography variant="h6" sx={{ flex: 1 }}>{t('guide', lang)}</Typography><IconButton onClick={() => setGuideOpen(false)}><CloseIcon /></IconButton></Box>
        <Guide ctx={ctx} setTab={setTab} setMode={setMode} close={() => setGuideOpen(false)} />
      </Drawer>
      <Snackbar open={!!snack} autoHideDuration={4000} onClose={() => setSnack(null)} anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}>
        {snack ? <MuiAlert severity={snack.sev} variant="filled" onClose={() => setSnack(null)}>{snack.m}</MuiAlert> : undefined}
      </Snackbar>
    </ThemeProvider>
  )
}

function ago(h: number) {
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min ago`
  if (h < 48) return `${Math.round(h)} h ago`
  return `${Math.round(h / 24)} d ago`
}

function dataChip(s: any) {
  if (s.mode === 'replay') return `REPLAY ${s.as_of}`
  if (s.mode === 'live') return s.stale ? `STALE · ${ago(s.age_hours)}` : `LIVE · updated ${ago(s.age_hours)}`
  if (s.mode === 'live-era5') return `ERA5 · data to ${s.as_of}`
  return 'OFFLINE PROXY'
}

function Legend({ mode, onlineBasemap, setOnlineBasemap, mobile, showGlc, setShowGlc, nGlc }: { mode: string; onlineBasemap: boolean; setOnlineBasemap: (b: boolean) => void; mobile: boolean; showGlc: boolean; setShowGlc: (b: boolean) => void; nGlc: number }) {
  const [open, setOpen] = useState(!mobile)
  if (!open) return <Button size="small" variant="contained" onClick={() => setOpen(true)} sx={{ position: 'absolute', bottom: 28, right: 8, bgcolor: '#fcfcfb', color: '#0b0b0b', '&:hover': { bgcolor: '#f0efec' } }}>Legend</Button>
  const items = mode === 'susceptibility'
    ? [['#f0f5fc', 'low'], ['#9ec5f4', ''], ['#3987e5', ''], ['#184f95', ''], ['#0d366b', 'very high']]
    : [['#0ca30c', 'Low'], ['#fab219', 'Moderate'], ['#ec835a', 'High'], ['#d03b3b', 'Severe']]
  return (
    <Box sx={{ position: 'absolute', bottom: 28, right: 8, bgcolor: 'rgba(252,252,251,.94)', p: 1, borderRadius: 1, fontSize: 12, boxShadow: 1 }}>
      <Box sx={{ display: 'flex', alignItems: 'center' }}><Typography variant="caption" sx={{ fontWeight: 700, flex: 1 }}>{mode === 'susceptibility' ? 'Susceptibility rank' : mode === 'forecast' ? 'Projected risk (+3 d)' : 'Landslide risk now'}</Typography>
        <IconButton size="small" onClick={() => setOpen(false)} aria-label="hide legend" sx={{ p: 0.25, ml: 1 }}><CloseIcon sx={{ fontSize: 14 }} /></IconButton></Box>
      {items.map(([c, l]) => <Box key={c} sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}><Box sx={{ width: 14, height: 10, bgcolor: c, borderRadius: '2px' }} />{l}</Box>)}
      <Box sx={{ mt: 0.5, display: 'flex', alignItems: 'center', gap: 0.75 }}><Box sx={{ width: 14, borderTop: '3px dashed #d03b3b' }} />blocked road</Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}><Box sx={{ width: 14, borderTop: '3px solid #2a78d6' }} />alternate route</Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}><Box sx={{ width: 9, height: 9, border: '2px solid #6250d6', borderRadius: '50%' }} />NASA GLC event (Sikkim)</Box>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}><Box sx={{ width: 9, height: 9, border: '2.5px solid #d03b3b', borderRadius: '50%' }} />priority settlement</Box>
      <label style={{ display: 'block', marginTop: 4, cursor: 'pointer' }}><input type="checkbox" checked={showGlc} onChange={e => setShowGlc(e.target.checked)} /> past landslides (NASA GLC 2007-16, {nGlc})</label>
      <label style={{ display: 'block', cursor: 'pointer' }}><input type="checkbox" checked={onlineBasemap} onChange={e => setOnlineBasemap(e.target.checked)} /> online OSM basemap</label>
    </Box>
  )
}

function LoginDialog({ open, onClose, onLogin }: { open: boolean; onClose: () => void; onLogin: (u: User) => void }) {
  const [u, setU] = useState(''); const [p, setP] = useState(''); const [err, setErr] = useState('')
  const go = async (username = u, password = p) => {
    try { const r = await api('/api/auth/login', { method: 'POST', json: { username, password } }); setToken(r.token); onLogin(r.user); setErr('') }
    catch (e: any) { setErr(e.message) }
  }
  return (
    <Dialog open={open} onClose={onClose}>
      <DialogTitle>Log in</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1, minWidth: 280 }}>
          <TextField size="small" label="Username" value={u} onChange={e => setU(e.target.value)} />
          <TextField size="small" label="Password" type="password" value={p} onChange={e => setP(e.target.value)} onKeyDown={e => e.key === 'Enter' && go()} />
          {err && <MuiAlert severity="error">{err}</MuiAlert>}
          <Button variant="contained" onClick={() => go()}>Log in</Button>
          <Typography variant="caption" color="text.secondary">Demo accounts (seeded):</Typography>
          <Stack direction="row" spacing={1}>
            {[['admin', 'admin123'], ['officer', 'officer123'], ['citizen', 'citizen123']].map(([a, b]) =>
              <Button key={a} size="small" variant="outlined" onClick={() => go(a, b)}>{a}</Button>)}
          </Stack>
        </Stack>
      </DialogContent>
    </Dialog>
  )
}
