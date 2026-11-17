import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import type { Map as MLMap, GeoJSONSource } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(workerUrl)
import { LEVEL_COLORS, LEVELS } from './api'
import { MAP, TOKENS } from './theme'

export type RiskArr = { level: number[]; score: number[]; sus: number[]; projected_level?: number[]; projected_levels?: number[][]; forecast_days?: string[] } | null
export type Hub = { hub: string; status: string; lon: number; lat: number; base_route: any; current_route: any }

type Props = {
  riskN: RiskArr; riskS: RiskArr; mode: 'risk' | 'susceptibility' | 'forecast'
  roads: any; hubs: Hub[]; reports: any[]; events: any[]; villages: any[]; glc: any[]; sensors: any[]
  onCellClick: (cellId: string) => void; flyTo: { center: [number, number]; zoom: number; key: number } | null
  onlineBasemap: boolean; pickMode: boolean; onPick: (lon: number, lat: number) => void
  selectedCell: string | null; dark: boolean
  day?: number                        // 0 = today, 1..3 = projected level for that forecast day
  selectedDistrict?: string | null
  pad?: { left: number; bottom: number; top: number }   // floating UI over the map: flights centre in the visible part
  roadReports?: any[]                 // officer road reports (blocked / clear), from /api/roads
  replayDay?: string | null           // date being replayed: landslides recorded on that day get a ring
  onReplay?: (day: string, lon: number, lat: number) => void   // set only when the user may replay (officer/admin)
}

const REPORT_COL = { blocked: '#DC2626', clear: '#16A34A' }

/** Popup body as DOM: escaped HTML plus an optional real button (no inline handlers - CSP forbids them). */
function popupEl(html: string, action?: { label: string; run: () => void }) {
  const el = document.createElement('div'); el.innerHTML = html
  if (action) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'popup-action'; b.textContent = action.label
    b.addEventListener('click', action.run); el.appendChild(b)
  }
  return el
}

const levelColor: any = ['match', ['coalesce', ['feature-state', 'v'], 0], 0, LEVEL_COLORS[0], 1, LEVEL_COLORS[1], 2, LEVEL_COLORS[2], LEVEL_COLORS[3]]
const levelOpacity: any = ['match', ['coalesce', ['feature-state', 'v'], 0], 0, 0.07, 1, 0.45, 2, 0.62, 0.75]
const susColor: any = ['interpolate', ['linear'], ['coalesce', ['feature-state', 's'], 0], 0, MAP.susRamp[0], 0.4, MAP.susRamp[1], 0.7, MAP.susRamp[2], 0.9, MAP.susRamp[3], 1, MAP.susRamp[4]]
/** Escape untrusted text (citizen notes, OSM names) before putting it into popup HTML. */
export const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
const STATUS_COL: Record<string, string> = { CONNECTED: '#16A34A', DETOUR: '#F5B301', 'CUT OFF': '#DC2626' }
/** "212 mm / 24 h" for rain gauges, "0.41 m³/m³" for soil-moisture probes, '' when no reading inside 24 h. */
export const sensorLabel = (s: any) => !s.current ? '' : s.current.kind === 'rain24h_mm'
  ? `${Math.round(s.current.value)} mm / 24 h` : `${(+s.current.value).toFixed(2)} m³/m³`

export default function MapView(p: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const map = useRef<MLMap | null>(null)
  const ready = useRef(false)
  const markers = useRef<maplibregl.Marker[]>([])
  const latest = useRef(p); latest.current = p
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    const m = new maplibregl.Map({
      container: ref.current!, center: [92.9, 26.2], zoom: 5.4, minZoom: 4, maxZoom: 13, attributionControl: false, hash: true,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e9ebe6' } }] },
    })
    map.current = m
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ maxWidth: 100 }), 'top-right')
    m.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Copernicus DEM, ESA WorldCover, IMD, NASA GLC, © OpenStreetMap contributors' }))
    m.on('load', async () => {
      const layers = await fetch('/data/layers.json').then(r => r.json()).catch(() => null)
      m.addSource('osm', { type: 'raster', tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'], tileSize: 256, attribution: '© OpenStreetMap' })
      m.addLayer({ id: 'osm', type: 'raster', source: 'osm', layout: { visibility: 'none' }, paint: { 'raster-opacity': 0.75 } })
      m.addSource('states', { type: 'geojson', data: '/data/states.geojson' })
      m.addLayer({ id: 'states-fill', type: 'fill', source: 'states', paint: { 'fill-color': '#f7f6f1' } })
      if (layers) {
        m.addSource('hs-ner', { type: 'image', url: '/data/hillshade_ner.png', coordinates: layers.hillshade_ner })
        m.addLayer({ id: 'hs-ner', type: 'raster', source: 'hs-ner', paint: { 'raster-opacity': ['interpolate', ['linear'], ['zoom'], 7, 0.9, 8, 0] } })
        m.addSource('hs-sk', { type: 'image', url: '/data/hillshade_sikkim.png', coordinates: layers.hillshade_sikkim })
        m.addLayer({ id: 'hs-sk', type: 'raster', source: 'hs-sk', minzoom: 7, paint: { 'raster-opacity': 0.9 } })
      }
      m.addSource('grid-N', { type: 'geojson', data: '/data/grid_N.geojson' })
      m.addSource('grid-S', { type: 'geojson', data: '/data/grid_S.geojson' })
      m.addLayer({ id: 'grid-N', type: 'fill', source: 'grid-N', paint: { 'fill-antialias': false, 'fill-color': levelColor, 'fill-opacity': ['interpolate', ['linear'], ['zoom'], 7.5, levelOpacity, 8.2, 0] } })
      m.addLayer({ id: 'grid-S', type: 'fill', source: 'grid-S', minzoom: 7.5, paint: { 'fill-antialias': false, 'fill-color': levelColor, 'fill-opacity': levelOpacity } })
      m.addLayer({ id: 'grid-sel', type: 'line', source: 'grid-S', paint: { 'line-color': '#0b0b0b', 'line-width': 2 }, filter: ['==', ['get', 'cell_id'], ''] })
      m.addLayer({ id: 'grid-sel-n', type: 'line', source: 'grid-N', paint: { 'line-color': '#0b0b0b', 'line-width': 2 }, filter: ['==', ['get', 'cell_id'], ''] })
      m.addSource('rivers', { type: 'geojson', data: '/data/rivers.geojson' })
      m.addLayer({ id: 'rivers', type: 'line', source: 'rivers', paint: { 'line-color': '#86b6ef', 'line-width': ['interpolate', ['linear'], ['zoom'], 5, 0.4, 10, 1.6] } })
      m.addSource('districts', { type: 'geojson', data: '/data/districts.geojson' })
      m.addLayer({ id: 'districts', type: 'line', source: 'districts', minzoom: 6.3, paint: { 'line-color': '#898781', 'line-width': 0.7, 'line-dasharray': [3, 2] } })
      m.addLayer({ id: 'districts-sel', type: 'line', source: 'districts', paint: { 'line-color': MAP.route, 'line-width': ['interpolate', ['linear'], ['zoom'], 5, 1.5, 10, 3.5], 'line-opacity': 0.95 }, filter: ['==', ['get', 'name'], ''] })
      m.addLayer({ id: 'states-line', type: 'line', source: 'states', paint: { 'line-color': '#52514e', 'line-width': 1.2 } })
      m.addSource('roads-ner', { type: 'geojson', data: '/data/roads_ner.geojson' })
      m.addLayer({ id: 'roads-ner', type: 'line', source: 'roads-ner', minzoom: 6, maxzoom: 8.5, paint: { 'line-color': '#6b6a66', 'line-width': 0.8 } })
      m.addSource('roads-sk', { type: 'geojson', data: '/data/roads_sikkim.geojson' })
      m.addLayer({ id: 'roads-sk-casing', type: 'line', source: 'roads-sk', minzoom: 10, paint: { 'line-color': '#ffffff', 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 2, 13, 5], 'line-opacity': 0.7 } })
      m.addLayer({ id: 'roads-sk', type: 'line', source: 'roads-sk', minzoom: 8, paint: {
        'line-color': ['match', ['coalesce', ['feature-state', 'lv'], 0], 0, '#7d7c77', 1, '#c98500', 2, '#ec835a', '#d03b3b'],
        'line-opacity': ['match', ['coalesce', ['feature-state', 'lv'], 0], 0, 0.55, 1],
        'line-width': ['interpolate', ['linear'], ['zoom'], 8, ['match', ['coalesce', ['feature-state', 'lv'], 0], 0, 0.6, 1.4], 12, 3] } })
      m.addLayer({ id: 'roads-blocked', type: 'line', source: 'roads-sk', minzoom: 7,
        paint: { 'line-color': MAP.blocked, 'line-width': ['interpolate', ['linear'], ['zoom'], 7, 2, 12, 5], 'line-dasharray': [1.5, 1],
          // ov: 1 = officer reported blocked (drawn by road-reports), 2 = reported open (model block lifted)
          'line-opacity': ['case', ['==', ['coalesce', ['feature-state', 'ov'], 0], 2], 0, ['>=', ['coalesce', ['feature-state', 'lv'], 0], 2], 1, 0] } })
      m.addSource('road-reports', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'road-reports-line', type: 'line', source: 'road-reports', filter: ['==', ['geometry-type'], 'LineString'],
        paint: { 'line-color': ['match', ['get', 'status'], 'blocked', REPORT_COL.blocked, REPORT_COL.clear], 'line-width': ['interpolate', ['linear'], ['zoom'], 7, 3, 12, 7] } })
      m.addLayer({ id: 'road-reports-pt', type: 'circle', source: 'road-reports', filter: ['==', ['geometry-type'], 'Point'],
        paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 6, 5, 12, 9], 'circle-color': ['case', ['get', 'sim'], '#ffffff', ['match', ['get', 'status'], 'blocked', REPORT_COL.blocked, REPORT_COL.clear]],
          'circle-stroke-color': ['match', ['get', 'status'], 'blocked', REPORT_COL.blocked, REPORT_COL.clear], 'circle-stroke-width': 3 } })
      m.addSource('routes', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'route-base', type: 'line', source: 'routes', filter: ['==', ['get', 'kind'], 'base'], paint: { 'line-color': '#0F172A', 'line-width': 2, 'line-dasharray': [2, 2], 'line-opacity': 0.6 } })
      m.addLayer({ id: 'route-alt', type: 'line', source: 'routes', filter: ['==', ['get', 'kind'], 'alt'], paint: { 'line-color': MAP.route, 'line-width': 4, 'line-opacity': 0.9 } })
      m.addSource('glc', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'glc', type: 'circle', source: 'glc', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 2.5, 10, 6], 'circle-color': MAP.glc, 'circle-opacity': 0.8,
        'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1 } })
      m.addSource('events', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'events', type: 'circle', source: 'events', minzoom: 7.2,   // pilot backtest events: hidden NER-wide (they crowd Sikkim)
        paint: { 'circle-radius': 3.5, 'circle-color': '#ffffff', 'circle-stroke-color': MAP.glc, 'circle-stroke-width': 1.5 } })
      m.addSource('event-focus', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'event-focus', type: 'circle', source: 'event-focus', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 9, 10, 16], 'circle-color': 'rgba(0,0,0,0)',
        'circle-stroke-color': MAP.glc, 'circle-stroke-width': 3 } })
      m.addSource('villages', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'villages', type: 'circle', source: 'villages', minzoom: 7.5, paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'rank'], 1, 9, 10, 6, 40, 4],
        'circle-color': '#ffffff', 'circle-stroke-width': 2.5,
        'circle-stroke-color': ['case', ['get', 'cut_off'], MAP.blocked, ['>', ['get', 'detour_pct'], 1], '#B45309', MAP.village] } })
      m.addSource('reports', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'reports', type: 'circle', source: 'reports', paint: { 'circle-radius': 7, 'circle-color': ['match', ['get', 'status'], 'approved', MAP.report, '#94A3B8'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      m.addSource('sensors', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'sensors', type: 'circle', source: 'sensors', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 4, 10, 8],
        'circle-color': ['case', ['get', 'sim'], '#ffffff', ['get', 'stale'], '#94A3B8', MAP.sensor],
        'circle-stroke-color': ['case', ['get', 'stale'], '#64748B', MAP.sensor], 'circle-stroke-width': ['case', ['get', 'sim'], 3, 2] } })
      ready.current = true; setLoaded(true)
      ref.current?.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show')   // start collapsed (i button)
      ref.current?.querySelector('.maplibregl-ctrl-attrib')?.removeAttribute('open')
      applyTheme()
      applyAll()
    })
    const zoomClass = () => ref.current?.classList.toggle('zoomed-out', m.getZoom() < 7.2)
    m.on('zoom', zoomClass); zoomClass()
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 8 })
    const hover = (grid: 'N' | 'S') => (e: any) => {
      const f = e.features?.[0]; if (!f) return
      const r = grid === 'N' ? latest.current.riskN : latest.current.riskS; if (!r) return
      const i = f.id as number; const lv = r.level[i]
      m.getCanvas().style.cursor = 'pointer'
      popup.setLngLat(e.lngLat).setHTML(`<b>${LEVELS[lv]}</b> risk · score ${r.score[i].toFixed(2)}<br/>susceptibility rank ${r.sus[i].toFixed(2)}<br/><span class="muted">click for details</span>`).addTo(m)
    }
    m.on('mousemove', 'grid-S', hover('S'))
    m.on('mousemove', 'grid-N', (e: any) => { if (m.getZoom() < 8) hover('N')(e) })
    for (const l of ['grid-S', 'grid-N']) m.on('mouseleave', l, () => { popup.remove(); m.getCanvas().style.cursor = '' })
    m.on('click', (e: any) => {
      if (latest.current.pickMode) { latest.current.onPick(e.lngLat.lng, e.lngLat.lat); return }
      const fs = m.queryRenderedFeatures(e.point, { layers: ['sensors', 'road-reports-pt', 'road-reports-line', 'reports', 'villages', 'events', 'glc', 'grid-S', 'grid-N'].filter(l => m.getLayer(l)) })
      const sen = fs.find((f: any) => f.layer.id === 'sensors')
      if (sen) {
        const s: any = sen.properties
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>${esc(s.name)}</b>${s.sim ? ' <b style="color:#DC2626">SIMULATED</b>' : ''}<br/>${esc(s.sensor_type)} · ${esc(s.label || 'no reading in 24 h')}<br/><span class="muted">last reading ${esc(s.last_seen || '–')}${s.in_model ? ' · feeds risk model' : ''}</span>`).addTo(m)
        return
      }
      const rr = fs.find((f: any) => f.layer.id === 'road-reports-pt' || f.layer.id === 'road-reports-line')
      if (rr) {
        const o: any = rr.properties
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>Officer report: road ${o.status === 'blocked' ? 'blocked' : 'open'}</b>${o.sim ? ' <b style="color:#DC2626">SIMULATED</b>' : ''}<br/>${esc(o.road)}${o.reason ? ' · ' + esc(o.reason) : ''}<br/><span class="muted">by ${esc(o.by)} · ${esc(String(o.at).replace('T', ' '))} · until ${esc(String(o.until).replace('T', ' '))}</span>`).addTo(m)
        return
      }
      const replayAction = (g: any) => latest.current.onReplay && g.date
        ? { label: `Replay ${g.date}`, run: () => latest.current.onReplay!(g.date, +g.lon, +g.lat) } : undefined
      const bt = fs.find((f: any) => f.layer.id === 'events')
      if (bt) {
        const g: any = bt.properties
        const res = g.hit === true || g.hit === 'true' ? '<b style="color:#16A34A">HIT</b>: district alert on the day or the day before' : '<b>MISS</b>: no district alert on the day or the day before'
        new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(popupEl(`<b>${esc(g.date)}</b> ${esc(g.title)}<br/>${esc(g.district)} · location ±${esc(g.accuracy)}<br/>Backtest: ${res}<br/><span class="muted">NASA GLC, Sikkim pilot backtest</span><br/>`, replayAction(g))).addTo(m)
        return
      }
      const gl = fs.find((f: any) => f.layer.id === 'glc')
      if (gl) {
        const g: any = gl.properties
        const src = typeof g.source === 'string' && /^https?:\/\//.test(g.source) ? `<br/><a href="${esc(g.source)}" target="_blank" rel="noopener noreferrer">source</a>` : ''
        new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(popupEl(`<b>${esc(g.date)}</b> ${esc(g.title)}<br/>${esc(g.state)} · trigger ${esc(g.trigger)} · size ${esc(g.size)} · location ±${esc(g.accuracy)}${g.fatalities ? ' · deaths ' + esc(g.fatalities) : ''}${src}<br/><span class="muted">NASA Global Landslide Catalog</span><br/>`, replayAction(g))).addTo(m)
        return
      }
      const vil = fs.find((f: any) => f.layer.id === 'villages')
      if (vil) {
        const v: any = vil.properties
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>#${esc(v.rank)} ${esc(v.name)}</b> (${esc(v.place)})<br/>priority ${(+v.priority).toFixed(2)} · pop ${v.pop}${v.pop_estimated ? ' (est.)' : ''}<br/>${v.cut_off ? '<b style="color:#DC2626">cut off</b>' : v.detour_pct > 1 ? 'detour +' + Math.round(v.detour_pct) + '%' : ''} · risk ${esc(v.risk_level_name)}`).addTo(m)
        return
      }
      const rep = fs.find((f: any) => f.layer.id === 'reports')
      if (rep) {
        const pr: any = rep.properties
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>Field report: ${esc(pr.rtype)}</b> (${esc(pr.status)})<br/>${esc(pr.note)}<br/>${pr.photo ? `<img src="/api/uploads/${encodeURIComponent(pr.photo)}" style="max-width:200px;margin-top:4px"/>` : ''}`).addTo(m)
        return
      }
      const s = fs.find((f: any) => f.layer.id === 'grid-S' && m.getZoom() >= 7.5) || fs.find((f: any) => f.layer.id === 'grid-N')
      if (s) latest.current.onCellClick(String(s.properties!.cell_id))
    })
    return () => m.remove()
  }, [])

  // Last values written per grid: real-time pushes arrive every few seconds during a storm, so only cells whose
  // level/susceptibility changed get a new feature-state (setting all ~11 700 cells each time is the slow part).
  const painted = useRef<Record<string, { v: number[]; s: number[] }>>({})
  const reportedIds = useRef<number[]>([])
  function applyGrid(src: 'grid-N' | 'grid-S', r: RiskArr) {
    const m = map.current; if (!m || !ready.current || !r) return
    const mode = latest.current.mode
    const day = latest.current.day || 0
    const vals = day > 0 && r.projected_levels?.[day - 1] ? r.projected_levels[day - 1] : mode === 'forecast' && r.projected_level ? r.projected_level : r.level
    const prev = painted.current[src]
    for (let i = 0; i < r.level.length; i++)
      if (!prev || prev.v[i] !== vals[i] || prev.s[i] !== r.sus[i]) m.setFeatureState({ source: src, id: i }, { v: vals[i], s: r.sus[i] })
    painted.current[src] = { v: vals.slice(), s: r.sus.slice() }
    const layer = src
    m.setPaintProperty(layer, 'fill-color', mode === 'susceptibility' ? susColor : levelColor)
    const op: any = mode === 'susceptibility' ? 0.7 : levelOpacity
    m.setPaintProperty(layer, 'fill-opacity', src === 'grid-N' ? ['interpolate', ['linear'], ['zoom'], 7.5, op, 8.2, 0] : op)
  }

  /** Basemap + neutral marks follow the light/dark theme; risk fills and status colours stay the same. */
  function applyTheme() {
    const m = map.current; if (!m || !ready.current) return
    const dark = latest.current.dark, T = TOKENS[dark ? 'dark' : 'light']
    const set = (l: string, k: string, v: any) => { if (m.getLayer(l)) m.setPaintProperty(l, k as any, v) }
    set('bg', 'background-color', T.mapBg)
    set('states-fill', 'fill-color', T.land)
    for (const l of ['hs-ner', 'hs-sk']) { set(l, 'raster-brightness-max', dark ? 0.42 : 1); set(l, 'raster-contrast', dark ? 0.15 : 0) }
    set('rivers', 'line-color', T.river)
    set('districts', 'line-color', T.district)
    set('states-line', 'line-color', T.stateLine)
    set('roads-ner', 'line-color', T.road)
    set('roads-sk-casing', 'line-color', dark ? '#0B1220' : '#FFFFFF')
    set('roads-sk', 'line-color', ['match', ['coalesce', ['feature-state', 'lv'], 0], 0, T.roadQuiet, 1, '#B45309', 2, LEVEL_COLORS[2], LEVEL_COLORS[3]])
    for (const l of ['grid-sel', 'grid-sel-n']) set(l, 'line-color', T.text)
    set('route-base', 'line-color', T.text)
    for (const l of ['villages', 'events']) set(l, 'circle-color', T.surface)
    for (const l of ['glc', 'reports']) set(l, 'circle-stroke-color', T.surface)
    set('sensors', 'circle-color', ['case', ['get', 'sim'], T.surface, ['get', 'stale'], '#94A3B8', MAP.sensor])
  }
  useEffect(applyTheme, [p.dark])

  function applyAll() {
    // Always read the LATEST props: this is also called from the map 'load' handler, whose closure
    // was created on the first render (stale props) - data may have arrived before the map finished loading.
    const p = latest.current
    const m = map.current; if (!m || !ready.current) return
    applyGrid('grid-N', p.riskN); applyGrid('grid-S', p.riskS)
    if (p.roads?.level) p.roads.level.forEach((lv: number, i: number) => m.setFeatureState({ source: 'roads-sk', id: i }, { lv }))
    const reps = p.roadReports || []
    for (const id of reportedIds.current) m.setFeatureState({ source: 'roads-sk', id }, { ov: 0 })
    for (const o of reps) m.setFeatureState({ source: 'roads-sk', id: o.eid }, { ov: o.status === 'blocked' ? 1 : 2 })
    reportedIds.current = reps.map(o => o.eid)
    const props = (o: any) => ({ status: o.status, sim: !!o.simulated, reason: o.reason || '', by: o.created_by, at: o.created_at, until: o.expires_at,
      road: [o.ref, o.name].filter(Boolean).join(' ') || o.highway || 'road segment' })
    ;(m.getSource('road-reports') as GeoJSONSource).setData({ type: 'FeatureCollection', features: reps.flatMap(o => [
      { type: 'Feature', properties: props(o), geometry: o.geometry },
      { type: 'Feature', properties: props(o), geometry: { type: 'Point', coordinates: [o.lon, o.lat] } }]) } as any)
    const focus = p.replayDay ? [...p.glc, ...p.events].filter(r => r.date === p.replayDay) : []
    ;(m.getSource('event-focus') as GeoJSONSource).setData({ type: 'FeatureCollection', features: focus.map(r => ({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
    const rf: any[] = []
    for (const h of p.hubs) {
      if (h.base_route && h.status !== 'CONNECTED') rf.push({ type: 'Feature', properties: { kind: 'base', hub: h.hub }, geometry: h.base_route })
      if (h.current_route) rf.push({ type: 'Feature', properties: { kind: 'alt', hub: h.hub }, geometry: h.current_route })
    }
    ;(m.getSource('routes') as GeoJSONSource).setData({ type: 'FeatureCollection', features: rf } as any)
    ;(m.getSource('reports') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.reports.map(r => ({ type: 'Feature', properties: r, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
    ;(m.getSource('villages') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.villages.filter(v => v.priority > 0).map((v, i) => ({ type: 'Feature', properties: { ...v, rank: i + 1 }, geometry: { type: 'Point', coordinates: [v.lon, v.lat] } })) } as any)
    ;(m.getSource('glc') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.glc.map(r => ({ type: 'Feature', properties: r, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
    ;(m.getSource('sensors') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.sensors.map(s => ({ type: 'Feature',
      properties: { name: s.name, sensor_type: s.sensor_type, sim: !!s.simulated, stale: !s.current, in_model: !!s.in_model,
        last_seen: (s.current?.last_ts || s.last_seen || '').replace('T', ' '), label: sensorLabel(s) },
      geometry: { type: 'Point', coordinates: [s.lon, s.lat] } })) } as any)
    ;(m.getSource('events') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.events.map(r => ({ type: 'Feature', properties: r, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
    markers.current.forEach(mk => mk.remove())
    markers.current = p.hubs.map(h => {
      const el = document.createElement('div')
      el.className = 'hub-marker'
      el.innerHTML = `<span class="dot" style="background:${STATUS_COL[h.status] || '#898781'}"></span><span class="lbl">${esc(h.hub)}${h.status !== 'CONNECTED' ? ' · ' + esc(h.status) : ''}</span>`
      return new maplibregl.Marker({ element: el, anchor: 'left' }).setLngLat([h.lon, h.lat]).addTo(m)
    })
    m.setLayoutProperty('osm', 'visibility', p.onlineBasemap ? 'visible' : 'none')
    const sel = p.selectedCell || ''
    m.setFilter('grid-sel', ['==', ['get', 'cell_id'], sel]); m.setFilter('grid-sel-n', ['==', ['get', 'cell_id'], sel])
    if (m.getLayer('districts-sel')) m.setFilter('districts-sel', ['==', ['get', 'name'], p.selectedDistrict || ''])
    m.getCanvas().style.cursor = p.pickMode ? 'crosshair' : ''
  }

  // the floating sheet and strip cover part of the map: the camera's padding keeps the view centred in what is visible
  useEffect(() => { const m = map.current; if (m && p.pad) m.easeTo({ padding: { left: p.pad.left, bottom: p.pad.bottom, top: p.pad.top, right: 0 }, duration: 0 }) },
    [p.pad?.left, p.pad?.bottom, p.pad?.top])
  useEffect(applyAll, [p.riskN, p.riskS, p.mode, p.roads, p.hubs, p.reports, p.events, p.villages, p.glc, p.sensors, p.onlineBasemap, p.selectedCell, p.pickMode, p.day, p.selectedDistrict, p.roadReports, p.replayDay])
  useEffect(() => { if (p.flyTo && map.current) map.current.flyTo({ center: p.flyTo.center, zoom: p.flyTo.zoom,
    padding: { left: latest.current.pad?.left ?? 0, bottom: latest.current.pad?.bottom ?? 0, top: latest.current.pad?.top ?? 0, right: 0 },
    duration: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 0 : 1600 }) }, [p.flyTo?.key])

  return (<>
    <div ref={ref} style={{ position: 'absolute', inset: 0 }} />
    <div className={'map-veil' + (loaded ? ' is-done' : '')} role="status" aria-hidden={loaded}>
      <div className="contours" />
      <span className="map-veil__label"><i />Loading terrain and risk layers</span>
    </div>
  </>)
}
