// Bottom of the map: what the map shows (risk / susceptibility), when (today, +1, +2, +3 days from the forecast) and where.
import { Box, ToggleButtonGroup, ToggleButton, Divider, Typography, Button, Chip, Tooltip } from '@mui/material'
import { FloatPaper } from './common'

type Props = {
  mode: 'risk' | 'susceptibility'; setMode: (m: 'risk' | 'susceptibility') => void; day: number; setDay: (d: number) => void
  days: string[]; hasDays: boolean; replay: string | null; canLeaveReplay: boolean; onLeaveReplay: () => void
  onRegion: (r: 'ner' | 'sikkim') => void; compact: boolean; nerLabel: string; sikkimLabel: string
}

const short = (iso: string) => { const d = new Date(iso + 'T00:00:00'); return isNaN(+d) ? iso : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) }

export default function TimeScrubber(p: Props) {
  return (
    <FloatPaper role="toolbar" aria-label="Map view" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, px: 0.5, flexWrap: 'wrap', justifyContent: 'center' }}>
      <ToggleButtonGroup size="small" exclusive value={p.mode} onChange={(_, v) => v && p.setMode(v)} aria-label="Map layer">
        <ToggleButton value="risk">Risk</ToggleButton>
        <ToggleButton value="susceptibility">Susceptibility</ToggleButton>
      </ToggleButtonGroup>
      <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />
      {p.replay ? (
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, px: 0.5 }}>
          <Chip size="small" label={`Replay · ${p.replay}`} sx={{ fontWeight: 500 }} />
          {p.canLeaveReplay && <Button size="small" onClick={p.onLeaveReplay}>Back to today</Button>}
        </Box>
      ) : (
        <Tooltip title={p.hasDays ? 'Projected risk uses the Open-Meteo 3-day forecast' : 'Forecast not available (offline or rate-limited)'}>
          <ToggleButtonGroup size="small" exclusive value={p.mode === 'susceptibility' ? -1 : p.day} onChange={(_, v) => v != null && v >= 0 && p.setDay(v)}
            aria-label="Day" disabled={p.mode === 'susceptibility'}>
            <ToggleButton value={0}>Today</ToggleButton>
            {[1, 2, 3].map(k => (
              <ToggleButton key={k} value={k} disabled={!p.hasDays} aria-label={`Forecast, ${k} day${k > 1 ? 's' : ''} ahead${p.days[k - 1] ? ', ' + p.days[k - 1] : ''}`}>
                <Box sx={{ display: 'grid', lineHeight: 1.1, textAlign: 'center' }}>
                  <span>+{k} d</span>
                  {!p.compact && p.days[k - 1] && <Typography component="span" sx={{ fontSize: 10.5, opacity: 0.75 }}>{short(p.days[k - 1])}</Typography>}
                </Box>
              </ToggleButton>))}
          </ToggleButtonGroup>
        </Tooltip>
      )}
      {!p.compact && <>
        <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />
        <ToggleButtonGroup size="small" aria-label="Zoom to region">
          <ToggleButton value="ner" onClick={() => p.onRegion('ner')}>{p.nerLabel}</ToggleButton>
          <ToggleButton value="sk" onClick={() => p.onRegion('sikkim')}>{p.sikkimLabel}</ToggleButton>
        </ToggleButtonGroup>
      </>}
    </FloatPaper>
  )
}
