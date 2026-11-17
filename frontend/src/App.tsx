import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ComponentType } from 'react'
import { Box, Typography, IconButton, Drawer, Alert as MuiAlert, Snackbar, useMediaQuery, Button } from '@mui/material'
import { ThemeProvider, CssBaseline } from '@mui/material'
import MenuBookIcon from '@mui/icons-material/MenuBookOutlined'
import CloseIcon from '@mui/icons-material/Close'
import ChevronRightIcon from '@mui/icons-material/ChevronRight'
import PlaceIcon from '@mui/icons-material/PlaceOutlined'
import HomeWorkIcon from '@mui/icons-material/HomeWorkOutlined'
import BoltIcon from '@mui/icons-material/BoltOutlined'
import MapView from './MapView'
import type { RiskArr, Hub } from './MapView'
import { api, setToken, getToken, syncQueue } from './api'
import { t } from './i18n'
import type { Lang } from './i18n'
import { freshness } from './LivePanel'
import Guide from './Guide'
import { makeTheme, TOKENS, TokensContext, ELEVATION } from './theme'
import type { Mode, Tokens } from './theme'
import { PanelSkeleton, Contours } from './ui'
import Rail from './shell/Rail'
import TopStrip from './shell/TopStrip'
import Sheet from './shell/Sheet'
import BottomSheet from './shell/BottomSheet'
import type { Snap } from './shell/BottomSheet'
import CommandPalette from './shell/CommandPalette'
import type { PaletteItem } from './shell/CommandPalette'
import TimeScrubber from './shell/TimeScrubber'
import { SECTIONS, Legend, LoginDialog, FloatPaper, typing } from './shell/common'

// Section panels load after the map and the shell (recharts and the forms stay out of the first bundle).
type PanelC = ComponentType<{ ctx: Ctx }>
const P = (name: string) => lazy<PanelC>(() => import('./panels').then(m => ({ default: (m as any)[name] as PanelC })))
const OverviewPanel = P('OverviewPanel'), SimulatePanel = P('SimulatePanel'), RoadsPanel = P('RoadsPanel'),
  PriorityPanel = P('PriorityPanel'), ReportPanel = P('ReportPanel'), SystemPanel = P('SystemPanel')
const LivePanel = lazy<PanelC>(() => import('./LivePanel').then(m => ({ default: m.LivePanel })))
const CellDetail = lazy(() => import('./CellDetail'))

export type User = { username: string; role: string; full_name: string; district: string; lang: string } | null
export type Ctx = {
  lang: Lang; user: User; meta: any; districts: any[]; alerts: any[]; conn: any; priority: any; reports: any[]; health: any
  refresh: () => Promise<void>; notify: (m: string, sev?: 'success' | 'info' | 'warning' | 'error') => void
  fly: (center: [number, number], zoom: number) => void; selectCell: (id: string) => void
  selectDistrict: (name: string | null) => void
  startPick: (cb: (lon: number, lat: number) => void) => void; forceOffline: boolean; setForceOffline: (b: boolean) => void
  queueVersion: number; bumpQueue: () => void; events: any[]
  sensors: any[]; rt: any; lastPush: any
  roads: any; replay: string | null
  /** Replay a historical day (real IMD rain) and fly to the event; officer/admin only (the API enforces it). */
  replayEvent: (day: string, lon?: number, lat?: number) => Promise<void>
}

const GAP = 12
const store = { get: (k: string) => { try { return localStorage.getItem(k) } catch { return null } }, set: (k: string, v: string) => { try { localStorage.setItem(k, v) } catch { /* ignore */ } } }
const can = (u: User, role: 'officer' | 'admin') => !!u && ({ citizen: 0, officer: 1, admin: 2 } as any)[u.role] >= ({ officer: 1, admin: 2 } as any)[role]

export default function App() {
  const mobile = useMediaQuery('(max-width:900px)')
  const narrow = useMediaQuery('(max-width:1280px)')
  const qs = useMemo(() => new URLSearchParams(window.location.search), [])
  const [lang, setLang] = useState<Lang>(() => (qs.get('lang') as Lang) || (store.get('lews_lang') as Lang) || 'en')
  const [user, setUser] = useState<User>(null)
  const [tab, setTab] = useState(() => Math.min(6, Math.max(0, Number(qs.get('tab') || 0))))
  const [sheetOpen, setSheetOpen] = useState(true)
  const [sheetW, setSheetW] = useState(() => Number(store.get('lews_sheet_w')) || 420)
  const [snap, setSnap] = useState<Snap>(() => qs.get('tab') ? 'half' : 'peek')
  const [sheetH, setSheetH] = useState(0)
  const [paletteOpen, setPaletteOpen] = useState(false)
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
  const qMode = qs.get('mode')
  const [mode, setMode] = useState<'risk' | 'susceptibility'>(qMode === 'susceptibility' ? 'susceptibility' : 'risk')
  const [day, setDay] = useState(qMode === 'forecast' ? 3 : 0)
  const [flyTo, setFlyTo] = useState<{ center: [number, number]; zoom: number; key: number } | null>(null)
  const [cell, setCell] = useState<string | null>(qs.get('cell'))
  const [district, setDistrict] = useState<string | null>(null)
  const [loginOpen, setLoginOpen] = useState(false)
  const [guideOpen, setGuideOpen] = useState(false)
  const [snack, setSnack] = useState<{ m: string; sev: any } | null>(null)
  const [online, setOnline] = useState(true)
  const [onlineBasemap, setOnlineBasemap] = useState(false)
  const [pick, setPick] = useState<null | ((lon: number, lat: number) => void)>(null)
  const [forceOffline, setForceOffline] = useState(false)
  const [queueVersion, setQueueVersion] = useState(0)
  const [offlineData, setOfflineData] = useState(false)
  const [sensors, setSensors] = useState<any[]>([])
  const [rt, setRt] = useState<any>(null)
  const [lastPush, setLastPush] = useState<any>(null)

  // Theme: dark by default (Linear-style ops console, DESIGN.md); the header toggle switches to light, remembered per device.
  const [themePref, setThemePref] = useState<Mode | null>(() => (store.get('lews_theme') as Mode) || null)
  const cmode: Mode = themePref || 'dark'
  const muiTheme = useMemo(() => makeTheme(cmode), [cmode])
  const tok = useMemo(() => ({ mode: cmode, t: TOKENS[cmode] as Tokens }), [cmode])
  useEffect(() => {
    document.documentElement.dataset.theme = cmode
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', TOKENS[cmode].surface)
  }, [cmode])
  const toggleTheme = useCallback(() => { const m: Mode = cmode === 'dark' ? 'light' : 'dark'; setThemePref(m); store.set('lews_theme', m) }, [cmode])
  useEffect(() => { store.set('lews_sheet_w', String(sheetW)) }, [sheetW])
  useEffect(() => { store.set('lews_lang', lang) }, [lang])

  const notify = useCallback((m: string, sev: any = 'info') => setSnack({ m, sev }), [])

  const refresh = useCallback(async () => {
    const safe = async <T,>(p: Promise<T>, set: (v: T) => void) => { try { set(await p) } catch { setOfflineData(true) } }
    setOfflineData(false)
    await Promise.all([
      safe(api('/api/meta'), setMeta), safe(api('/api/risk/N'), setRiskN), safe(api('/api/risk/S'), setRiskS),
      safe(api('/api/districts'), (d: any) => setDistricts(d.rows)), safe(api('/api/alerts?limit=40'), setAlerts),
      safe(api('/api/roads'), setRoads), safe(api('/api/connectivity'), setConn),
      safe(api('/api/villages/priority?limit=40'), setPriority), safe(api('/api/reports'), setReports),
      safe(api('/api/health'), setHealth), safe(api('/api/sensors'), (d: any) => setSensors(d.sensors)),
      safe(api('/api/realtime'), setRt),
    ])
  }, [])

  // Coalesce bursts of server pushes (a storm of sensor readings) into at most one refresh in flight + one queued.
  const busy = useRef(false); const again = useRef(false)
  const pushRefresh = useCallback(async () => {
    if (busy.current) { again.current = true; return }
    busy.current = true
    try { do { again.current = false; await refresh() } while (again.current) } finally { busy.current = false }
  }, [refresh])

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

  // Instant push (Server-Sent Events): `risk` on every recompute and `alert` for each new alert; 20 s polling stays as fallback.
  const langRef = useRef(lang); langRef.current = lang
  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const es = new EventSource('/api/alerts/stream')
    es.addEventListener('risk', (ev: MessageEvent) => {
      try { setLastPush({ ...JSON.parse(ev.data), received: Date.now() }) } catch { /* malformed */ }
      pushRefresh()
    })
    es.addEventListener('alert', (ev: MessageEvent) => {
      try {
        const a = JSON.parse(ev.data)
        setAlerts(prev => prev.some(x => x.id === a.id) ? prev : [a, ...prev].slice(0, 60))
        const msg = a.messages?.[langRef.current] || a.messages?.en || ''
        setSnack({ m: (a.simulated ? '[SIMULATED] ' : '') + msg, sev: a.kind === 'clear' ? 'success' : a.level >= 3 ? 'error' : 'warning' })
        if ('Notification' in window && Notification.permission === 'granted' && a.kind !== 'clear')
          new Notification(`Landslide ${a.level_name} - ${a.district}`, { body: msg, tag: `lews-${a.id}` })
        pushRefresh()
      } catch { /* malformed event */ }
    })
    return () => es.close()
  }, [pushRefresh])

  const openSection = useCallback((i: number) => {
    setCell(null)
    if (mobile) { setTab(i); if (snap === 'peek') setSnap('half'); return }
    if (sheetOpen && tab === i) setSheetOpen(false)              // a second click on the open section hides the sheet
    else { setTab(i); setSheetOpen(true) }
  }, [mobile, snap, sheetOpen, tab])
  const fly = useCallback((center: [number, number], zoom: number) => setFlyTo({ center, zoom, key: Date.now() }), [])
  const selectCell = useCallback((id: string) => { setCell(id); if (mobile) setSnap(s => s === 'peek' ? 'half' : s); else setSheetOpen(true) }, [mobile])
  const signOut = useCallback(() => { setToken(null); setUser(null); notify('Signed out', 'info') }, [notify])

  // keyboard: 1-7 sections, Ctrl/Cmd+K or / search, [ panel, T theme, Esc closes a detail
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(o => !o); return }
      if (typing(e) || e.ctrlKey || e.metaKey || e.altKey || paletteOpen || loginOpen || guideOpen) return
      if (e.key === '/') { e.preventDefault(); setPaletteOpen(true) }
      else if (/^[1-7]$/.test(e.key)) openSection(Number(e.key) - 1)
      else if (e.key === '[') setSheetOpen(o => !o)
      else if (e.key.toLowerCase() === 't') toggleTheme()
      else if (e.key === 'Escape' && cell) setCell(null)
    }
    window.addEventListener('keydown', onKey); return () => window.removeEventListener('keydown', onKey)
  }, [openSection, toggleTheme, paletteOpen, loginOpen, guideOpen, cell])

  const scen = meta?.summary?.scenario
  const simulated = !!meta?.summary?.simulated
  const hubs: Hub[] = useMemo(() => conn?.hubs || [], [conn])
  const approved = useMemo(() => reports.filter(r => r.status === 'approved' || r.username === user?.username), [reports, user])
  const fr = scen ? freshness(meta?.summary, scen) : null
  const isOffline = !online || forceOffline || offlineData
  const replay = scen?.mode === 'replay' ? scen.as_of : null
  const fdays: string[] = useMemo(() => riskN?.forecast_days || [], [riskN])
  const hasDays = !!riskN?.projected_levels?.length
  const shownDay = hasDays && mode === 'risk' ? day : 0          // no forecast (offline, replay): the map shows today

  const run = useCallback(async (fn: () => Promise<any>, ok: string) => {
    try { const r = await fn(); await refresh(); const n = r?.new_alerts?.length || 0; notify(`${ok}${n ? ` · ${n} new alert(s)` : ''}`, n ? 'warning' : 'success') }
    catch (e: any) { notify(e.message, 'error') }
  }, [refresh, notify])
  const officer = can(user, 'officer')
  const replayEvent = useCallback(async (d: string, lon?: number, lat?: number) => {
    if (lon != null && lat != null) fly([lon, lat], 9.5)
    await run(() => api('/api/replay', { method: 'POST', json: { day: d } }), `Replaying ${d}`)
  }, [run, fly])

  const ctx: Ctx = {
    lang, user, meta, districts, alerts, conn, priority, reports, health, refresh, notify, events, sensors, rt, lastPush,
    fly, selectCell, selectDistrict: setDistrict,
    startPick: (cb) => { setPick(() => cb); if (mobile) setSnap('peek') },
    forceOffline, setForceOffline, queueVersion, bumpQueue: () => setQueueVersion(v => v + 1),
    roads, replay, replayEvent,
  }

  const paletteItems: PaletteItem[] = useMemo(() => {
    const items: PaletteItem[] = SECTIONS.map((s, i) => ({ id: `sec-${s.key}`, group: 'Sections', label: t(s.key, lang), sub: s.hint, icon: <s.Icon fontSize="small" />, keys: String(i + 1), run: () => { if (mobile) { setTab(i); setSnap('half') } else { setTab(i); setSheetOpen(true) } } }))
    for (const d of districts) items.push({ id: `d-${d.district}`, group: 'Districts', label: d.district, sub: `${d.state} · ${d.n_high} of ${d.n_cells} cells High or above`, level: d.level,
      icon: <PlaceIcon fontSize="small" />, run: () => { setDistrict(d.district); fly([d.lon, d.lat], d.grid === 'S' ? 9.5 : 8) } })
    for (const r of priority?.rows || []) items.push({ id: `v-${r.name}-${r.lon}`, group: 'Settlements', label: r.name, sub: `${r.place} · ${r.district} · pop ${Number(r.pop).toLocaleString()}`, level: r.risk_level,
      icon: <HomeWorkIcon fontSize="small" />, run: () => fly([r.lon, r.lat], 11) })
    for (const h of hubs) items.push({ id: `h-${h.hub}`, group: 'District HQs', label: h.hub, sub: `Road access: ${h.status.toLowerCase()}`, icon: <HomeWorkIcon fontSize="small" />, run: () => fly([h.lon, h.lat], 10) })
    for (const e of events) items.push({ id: `ev-${e.event_id}`, group: 'Past landslides (Sikkim backtest)', label: `${e.date} · ${e.title}`,
      sub: `${e.district} · backtest ${e.hit ? 'HIT' : 'miss'}${officer ? ' · Enter replays the day' : ''}`, icon: <PlaceIcon fontSize="small" />,
      run: () => officer ? replayEvent(e.date, e.lon, e.lat) : fly([e.lon, e.lat], 9.5) })
    const A = (id: string, label: string, sub: string, fn: () => void, keys?: string) => items.push({ id: `a-${id}`, group: 'Actions', label, sub, icon: <BoltIcon fontSize="small" />, keys, run: fn })
    A('theme', cmode === 'dark' ? 'Switch to light theme' : 'Switch to dark theme', 'Remembered on this device', toggleTheme, 'T')
    A('layer', mode === 'risk' ? 'Show susceptibility' : 'Show risk', 'Map layer', () => setMode(m => m === 'risk' ? 'susceptibility' : 'risk'))
    if (hasDays) [1, 2, 3].forEach(k => A(`day${k}`, `Show projected risk, +${k} day${k > 1 ? 's' : ''}`, fdays[k - 1] || 'Open-Meteo forecast', () => { setMode('risk'); setDay(k) }))
    A('ner', 'Zoom to all of North-East India', 'Map', () => fly([92.9, 26.2], 5.4)); A('sk', 'Zoom to the Sikkim pilot', 'Map', () => fly([88.5, 27.4], 8.6))
    if (officer) {
      if (replay) A('today', 'Back to today', `Leave the replay of ${replay}`, () => run(() => api('/api/live', { method: 'POST' }), 'Back to current conditions'))
      A('replay', 'Replay 19 Aug 2010', 'Real IMD rain on a documented landslide day', () => replayEvent('2010-08-19'))
      A('storm', rt?.sim_feed ? 'Stop the simulated storm' : 'Start a simulated storm', 'Three simulated gauges, labelled SIMULATED', () => run(() => api('/api/sim-feed', { method: 'POST', json: { enabled: !rt?.sim_feed, mm: 180 } }), rt?.sim_feed ? 'Simulated sensors removed' : 'Simulated storm started'))
      if (simulated) A('clear', 'Clear the simulation', 'Back to observed data', () => run(() => api('/api/simulate/reset', { method: 'POST' }), 'Simulation cleared'))
    }
    A('guide', 'Open the demo guide', 'Step-by-step walkthrough', () => setGuideOpen(true))
    A('project', 'Open the project page', 'What NER LEWS is and how it was tested', () => window.location.assign('/'))
    A('sign', user ? 'Sign out' : 'Sign in', user ? `${user.username} · ${user.role}` : 'Officer and admin accounts unlock scenarios', () => user ? signOut() : setLoginOpen(true))
    return items
  }, [districts, priority, hubs, events, lang, cmode, mode, hasDays, fdays, officer, replay, rt?.sim_feed, simulated, user, mobile, fly, toggleTheme, run, signOut, replayEvent])

  const panels = [OverviewPanel, LivePanel, SimulatePanel, RoadsPanel, PriorityPanel, ReportPanel, SystemPanel]
  const Panel = panels[tab]
  const body = <Box key={tab} className="panel-enter"><Suspense fallback={<PanelSkeleton />}><Panel ctx={ctx} /></Suspense></Box>
  const detail = cell ? { title: `Grid cell ${cell}`, onBack: () => setCell(null),
    body: <Box key={cell} className="panel-enter"><Suspense fallback={<PanelSkeleton cards={2} />}><CellDetail cellId={cell} lang={lang} onClose={() => setCell(null)} embedded /></Suspense></Box> } : null
  const sheetRight = !mobile && sheetOpen ? GAP + sheetW : 0
  const pad = mobile ? { left: 0, bottom: sheetH, top: 64 } : { left: sheetRight + GAP, bottom: 64, top: 64 }

  const strip = (
    <TopStrip lang={lang} setLang={setLang} districts={districts} alerts={alerts} conn={conn} fr={fr} simulated={simulated} offline={isOffline}
      onSearch={() => setPaletteOpen(true)} onSection={openSection} canAck={officer} compact={narrow}
      onAck={id => run(() => api(`/api/alerts/${id}/ack`, { method: 'POST' }), 'Alert acknowledged')} mobile={mobile}
      mobileMenu={{ dark: cmode === 'dark', onTheme: toggleTheme, onGuide: () => setGuideOpen(true), signedIn: !!user, onSign: () => user ? signOut() : setLoginOpen(true) }} />)
  const scrubber = (
    <TimeScrubber mode={mode} setMode={setMode} day={shownDay} setDay={setDay} days={fdays} hasDays={hasDays} replay={replay} canLeaveReplay={officer}
      onLeaveReplay={() => run(() => api('/api/live', { method: 'POST' }), 'Back to current conditions')} compact={mobile}
      onRegion={r => r === 'ner' ? fly([92.9, 26.2], 5.4) : fly([88.5, 27.4], 8.6)} nerLabel={t('ner', lang)} sikkimLabel={t('sikkim', lang)} />)

  return (
    <ThemeProvider theme={muiTheme}>
      <TokensContext.Provider value={tok}>
      <CssBaseline />
      <Box sx={{ height: '100dvh', display: 'flex', overflow: 'hidden' }}>
        {!mobile && <Rail lang={lang} section={tab} sheetOpen={sheetOpen} onSection={openSection} dark={cmode === 'dark'} onTheme={toggleTheme}
          onGuide={() => setGuideOpen(true)} user={user} onSignIn={() => setLoginOpen(true)} onSignOut={signOut} />}
        <Box component="main" aria-label="Risk map" sx={{ position: 'relative', flex: 1, minWidth: 0 }}>
          <MapView riskN={riskN} riskS={riskS} mode={mode} day={shownDay} roads={roads} hubs={hubs} reports={approved} events={events}
            villages={priority?.rows || []} glc={showGlc ? glc : []} sensors={sensors} onCellClick={selectCell} flyTo={flyTo} onlineBasemap={onlineBasemap}
            selectedCell={cell} selectedDistrict={district} dark={cmode === 'dark'} pad={pad}
            roadReports={roads?.overrides || []} replayDay={replay} onReplay={officer ? replayEvent : undefined}
            pickMode={!!pick} onPick={(lo, la) => { pick?.(lo, la); setPick(null) }} />

          {/* floating chrome: the strip across the top, the sheet on the left, the scrubber and the legend at the foot */}
          <Box sx={{ position: 'absolute', top: GAP, left: mobile ? 8 : sheetRight + GAP, right: mobile ? 8 : GAP, zIndex: 3, transition: 'left 220ms cubic-bezier(.2,.8,.2,1)' }}>{strip}</Box>
          {!mobile && <>
            <Sheet open={sheetOpen} title={t(SECTIONS[tab].key, lang)} hint={SECTIONS[tab].hint} width={sheetW} setWidth={setSheetW}
              onCollapse={() => setSheetOpen(false)} detail={detail} focusKey={SECTIONS[tab].key}>{body}</Sheet>
            {!sheetOpen && <FloatPaper sx={{ position: 'absolute', left: GAP, top: 72, zIndex: 3, p: 0 }}>
              <Button size="small" endIcon={<ChevronRightIcon />} onClick={() => setSheetOpen(true)} sx={{ color: 'text.primary', px: 1.5, minHeight: 36 }}>{t(SECTIONS[tab].key, lang)}</Button></FloatPaper>}
          </>}
          <Box sx={{ position: 'absolute', zIndex: 3, display: 'flex', justifyContent: 'center', pointerEvents: 'none', '& > *': { pointerEvents: 'auto' },
            ...(mobile ? { left: 8, right: 8, top: 66 } : { left: sheetRight + GAP, right: 264, bottom: GAP }), transition: 'left 220ms cubic-bezier(.2,.8,.2,1)' }}>{scrubber}</Box>
          <Box sx={{ position: 'absolute', zIndex: 3, ...(mobile ? { left: 8, top: 158 } : { right: GAP, bottom: GAP }) }}>
            <Legend mode={mode} day={shownDay} onlineBasemap={onlineBasemap} setOnlineBasemap={setOnlineBasemap} startOpen={!mobile}
              showGlc={showGlc} setShowGlc={setShowGlc} nGlc={glc.length} roadReports={(roads?.overrides || []).length > 0} replay={!!replay} />
          </Box>
          {pick && <FloatPaper sx={{ position: 'absolute', zIndex: 4, left: '50%', transform: 'translateX(-50%)', ...(mobile ? { top: 120 } : { bottom: 72 }), px: 1.5, py: 0.75, display: 'flex', alignItems: 'center', gap: 1 }} role="status">
            <Typography variant="body2" sx={{ fontWeight: 500 }}>Click on the map to choose a location</Typography>
            <Button size="small" onClick={() => setPick(null)}>Cancel</Button></FloatPaper>}
        </Box>
        {mobile && <BottomSheet lang={lang} section={tab} onSection={openSection} snap={snap} setSnap={setSnap} detail={detail} onHeight={setSheetH}>{body}</BottomSheet>}
      </Box>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} items={paletteItems} />
      <LoginDialog open={loginOpen} onClose={() => setLoginOpen(false)} onLogin={(u) => { setUser(u); setLoginOpen(false); notify(`Signed in as ${u!.username}`, 'success'); refresh() }} />
      <Drawer anchor="right" open={guideOpen} onClose={() => setGuideOpen(false)} slotProps={{ paper: { sx: { width: mobile ? '100%' : 420, bgcolor: 'background.default' } } }}>
        <Box sx={{ position: 'relative', overflow: 'hidden', flex: 'none', display: 'flex', alignItems: 'center', px: 2, py: 2, borderBottom: '1px solid', borderColor: 'divider', bgcolor: 'background.paper' }}>
          <Contours sx={{ opacity: 0.8 }} />
          <MenuBookIcon sx={{ position: 'relative', mr: 1, color: 'primary.main' }} aria-hidden="true" />
          <Typography variant="h6" sx={{ position: 'relative', flex: 1, fontSize: 17 }}>{t('guide', lang)}</Typography>
          <IconButton onClick={() => setGuideOpen(false)} aria-label="Close guide"><CloseIcon /></IconButton></Box>
        <Guide ctx={ctx} setTab={(i: number) => { setTab(i); setSheetOpen(true); if (mobile) setSnap('half') }}
          setMode={(m: any) => { if (m === 'forecast') { setMode('risk'); setDay(3) } else setMode(m) }} close={() => setGuideOpen(false)} />
      </Drawer>
      <Snackbar open={!!snack} autoHideDuration={4500} onClose={() => setSnack(null)} anchorOrigin={{ vertical: 'top', horizontal: 'center' }} sx={{ top: { xs: 120, md: 72 } }}>
        {snack ? <MuiAlert severity={snack.sev} variant="filled" onClose={() => setSnack(null)} sx={{ boxShadow: ELEVATION[cmode][3], maxWidth: 640 }}>{snack.m}</MuiAlert> : undefined}
      </Snackbar>
      </TokensContext.Provider>
    </ThemeProvider>
  )
}
