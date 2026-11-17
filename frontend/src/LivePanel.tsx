// Live tab: freshness of every real-time input, field sensors (register / list), simulated storm feed.
import { useEffect, useState } from 'react'
import {
  Box, Typography, Button, Stack, MenuItem, TextField, Table, TableHead, TableRow, TableCell, TableBody,
  Alert, Switch, FormControlLabel, Slider, Tooltip,
} from '@mui/material'
import type { Ctx } from './App'
import { api } from './api'
import { sensorLabel } from './MapView'
import { Section, SimChip, Num, tableSx, PanelSkeleton, EmptyState } from './ui'
import SensorsIcon from '@mui/icons-material/SensorsOutlined'
import RefreshIcon from '@mui/icons-material/Refresh'
import { LEVEL_FILL } from './theme'

const msAgo = (iso?: string | null) => iso ? Date.now() - new Date(iso).getTime() : Infinity

export function ago(iso?: string | null) {
  const ms = msAgo(iso); if (!isFinite(ms)) return '–'
  const s = Math.max(0, Math.round(ms / 1000))
  if (s < 60) return `${s} s ago`
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 48 * 3600) return `${(s / 3600).toFixed(s < 36000 ? 1 : 0)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

/** Header chip: the freshest *real* rain input in live mode, with every source in the tooltip. */
export function freshness(summary: any, scen: any): { label: string; tooltip: string; stale: boolean } {
  if (scen.mode === 'replay') return { label: `REPLAY ${scen.as_of}`, tooltip: scen.rain_source, stale: false }
  if (scen.mode === 'live-era5') return { label: `ERA5 · data to ${scen.as_of}`, tooltip: scen.rain_source, stale: true }
  if (scen.mode !== 'live') return { label: 'OFFLINE PROXY', tooltip: scen.rain_source, stale: true }
  const r = summary?.realtime || {}
  const nc = r.nowcast?.used ? r.nowcast : null, im = r.imerg?.used ? r.imerg : null, se = r.sensors || {}
  const real = (se.active || 0) - (se.simulated || 0)
  const cands: [string, string | null | undefined][] = [['weather model', scen.fetched_at], ['hourly nowcast', nc?.fetched_at]]
  if (real > 0) cands.push(['field sensors', se.last_ts])
  const [src, ts] = cands.reduce((a, b) => msAgo(b[1]) < msAgo(a[1]) ? b : a)
  const lines = [
    `Weather model (all pixels): fetched ${ago(scen.fetched_at)}`,
    nc ? `Hourly nowcast: ${ago(nc.fetched_at)} (${nc.n_points} points)` : 'Hourly nowcast: not applied',
    im ? `Satellite (IMERG): 24 h ending ${new Date(im.end_utc).toLocaleTimeString()} (${im.age_h} h latency)` : 'Satellite (IMERG): off',
    `Field sensors: ${se.active || 0} active${se.simulated ? ` (${se.simulated} SIMULATED)` : ''}`,
  ]
  const stale = msAgo(ts) > 6 * 3600e3
  return { label: `${stale ? 'STALE' : 'LIVE'} · ${src} ${ago(ts)}${se.active ? ` · ${se.active} sensor${se.active > 1 ? 's' : ''}` : ''}`,
    tooltip: lines.join('\n'), stale }
}

const can = (ctx: Ctx) => !!ctx.user && ['officer', 'admin'].includes(ctx.user.role)
const Dot = ({ ok, warn }: { ok: boolean; warn?: boolean }) =>
  <Box component="span" role="img" aria-label={ok ? 'active' : warn ? 'not current' : 'off'}
    sx={{ display: 'inline-block', width: 9, height: 9, borderRadius: '50%', mr: 0.75, bgcolor: ok ? LEVEL_FILL[0] : warn ? LEVEL_FILL[1] : 'text.disabled', verticalAlign: 'middle' }} />

export function LivePanel({ ctx }: { ctx: Ctx }) {
  const rt = ctx.rt; const [, tick] = useState(0)
  useEffect(() => { const iv = setInterval(() => tick(x => x + 1), 5000); return () => clearInterval(iv) }, [])   // keep "x s ago" moving
  if (!rt) return <PanelSkeleton />
  const f = rt.feeds, ov = rt.overlays, scen = rt.scenario, lr = rt.last_recompute
  const refresh = async (feed: string) => {
    try { const r = await api(`/api/realtime/refresh/${feed}`, { method: 'POST' }); ctx.notify(r.started ? `${feed} refresh started – the map updates by itself when it finishes` : r.detail, 'info') }
    catch (e: any) { ctx.notify(e.message, 'error') }
  }
  const refreshAll = async () => {
    try {
      const r = await api('/api/realtime/refresh/all', { method: 'POST' })
      ctx.notify(r.started ? `Refreshing ${r.feeds.join(', ')} – weather takes ~3–4 min; the map updates as each one finishes` : r.detail, 'info')
      await ctx.refresh()
    } catch (e: any) { ctx.notify(e.message, 'error') }
  }
  const anyRunning = ['weather', 'nowcast', 'imerg'].some(k => f[k]?.running)
  const err = (x: any) => x?.last_result && !x.last_result.ok ? String(x.last_result.error).slice(0, 90) : null
  const rows = [
    { name: 'Field sensors', what: 'rain gauges + soil-moisture probes push readings', lat: 'instant (~1 s)',
      ok: ov.sensors.active - ov.sensors.simulated > 0, when: ov.sensors.last_ts, note: `${ov.sensors.active} active${ov.sensors.simulated ? `, ${ov.sensors.simulated} simulated` : ''}`, feed: null },
    { name: 'Hourly nowcast', what: 'Open-Meteo hourly rain, 0.5° subsample → today', lat: `every ${f.nowcast.every_min} min`,
      ok: !!ov.nowcast?.used, when: ov.nowcast?.fetched_at, note: err(f.nowcast) || (ov.nowcast ? `${ov.nowcast.n_points} points` : 'not fetched yet'), feed: 'nowcast' },
    { name: 'Satellite (IMERG)', what: 'NASA GPM IMERG Early, observed 24 h rain (floor)', lat: `every ${f.imerg.every_min} min, ~4–5 h latency`,
      ok: !!ov.imerg?.used, when: ov.imerg?.end_utc, note: err(f.imerg) || (ov.imerg ? `24 h to ${new Date(ov.imerg.end_utc).toLocaleTimeString()}${ov.imerg.used ? '' : ' (too old to use)'}${f.imerg.enabled ? '' : ' · refresh off'}`
        : !f.imerg.enabled ? 'off – needs a NASA Earthdata login (see README)' : 'not fetched yet'), feed: f.imerg.enabled ? 'imerg' : null },
    { name: 'Weather model', what: 'Open-Meteo, all 565 pixels: 14 d rain, soil moisture, +3 d forecast', lat: `every ${f.weather.every_min / 60} h`,
      ok: scen.mode === 'live' && !scen.stale, when: scen.fetched_at, note: err(f.weather) || scen.mode, feed: 'weather' },
  ]
  return (<>
    <Alert severity="info" sx={{ mb: 1.5 }} role="status">
      Risk is recomputed the moment any input changes and pushed to this page (no reload).
      {lr && <> Last recompute <b>{ago(lr.computed_at)}</b> ({lr.reason}, {lr.compute_ms} ms).</>}
    </Alert>
    <Section title="Real-time inputs" right={can(ctx) ? <Tooltip title="Weather model, then the hourly nowcast, plus satellite rain in parallel (if configured)">
      <span><Button size="small" variant="outlined" startIcon={<RefreshIcon fontSize="small" />} disabled={anyRunning} onClick={refreshAll}>
        {anyRunning ? 'Refreshing…' : 'Refresh all'}</Button></span></Tooltip> : undefined}>
      <Table size="small" sx={{ ...tableSx, '& td': { verticalAlign: 'top' } }}>
        <TableHead><TableRow><TableCell>Source</TableCell><TableCell>Updated</TableCell><TableCell /></TableRow></TableHead>
        <TableBody>{rows.map(r => (
          <TableRow key={r.name}>
            <TableCell><Dot ok={r.ok} warn={!r.ok && !!r.when} /><b>{r.name}</b>
              <Typography variant="caption" color="text.secondary" component="div">{r.what} · {r.lat}</Typography>
              <Typography variant="caption" component="div" sx={{ color: r.note?.includes('fail') || r.note?.includes('Error') || r.note?.includes('skipped') || r.note?.includes('timed out') ? 'error.main' : 'text.secondary' }}>{r.note}</Typography></TableCell>
            <TableCell sx={{ whiteSpace: 'nowrap' }}><Num weight={500}>{ago(r.when)}</Num></TableCell>
            <TableCell>{r.feed && <Button size="small" disabled={!can(ctx) || f[r.feed]?.running} onClick={() => refresh(r.feed!)}>{f[r.feed]?.running ? 'running…' : 'Refresh'}</Button>}</TableCell>
          </TableRow>))}</TableBody>
      </Table>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>
        Open-Meteo calls today ≈ {Math.round(f.openmeteo_quota.used_today)} / {f.openmeteo_quota.daily_budget} budget (free limit 10 000/day).
        Weather models update hourly at best, so polling faster adds no information.
      </Typography>
    </Section>
    <SensorList ctx={ctx} />
    {can(ctx) && <RegisterSensor ctx={ctx} />}
    <StormFeed ctx={ctx} />
  </>)
}

function SensorList({ ctx }: { ctx: Ctx }) {
  const list = [...ctx.sensors].sort((a, b) => (b.current ? 1 : 0) - (a.current ? 1 : 0) || a.sensor_id.localeCompare(b.sensor_id))
  return (
    <Section title={`Field sensors (${list.length})`}>
      {list.length === 0 ? <EmptyState icon={<SensorsIcon fontSize="small" />} text="No sensors yet. Register one below, or start the simulated storm." /> :
        <Table size="small" sx={tableSx}><TableHead><TableRow><TableCell>Sensor</TableCell><TableCell>Now</TableCell><TableCell>Last reading</TableCell></TableRow></TableHead>
          <TableBody>{list.map(s => (
            <TableRow key={s.sensor_id} hover sx={{ cursor: 'pointer' }} onClick={() => ctx.fly([s.lon, s.lat], 10)}>
              <TableCell>{s.name}{s.simulated && <Box component="span" sx={{ ml: 0.75 }}><SimChip label="SIM" /></Box>}
                <Typography variant="caption" color="text.secondary" component="div">{s.sensor_type}{s.in_model ? ' · in risk model' : ''}</Typography></TableCell>
              <TableCell sx={{ whiteSpace: 'nowrap' }}><Num>{sensorLabel(s) || '–'}</Num></TableCell>
              <TableCell sx={{ whiteSpace: 'nowrap' }}>{ago(s.current?.last_ts || s.last_seen)}</TableCell>
            </TableRow>))}</TableBody></Table>}
    </Section>)
}

function RegisterSensor({ ctx }: { ctx: Ctx }) {
  const [id, setId] = useState(''); const [type, setType] = useState('rain_mm')
  const [loc, setLoc] = useState<{ lon: number; lat: number } | null>(null)
  const [key, setKey] = useState<{ id: string; key: string } | null>(null)
  const go = async () => {
    try {
      const r = await api('/api/sensors', { method: 'POST', json: { sensor_id: id, name: id, sensor_type: type, lon: loc!.lon, lat: loc!.lat } })
      setKey({ id: r.sensor_id, key: r.api_key }); ctx.refresh()
    } catch (e: any) { ctx.notify(e.message, 'error') }
  }
  const example = key && `curl -X POST ${location.origin}/api/ingest/readings -H "X-Sensor-Key: ${key.key}" -H "Content-Type: application/json" -d "[{\\"value\\": 12.5}]"`
  return (
    <Section title="Register a field sensor">
      <Stack spacing={1}>
        <Stack direction="row" spacing={1}>
          <TextField size="small" label="Sensor ID" value={id} onChange={e => setId(e.target.value.replace(/[^A-Za-z0-9_.:-]/g, ''))} sx={{ flex: 1 }} />
          <TextField select size="small" label="Type" value={type} onChange={e => setType(e.target.value)} sx={{ flex: 1 }}>
            <MenuItem value="rain_mm">rain gauge – mm since last report</MenuItem>
            <MenuItem value="rain_mm_24h">rain gauge – rolling 24 h mm</MenuItem>
            <MenuItem value="soil_moisture">soil moisture (m³/m³ or %)</MenuItem>
            <MenuItem value="tilt_deg">tiltmeter (stored, not in model)</MenuItem>
            <MenuItem value="piezometer_kpa">piezometer (stored, not in model)</MenuItem>
          </TextField>
        </Stack>
        <Stack direction="row" spacing={1} sx={{ alignItems: 'center' }}>
          <Button size="small" variant="outlined" onClick={() => ctx.startPick((lon, lat) => setLoc({ lon, lat }))}>Pick location</Button>
          <Typography variant="caption" sx={{ flex: 1 }}>{loc ? `${loc.lat.toFixed(4)}, ${loc.lon.toFixed(4)}` : 'no location'}</Typography>
          <Button size="small" variant="contained" disabled={id.length < 3 || !loc} onClick={go}>Register</Button>
        </Stack>
        {key && <Alert severity="success" onClose={() => setKey(null)}>
          Key for <b>{key.id}</b> (shown once – copy it to the device):<Box component="code" sx={{ display: 'block', wordBreak: 'break-all', my: 0.5, fontFamily: 'var(--font-mono)', fontSize: 12.5, p: 0.75, borderRadius: 1, bgcolor: 'background.paper' }}>{key.key}</Box>
          Example: <Box component="code" sx={{ display: 'block', wordBreak: 'break-all', fontSize: 11 }}>{example}</Box>
        </Alert>}
      </Stack>
    </Section>)
}

function StormFeed({ ctx }: { ctx: Ctx }) {
  const [on, setOn] = useState<boolean>(!!ctx.rt?.sim_feed)
  const [mm, setMm] = useState(180)
  useEffect(() => { setOn(!!ctx.rt?.sim_feed) }, [ctx.rt?.sim_feed])
  const set = async (v: boolean) => {
    try {
      await api('/api/sim-feed', { method: 'POST', json: { enabled: v, mm } }); setOn(v)
      ctx.notify(v ? `SIMULATED storm: 3 gauges climb to ${mm} mm/24 h over ~${Math.round(10 * (ctx.rt?.sim_feed_every_s || 5))} s` : 'Simulated sensors removed', v ? 'warning' : 'success')
      ctx.refresh()
    } catch (e: any) { ctx.notify(e.message, 'error') }
  }
  return (
    <Section title="Simulated storm feed (demo)">
      <Typography variant="body2" sx={{ mb: 0.5 }}>Three simulated gauges (Gangtok, Mangan, Kalimpong) and one soil-moisture probe report every {ctx.rt?.sim_feed_every_s || 5} s through the same sensor pipeline. Rain climbs to the peak in 10 steps; watch the map and alerts update by themselves. Everything is labelled SIMULATED.</Typography>
      <Box sx={{ px: 1 }}><Typography variant="caption">Peak: <b>{mm} mm / 24 h</b></Typography>
        <Slider size="small" value={mm} min={50} max={400} step={10} disabled={on} onChange={(_, v) => setMm(v as number)} /></Box>
      <FormControlLabel control={<Switch checked={on} disabled={!can(ctx)} onChange={(_, v) => set(v)} />} label={on ? 'Storm feed running' : 'Start simulated storm'} />
      {!can(ctx) && <Typography variant="caption" color="text.secondary" component="div">Log in as officer or admin to control the feed.</Typography>}
    </Section>)
}
