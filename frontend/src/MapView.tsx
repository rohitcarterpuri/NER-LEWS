import { useEffect, useRef } from 'react'
import * as maplibregl from 'maplibre-gl'
import type { Map as MLMap, GeoJSONSource } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(workerUrl)
import { LEVEL_COLORS, LEVELS } from './api'

export type RiskArr = { level: number[]; score: number[]; sus: number[]; projected_level?: number[] } | null
export type Hub = { hub: string; status: string; lon: number; lat: number; base_route: any; current_route: any }

type Props = {
  riskN: RiskArr; riskS: RiskArr; mode: 'risk' | 'susceptibility' | 'forecast'
  roads: any; hubs: Hub[]; reports: any[]; events: any[]; villages: any[]; glc: any[]
  onCellClick: (cellId: string) => void; flyTo: { center: [number, number]; zoom: number; key: number } | null
  onlineBasemap: boolean; pickMode: boolean; onPick: (lon: number, lat: number) => void
  selectedCell: string | null
}

const levelColor: any = ['match', ['coalesce', ['feature-state', 'v'], 0], 0, LEVEL_COLORS[0], 1, LEVEL_COLORS[1], 2, LEVEL_COLORS[2], LEVEL_COLORS[3]]
const levelOpacity: any = ['match', ['coalesce', ['feature-state', 'v'], 0], 0, 0.07, 1, 0.45, 2, 0.62, 0.75]
const susColor: any = ['interpolate', ['linear'], ['coalesce', ['feature-state', 's'], 0], 0, '#f0f5fc', 0.4, '#9ec5f4', 0.7, '#3987e5', 0.9, '#184f95', 1, '#0d366b']
/** Escape untrusted text (citizen notes, OSM names) before putting it into popup HTML. */
export const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]!))
const STATUS_COL: Record<string, string> = { CONNECTED: '#0ca30c', DETOUR: '#fab219', 'CUT OFF': '#d03b3b' }

export default function MapView(p: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const map = useRef<MLMap | null>(null)
  const ready = useRef(false)
  const markers = useRef<maplibregl.Marker[]>([])
  const latest = useRef(p); latest.current = p

  useEffect(() => {
    const m = new maplibregl.Map({
      container: ref.current!, center: [92.9, 26.2], zoom: 5.4, minZoom: 4, maxZoom: 13, attributionControl: false, hash: true,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#e9ebe6' } }] },
    })
    map.current = m
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.addControl(new maplibregl.ScaleControl({ maxWidth: 100 }), 'bottom-left')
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
        paint: { 'line-color': '#d03b3b', 'line-width': ['interpolate', ['linear'], ['zoom'], 7, 2, 12, 5], 'line-dasharray': [1.5, 1],
          'line-opacity': ['case', ['>=', ['coalesce', ['feature-state', 'lv'], 0], 2], 1, 0] } })
      m.addSource('routes', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'route-base', type: 'line', source: 'routes', filter: ['==', ['get', 'kind'], 'base'], paint: { 'line-color': '#0b0b0b', 'line-width': 2, 'line-dasharray': [2, 2], 'line-opacity': 0.6 } })
      m.addLayer({ id: 'route-alt', type: 'line', source: 'routes', filter: ['==', ['get', 'kind'], 'alt'], paint: { 'line-color': '#2a78d6', 'line-width': 4, 'line-opacity': 0.9 } })
      m.addSource('glc', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'glc', type: 'circle', source: 'glc', paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 2.5, 10, 6], 'circle-color': '#6250d6', 'circle-opacity': 0.75,
        'circle-stroke-color': '#ffffff', 'circle-stroke-width': 1 } })
      m.addSource('events', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'events', type: 'circle', source: 'events', minzoom: 5, paint: { 'circle-radius': 3.5, 'circle-color': '#ffffff', 'circle-stroke-color': '#6250d6', 'circle-stroke-width': 1.5 } })
      m.addSource('villages', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'villages', type: 'circle', source: 'villages', minzoom: 7.5, paint: {
        'circle-radius': ['interpolate', ['linear'], ['get', 'rank'], 1, 9, 10, 6, 40, 4],
        'circle-color': '#fcfcfb', 'circle-stroke-width': 2.5,
        'circle-stroke-color': ['case', ['get', 'cut_off'], '#d03b3b', ['>', ['get', 'detour_pct'], 1], '#c98500', '#ec835a'] } })
      m.addSource('reports', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'reports', type: 'circle', source: 'reports', paint: { 'circle-radius': 7, 'circle-color': ['match', ['get', 'status'], 'approved', '#6250d6', '#c3c2b7'], 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      ready.current = true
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
      popup.setLngLat(e.lngLat).setHTML(`<b>${LEVELS[lv]}</b> risk · score ${r.score[i].toFixed(2)}<br/>susceptibility rank ${r.sus[i].toFixed(2)}<br/><span style="color:#898781">click for details</span>`).addTo(m)
    }
    m.on('mousemove', 'grid-S', hover('S'))
    m.on('mousemove', 'grid-N', (e: any) => { if (m.getZoom() < 8) hover('N')(e) })
    for (const l of ['grid-S', 'grid-N']) m.on('mouseleave', l, () => { popup.remove(); m.getCanvas().style.cursor = '' })
    m.on('click', (e: any) => {
      if (latest.current.pickMode) { latest.current.onPick(e.lngLat.lng, e.lngLat.lat); return }
      const fs = m.queryRenderedFeatures(e.point, { layers: ['reports', 'villages', 'glc', 'grid-S', 'grid-N'].filter(l => m.getLayer(l)) })
      const gl = fs.find((f: any) => f.layer.id === 'glc')
      if (gl) {
        const g: any = gl.properties
        const src = typeof g.source === 'string' && /^https?:\/\//.test(g.source) ? `<br/><a href="${esc(g.source)}" target="_blank" rel="noopener noreferrer">source</a>` : ''
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>${esc(g.date)}</b> ${esc(g.title)}<br/>${esc(g.state)} · trigger ${esc(g.trigger)} · size ${esc(g.size)} · location ±${esc(g.accuracy)}${g.fatalities ? ' · deaths ' + esc(g.fatalities) : ''}${src}<br/><span style="color:#898781">NASA Global Landslide Catalog</span>`).addTo(m)
        return
      }
      const vil = fs.find((f: any) => f.layer.id === 'villages')
      if (vil) {
        const v: any = vil.properties
        new maplibregl.Popup().setLngLat(e.lngLat).setHTML(`<b>#${esc(v.rank)} ${esc(v.name)}</b> (${esc(v.place)})<br/>priority ${(+v.priority).toFixed(2)} · pop ${v.pop}${v.pop_estimated ? ' (est.)' : ''}<br/>${v.cut_off ? '<b style="color:#d03b3b">cut off</b>' : v.detour_pct > 1 ? 'detour +' + Math.round(v.detour_pct) + '%' : ''} · risk ${esc(v.risk_level_name)}`).addTo(m)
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

  function applyGrid(src: 'grid-N' | 'grid-S', r: RiskArr) {
    const m = map.current; if (!m || !ready.current || !r) return
    const mode = latest.current.mode
    const vals = mode === 'forecast' && r.projected_level ? r.projected_level : r.level
    for (let i = 0; i < r.level.length; i++) m.setFeatureState({ source: src, id: i }, { v: vals[i], s: r.sus[i] })
    const layer = src
    m.setPaintProperty(layer, 'fill-color', mode === 'susceptibility' ? susColor : levelColor)
    const op: any = mode === 'susceptibility' ? 0.7 : levelOpacity
    m.setPaintProperty(layer, 'fill-opacity', src === 'grid-N' ? ['interpolate', ['linear'], ['zoom'], 7.5, op, 8.2, 0] : op)
  }

  function applyAll() {
    // Always read the LATEST props: this is also called from the map 'load' handler, whose closure
    // was created on the first render (stale props) - data may have arrived before the map finished loading.
    const p = latest.current
    const m = map.current; if (!m || !ready.current) return
    applyGrid('grid-N', p.riskN); applyGrid('grid-S', p.riskS)
    if (p.roads?.level) p.roads.level.forEach((lv: number, i: number) => m.setFeatureState({ source: 'roads-sk', id: i }, { lv }))
    const rf: any[] = []
    for (const h of p.hubs) {
      if (h.base_route && h.status !== 'CONNECTED') rf.push({ type: 'Feature', properties: { kind: 'base', hub: h.hub }, geometry: h.base_route })
      if (h.current_route) rf.push({ type: 'Feature', properties: { kind: 'alt', hub: h.hub }, geometry: h.current_route })
    }
    ;(m.getSource('routes') as GeoJSONSource).setData({ type: 'FeatureCollection', features: rf } as any)
    ;(m.getSource('reports') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.reports.map(r => ({ type: 'Feature', properties: r, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
    ;(m.getSource('villages') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.villages.filter(v => v.priority > 0).map((v, i) => ({ type: 'Feature', properties: { ...v, rank: i + 1 }, geometry: { type: 'Point', coordinates: [v.lon, v.lat] } })) } as any)
    ;(m.getSource('glc') as GeoJSONSource).setData({ type: 'FeatureCollection', features: p.glc.map(r => ({ type: 'Feature', properties: r, geometry: { type: 'Point', coordinates: [r.lon, r.lat] } })) } as any)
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
    m.getCanvas().style.cursor = p.pickMode ? 'crosshair' : ''
  }

  useEffect(applyAll, [p.riskN, p.riskS, p.mode, p.roads, p.hubs, p.reports, p.events, p.villages, p.glc, p.onlineBasemap, p.selectedCell, p.pickMode])
  useEffect(() => { if (p.flyTo && map.current) map.current.flyTo({ center: p.flyTo.center, zoom: p.flyTo.zoom, duration: 1800 }) }, [p.flyTo?.key])

  return <div ref={ref} style={{ position: 'absolute', inset: 0 }} />
}
