// Phone: the map fills the screen; sections live in a bottom sheet with three snap points (peek, half, full).
// Drag the handle (pointer) or press it (keyboard: Enter cycles, arrows step); the section bar sits in the peek.
import { useEffect, useRef, useState } from 'react'
import { Box, ButtonBase, Typography, Menu, MenuItem, ListItemIcon, IconButton } from '@mui/material'
import MoreIcon from '@mui/icons-material/MoreHoriz'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'
import { SECTIONS } from './common'
import { t } from '../i18n'
import type { Lang } from '../i18n'

export type Snap = 'peek' | 'half' | 'full'
const BAR = 64, HANDLE = 22
const PRIMARY = [0, 1, 2, 5]          // Overview, Live, Simulate, Report in the bar; Roads, Priority, System under More

type Props = {
  lang: Lang; section: number; onSection: (i: number) => void; snap: Snap; setSnap: (s: Snap) => void
  detail: { title: string; onBack: () => void; body: any } | null; children: any; onHeight?: (px: number) => void
}

export default function BottomSheet(p: Props) {
  const [vh, setVh] = useState(() => window.innerHeight)
  const [dragH, setDragH] = useState<number | null>(null)
  const [more, setMore] = useState<HTMLElement | null>(null)
  const start = useRef<{ y: number; h: number } | null>(null)
  useEffect(() => { const r = () => setVh(window.innerHeight); window.addEventListener('resize', r); return () => window.removeEventListener('resize', r) }, [])
  const heights: Record<Snap, number> = { peek: HANDLE + BAR + 8, half: Math.round(vh * 0.52), full: vh - 72 }
  const h = dragH ?? heights[p.snap]
  useEffect(() => { p.onHeight?.(dragH ?? heights[p.snap]) }, [h])   // eslint-disable-line react-hooks/exhaustive-deps
  const nearest = (x: number): Snap => (Object.entries(heights) as [Snap, number][]).reduce((a, b) => Math.abs(b[1] - x) < Math.abs(a[1] - x) ? b : a)[0]
  const onDown = (e: React.PointerEvent) => { start.current = { y: e.clientY, h }; (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId) }
  const onMove = (e: React.PointerEvent) => { if (start.current) setDragH(Math.max(heights.peek, Math.min(heights.full, start.current.h - (e.clientY - start.current.y)))) }
  const onUp = (e: React.PointerEvent) => {
    if (!start.current) return
    const moved = Math.abs(e.clientY - start.current.y) > 6; start.current = null
    if (moved && dragH != null) p.setSnap(nearest(dragH)); else p.setSnap(p.snap === 'peek' ? 'half' : p.snap === 'half' ? 'full' : 'peek')
    setDragH(null)
  }
  const onKey = (e: React.KeyboardEvent) => {
    const order: Snap[] = ['peek', 'half', 'full'], i = order.indexOf(p.snap)
    if (e.key === 'ArrowUp') { e.preventDefault(); p.setSnap(order[Math.min(2, i + 1)]) }
    if (e.key === 'ArrowDown') { e.preventDefault(); p.setSnap(order[Math.max(0, i - 1)]) }
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); p.setSnap(order[(i + 1) % 3]) }
  }
  const go = (i: number) => { p.onSection(i); if (p.snap === 'peek') p.setSnap('half') }
  const inMore = !PRIMARY.includes(p.section)
  return (
    <Box component="section" role="region" aria-label="Panel"
      sx={{ position: 'fixed', left: 0, right: 0, bottom: 0, height: h, zIndex: 5, display: 'flex', flexDirection: 'column',
        bgcolor: 'background.default', borderTop: '1px solid', borderColor: 'divider', borderRadius: '16px 16px 0 0', boxShadow: 'var(--edge), 0 -6px 24px rgba(0,0,0,.14)',
        transition: dragH == null ? 'height 240ms cubic-bezier(.2,.8,.2,1)' : 'none', pb: 'env(safe-area-inset-bottom)' }}>
      <Box role="button" tabIndex={0} aria-label={`Panel size: ${p.snap}. Press to change`} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onKeyDown={onKey}
        sx={{ height: HANDLE, flex: 'none', display: 'grid', placeItems: 'center', cursor: 'grab', touchAction: 'none' }}>
        <Box sx={{ width: 40, height: 5, borderRadius: 3, bgcolor: 'divider' }} />
      </Box>
      <Box component="nav" aria-label="Sections" sx={{ height: BAR, flex: 'none', display: 'flex', borderBottom: '1px solid', borderColor: 'divider', px: 0.5 }}>
        {PRIMARY.map(i => { const { key, Icon } = SECTIONS[i], on = p.section === i
          return <ButtonBase key={key} onClick={() => go(i)} aria-current={on ? 'page' : undefined}
            sx={{ flex: 1, flexDirection: 'column', gap: 0.25, color: on ? 'primary.main' : 'text.secondary', borderRadius: 2 }}>
            <Icon aria-hidden="true" sx={{ fontSize: 22 }} /><Typography component="span" sx={{ fontSize: 11, fontWeight: 500 }}>{t(key, p.lang)}</Typography></ButtonBase> })}
        <ButtonBase onClick={e => setMore(e.currentTarget)} aria-haspopup="menu" aria-current={inMore ? 'page' : undefined}
          sx={{ flex: 1, flexDirection: 'column', gap: 0.25, color: inMore ? 'primary.main' : 'text.secondary', borderRadius: 2 }}>
          <MoreIcon aria-hidden="true" /><Typography component="span" sx={{ fontSize: 11, fontWeight: 500 }}>{inMore ? t(SECTIONS[p.section].key, p.lang) : 'More'}</Typography></ButtonBase>
        <Menu anchorEl={more} open={!!more} onClose={() => setMore(null)} anchorOrigin={{ vertical: 'top', horizontal: 'right' }} transformOrigin={{ vertical: 'bottom', horizontal: 'right' }}>
          {SECTIONS.map((s, i) => PRIMARY.includes(i) ? null :
            <MenuItem key={s.key} selected={p.section === i} onClick={() => { setMore(null); go(i) }}><ListItemIcon><s.Icon fontSize="small" /></ListItemIcon>{t(s.key, p.lang)}</MenuItem>)}
        </Menu>
      </Box>
      {p.detail && <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, px: 1, py: 0.5, borderBottom: '1px solid', borderColor: 'divider', bgcolor: 'background.paper' }}>
        <IconButton onClick={p.detail.onBack} aria-label="Back"><ArrowBackIcon /></IconButton>
        <Typography sx={{ fontSize: 15, fontWeight: 500 }}>{p.detail.title}</Typography></Box>}
      <Box sx={{ flex: 1, overflow: 'auto', p: 1.5, overscrollBehavior: 'contain', visibility: p.snap === 'peek' && dragH == null ? 'hidden' : 'visible' }}>
        {p.detail ? p.detail.body : p.children}
      </Box>
    </Box>
  )
}
