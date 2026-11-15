import { useEffect, useState } from 'react'
import {
  Box, Typography, Chip, Button, Stack, Slider, Select, MenuItem, TextField, Table, TableHead, TableRow, TableCell,
  TableBody, Alert, Divider, Switch, FormControlLabel, LinearProgress, Card, CardContent, Link,
} from '@mui/material'
import type { Ctx } from './App'
import { api, LEVELS, LEVEL_COLORS, queueReport, listQueue, syncQueue, compressImage, uuid } from './api'
import type { QueuedReport } from './api'
import { t } from './i18n'
import { LineChart, Line, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, CartesianGrid } from 'recharts'

export const LevelChip = ({ l, small = true }: { l: number; small?: boolean }) =>
  <Chip size={small ? 'small' : 'medium'} label={LEVELS[l]} sx={{ bgcolor: LEVEL_COLORS[l], color: l === 1 ? '#0b0b0b' : '#fff', fontWeight: 600, minWidth: 74 }} />

const Section = ({ title, children, right }: { title: string; children: any; right?: any }) => (
  <Box sx={{ mb: 2 }}>
    <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.75 }}><Typography variant="subtitle2" sx={{ flex: 1, fontWeight: 700 }}>{title}</Typography>{right}</Box>
    {children}
  </Box>
)

const needRole = (ctx: Ctx, role: 'citizen' | 'officer' | 'admin') => {
  const rank: any = { citizen: 0, officer: 1, admin: 2 }
  return ctx.user && rank[ctx.user.role] >= rank[role]
}

// ------------------------------------------------------------------ Overview
export function OverviewPanel({ ctx }: { ctx: Ctx }) {
  const s = ctx.meta?.summary
  const [sel, setSel] = useState<string | null>(null)
  if (!s) return <LinearProgress />
  const tiles = (g: 'N' | 'S', label: string) => (
    <Box sx={{ flex: 1 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Stack direction="row" spacing={0.5} sx={{ mt: 0.5 }}>
        {s.level_counts[g].map((n: number, i: number) => (
          <Box key={i} sx={{ flex: 1, borderTop: `4px solid ${LEVEL_COLORS[i]}`, bgcolor: '#f4f3ef', p: 0.75, borderRadius: '0 0 6px 6px' }}>
            <Typography sx={{ fontWeight: 700, fontSize: 18, fontVariantNumeric: 'tabular-nums' }}>{n}</Typography>
            <Typography variant="caption" color="text.secondary">{LEVELS[i]}</Typography>
          </Box>))}
      </Stack>
    </Box>)
  const hot = ctx.districts.filter(d => d.level >= 1).slice(0, 12)
  return (<>
    <MyLocation ctx={ctx} />
    <Section title="Cells by risk level">
      <Stack spacing={1}>{tiles('N', 'NER grid (0.05°, ' + s.level_counts.N.reduce((a: number, b: number) => a + b, 0) + ' cells)')}{tiles('S', 'Sikkim pilot grid (0.02°)')}</Stack>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.75 }}>
        Rain: {s.scenario.rain_source}. Soil moisture: {s.scenario.sm_source}. Updated {s.computed_at}.
        {s.simulation && <b style={{ color: '#d03b3b' }}> SIMULATION ACTIVE: +{s.simulation.mm_per_day} mm/day × {s.simulation.days} d over {s.simulation.label}.</b>}
      </Typography>
    </Section>
    <Section title={t('districts', ctx.lang)}>
      {hot.length === 0 ? <Typography variant="body2" color="text.secondary">All districts Low.</Typography> :
        <Table size="small"><TableHead><TableRow><TableCell>District</TableCell><TableCell>Level</TableCell><TableCell align="right">High+ cells</TableCell><TableCell>+3d</TableCell></TableRow></TableHead>
          <TableBody>{hot.map(d => (
            <TableRow key={d.district} hover selected={sel === d.district} sx={{ cursor: 'pointer' }} onClick={() => { setSel(d.district); ctx.fly([d.lon, d.lat], d.grid === 'S' ? 9.5 : 8) }}>
              <TableCell>{d.district}<Typography variant="caption" color="text.secondary" component="div">{d.state}</Typography></TableCell>
              <TableCell><LevelChip l={d.level} /></TableCell>
              <TableCell align="right">{d.n_high}/{d.n_cells}</TableCell>
              <TableCell>{d.projected_level == null ? '–' : LEVELS[d.projected_level]}</TableCell>
            </TableRow>))}</TableBody></Table>}
      {sel && <DistrictTrend name={sel} />}
    </Section>
    <AlertFeed ctx={ctx} />
  </>)
}

function MyLocation({ ctx }: { ctx: Ctx }) {
  const [res, setRes] = useState<any>(null)
  const check = async (lat: number, lon: number) => {
    try { setRes(await api(`/api/point?lat=${lat}&lon=${lon}&lang=${ctx.lang}`)); ctx.fly([lon, lat], 10) } catch (e: any) { ctx.notify(e.message, 'error') }
  }
  const gps = () => navigator.geolocation ? navigator.geolocation.getCurrentPosition(
    p => check(p.coords.latitude, p.coords.longitude),
    () => { ctx.notify('GPS unavailable - pick your location on the map', 'warning'); ctx.startPick((lo, la) => check(la, lo)) },
    { timeout: 8000 }) : ctx.startPick((lo, la) => check(la, lo))
  return (
    <Card variant="outlined" sx={{ mb: 2 }}><CardContent sx={{ p: 1.25, '&:last-child': { pb: 1.25 } }}>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
        <Typography variant="subtitle2" sx={{ fontWeight: 700, flex: 1 }}>Is my location at risk?</Typography>
        <Button size="small" variant="outlined" onClick={gps}>Use GPS</Button>
        <Button size="small" onClick={() => ctx.startPick((lo, la) => check(la, lo))}>Pick on map</Button>
      </Stack>
      {res && (res.inside ? <Box sx={{ mt: 1 }}>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}><LevelChip l={res.level} /><Typography variant="body2">{res.district}, {res.state} · susceptibility {res.susceptibility_class}</Typography></Stack>
        <Typography variant="body2" sx={{ mt: 0.5 }}>{res.advice}</Typography>
        {res.simulated && <Typography variant="caption" sx={{ color: '#d03b3b' }}>Includes SIMULATED rainfall.</Typography>}
      </Box> : <Typography variant="body2" sx={{ mt: 1 }}>{res.message}</Typography>)}
    </CardContent></Card>)
}

function DistrictTrend({ name }: { name: string }) {
  const [rows, setRows] = useState<any[] | null>(null)
  useEffect(() => { setRows(null); api(`/api/districts/${encodeURIComponent(name)}/history?days=7`).then(r => setRows(r.rows)).catch(() => setRows([])) }, [name])
  if (rows === null) return <LinearProgress sx={{ mt: 1 }} />
  if (rows.length < 2) return <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>{name}: risk history builds up with each live data refresh (every 3 h); {rows.length} point(s) so far.</Typography>
  const data = rows.map(r => ({ t: r.ts.slice(5, 16).replace('T', ' '), level: r.level }))
  return (<Box sx={{ mt: 1 }}>
    <Typography variant="caption" sx={{ fontWeight: 700 }}>{name}: district level, last 7 days (live refreshes only)</Typography>
    <Box sx={{ height: 120 }}><ResponsiveContainer>
      <LineChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="#e1e0d9" vertical={false} />
        <XAxis dataKey="t" tick={{ fontSize: 10, fill: '#898781' }} minTickGap={24} />
        <YAxis domain={[0, 3]} ticks={[0, 1, 2, 3]} tickFormatter={(v: number) => LEVELS[v]} tick={{ fontSize: 10, fill: '#898781' }} width={70} />
        <RTooltip formatter={(v: any) => [LEVELS[v], 'level']} />
        <Line type="stepAfter" dataKey="level" stroke="#2a78d6" strokeWidth={2} dot={{ r: 3 }} />
      </LineChart></ResponsiveContainer></Box>
  </Box>)
}

export function AlertFeed({ ctx }: { ctx: Ctx }) {
  const [filter, setFilter] = useState<'active' | 'all'>('active')
  const shown = ctx.alerts.filter(a => filter === 'all' || a.status === 'active' || a.status === 'acknowledged')
  const canNotify = typeof window !== 'undefined' && 'Notification' in window
  return (
    <Section title={t('alerts', ctx.lang) + ` (${t('alert_lang', ctx.lang)}: ${ctx.lang})`} right={<Stack direction="row" spacing={0.5}>
      <Chip size="small" label="Active" color={filter === 'active' ? 'primary' : 'default'} onClick={() => setFilter('active')} />
      <Chip size="small" label="All" color={filter === 'all' ? 'primary' : 'default'} onClick={() => setFilter('all')} />
      {canNotify && Notification.permission === 'default' && <Chip size="small" variant="outlined" label="Notify me" onClick={() => Notification.requestPermission().then(() => ctx.refresh())} />}
    </Stack>}>
      {shown.length === 0 && <Typography variant="body2" color="text.secondary">{t('no_alerts', ctx.lang)}</Typography>}
      <Stack spacing={1}>
        {shown.slice(0, 15).map(a => (
          <Card key={a.id} variant="outlined" sx={{ borderLeft: `5px solid ${a.kind === 'clear' ? '#0ca30c' : LEVEL_COLORS[a.level]}` }}>
            <CardContent sx={{ p: 1, '&:last-child': { pb: 1 } }}>
              <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center', mb: 0.5, flexWrap: 'wrap' }}>
                {a.kind === 'clear' ? <Chip size="small" label="All-clear" /> : <LevelChip l={a.level} />}
                <Chip size="small" variant="outlined" label={a.kind} />
                {!!a.simulated && <Chip size="small" label="SIMULATED" sx={{ bgcolor: '#d03b3b', color: '#fff' }} />}
                <Typography variant="caption" color="text.secondary" sx={{ flex: 1, textAlign: 'right' }}>{a.created_at.replace('T', ' ')}</Typography>
              </Stack>
              <Typography variant="body2">{a.messages[ctx.lang] || a.messages.en}</Typography>
              <Stack direction="row" sx={{ mt: 0.5, alignItems: 'center' }}>
                <Typography variant="caption" color="text.secondary" sx={{ flex: 1 }}>{a.resolved_by ? `Resolved by ${a.resolved_by}` : a.acknowledged_by ? `Acknowledged by ${a.acknowledged_by}` : a.kind === 'clear' ? 'Information' : 'Not acknowledged'}</Typography>
                {!a.acknowledged_by && a.kind !== 'clear' && needRole(ctx, 'officer') && <Button size="small" onClick={async () => { await api(`/api/alerts/${a.id}/ack`, { method: 'POST' }); ctx.refresh() }}>Acknowledge</Button>}
                {!a.resolved_by && a.kind !== 'clear' && needRole(ctx, 'admin') && <Button size="small" color="success" onClick={async () => { await api(`/api/alerts/${a.id}/resolve`, { method: 'POST' }); ctx.refresh() }}>Resolve</Button>}
              </Stack>
            </CardContent>
          </Card>))}
      </Stack>
      {ctx.lang !== 'en' && <Typography variant="caption" color="text.secondary">Translations drafted by the developer, pending native-speaker review.</Typography>}
    </Section>)
}

// ------------------------------------------------------------------ Simulate
export function SimulatePanel({ ctx }: { ctx: Ctx }) {
  const targets = ctx.meta?.summary?.sim_targets || {}
  const [target, setTarget] = useState('nh10')
  const [mm, setMm] = useState(150)
  const [days, setDays] = useState(3)
  const [custom, setCustom] = useState<{ lon: number; lat: number } | null>(null)
  const [radius, setRadius] = useState(15)
  const [busy, setBusy] = useState(false)
  const [day, setDay] = useState('2010-08-19')
  const [feed, setFeed] = useState<boolean>(!!ctx.meta?.sim_feed)
  useEffect(() => { setFeed(!!ctx.meta?.sim_feed) }, [ctx.meta?.sim_feed])
  const can = needRole(ctx, 'officer')
  const run = async (fn: () => Promise<any>, msg: string) => {
    setBusy(true)
    try { const r = await fn(); await ctx.refresh(); const n = r?.new_alerts?.length || 0; ctx.notify(`${msg}${n ? ` · ${n} new alert(s)` : ''}`, n ? 'warning' : 'success') }
    catch (e: any) { ctx.notify(e.message, 'error') } finally { setBusy(false) }
  }
  return (<>
    {!can && <Alert severity="info" sx={{ mb: 1 }}>Log in as <b>officer</b> or <b>admin</b> to run simulations.</Alert>}
    <Alert severity="warning" sx={{ mb: 1.5 }}>Simulated rainfall is added on top of the current observed/proxy rainfall. All outputs are labelled SIMULATED.</Alert>
    <Section title="Simulate heavy rainfall">
      <Stack spacing={1.5}>
        <Select size="small" value={target} onChange={e => setTarget(e.target.value)}>
          {Object.entries(targets).map(([k, v]: any) => <MenuItem key={k} value={k}>{v}</MenuItem>)}
          <MenuItem value="custom">Custom point on map…</MenuItem>
        </Select>
        {target === 'custom' && <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <Button size="small" variant="outlined" onClick={() => ctx.startPick((lon, lat) => setCustom({ lon, lat }))}>Pick on map</Button>
          <Typography variant="caption">{custom ? `${custom.lat.toFixed(3)}, ${custom.lon.toFixed(3)}` : 'no point'}</Typography>
          <TextField size="small" type="number" label="radius km" value={radius} onChange={e => setRadius(+e.target.value)} sx={{ width: 100 }} />
        </Stack>}
        <Box><Typography variant="caption">Rainfall: <b>{mm} mm/day</b> (IMD "extremely heavy" ≥ 204.5 mm/day)</Typography>
          <Slider value={mm} min={0} max={400} step={10} onChange={(_, v) => setMm(v as number)} marks={[{ value: 64.5, label: 'heavy' }, { value: 115.6, label: 'v. heavy' }, { value: 204.5, label: 'extreme' }]} /></Box>
        <Box><Typography variant="caption">Duration: <b>{days} day(s)</b></Typography>
          <Slider value={days} min={1} max={7} step={1} marks onChange={(_, v) => setDays(v as number)} /></Box>
        <Stack direction="row" spacing={1}>
          <Button variant="contained" color="secondary" disabled={!can || busy || (target === 'custom' && !custom)}
            onClick={() => run(() => api('/api/simulate', { method: 'POST', json: { target, mm_per_day: mm, days, lon: custom?.lon, lat: custom?.lat, radius_km: radius } }), 'Simulation applied')}>Run simulation</Button>
          <Button variant="outlined" disabled={!can || busy} onClick={() => run(() => api('/api/simulate/reset', { method: 'POST' }), 'Simulation cleared')}>Clear</Button>
        </Stack>
        {busy && <LinearProgress />}
      </Stack>
    </Section>
    <Divider sx={{ my: 1.5 }} />
    <Section title="Live data (Open-Meteo, refreshed every 3 h when online)">
      <Typography variant="body2" sx={{ mb: 1 }}>
        {ctx.meta?.summary?.scenario?.fetched_at ? <>Last fetched {ctx.meta.summary.scenario.fetched_at.replace('T', ' ')}; data up to {ctx.meta.summary.scenario.as_of}.</> : 'No live data cached yet.'}
        {ctx.health?.live_data?.last_result && !ctx.health.live_data.last_result.ok && <> Last attempt failed: {String(ctx.health.live_data.last_result.error).slice(0, 80)}</>}
      </Typography>
      <Button variant="outlined" disabled={!can || busy} onClick={() => run(() => api('/api/live/refresh', { method: 'POST' }), 'Live data refreshed')}>Refresh live data now (~3-4 min)</Button>
    </Section>
    <Divider sx={{ my: 1.5 }} />
    <Section title="Replay a historical date (real IMD rainfall)">
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        <TextField size="small" type="date" value={day} onChange={e => setDay(e.target.value)} />
        <Button variant="outlined" disabled={!can || busy} onClick={() => run(() => api('/api/replay', { method: 'POST', json: { day } }), `Replaying ${day}`)}>Replay</Button>
        <Button disabled={!can || busy} onClick={() => run(() => api('/api/live', { method: 'POST' }), 'Back to current conditions')}>Current</Button>
      </Stack>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>Documented Sikkim events (NASA GLC) – click to replay:</Typography>
      <Box sx={{ maxHeight: 160, overflow: 'auto' }}>
        {ctx.events.map((e: any) => <Box key={e.event_id} sx={{ fontSize: 12, py: 0.25 }}>
          <Link component="button" onClick={() => { setDay(e.date); ctx.fly([e.lon, e.lat], 9.5) }}>{e.date}</Link> · {e.title}
          {e.hit != null && <Chip size="small" sx={{ ml: 0.5, height: 18 }} label={e.hit ? 'backtest: hit' : 'backtest: miss'} color={e.hit ? 'success' : 'default'} />}
        </Box>)}
      </Box>
    </Section>
    <Divider sx={{ my: 1.5 }} />
    <Section title="Simulated sensor feed (scheduler)">
      <FormControlLabel control={<Switch checked={feed} disabled={!can} onChange={async (_, v) => { setFeed(v); await api('/api/sim-feed', { method: 'POST', json: { enabled: v, mm: 120 } }); ctx.notify(v ? 'Simulated gauges ON (2 gauges, 120 mm/24h, every tick)' : 'Simulated gauges OFF') }} />}
        label="Two simulated rain gauges (Gangtok, Mangan) post 120 mm/24h each scheduler tick" />
      <Typography variant="caption" color="text.secondary">Real sensors can POST to <code>/api/ingest/readings</code> (generic JSON: sensor_id, sensor_type, lon, lat, value, unit, ts).</Typography>
    </Section>
  </>)
}

// ------------------------------------------------------------------ Roads
const STATUS_COLOR: Record<string, string> = { CONNECTED: '#0ca30c', DETOUR: '#fab219', 'CUT OFF': '#d03b3b' }
export function RoadsPanel({ ctx }: { ctx: Ctx }) {
  const c = ctx.conn
  if (!c) return <Alert severity="info">Road network loading or unavailable.</Alert>
  return (<>
    <Section title="Sikkim road connectivity (to Siliguri gateway)">
      <Typography variant="body2" sx={{ mb: 1 }}><b>{c.edges_blocked}</b> of {c.edges_total} road segments flagged blocked ({c.km_blocked} km). Rule: {c.rule}.</Typography>
      <Table size="small"><TableHead><TableRow><TableCell>District HQ</TableCell><TableCell>Status</TableCell><TableCell align="right">Normal km</TableCell><TableCell align="right">Now km</TableCell></TableRow></TableHead>
        <TableBody>{c.hubs.map((h: any) => (
          <TableRow key={h.hub} hover sx={{ cursor: 'pointer' }} onClick={() => ctx.fly([h.lon, h.lat], 10)}>
            <TableCell>{h.hub}</TableCell>
            <TableCell><Chip size="small" label={h.status} sx={{ bgcolor: STATUS_COLOR[h.status] || '#c3c2b7', color: h.status === 'DETOUR' ? '#0b0b0b' : '#fff', fontWeight: 600 }} /></TableCell>
            <TableCell align="right">{h.base_km ?? '–'}</TableCell><TableCell align="right">{h.current_km ?? '—'}</TableCell>
          </TableRow>))}</TableBody></Table>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
        Map: red dashed = blocked segment; blue = alternate route for DETOUR districts; black dashed = normal route of affected districts.
        Routing on OSM trunk–unclassified roads (NetworkX Dijkstra); Moderate-risk segments carry a 50% time penalty.</Typography>
    </Section>
  </>)
}

// ------------------------------------------------------------------ Priority
export function PriorityPanel({ ctx }: { ctx: Ctx }) {
  const p = ctx.priority
  if (!p) return <Alert severity="info">Loading…</Alert>
  const rows = p.rows.filter((r: any) => r.priority > 0)
  return (<>
    <Section title="Emergency prioritisation – settlements (Sikkim pilot)">
      {rows.length === 0 ? <Alert severity="success">No settlement currently has elevated landslide risk or lost road access.</Alert> :
        <Table size="small" sx={{ '& td, & th': { px: 0.6 } }}><TableHead><TableRow><TableCell>#</TableCell><TableCell>Settlement</TableCell><TableCell>Risk</TableCell><TableCell>Access</TableCell><TableCell align="right">Score</TableCell></TableRow></TableHead>
          <TableBody>{rows.map((r: any, i: number) => (
            <TableRow key={r.name + i} hover sx={{ cursor: 'pointer' }} onClick={() => ctx.fly([r.lon, r.lat], 11)}>
              <TableCell>{i + 1}</TableCell>
              <TableCell>{r.name}<Typography variant="caption" color="text.secondary" component="div">{r.place} · {r.district} · pop {r.pop.toLocaleString()}{r.pop_estimated ? '*' : ''}</Typography></TableCell>
              <TableCell><LevelChip l={r.risk_level} /></TableCell>
              <TableCell>{r.cut_off ? <Chip size="small" label="cut off" sx={{ bgcolor: '#d03b3b', color: '#fff' }} /> :
                <>{r.detour_pct > 1 ? <Chip size="small" label={`detour +${Math.round(r.detour_pct)}%`} sx={{ bgcolor: '#fab219' }} /> : null}
                  <Typography variant="caption" component="div">{r.hosp_km_now == null ? 'no hospital reachable' : `${r.hosp_km_now.toFixed(1)} km to hospital`}</Typography></>}</TableCell>
              <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>{r.priority.toFixed(2)}</TableCell>
            </TableRow>))}</TableBody></Table>}
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>{p.formula}. *{p.population_note}.</Typography>
    </Section>
  </>)
}

// ------------------------------------------------------------------ Field report (offline-capable)
export function ReportPanel({ ctx }: { ctx: Ctx }) {
  const [rtype, setRtype] = useState('landslide')
  const [sev, setSev] = useState('road blocked')
  const [note, setNote] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [loc, setLoc] = useState<{ lon: number; lat: number; acc?: number | null } | null>(null)
  const [queue, setQueue] = useState<QueuedReport[]>([])
  const [busy, setBusy] = useState(false)
  useEffect(() => { listQueue().then(setQueue) }, [ctx.queueVersion])

  const gps = () => navigator.geolocation?.getCurrentPosition(
    p => setLoc({ lon: p.coords.longitude, lat: p.coords.latitude, acc: p.coords.accuracy }),
    () => ctx.notify('GPS unavailable – pick the location on the map', 'warning'), { enableHighAccuracy: true, timeout: 8000 })

  const submit = async () => {
    if (!loc) return ctx.notify('Location required', 'warning')
    setBusy(true)
    const item = { client_uuid: uuid(), lon: loc.lon, lat: loc.lat, accuracy_m: loc.acc ?? null, rtype, severity: sev, note,
      created_at: new Date().toISOString(), photo: photo ? await compressImage(photo) : null }
    await queueReport(item)                     // always queue first (survives reloads / no network)
    const r = await syncQueue(ctx.forceOffline)
    ctx.bumpQueue(); setNote(''); setPhoto(null); setBusy(false)
    if (r.sent) { ctx.notify('Report sent', 'success'); ctx.refresh() } else ctx.notify('Saved offline – will sync when online', 'warning')
  }
  const syncNow = async () => { const r = await syncQueue(ctx.forceOffline); ctx.bumpQueue(); ctx.refresh(); ctx.notify(`Synced ${r.sent}, failed ${r.failed}`, r.failed ? 'warning' : 'success') }

  const pending = ctx.reports.filter(r => r.status === 'pending')
  return (<>
    {!ctx.user && <Alert severity="info" sx={{ mb: 1 }}>Log in (citizen / officer) to submit reports. Reports are queued on this device until they reach the server.</Alert>}
    <Section title="New geo-tagged field report" right={<FormControlLabel control={<Switch size="small" checked={ctx.forceOffline} onChange={(_, v) => ctx.setForceOffline(v)} />} label={<Typography variant="caption">Force offline</Typography>} />}>
      <Stack spacing={1.25}>
        <Stack direction="row" spacing={1}>
          <Select size="small" value={rtype} onChange={e => setRtype(e.target.value)} sx={{ flex: 1 }}>
            {['landslide', 'crack in slope', 'road blocked', 'rockfall', 'water seepage', 'other'].map(x => <MenuItem key={x} value={x}>{x}</MenuItem>)}
          </Select>
          <Select size="small" value={sev} onChange={e => setSev(e.target.value)} sx={{ flex: 1 }}>
            {['minor', 'road blocked', 'houses at risk', 'casualties'].map(x => <MenuItem key={x} value={x}>{x}</MenuItem>)}
          </Select>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
          <Button size="small" variant="outlined" onClick={gps}>Use GPS</Button>
          <Button size="small" variant="outlined" onClick={() => ctx.startPick((lon, lat) => setLoc({ lon, lat, acc: null }))}>Pick on map</Button>
          <Typography variant="caption">{loc ? `${loc.lat.toFixed(4)}, ${loc.lon.toFixed(4)}${loc.acc ? ` ±${Math.round(loc.acc)} m` : ''}` : 'no location'}</Typography>
        </Stack>
        <Button size="small" variant="outlined" component="label">{photo ? `Photo: ${photo.name}` : 'Add photo'}
          <input hidden type="file" accept="image/*" capture="environment" onChange={e => setPhoto(e.target.files?.[0] || null)} /></Button>
        <TextField size="small" multiline minRows={2} label="Note" value={note} onChange={e => setNote(e.target.value)} />
        <Button variant="contained" disabled={!ctx.user || busy} onClick={submit}>Submit report</Button>
      </Stack>
    </Section>
    <Section title={`Offline queue on this device (${queue.length})`} right={<Button size="small" disabled={!queue.length} onClick={syncNow}>Sync now</Button>}>
      {queue.length === 0 ? <Typography variant="caption" color="text.secondary">Nothing waiting.</Typography> :
        queue.map(q => <Typography key={q.client_uuid} variant="body2">• {q.rtype} @ {q.lat.toFixed(3)},{q.lon.toFixed(3)} – {new Date(q.created_at).toLocaleTimeString()} {q.photo ? '📷' : ''} {q.attempts ? `(tries ${q.attempts})` : ''}</Typography>)}
    </Section>
    {needRole(ctx, 'admin') && <Section title={`Pending review (${pending.length})`}>
      {pending.map(r => (
        <Card key={r.id} variant="outlined" sx={{ mb: 1 }}><CardContent sx={{ p: 1, '&:last-child': { pb: 1 } }}>
          <Typography variant="body2"><b>{r.rtype}</b> · {r.severity} · by {r.username} · {r.created_at?.slice(0, 16)}</Typography>
          <Typography variant="body2">{r.note}</Typography>
          {r.photo && <img src={`/api/uploads/${r.photo}`} style={{ maxWidth: '100%', maxHeight: 160, marginTop: 4 }} />}
          <Stack direction="row" spacing={1} sx={{ mt: 0.5 }}>
            <Button size="small" variant="contained" onClick={async () => { await api(`/api/reports/${r.id}/review`, { method: 'POST', json: { decision: 'approved' } }); ctx.refresh() }}>Approve</Button>
            <Button size="small" onClick={async () => { await api(`/api/reports/${r.id}/review`, { method: 'POST', json: { decision: 'rejected' } }); ctx.refresh() }}>Reject</Button>
            <Button size="small" onClick={() => ctx.fly([r.lon, r.lat], 11)}>Show</Button>
          </Stack>
        </CardContent></Card>))}
    </Section>}
    <Typography variant="caption" color="text.secondary">Approved reports appear on the map as purple dots. Citizen reports need district-admin approval; officer reports are auto-approved.</Typography>
  </>)
}

// ------------------------------------------------------------------ System
export function SystemPanel({ ctx }: { ctx: Ctx }) {
  const h = ctx.health; const m = ctx.meta?.model_metrics
  const [outbox, setOutbox] = useState<any[]>([])
  useEffect(() => { if (needRole(ctx, 'officer')) api('/api/outbox?limit=20').then(setOutbox).catch(() => { }) }, [ctx.alerts.length, ctx.user])
  return (<>
    <Section title="Health">
      {h ? <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.5 }}>
        {Object.entries(h.checks).map(([k, v]) => <Chip key={k} size="small" label={`${v ? '✔' : '✖'} ${k.replace(/_/g, ' ')}`} sx={{ bgcolor: v ? '#e3f3e3' : '#fbe7e7' }} />)}
      </Stack> : <LinearProgress />}
      {h && <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>uptime {h.uptime_s}s · last scheduler tick {h.last_tick || '–'} · {Object.entries(h.counts).map(([k, v]) => `${k}: ${v}`).join(' · ')}</Typography>}
    </Section>
    {m && <Section title="Susceptibility model (honest validation)">
      <Table size="small"><TableHead><TableRow><TableCell>Model</TableCell><TableCell align="right">Spatial-CV AUC</TableCell><TableCell align="right">PR-AUC</TableCell><TableCell align="right">Sikkim hold-out AUC</TableCell></TableRow></TableHead>
        <TableBody>{[['xgb', 'XGBoost'], ['lr', 'Logistic reg.'], ['slope', 'Slope only']].map(([k, n]) => (
          <TableRow key={k}><TableCell>{n}</TableCell><TableCell align="right">{m.spatial_cv[k].roc_auc.toFixed(3)}</TableCell><TableCell align="right">{m.spatial_cv[k].pr_auc.toFixed(3)}</TableCell>
            <TableCell align="right">{m.pilot_holdout?.[k]?.roc_auc?.toFixed(3) ?? '–'}</TableCell></TableRow>))}</TableBody></Table>
      <Typography variant="caption" color="text.secondary">{m.n_train} training cells, {m.n_pos} with landslides (base rate {(m.base_rate * 100).toFixed(1)}%). Spatial block CV, 1°×1° blocks. Full results in docs/results.</Typography>
    </Section>}
    {ctx.meta && <Section title="Data sources">
      {ctx.meta.data_sources.map((d: any) => <Typography key={d.name} variant="body2">• <b>{d.name}</b> – {d.use}</Typography>)}
      <Typography variant="caption" color="text.secondary">Susceptibility: {ctx.meta.summary.susceptibility_source}</Typography>
    </Section>}
    {needRole(ctx, 'officer') && <Section title="Mock SMS outbox (latest)">
      {outbox.length === 0 ? <Typography variant="caption">empty</Typography> : outbox.map(o => <Typography key={o.id} variant="caption" component="div" sx={{ borderBottom: '1px solid #eee', py: 0.25 }}>{o.recipient} [{o.lang}] {o.status}: {o.body}</Typography>)}
      <Typography variant="caption" color="text.secondary">DEMO subscribers with fake numbers. Real SMS only if TWILIO_* env vars are set.</Typography>
    </Section>}
    <Section title="Downloads (GIS / spreadsheet)">
      <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
        {[['/api/export/risk.geojson?grid=N', 'Risk grid NER (GeoJSON)'], ['/api/export/risk.geojson?grid=S', 'Risk grid Sikkim (GeoJSON)'],
          ['/api/export/risk.csv?grid=N&min_level=1', 'Elevated cells (CSV)'], ['/api/export/districts.csv', 'Districts (CSV)'],
          ['/api/export/villages.csv', 'Village priority (CSV)'], ['/api/roads.geojson?min_level=2', 'Blocked roads (GeoJSON)']].map(([href, label]) =>
          <Button key={href} size="small" variant="outlined" href={href} download>{label}</Button>)}
      </Stack>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>Every file records the scenario, time and a SIMULATED flag. Open GeoJSON in QGIS / geojson.io, CSV in Excel.</Typography>
    </Section>
    {needRole(ctx, 'admin') && <Section title="Demo controls">
      <Button color="error" variant="outlined" onClick={async () => { await api('/api/demo/reset', { method: 'POST' }); ctx.notify('Demo reset: alerts, reports and simulation cleared', 'success'); ctx.refresh() }}>Reset demo</Button>
    </Section>}
  </>)
}
