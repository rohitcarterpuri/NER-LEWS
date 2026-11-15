// API client + offline field-report queue (IndexedDB via idb-keyval).
import { get, set, del, keys } from 'idb-keyval'

export const LEVELS = ['Low', 'Moderate', 'High', 'Severe']
// Status palette (always paired with a text label in the UI)
export const LEVEL_COLORS = ['#0ca30c', '#fab219', '#ec835a', '#d03b3b']

let token: string | null = null
try { token = localStorage.getItem('lews_token') } catch { /* storage blocked */ }

export function setToken(t: string | null) {
  token = t
  try { t ? localStorage.setItem('lews_token', t) : localStorage.removeItem('lews_token') } catch { /* ignore */ }
}
export const getToken = () => token

export async function api<T = any>(path: string, opts: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers as Record<string, string> || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  let body = opts.body
  if (opts.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.json) }
  const r = await fetch(path, { ...opts, headers, body })
  if (!r.ok) {
    let msg = `${r.status}`
    try { msg = (await r.json()).detail || msg } catch { /* not json */ }
    throw new Error(msg)
  }
  return r.json()
}

// ------------------------------------------------------------------ offline queue
export type QueuedReport = {
  client_uuid: string; lon: number; lat: number; accuracy_m?: number | null
  rtype: string; severity: string; note: string; created_at: string; photo?: Blob | null
  attempts: number; last_error?: string
}
const QPREFIX = 'report:'

export async function queueReport(r: Omit<QueuedReport, 'attempts'>) {
  await set(QPREFIX + r.client_uuid, { ...r, attempts: 0 })
}
export async function listQueue(): Promise<QueuedReport[]> {
  const ks = (await keys()).filter(k => String(k).startsWith(QPREFIX))
  const items = await Promise.all(ks.map(k => get(k)))
  return (items.filter(Boolean) as QueuedReport[]).sort((a, b) => a.created_at.localeCompare(b.created_at))
}

/** Try to upload every queued report. Server is idempotent on client_uuid, so retries are safe. */
export async function syncQueue(forceOffline = false): Promise<{ sent: number; failed: number }> {
  if (forceOffline || !navigator.onLine) return { sent: 0, failed: 0 }
  let sent = 0, failed = 0
  for (const r of await listQueue()) {
    const fd = new FormData()
    for (const k of ['client_uuid', 'lon', 'lat', 'rtype', 'severity', 'note', 'created_at'] as const) fd.append(k, String(r[k]))
    if (r.accuracy_m != null) fd.append('accuracy_m', String(r.accuracy_m))
    if (r.photo) fd.append('photo', r.photo, 'photo.jpg')
    try {
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {}
      const res = await fetch('/api/reports', { method: 'POST', body: fd, headers })
      if (res.ok || res.status === 409) { await del(QPREFIX + r.client_uuid); sent++ }
      else { failed++; await set(QPREFIX + r.client_uuid, { ...r, attempts: r.attempts + 1, last_error: `HTTP ${res.status}` }) }
    } catch (e) {
      failed++; await set(QPREFIX + r.client_uuid, { ...r, attempts: r.attempts + 1, last_error: String(e) })
    }
  }
  return { sent, failed }
}

/** Downscale a photo to <=1280 px JPEG so it fits the queue and slow networks. */
export async function compressImage(file: File, maxDim = 1280, quality = 0.75): Promise<Blob> {
  const bmp = await createImageBitmap(file)
  const s = Math.min(1, maxDim / Math.max(bmp.width, bmp.height))
  const c = document.createElement('canvas'); c.width = Math.round(bmp.width * s); c.height = Math.round(bmp.height * s)
  c.getContext('2d')!.drawImage(bmp, 0, 0, c.width, c.height)
  return await new Promise(res => c.toBlob(b => res(b!), 'image/jpeg', quality))
}

export const uuid = () => (crypto.randomUUID ? crypto.randomUUID() :
  'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => { const r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 3 | 8)).toString(16) }))
