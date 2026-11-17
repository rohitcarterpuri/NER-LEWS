// Floating status strip over the map: the situation at a glance, the alert bell, data freshness, search, language.
import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Box, ButtonBase, Chip, Typography, Tooltip, IconButton, Badge, Popover, Stack, Button, Select, MenuItem, Divider, Menu,
} from '@mui/material'
import NotificationsIcon from '@mui/icons-material/NotificationsOutlined'
import SearchIcon from '@mui/icons-material/SearchOutlined'
import ScienceIcon from '@mui/icons-material/ScienceOutlined'
import CloudOffIcon from '@mui/icons-material/CloudOffOutlined'
import MoreIcon from '@mui/icons-material/MoreHoriz'
import { FloatPaper, Logo } from './common'
import { LevelChip, Num, useCountUp, SrOnly } from '../ui'
import { LEVELS } from '../api'
import { SIM_RED, FONT_MONO } from '../theme'
import { LANG_LABELS, t } from '../i18n'
import type { Lang } from '../i18n'

type Props = {
  lang: Lang; setLang: (l: Lang) => void; districts: any[]; alerts: any[]; conn: any; fr: any; simulated: boolean; offline: boolean
  onSearch: () => void; onSection: (i: number) => void; canAck: boolean; onAck: (id: number) => void; compact: boolean; mobile: boolean
  mobileMenu?: { dark: boolean; onTheme: () => void; onGuide: () => void; signedIn: boolean; onSign: () => void }
}

const SEEN_KEY = 'lews_alert_seen'
const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

function Kpi({ value, label, short, onClick, tone, compact, bare }: { value: number; label: string; short: string; onClick: () => void; tone?: string; compact: boolean; bare?: boolean }) {
  const n = useCountUp(value)
  return (
    <ButtonBase onClick={onClick} aria-label={`${value} ${label}`} title={`${value} ${label}`} sx={{ px: 1, py: 0.5, borderRadius: 2, gap: 0.75, '&:hover': { bgcolor: 'action.hover' } }}>
      <Box component="span" sx={{ fontFamily: FONT_MONO, fontSize: 18, fontWeight: 500, color: tone || 'text.primary', fontVariantNumeric: 'tabular-nums' }}>{n}</Box>
      {!bare && <Typography component="span" sx={{ fontSize: 12.5, color: 'text.secondary', whiteSpace: 'nowrap' }}>{compact ? short : label}</Typography>}
    </ButtonBase>)
}

function AlertBell({ alerts, lang, canAck, onAck, onAll }: { alerts: any[]; lang: Lang; canAck: boolean; onAck: (id: number) => void; onAll: () => void }) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)
  const [seen, setSeen] = useState<number>(() => { try { return Number(localStorage.getItem(SEEN_KEY) || 0) } catch { return 0 } })
  const active = useMemo(() => alerts.filter(a => a.status === 'active' || a.status === 'acknowledged'), [alerts])
  const unread = alerts.filter(a => a.id > seen && a.kind !== 'clear').length
  const newest = alerts[0]
  const open = (e: any) => {
    setAnchor(e.currentTarget)
    const top = alerts.reduce((m, a) => Math.max(m, a.id), 0); setSeen(top); try { localStorage.setItem(SEEN_KEY, String(top)) } catch { /* ignore */ }
  }
  return <>
    <Tooltip title="Alerts">
      <IconButton onClick={open} aria-label={`Alerts, ${unread} unread`} aria-haspopup="dialog">
        <Badge badgeContent={unread} color="error" max={99}><NotificationsIcon /></Badge>
      </IconButton>
    </Tooltip>
    {newest && <SrOnly live="polite">{newest.kind === 'clear' ? 'All-clear' : `${newest.level_name} alert`} for {newest.district}</SrOnly>}
    <Popover open={!!anchor} anchorEl={anchor} onClose={() => setAnchor(null)} anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      transformOrigin={{ vertical: 'top', horizontal: 'right' }} slotProps={{ paper: { sx: { width: 380, maxHeight: 480, mt: 1, borderRadius: 3 } } }}>
      <Box sx={{ display: 'flex', alignItems: 'center', px: 2, py: 1.25, borderBottom: '1px solid', borderColor: 'divider' }}>
        <Typography variant="subtitle2" sx={{ flex: 1 }}>{t('alerts', lang)}</Typography>
        <Typography variant="caption" color="text.secondary"><Num weight={500}>{active.length}</Num> active</Typography>
      </Box>
      <Box sx={{ maxHeight: 360, overflow: 'auto' }}>
        {active.length === 0 && <Typography variant="body2" color="text.secondary" sx={{ p: 2 }}>{t('no_alerts', lang)}</Typography>}
        {active.slice(0, 10).map(a => (
          <Box key={a.id} sx={{ px: 2, py: 1.25, borderBottom: '1px solid', borderColor: 'divider', '&:last-of-type': { borderBottom: 0 } }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: 'center', mb: 0.5 }}>
              <LevelChip l={a.level} />
              <Typography variant="body2" sx={{ fontWeight: 500, flex: 1 }}>{a.district}</Typography>
              {!!a.simulated && <Chip size="small" label="SIM" sx={{ height: 20, bgcolor: SIM_RED, color: '#fff' }} />}
              <Typography variant="caption" color="text.secondary"><Num weight={500}>{a.created_at.slice(11, 16)}</Num></Typography>
            </Stack>
            <Typography variant="caption" color="text.secondary" component="div" sx={{ display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
              {a.messages?.[lang] || a.messages?.en}</Typography>
            {canAck && !a.acknowledged_by && <Button size="small" sx={{ mt: 0.5, ml: -1 }} onClick={() => onAck(a.id)}>Acknowledge</Button>}
          </Box>))}
      </Box>
      <Box sx={{ p: 1, borderTop: '1px solid', borderColor: 'divider' }}><Button fullWidth onClick={() => { setAnchor(null); onAll() }}>See all alerts</Button></Box>
    </Popover>
  </>
}

export default function TopStrip(p: Props) {
  const [more, setMore] = useState<HTMLElement | null>(null)
  // compact by the strip's own width (the sheet takes part of the screen), not the window's
  const box = useRef<HTMLElement>(null); const [w, setW] = useState(1200)
  useEffect(() => { const el = box.current; if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width)); ro.observe(el); return () => ro.disconnect() }, [])
  const compact = p.compact || w < 1040, tight = w < 760
  const peak = Math.max(0, ...p.districts.map(d => d.level))
  const high = p.districts.filter(d => d.level >= 2).length
  const active = p.alerts.filter(a => a.status === 'active' || a.status === 'acknowledged').length
  const blocked = p.conn?.edges_blocked ?? 0
  // a replayed past date must never read as LIVE, not even in the compact chip
  const replayFr = !!p.fr?.label.startsWith('REPLAY')
  const status = <>
    {p.simulated && <Chip size="small" icon={<ScienceIcon aria-hidden="true" sx={{ color: '#fff !important' }} />} label={compact ? 'SIM' : 'SIMULATED'} sx={{ bgcolor: SIM_RED, color: '#fff', fontWeight: 700 }} />}
    {p.offline && <Chip size="small" icon={<CloudOffIcon aria-hidden="true" sx={{ color: '#111827 !important' }} />} label="OFFLINE" sx={{ bgcolor: '#F5B301', color: '#111827', fontWeight: 700 }} />}
    {p.fr && <Tooltip title={<span style={{ whiteSpace: 'pre-line' }}>{p.fr.tooltip}</span>}>
      <Chip size="small" role="status" aria-atomic="true" variant="outlined" onClick={() => p.onSection(1)}
        icon={<span className={'live-dot' + (p.fr.stale || replayFr ? '' : ' pulse')} style={{ color: replayFr ? '#64748B' : p.fr.stale ? '#D97706' : '#16A34A', marginLeft: 8 }} aria-hidden="true" />}
        label={compact ? (replayFr ? 'REPLAY' : p.fr.stale ? 'STALE' : 'LIVE') : p.fr.label} sx={{ fontWeight: 500, maxWidth: '100%', minWidth: 0, bgcolor: 'background.default' }} /></Tooltip>}
  </>

  if (p.mobile) return (
    <FloatPaper component="header" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, px: 1, py: 0.5 }}>
      <Box component="a" href="/" aria-label="NER LEWS project page" sx={{ display: 'grid', placeItems: 'center', width: 36, height: 36 }}><Logo /></Box>
      <Typography sx={{ fontWeight: 500, fontSize: 15, mr: 0.5, whiteSpace: 'nowrap' }}>NER LEWS</Typography>
      <Box sx={{ flex: 1, display: 'flex', gap: 0.5, minWidth: 0, overflow: 'hidden' }}>{status}</Box>
      <AlertBell alerts={p.alerts} lang={p.lang} canAck={p.canAck} onAck={p.onAck} onAll={() => p.onSection(0)} />
      <IconButton onClick={p.onSearch} aria-label="Search"><SearchIcon /></IconButton>
      <IconButton onClick={e => setMore(e.currentTarget)} aria-label="More" aria-haspopup="menu"><MoreIcon /></IconButton>
      <Menu anchorEl={more} open={!!more} onClose={() => setMore(null)}>
        {p.mobileMenu && <MenuItem onClick={() => { setMore(null); p.mobileMenu!.onTheme() }}>{p.mobileMenu.dark ? 'Light theme' : 'Dark theme'}</MenuItem>}
        {p.mobileMenu && <MenuItem onClick={() => { setMore(null); p.mobileMenu!.onGuide() }}>{t('guide', p.lang)}</MenuItem>}
        {p.mobileMenu && <MenuItem onClick={() => { setMore(null); p.mobileMenu!.onSign() }}>{p.mobileMenu.signedIn ? t('logout', p.lang) : t('login', p.lang)}</MenuItem>}
        <Divider />
        {(Object.keys(LANG_LABELS) as Lang[]).map(l => <MenuItem key={l} selected={l === p.lang} onClick={() => { setMore(null); p.setLang(l) }}>{LANG_LABELS[l]}</MenuItem>)}
      </Menu>
    </FloatPaper>)

  return (
    <FloatPaper ref={box} component="header" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, px: 0.75, py: 0.5, flexWrap: 'nowrap', minWidth: 0, height: 52 }}>
      <Tooltip title="Highest district level now"><Box sx={{ pl: 0.5 }}><LevelChip l={peak} label={`Peak: ${LEVELS[peak]}`} /></Box></Tooltip>
      <Kpi value={high} label="districts High or above" short="High+" onClick={() => p.onSection(0)} compact={compact} bare={tight} tone={high ? '#C2410C' : undefined} />
      {!tight && <Kpi value={active} label="active alerts" short="alerts" onClick={() => p.onSection(0)} compact={compact} />}
      <Kpi value={blocked} label="road segments blocked" short="roads" onClick={() => p.onSection(3)} compact={compact} bare={tight} tone={blocked ? '#B91C1C' : undefined} />
      <Box sx={{ flex: 1 }} />
      <Box sx={{ display: 'flex', gap: 0.75, alignItems: 'center', minWidth: 0, overflow: 'hidden', flexShrink: 1 }}>{status}</Box>
      <AlertBell alerts={p.alerts} lang={p.lang} canAck={p.canAck} onAck={p.onAck} onAll={() => p.onSection(0)} />
      <Tooltip title={`Search districts, places and actions · ${isMac ? '⌘' : 'Ctrl'}+K`}>
        <ButtonBase onClick={p.onSearch} aria-label="Search" sx={{ gap: 0.75, px: 1.25, height: 34, borderRadius: 2, border: '1px solid', borderColor: 'divider', color: 'text.secondary',
          bgcolor: 'background.default', '&:hover': { borderColor: 'text.secondary' } }}>
          <SearchIcon sx={{ fontSize: 18 }} />
          {!compact && <Typography component="span" sx={{ fontSize: 13 }}>Search</Typography>}
          <Box component="kbd" sx={{ fontFamily: 'inherit', fontSize: 11.5, px: 0.6, borderRadius: 1, border: '1px solid', borderColor: 'divider', bgcolor: 'background.paper' }}>{isMac ? '⌘K' : 'Ctrl K'}</Box>
        </ButtonBase>
      </Tooltip>
      <Select size="small" value={p.lang} onChange={e => p.setLang(e.target.value as Lang)} inputProps={{ 'aria-label': 'Language' }}
        sx={{ height: 34, minWidth: compact ? 72 : 108, fontSize: 13, ml: 0.25, flex: 'none' }}>
        {(Object.keys(LANG_LABELS) as Lang[]).map(l => <MenuItem key={l} value={l}>{LANG_LABELS[l]}</MenuItem>)}
      </Select>
    </FloatPaper>
  )
}
