// Desktop: the floating side sheet over the map. Resizable (drag or arrow keys on the handle), collapsible,
// and a detail view (a cell) that stacks over the section with a back button.
import { useEffect, useRef } from 'react'
import { Box, Typography, IconButton, Tooltip } from '@mui/material'
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft'
import ArrowBackIcon from '@mui/icons-material/ArrowBack'

export const SHEET_MIN = 360, SHEET_MAX = 600

type Props = {
  open: boolean; title: string; hint: string; width: number; setWidth: (w: number) => void; onCollapse: () => void
  detail: { title: string; onBack: () => void; body: any } | null; children: any; focusKey: string
}

export default function Sheet(p: Props) {
  const head = useRef<HTMLHeadingElement>(null)
  const drag = useRef<{ x: number; w: number } | null>(null)
  // move focus to the sheet's heading when a section or a detail opens (keyboard and screen-reader users land in it)
  useEffect(() => { if (p.open) head.current?.focus({ preventScroll: true }) }, [p.open, p.focusKey, !!p.detail])
  const clamp = (w: number) => Math.max(SHEET_MIN, Math.min(SHEET_MAX, Math.round(w)))
  const onDown = (e: React.PointerEvent) => { drag.current = { x: e.clientX, w: p.width }; (e.target as HTMLElement).setPointerCapture(e.pointerId) }
  const onMove = (e: React.PointerEvent) => { if (drag.current) p.setWidth(clamp(drag.current.w + e.clientX - drag.current.x)) }
  const onUp = () => { drag.current = null }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); p.setWidth(clamp(p.width - 24)) }
    if (e.key === 'ArrowRight') { e.preventDefault(); p.setWidth(clamp(p.width + 24)) }
  }
  return (
    <Box component="section" role="region" aria-label={p.detail ? p.detail.title : p.title}
      sx={{ position: 'absolute', top: 12, bottom: 12, left: 12, width: p.width, zIndex: 4, display: 'flex', flexDirection: 'column',
        bgcolor: 'background.default', border: '1px solid', borderColor: 'divider', borderRadius: '14px', boxShadow: 'var(--edge), var(--shadow)', overflow: 'hidden',
        transform: p.open ? 'none' : `translateX(calc(-100% - 24px))`, visibility: p.open ? 'visible' : 'hidden',
        transition: 'transform 220ms cubic-bezier(.2,.8,.2,1), visibility 0s linear ' + (p.open ? '0s' : '220ms') }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 1.5, minHeight: 52, bgcolor: 'background.paper', borderBottom: '1px solid', borderColor: 'divider' }}>
        {p.detail && <IconButton size="small" onClick={p.detail.onBack} aria-label="Back"><ArrowBackIcon fontSize="small" /></IconButton>}
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography ref={head} tabIndex={-1} component="h2" sx={{ fontSize: 16, fontWeight: 500, letterSpacing: '-0.01em', outline: 'none', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {p.detail ? p.detail.title : p.title}</Typography>
          {!p.detail && <Typography sx={{ fontSize: 12, color: 'text.secondary', lineHeight: 1.2 }}>{p.hint}</Typography>}
        </Box>
        <Tooltip title="Hide panel · ["><IconButton size="small" onClick={p.onCollapse} aria-label="Hide panel"><ChevronLeftIcon /></IconButton></Tooltip>
      </Box>
      <Box sx={{ flex: 1, overflow: 'auto', p: 1.5, overscrollBehavior: 'contain' }}>{p.detail ? p.detail.body : p.children}</Box>
      <Box role="separator" aria-orientation="vertical" aria-label="Resize panel" aria-valuemin={SHEET_MIN} aria-valuemax={SHEET_MAX} aria-valuenow={p.width}
        tabIndex={0} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onKeyDown={onKey}
        sx={{ position: 'absolute', top: 0, bottom: 0, right: -4, width: 10, cursor: 'col-resize', zIndex: 2,
          '&::after': { content: '""', position: 'absolute', top: '50%', left: 3, width: 4, height: 40, mt: '-20px', borderRadius: 2, bgcolor: 'divider', opacity: 0, transition: 'opacity 150ms' },
          '&:hover::after, &:focus-visible::after': { opacity: 1 } }} />
    </Box>
  )
}
