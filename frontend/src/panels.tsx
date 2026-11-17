import { useEffect, useState } from 'react'
import {
  Box, Typography, Chip, Button, Stack, Slider, Select, MenuItem, TextField, Table, TableHead, TableRow, TableCell,
  TableBody, Alert, Switch, FormControlLabel, LinearProgress, Card, CardContent, Link,
} from '@mui/material'
import type { Ctx } from './App'
import { api, LEVELS, LEVEL_COLORS, queueReport, listQueue, syncQueue, compressImage, uuid } from './api'
import type { QueuedReport } from './api'
import { t } from './i18n'
import { LineChart, Line, XAxis, YAxis, Tooltip as RTooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { LevelChip, SimChip, Section, Num, tableSx, PanelSkeleton, RowsSkeleton, EmptyState } from './ui'
import { useTokens, MAP } from './theme'
import MyLocationIcon from '@mui/icons-material/MyLocationOutlined'
import CheckIcon from '@mui/icons-material/CheckCircle'
import CrossIcon from '@mui/icons-material/Dangerous'
import DownloadIcon from '@mui/icons-material/DownloadOutlined'
export { LevelChip }

const needRole = (ctx: Ctx, role: 'citizen' | 'officer' | 'admin') => {
  const rank: any = { citizen: 0, officer: 1, admin: 2 }
  return ctx.user && rank[ctx.user.role] >= rank[role]
}

// ------------------------------------------------------------------ Overview
export function OverviewPanel({ ctx }: { ctx: Ctx }) {
  const s = ctx.meta?.summary
  const [sel, setSel] = useState<string | null>(null)
  if (!s) return <PanelSkeleton />
  const tiles = (g: 'N' | 'S', label: string) => {
    const total = s.level_counts[g].reduce((a: number, b: number) => a + b, 0) || 1
    return (
      <Box>
        <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 0.5 }}>{label}</Typography>
        <Stack direction="row" spacing={0.75}>
          {s.level_counts[g].map((n: number, i: number) => (
            <Box key={i} sx={{ flex: 1, bgcolor: 'background.default', border: '1px solid', borderColor: 'divider', borderRadius: 2, px: 1, py: 0.75, position: 'relative', overflow: 'hidden' }}>
              <Box aria-hidden="true" sx={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 4, bgcolor: LEVEL_COLORS[i] }} />
              <Num size={20} weight={600}>{n.toLocaleString()}</Num>
              <Typography variant="caption" color="text.secondary" component="div" sx={{ lineHeight: 1.2 }}>{LEVELS[i]}</Typography>
            </Box>))}
        </Stack>
        <Box aria-hidden="true" sx={{ display: 'flex', height: 6, borderRadius: 3, overflow: 'hidden', mt: 0.75, bgcolor: 'divider' }}>
          {s.level_counts[g].map((n: number, i: number) => i > 0 && n > 0 ? <Box key={i} sx={{ width: `${Math.max(0.6, 100 * n / total)}%`, bgcolor: LEVEL_COLORS[i] }} /> : null)}
        </Box>
      </Box>)
  }
  const hot = ctx.districts.filter(d => d.level >= 1).slice(0, 12)
  return (<>
    <MyLocation ctx={ctx} />
    <Section title="Cells by risk level">
      <Stack spacing={1.5}>{tiles('N', 'NER grid · 0.05° · ' + s.level_counts.N.reduce((a: number, b: number) => a + b, 0).toLocaleString() + ' cells')}{tiles('S', 'Sikkim pilot grid · 0.02°')}</Stack>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
        Rain: {s.scenario.rain_source}. Soil moisture: {s.scenario.sm_source}. Computed {s.computed_at.replace('T', ' ')}.
      </Typography>
      {s.simulation && <Alert severity="error" icon={false} sx={{ mt: 1, py: 0.25 }}><b>Simulation active:</b> +{s.simulation.mm_per_day} mm/day × {s.simulation.days} d over {s.simulation.label}.</Alert>}
    </Section>
    <Section title={t('districts', ctx.lang)} flush>
      {hot.length === 0 ? <Typography variant="body2" color="text.secondary" sx={{ px: 1.75 }}>All districts Low.</Typography> :
        <Table size="small" sx={tableSx}><TableHead><TableRow><TableCell sx={{ pl: '14px !important' }}>District</TableCell><TableCell>Level</TableCell><TableCell align="right" sx={{ whiteSpace: 'nowrap' }}>High+</TableCell><TableCell sx={{ pr: '14px !important', whiteSpace: 'nowrap' }}>+3 d</TableCell></TableRow></TableHead>
          <TableBody>{hot.map(d => (
            <TableRow key={d.district} hover selected={sel === d.district} tabIndex={0} sx={{ cursor: 'pointer' }}
              onClick={() => { setSel(d.district); ctx.selectDistrict(d.district); ctx.fly([d.lon, d.lat], d.grid === 'S' ? 9.5 : 8) }}
              onKeyDown={e => { if (e.key === 'Enter') { setSel(d.district); ctx.selectDistrict(d.district); ctx.fly([d.lon, d.lat], d.grid === 'S' ? 9.5 : 8) } }}>
              <TableCell sx={{ pl: '14px !important' }}><Typography variant="body2" sx={{ fontWeight: 600 }}>{d.district}</Typography><Typography variant="caption" color="text.secondary">{d.state}</Typography></TableCell>
              <TableCell><LevelChip l={d.level} /></TableCell>
              <TableCell align="right"><Num>{d.n_high}</Num><Typography component="span" variant="caption" color="text.secondary">/{d.n_cells}</Typography></TableCell>
              <TableCell sx={{ pr: '14px !important' }}>{d.projected_level == null ? '–' : LEVELS[d.projected_level]}</TableCell>
            </TableRow>))}</TableBody></Table>}
      {sel && <Box sx={{ px: 1.75 }}><DistrictTrend name={sel} /></Box>}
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
    <Card sx={{ mb: 1.5, borderColor: 'primary.main', borderWidth: 1 }}><CardContent sx={{ p: 1.5, '&:last-child': { pb: 1.5 } }}>
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 1 }}>
        <MyLocationIcon aria-hidden="true" sx={{ color: 'primary.main' }} />
        <Typography variant="subtitle2" component="h2" sx={{ flex: 1 }}>Is my location at risk?</Typography>
        <Button size="small" variant="contained" onClick={gps}>Use GPS</Button>
        <Button size="small" variant="outlined" onClick={() => ctx.startPick((lo, la) => check(la, lo))}>Pick on map</Button>
      </Stack>
      {res && (res.inside ? <Box sx={{ mt: 1.25 }} role="status">
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}><LevelChip l={res.level} /><Typography variant="body2">{res.district}, {res.state} · susceptibility {res.susceptibility_class}</Typography>{res.simulated && <SimChip />}</Stack>
        <Typography variant="body2" sx={{ mt: 0.75 }}>{res.advice}</Typography>
      </Box> : <Typography variant="body2" sx={{ mt: 1 }} role="status">{res.message}</Typography>)}
    </CardContent></Card>)
}

function DistrictTrend({ name }: { name: string }) {
  const { t: T } = useTokens()
  const [rows, setRows] = useState<any[] | null>(null)
  useEffect(() => { setRows(null); api(`/api/districts/${encodeURIComponent(name)}/history?days=7`).then(r => setRows(r.rows)).catch(() => setRows([])) }, [name])
  if (rows === null) return <RowsSkeleton rows={3} />
  if (rows.length < 2) return <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>{name}: risk history builds up with each full weather refresh (every 6 h); {rows.length} point(s) so far.</Typography>
  const data = rows.map(r => ({ t: r.ts.slice(5, 16).replace('T', ' '), level: r.level }))
  return (<Box sx={{ mt: 1 }}>
    <Typography variant="caption" sx={{ fontWeight: 700 }}>{name}: district level, last 7 days (live refreshes only)</Typography>
    <Box sx={{ height: 120 }}><ResponsiveContainer>
      <LineChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke={T.chartGrid} vertical={false} />
        <XAxis dataKey="t" tick={{ fontSize: 10, fill: T.chartAxis }} stroke={T.chartGrid} minTickGap={24} />
        <YAxis domain={[0, 3]} ticks={[0, 1, 2, 3]} tickFormatter={(v: number) => LEVELS[v]} tick={{ fontSize: 10, fill: T.chartAxis }} stroke={T.chartGrid} width={70} />
        <RTooltip formatter={(v: any) => [LEVELS[v], 'level']} contentStyle={{ background: T.surface, border: `1px solid ${T.border}`, borderRadius: 8, color: T.text }} />
        <Line type="stepAfter" dataKey="level" stroke={MAP.route} strokeWidth={2} dot={{ r: 3 }} />
      </LineChart></ResponsiveContainer></Box>
  </Box>)
}

export function AlertFeed({ ctx }: { ctx: Ctx }) {
  const [filter, setFilter] = useState<'active' | 'all'>('active')
  const shown = ctx.alerts.filter(a => filter === 'all' || a.status === 'active' || a.status === 'acknowledged')
  const canNotify = typeof window !== 'undefined' && 'Notification' in window
  return (
    <Section title={t('alerts', ctx.lang) + ` · ${ctx.lang.toUpperCase()}`} right={<Stack direction="row" spacing={0.5}>
      <Chip size="small" label="Active" color={filter === 'active' ? 'primary' : 'default'} variant={filter === 'active' ? 'filled' : 'outlined'} onClick={() => setFilter('active')} aria-pressed={filter === 'active'} />
      <Chip size="small" label="All" color={filter === 'all' ? 'primary' : 'default'} variant={filter === 'all' ? 'filled' : 'outlined'} onClick={() => setFilter('all')} aria-pressed={filter === 'all'} />
      {canNotify && Notification.permission === 'default' && <Chip size="small" variant="outlined" label="Notify me" onClick={() => Notification.requestPermission().then(() => ctx.refresh())} />}
    </Stack>}>
      {shown.length === 0 && <EmptyState icon={<CheckIcon fontSize="small" sx={{ color: 'success.main' }} />} text={filter === 'active' ? 'No active alerts. Every district is below the alert level.' : t('no_alerts', ctx.lang)} />}
      <Stack spacing={1}>
        {shown.slice(0, 15).map((a, i) => (
          <Card key={a.id} className="alert-in" style={{ animationDelay: `${Math.min(i, 6) * 35}ms` }} sx={{ borderLeft: `4px solid ${a.kind === 'clear' ? LEVEL_COLORS[0] : LEVEL_COLORS[a.level]}`, bgcolor: 'background.default' }}>
            <CardContent sx={{ p: 1.25, '&:last-child': { pb: 1 } }}>
              <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center', mb: 0.75, flexWrap: 'wrap', rowGap: 0.5 }}>
                {a.kind === 'clear' ? <LevelChip l={0} label="All-clear" /> : <LevelChip l={a.level} />}
                <Chip size="small" variant="outlined" label={a.kind} sx={{ textTransform: 'capitalize' }} />
                {!!a.simulated && <SimChip />}
                <Typography variant="caption" color="text.secondary" sx={{ flex: 1, textAlign: 'right' }}><Num weight={500}>{a.created_at.slice(5, 16).replace('T', ' ')}</Num></Typography>
              </Stack>
              <Typography variant="body2" sx={{ lineHeight: 1.5 }}>{a.messages[ctx.lang] || a.messages.en}</Typography>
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
  const can = needRole(ctx, 'officer')
  const run = async (fn: () => Promise<any>, msg: string) => {
    setBusy(true)
    try { const r = await fn(); await ctx.refresh(); const n = r?.new_alerts?.length || 0; ctx.notify(`${msg}${n ? ` · ${n} new alert(s)` : ''}`, n ? 'warning' : 'success') }
    catch (e: any) { ctx.notify(e.message, 'error') } finally { setBusy(false) }
  }
  return (<>
    {!can && <Alert severity="info" sx={{ mb: 1.5 }}>Log in as <b>officer</b> or <b>admin</b> to run simulations.</Alert>}
    <Alert severity="warning" sx={{ mb: 1.5 }}>Simulated rainfall is added on top of current rainfall. Every output is labelled <b>SIMULATED</b>.</Alert>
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
        <Box sx={{ px: 0.5 }}><Stack direction="row" sx={{ alignItems: 'baseline' }}><Typography variant="body2" sx={{ flex: 1 }} id="sim-mm">Rainfall</Typography><Num size={15}>{mm} mm/day</Num></Stack>
          <Slider aria-labelledby="sim-mm" value={mm} min={0} max={400} step={10} onChange={(_, v) => setMm(v as number)} marks={[{ value: 64.5, label: 'heavy' }, { value: 115.6, label: 'v. heavy' }, { value: 204.5, label: 'extreme' }]} sx={{ '& .MuiSlider-markLabel': { fontSize: 11 } }} />
          <Typography variant="caption" color="text.secondary">IMD "extremely heavy" ≥ 204.5 mm/day</Typography></Box>
        <Box sx={{ px: 0.5 }}><Stack direction="row" sx={{ alignItems: 'baseline' }}><Typography variant="body2" sx={{ flex: 1 }} id="sim-days">Duration</Typography><Num size={15}>{days} day{days > 1 ? 's' : ''}</Num></Stack>
          <Slider aria-labelledby="sim-days" value={days} min={1} max={7} step={1} marks onChange={(_, v) => setDays(v as number)} /></Box>
        <Stack direction="row" spacing={1}>
          <Button variant="contained" disabled={!can || busy || (target === 'custom' && !custom)}
            onClick={() => run(() => api('/api/simulate', { method: 'POST', json: { target, mm_per_day: mm, days, lon: custom?.lon, lat: custom?.lat, radius_km: radius } }), 'Simulation applied')}>Run simulation</Button>
          <Button variant="outlined" disabled={!can || busy} onClick={() => run(() => api('/api/simulate/reset', { method: 'POST' }), 'Simulation cleared')}>Clear</Button>
        </Stack>
        {busy && <LinearProgress />}
      </Stack>
    </Section>
    <Section title="Replay a historical date (real IMD rainfall)">
      <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
        <TextField size="small" type="date" value={day} onChange={e => setDay(e.target.value)} />
        <Button variant="outlined" disabled={!can || busy} onClick={() => run(() => api('/api/replay', { method: 'POST', json: { day } }), `Replaying ${day}`)}>Replay</Button>
        <Button disabled={!can || busy} onClick={() => run(() => api('/api/live', { method: 'POST' }), 'Back to current conditions')}>Current</Button>
      </Stack>
    </Section>
    <EventExplorer ctx={ctx} can={!!can} />
    <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>Live feeds, field sensors and the simulated storm feed are in the <b>Live</b> tab.</Typography>
  </>)
}

/** The Sikkim-pilot backtest made visible: every documented landslide, whether the model alerted, one-click replay. */
function EventExplorer({ ctx, can }: { ctx: Ctx; can: boolean }) {
  const ev: any[] = ctx.events
  const [res, setRes] = useState<'all' | 'hit' | 'miss'>('all')
  const [year, setYear] = useState('all')
  const [dist, setDist] = useState('all')
  const [q, setQ] = useState('')
  if (!ev.length) return null
  const hits = ev.filter(e => e.hit).length
  const years = [...new Set(ev.map(e => e.date.slice(0, 4)))].sort()
  const dists = [...new Set(ev.map(e => e.district).filter(Boolean))].sort()
  const shown = ev.filter(e => (res === 'all' || (res === 'hit') === !!e.hit) && (year === 'all' || e.date.startsWith(year))
    && (dist === 'all' || e.district === dist) && (!q || `${e.title} ${e.district}`.toLowerCase().includes(q.toLowerCase())))
  const today = ctx.replay ? ev.filter(e => e.date === ctx.replay) : []
  const lvl = (d: string) => ctx.districts.find(x => x.district === d)?.level
  return (
    <Section title="Past landslides: did the model warn?">
      <Typography variant="body2">
        The model raised a district alert on the day or the day before for <b>{hits} of {ev.length}</b> documented landslides in the
        Sikkim pilot, 2007–2016 (detection rate <Num>{(hits / ev.length).toFixed(2)}</Num>). Misses are listed too.</Typography>
      {today.length > 0 && <Alert severity="info" icon={false} sx={{ mt: 1 }}>
        <b>Replaying {ctx.replay}.</b> {today.map(e => <Box key={e.event_id} component="span" sx={{ display: 'block', mt: 0.5 }}>
          {e.title}: backtest <b>{e.hit ? 'HIT' : 'MISS'}</b>{lvl(e.district) != null ? <> · {e.district} on this day: <b>{LEVELS[lvl(e.district)]}</b></> : null}</Box>)}
        <Typography variant="caption" component="div" sx={{ mt: 0.5 }}>The backtest also counts an alert on the day before, so a hit can show a lower level on the event day itself.</Typography>
      </Alert>}
      <Stack direction="row" spacing={0.5} sx={{ mt: 1.25, flexWrap: 'wrap', rowGap: 0.75, alignItems: 'center' }}>
        {(['all', 'hit', 'miss'] as const).map(k => <Chip key={k} size="small" label={{ all: `All ${ev.length}`, hit: `Hits ${hits}`, miss: `Misses ${ev.length - hits}` }[k]}
          color={res === k ? 'primary' : 'default'} variant={res === k ? 'filled' : 'outlined'} onClick={() => setRes(k)} aria-pressed={res === k} />)}
        <Select size="small" value={year} onChange={e => setYear(e.target.value)} aria-label="Year" sx={{ height: 28, fontSize: 13 }}>
          <MenuItem value="all">All years</MenuItem>{years.map(y => <MenuItem key={y} value={y}>{y}</MenuItem>)}</Select>
        <Select size="small" value={dist} onChange={e => setDist(e.target.value)} aria-label="District" sx={{ height: 28, fontSize: 13 }}>
          <MenuItem value="all">All districts</MenuItem>{dists.map(d => <MenuItem key={d} value={d}>{d}</MenuItem>)}</Select>
      </Stack>
      <TextField size="small" fullWidth placeholder="Search place" value={q} onChange={e => setQ(e.target.value)} sx={{ mt: 1 }} slotProps={{ htmlInput: { 'aria-label': 'Search landslide events' } }} />
      <Box sx={{ maxHeight: 280, overflow: 'auto', mt: 1, border: '1px solid', borderColor: 'divider', borderRadius: 2 }}>
        {shown.length === 0 && <Typography variant="body2" color="text.secondary" sx={{ p: 1 }}>No events match.</Typography>}
        {shown.map(e => <Box key={e.event_id} sx={{ px: 1, py: 0.75, display: 'flex', gap: 1, alignItems: 'center', borderBottom: '1px solid', borderColor: 'divider', '&:last-of-type': { borderBottom: 0 },
          bgcolor: e.date === ctx.replay ? 'action.selected' : undefined }}>
          <Box sx={{ flex: 1, minWidth: 0, cursor: 'pointer' }} role="button" tabIndex={0} onClick={() => ctx.fly([e.lon, e.lat], 10)} onKeyDown={k => k.key === 'Enter' && ctx.fly([e.lon, e.lat], 10)}>
            <Typography variant="body2" sx={{ fontSize: 12.5 }}><Num weight={500}>{e.date}</Num> · {e.title}</Typography>
            <Typography variant="caption" color="text.secondary" component="div">{e.district} · location ±{e.accuracy}
              {e.source && /^https?:\/\//.test(e.source) && <> · <Link href={e.source} target="_blank" rel="noopener noreferrer" onClick={k => k.stopPropagation()}>source</Link></>}</Typography>
          </Box>
          <Chip size="small" sx={{ height: 20, fontSize: 11 }} label={e.hit ? 'hit' : 'miss'} color={e.hit ? 'success' : 'default'} variant={e.hit ? 'filled' : 'outlined'} />
          <Button size="small" disabled={!can} onClick={() => ctx.replayEvent(e.date, e.lon, e.lat)} sx={{ minWidth: 0 }}>Replay</Button>
        </Box>)}
      </Box>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.75 }}>
        Source: NASA Global Landslide Catalog; backtest in ml/backtest.py (hit = district alert on the event day or the day before).
        {!can && ' Log in as officer or admin to replay.'}</Typography>
    </Section>)
}

// ------------------------------------------------------------------ Roads
const STATUS_LEVEL: Record<string, number> = { CONNECTED: 0, DETOUR: 1, 'CUT OFF': 3 }
export function RoadsPanel({ ctx }: { ctx: Ctx }) {
  const c = ctx.conn
  if (!c) return <Alert severity="info">Road network loading or unavailable.</Alert>
  return (<>
    <Section title="Sikkim road connectivity (to Siliguri gateway)">
      <Stack direction="row" spacing={1} sx={{ mb: 1.5 }}>
        {[['Segments blocked', `${c.edges_blocked}`, `of ${c.edges_total}`], ['Length blocked', `${c.km_blocked}`, 'km'],
          ['HQs affected', `${c.hubs.filter((h: any) => h.status !== 'CONNECTED').length}`, `of ${c.hubs.length}`]].map(([l, v, u]) =>
          <Box key={l} sx={{ flex: 1, bgcolor: 'background.default', border: '1px solid', borderColor: 'divider', borderRadius: 2, px: 1.25, py: 0.75 }}>
            <Typography variant="caption" color="text.secondary" component="div">{l}</Typography>
            <Num size={18}>{v}</Num> <Typography component="span" variant="caption" color="text.secondary">{u}</Typography></Box>)}
      </Stack>
      <Table size="small" sx={tableSx}><TableHead><TableRow><TableCell>District HQ</TableCell><TableCell>Status</TableCell><TableCell align="right">Normal km</TableCell><TableCell align="right">Now km</TableCell></TableRow></TableHead>
        <TableBody>{c.hubs.map((h: any) => (
          <TableRow key={h.hub} hover tabIndex={0} sx={{ cursor: 'pointer' }} onClick={() => ctx.fly([h.lon, h.lat], 10)} onKeyDown={e => e.key === 'Enter' && ctx.fly([h.lon, h.lat], 10)}>
            <TableCell sx={{ fontWeight: 600 }}>{h.hub}</TableCell>
            <TableCell><LevelChip l={STATUS_LEVEL[h.status] ?? 0} label={h.status} /></TableCell>
            <TableCell align="right"><Num weight={500}>{h.base_km ?? '–'}</Num></TableCell><TableCell align="right"><Num>{h.current_km ?? '—'}</Num></TableCell>
          </TableRow>))}</TableBody></Table>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>Rule: {c.rule}.</Typography>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
        Map: red dashed = blocked segment (model); solid red / green = officer report; blue = alternate route for DETOUR districts; black dashed = normal route of affected districts.
        Routing on OSM trunk–unclassified roads (NetworkX Dijkstra); Moderate-risk segments carry a 50% time penalty.</Typography>
    </Section>
    <RoadReports ctx={ctx} />
  </>)
}

const roadName = (e: any) => [e.ref, e.name].filter(Boolean).join(' ') || (e.highway ? `${e.highway} road` : 'Road segment')

/** Officer road reports: ground truth overrides the model for routing (blocked = debris seen, open = seen passable). */
function RoadReports({ ctx }: { ctx: Ctx }) {
  const can = needRole(ctx, 'officer')
  const reps: any[] = ctx.roads?.overrides || []
  const [seg, setSeg] = useState<any>(null)
  const [status, setStatus] = useState<'blocked' | 'clear'>('blocked')
  const [reason, setReason] = useState('')
  const [hours, setHours] = useState(24)
  const [test, setTest] = useState(true)
  const [busy, setBusy] = useState(false)
  const pick = () => ctx.startPick(async (lon, lat) => {
    try {
      const e = await api(`/api/roads/nearest?lon=${lon}&lat=${lat}`)
      setSeg(e); setStatus(e.override === 'blocked' || (!e.override && !e.model_blocked) ? 'blocked' : 'clear'); ctx.fly([e.lon, e.lat], 12.5)
    } catch (e: any) { ctx.notify(e.message, 'warning') }
  })
  const act = async (fn: () => Promise<any>, ok: string) => {
    setBusy(true)
    try { await fn(); await ctx.refresh(); ctx.notify(ok, 'success') } catch (e: any) { ctx.notify(e.message, 'error') } finally { setBusy(false) }
  }
  const submit = () => act(async () => {
    await api('/api/roads/overrides', { method: 'POST', json: { eid: seg.eid, status, reason, hours, simulated: test } })
    setSeg(null); setReason('')
  }, status === 'blocked' ? 'Road reported blocked; routes recomputed' : 'Road reported open; routes recomputed')
  return (
    <Section title="Officer road reports" right={reps.length ? <Chip size="small" label={`${reps.length} active`} /> : undefined}>
      {ctx.replay && <Alert severity="info" sx={{ mb: 1 }}>Replaying {ctx.replay}: officer reports describe the road today, so they are not applied to the replay.</Alert>}
      {reps.length === 0 ? <Typography variant="body2" color="text.secondary">No active reports. The road status above comes from the risk model only.</Typography> :
        <Stack spacing={0.75}>{reps.map(o => (
          <Box key={o.eid} sx={{ display: 'flex', gap: 1, alignItems: 'flex-start', border: '1px solid', borderColor: 'divider', borderRadius: 2, p: 1, bgcolor: 'background.default' }}>
            <Box sx={{ flex: 1, minWidth: 0, cursor: 'pointer' }} role="button" tabIndex={0} onClick={() => ctx.fly([o.lon, o.lat], 12.5)} onKeyDown={e => e.key === 'Enter' && ctx.fly([o.lon, o.lat], 12.5)}>
              <Stack direction="row" spacing={0.5} sx={{ alignItems: 'center', flexWrap: 'wrap', rowGap: 0.5 }}>
                {o.status === 'blocked' ? <LevelChip l={3} label="Blocked (reported)" /> : <LevelChip l={0} label="Open (reported)" />}
                {o.simulated && <SimChip />}
                <Typography variant="body2" sx={{ fontWeight: 600 }}>{roadName(o)}</Typography>
              </Stack>
              {o.reason && <Typography variant="body2" sx={{ mt: 0.5 }}>{o.reason}</Typography>}
              <Typography variant="caption" color="text.secondary" component="div">
                {o.created_by} · {o.created_at.slice(5, 16).replace('T', ' ')} · expires {o.expires_at.slice(5, 16).replace('T', ' ')}
                {o.status === 'clear' && o.model_blocked ? ' · model still rates this segment High' : ''}</Typography>
            </Box>
            {can && <Button size="small" disabled={busy} onClick={() => act(() => api(`/api/roads/overrides/${o.eid}`, { method: 'DELETE' }), 'Report removed; routes recomputed')}>Remove</Button>}
          </Box>))}</Stack>}
      {!can ? <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>Officers can report a road blocked or open; citizens can file a field report instead.</Typography> :
        !seg ? <Button size="small" variant="outlined" sx={{ mt: 1.25 }} onClick={pick}>Report a road…</Button> :
          <Card sx={{ mt: 1.25, bgcolor: 'background.default' }}><CardContent sx={{ p: 1.25, '&:last-child': { pb: 1.25 } }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>{roadName(seg)}</Typography>
            <Typography variant="caption" color="text.secondary" component="div">
              {seg.length_m} m segment, {seg.distance_m} m from your point · model: {LEVELS[seg.model_level]}{seg.model_blocked ? ' (blocked)' : ''}</Typography>
            <Stack direction="row" spacing={0.75} sx={{ mt: 1 }}>
              <Chip label="Blocked: debris seen" color={status === 'blocked' ? 'error' : 'default'} variant={status === 'blocked' ? 'filled' : 'outlined'} onClick={() => setStatus('blocked')} aria-pressed={status === 'blocked'} />
              <Chip label="Open: seen passable" color={status === 'clear' ? 'success' : 'default'} variant={status === 'clear' ? 'filled' : 'outlined'} onClick={() => setStatus('clear')} aria-pressed={status === 'clear'} />
            </Stack>
            <TextField size="small" fullWidth label="What did you see?" value={reason} onChange={e => setReason(e.target.value)} slotProps={{ htmlInput: { maxLength: 300 } }} sx={{ mt: 1.25 }} />
            <Stack direction="row" spacing={1} sx={{ mt: 1.25, alignItems: 'center', flexWrap: 'wrap', rowGap: 1 }}>
              <Select size="small" value={hours} onChange={e => setHours(+e.target.value)} aria-label="Report expires after">
                {[6, 24, 72, 168].map(h => <MenuItem key={h} value={h}>Expires in {h < 48 ? `${h} h` : `${h / 24} days`}</MenuItem>)}
              </Select>
              <FormControlLabel control={<Switch size="small" checked={test} onChange={e => setTest(e.target.checked)} />} label={<Typography variant="body2">Test entry (labelled SIMULATED)</Typography>} />
            </Stack>
            <Stack direction="row" spacing={1} sx={{ mt: 1.25 }}>
              <Button variant="contained" disabled={busy} onClick={submit}>Submit report</Button>
              <Button disabled={busy} onClick={() => setSeg(null)}>Cancel</Button>
              <Button disabled={busy} onClick={pick}>Pick again</Button>
            </Stack>
          </CardContent></Card>}
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
        A report of debris blocks the segment whatever the model says; a report that it is open lifts the model's block and travel penalty.
        Reports expire, and they are ignored while replaying a past date.</Typography>
    </Section>)
}

// ------------------------------------------------------------------ Priority
export function PriorityPanel({ ctx }: { ctx: Ctx }) {
  const p = ctx.priority
  if (!p) return <Alert severity="info">Loading…</Alert>
  const rows = p.rows.filter((r: any) => r.priority > 0)
  return (<>
    <Section title="Emergency prioritisation – settlements (Sikkim pilot)">
      {rows.length === 0 ? <Alert severity="success">No settlement currently has elevated landslide risk or lost road access.</Alert> :
        <Table size="small" sx={tableSx}><TableHead><TableRow><TableCell>#</TableCell><TableCell>Settlement</TableCell><TableCell>Risk</TableCell><TableCell>Access</TableCell><TableCell align="right">Score</TableCell></TableRow></TableHead>
          <TableBody>{rows.map((r: any, i: number) => (
            <TableRow key={r.name + i} hover tabIndex={0} sx={{ cursor: 'pointer' }} onClick={() => ctx.fly([r.lon, r.lat], 11)} onKeyDown={e => e.key === 'Enter' && ctx.fly([r.lon, r.lat], 11)}>
              <TableCell><Num weight={500}>{i + 1}</Num></TableCell>
              <TableCell><Typography variant="body2" sx={{ fontWeight: 600 }}>{r.name}</Typography><Typography variant="caption" color="text.secondary" component="div">{r.place} · {r.district} · pop {r.pop.toLocaleString()}{r.pop_estimated ? '*' : ''}</Typography></TableCell>
              <TableCell><LevelChip l={r.risk_level} /></TableCell>
              <TableCell>{r.cut_off ? <LevelChip l={3} label="Cut off" /> :
                <>{r.detour_pct > 1 ? <LevelChip l={1} label={`Detour +${Math.round(r.detour_pct)}%`} /> : null}
                  <Typography variant="caption" component="div">{r.hosp_km_now == null ? 'no hospital reachable' : `${r.hosp_km_now.toFixed(1)} km to hospital`}</Typography></>}</TableCell>
              <TableCell align="right"><Num>{r.priority.toFixed(2)}</Num></TableCell>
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
    {!ctx.user && <Alert severity="info" sx={{ mb: 1.5 }}>Log in (citizen / officer) to submit reports. Reports are queued on this device until they reach the server.</Alert>}
    <Section title="New geo-tagged field report" right={<FormControlLabel control={<Switch size="small" checked={ctx.forceOffline} onChange={(_, v) => ctx.setForceOffline(v)} />} label={<Typography variant="caption">Force offline</Typography>} />}>
      <Stack spacing={1.25}>
        <Stack direction="row" spacing={1}>
          <TextField select size="small" label="What happened" value={rtype} onChange={e => setRtype(e.target.value)} sx={{ flex: 1 }}>
            {['landslide', 'crack in slope', 'road blocked', 'rockfall', 'water seepage', 'other'].map(x => <MenuItem key={x} value={x}>{x}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Severity" value={sev} onChange={e => setSev(e.target.value)} sx={{ flex: 1 }}>
            {['minor', 'road blocked', 'houses at risk', 'casualties'].map(x => <MenuItem key={x} value={x}>{x}</MenuItem>)}
          </TextField>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center', flexWrap: 'wrap' }}>
          <Button size="small" variant="outlined" onClick={gps}>Use GPS</Button>
          <Button size="small" variant="outlined" onClick={() => ctx.startPick((lon, lat) => setLoc({ lon, lat, acc: null }))}>Pick on map</Button>
          <Typography variant="caption" color={loc ? 'text.primary' : 'text.secondary'}>{loc ? <Num weight={500}>{`${loc.lat.toFixed(4)}, ${loc.lon.toFixed(4)}${loc.acc ? ` ±${Math.round(loc.acc)} m` : ''}`}</Num> : 'Location required'}</Typography>
        </Stack>
        <Button size="small" variant="outlined" component="label">{photo ? `Photo: ${photo.name}` : 'Add photo'}
          <input hidden type="file" accept="image/*" capture="environment" onChange={e => setPhoto(e.target.files?.[0] || null)} /></Button>
        <TextField size="small" multiline minRows={2} label="Note" value={note} onChange={e => setNote(e.target.value)} />
        <Button variant="contained" size="large" disabled={!ctx.user || busy} onClick={submit}>{busy ? 'Saving…' : 'Submit report'}</Button>
      </Stack>
    </Section>
    <Section title={`Offline queue on this device (${queue.length})`} right={<Button size="small" disabled={!queue.length} onClick={syncNow}>Sync now</Button>}>
      {queue.length === 0 ? <EmptyState icon={<CheckIcon fontSize="small" sx={{ color: 'success.main' }} />} text="Nothing waiting. Every report on this device has reached the server." /> :
        queue.map(q => <Typography key={q.client_uuid} variant="body2" sx={{ py: 0.25 }}>{q.rtype} · <Num weight={500}>{q.lat.toFixed(3)}, {q.lon.toFixed(3)}</Num> · {new Date(q.created_at).toLocaleTimeString()}{q.photo ? ' · with photo' : ''}{q.attempts ? ` · ${q.attempts} tries` : ''}</Typography>)}
    </Section>
    {needRole(ctx, 'admin') && <Section title={`Pending review (${pending.length})`}>
      {pending.map(r => (
        <Card key={r.id} sx={{ mb: 1, bgcolor: 'background.default' }}><CardContent sx={{ p: 1.25, '&:last-child': { pb: 1 } }}>
          <Typography variant="body2"><b>{r.rtype}</b> · {r.severity} · by {r.username} · {r.created_at?.slice(0, 16)}</Typography>
          <Typography variant="body2">{r.note}</Typography>
          {r.photo && <img src={`/api/uploads/${r.photo}`} alt={`Photo: ${r.rtype}`} style={{ maxWidth: '100%', maxHeight: 160, marginTop: 6, borderRadius: 6 }} />}
          <Stack direction="row" spacing={1} sx={{ mt: 0.5 }}>
            <Button size="small" variant="contained" onClick={async () => { await api(`/api/reports/${r.id}/review`, { method: 'POST', json: { decision: 'approved' } }); ctx.refresh() }}>Approve</Button>
            <Button size="small" color="error" onClick={async () => { await api(`/api/reports/${r.id}/review`, { method: 'POST', json: { decision: 'rejected' } }); ctx.refresh() }}>Reject</Button>
            <Button size="small" onClick={() => ctx.fly([r.lon, r.lat], 11)}>Show</Button>
          </Stack>
        </CardContent></Card>))}
    </Section>}
    <Typography variant="caption" color="text.secondary" component="div" sx={{ px: 0.5 }}>Approved reports appear on the map as purple dots. Citizen reports need district-admin approval; officer reports are auto-approved.</Typography>
  </>)
}

// ------------------------------------------------------------------ System
export function SystemPanel({ ctx }: { ctx: Ctx }) {
  const h = ctx.health; const m = ctx.meta?.model_metrics
  const [outbox, setOutbox] = useState<any[]>([])
  useEffect(() => { if (needRole(ctx, 'officer')) api('/api/outbox?limit=20').then(setOutbox).catch(() => { }) }, [ctx.alerts.length, ctx.user])
  return (<>
    <Section title="Health">
      {h ? <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 0.75 }}>
        {Object.entries(h.checks).map(([k, v]) => <Chip key={k} size="small" variant="outlined" color={v ? 'success' : 'error'} icon={v ? <CheckIcon aria-hidden="true" /> : <CrossIcon aria-hidden="true" />} label={k.replace(/_/g, ' ')} />)}
      </Stack> : <RowsSkeleton rows={2} />}
      {h && <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>uptime {h.uptime_s}s · last scheduler tick {h.last_tick || '–'} · {Object.entries(h.counts).map(([k, v]) => `${k}: ${v}`).join(' · ')}</Typography>}
    </Section>
    {m && <Section title="Susceptibility model (honest validation)">
      <Table size="small" sx={tableSx}><TableHead><TableRow><TableCell>Model</TableCell><TableCell align="right">Spatial-CV AUC</TableCell><TableCell align="right">PR-AUC</TableCell><TableCell align="right">Sikkim hold-out AUC</TableCell></TableRow></TableHead>
        <TableBody>{[['xgb', 'XGBoost'], ['lr', 'Logistic reg.'], ['slope', 'Slope only']].map(([k, n]) => (
          <TableRow key={k}><TableCell sx={{ fontWeight: k === 'xgb' ? 700 : 400 }}>{n}</TableCell><TableCell align="right"><Num>{m.spatial_cv[k].roc_auc.toFixed(3)}</Num></TableCell><TableCell align="right"><Num weight={500}>{m.spatial_cv[k].pr_auc.toFixed(3)}</Num></TableCell>
            <TableCell align="right"><Num weight={500}>{m.pilot_holdout?.[k]?.roc_auc?.toFixed(3) ?? '–'}</Num></TableCell></TableRow>))}</TableBody></Table>
      <Typography variant="caption" color="text.secondary">{m.n_train} training cells, {m.n_pos} with landslides (base rate {(m.base_rate * 100).toFixed(1)}%). Spatial block CV, 1°×1° blocks. Full results in docs/results.</Typography>
    </Section>}
    {ctx.meta && <Section title="Data sources">
      {ctx.meta.data_sources.map((d: any) => <Box key={d.name} sx={{ py: 0.5, borderBottom: '1px solid', borderColor: 'divider' }}><Typography variant="body2" sx={{ fontWeight: 600 }}>{d.name}</Typography><Typography variant="caption" color="text.secondary">{d.use}</Typography></Box>)}
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.75 }}>Susceptibility: {ctx.meta.summary.susceptibility_source}</Typography>
    </Section>}
    {needRole(ctx, 'officer') && <Section title="Mock SMS outbox (latest)">
      {outbox.length === 0 ? <Typography variant="caption">empty</Typography> : outbox.map(o => <Typography key={o.id} variant="caption" component="div" sx={{ borderBottom: '1px solid', borderColor: 'divider', py: 0.5 }}><Num weight={500}>{o.recipient}</Num> [{o.lang}] {o.status}: {o.body}</Typography>)}
      <Typography variant="caption" color="text.secondary">DEMO subscribers with fake numbers. Real SMS only if TWILIO_* env vars are set.</Typography>
    </Section>}
    <Section title="Downloads (GIS / spreadsheet)">
      <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 1 }}>
        {[['/api/export/risk.geojson?grid=N', 'Risk grid NER (GeoJSON)'], ['/api/export/risk.geojson?grid=S', 'Risk grid Sikkim (GeoJSON)'],
          ['/api/export/risk.csv?grid=N&min_level=1', 'Elevated cells (CSV)'], ['/api/export/districts.csv', 'Districts (CSV)'],
          ['/api/export/villages.csv', 'Village priority (CSV)'], ['/api/roads.geojson?min_level=2', 'Blocked roads (GeoJSON)']].map(([href, label]) =>
          <Button key={href} size="small" variant="outlined" href={href} download startIcon={<DownloadIcon aria-hidden="true" />}>{label}</Button>)}
      </Stack>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>Every file records the scenario, time and a SIMULATED flag. Open GeoJSON in QGIS / geojson.io, CSV in Excel.</Typography>
    </Section>
    {needRole(ctx, 'admin') && <Section title="Demo controls">
      <Button color="error" variant="outlined" onClick={async () => { await api('/api/demo/reset', { method: 'POST' }); ctx.notify('Demo reset: alerts, reports and simulation cleared', 'success'); ctx.refresh() }}>Reset demo</Button>
    </Section>}
  </>)
}
