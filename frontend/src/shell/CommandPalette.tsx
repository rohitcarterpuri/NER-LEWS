// Ctrl/Cmd+K (or /): search districts, settlements, district HQs, sections and actions; Enter flies the map or runs.
// An ARIA combobox: the input owns a listbox, arrows move the active option, Enter picks it, Esc closes.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Dialog, Box, InputBase, Typography, Stack } from '@mui/material'
import SearchIcon from '@mui/icons-material/SearchOutlined'
import { LevelChip } from '../ui'

export type PaletteItem = { id: string; group: string; label: string; sub?: string; level?: number; icon?: any; keys?: string; run: () => void }

function score(q: string, text: string) {
  if (!q) return 1
  const s = text.toLowerCase()
  if (s.startsWith(q)) return 4
  if (s.split(/[\s,·/-]+/).some(w => w.startsWith(q))) return 3
  if (s.includes(q)) return 2
  let i = 0; for (const c of s) if (c === q[i]) i++          // letters in order ("gtk" -> Gangtok)
  return i === q.length ? 1 : 0
}

export default function CommandPalette({ open, onClose, items }: { open: boolean; onClose: () => void; items: PaletteItem[] }) {
  const [q, setQ] = useState('')
  const [act, setAct] = useState(0)
  const list = useRef<HTMLDivElement>(null)
  useEffect(() => { if (open) { setQ(''); setAct(0) } }, [open])
  const hits = useMemo(() => {
    const t = q.trim().toLowerCase()
    return items.map(it => ({ it, s: Math.max(score(t, it.label), 0.9 * score(t, it.sub || '')) })).filter(x => x.s > 0)
      .sort((a, b) => b.s - a.s).slice(0, t ? 40 : 60).map(x => x.it)
  }, [q, items])
  const groups = useMemo(() => { const m = new Map<string, PaletteItem[]>(); for (const h of hits) m.set(h.group, [...(m.get(h.group) || []), h]); return [...m] }, [hits])
  const flat = groups.flatMap(([, v]) => v)
  useEffect(() => { setAct(0) }, [q])
  useEffect(() => { list.current?.querySelector(`[data-i="${act}"]`)?.scrollIntoView({ block: 'nearest' }) }, [act])
  const pick = (it?: PaletteItem) => { if (!it) return; onClose(); setTimeout(it.run, 0) }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setAct(a => Math.min(flat.length - 1, a + 1)) }
    if (e.key === 'ArrowUp') { e.preventDefault(); setAct(a => Math.max(0, a - 1)) }
    if (e.key === 'Enter') { e.preventDefault(); pick(flat[act]) }
  }
  let i = -1
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" sx={{ '& .MuiDialog-container': { alignItems: 'flex-start' } }}
      slotProps={{ paper: { sx: { mt: '12vh', borderRadius: 3, overflow: 'hidden' } } }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.25, px: 2, py: 1.25, borderBottom: '1px solid', borderColor: 'divider' }}>
        <SearchIcon sx={{ color: 'text.secondary' }} aria-hidden="true" />
        <InputBase autoFocus fullWidth value={q} onChange={e => setQ(e.target.value)} onKeyDown={onKey} placeholder="Search districts, places, sections or actions"
          inputProps={{ role: 'combobox', 'aria-expanded': true, 'aria-controls': 'palette-list', 'aria-activedescendant': flat[act] ? `pal-${flat[act].id}` : undefined, 'aria-label': 'Search' }}
          sx={{ fontSize: 16 }} />
        <Box component="kbd" sx={{ fontFamily: 'inherit', fontSize: 11.5, px: 0.75, borderRadius: 1, border: '1px solid', borderColor: 'divider', color: 'text.secondary' }}>Esc</Box>
      </Box>
      <Box ref={list} id="palette-list" role="listbox" aria-label="Results" sx={{ maxHeight: '55vh', overflow: 'auto', py: 0.5 }}>
        {flat.length === 0 && <Typography variant="body2" color="text.secondary" sx={{ px: 2, py: 2 }}>Nothing matches “{q}”.</Typography>}
        {groups.map(([g, its]) => (
          <Box key={g} role="group" aria-label={g}>
            <Typography sx={{ px: 2, pt: 1, pb: 0.5, fontSize: 12, color: 'text.secondary', fontWeight: 500 }}>{g}</Typography>
            {its.map(it => { i += 1; const on = i === act, idx = i
              return (
                <Box key={it.id} id={`pal-${it.id}`} data-i={idx} role="option" aria-selected={on} onMouseMove={() => setAct(idx)} onClick={() => pick(it)}
                  sx={{ display: 'flex', alignItems: 'center', gap: 1.25, mx: 0.75, px: 1.25, py: 0.9, borderRadius: 2, cursor: 'pointer',
                    bgcolor: on ? 'action.selected' : 'transparent' }}>
                  {it.icon && <Box aria-hidden="true" sx={{ color: 'text.secondary', display: 'grid', placeItems: 'center' }}>{it.icon}</Box>}
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Typography sx={{ fontSize: 14, fontWeight: 500, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.label}</Typography>
                    {it.sub && <Typography sx={{ fontSize: 12, color: 'text.secondary', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{it.sub}</Typography>}
                  </Box>
                  {it.level != null && it.level > 0 && <LevelChip l={it.level} />}
                  {it.keys && <Box component="kbd" sx={{ fontFamily: 'inherit', fontSize: 11.5, px: 0.75, borderRadius: 1, border: '1px solid', borderColor: 'divider', color: 'text.secondary' }}>{it.keys}</Box>}
                </Box>)
            })}
          </Box>))}
      </Box>
      <Stack direction="row" spacing={2} sx={{ px: 2, py: 1, borderTop: '1px solid', borderColor: 'divider', color: 'text.secondary', fontSize: 12 }}>
        <span>↑ ↓ to move</span><span>Enter to open</span><span>1–7 sections · [ panel · T theme</span>
      </Stack>
    </Dialog>
  )
}
