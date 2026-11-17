import { useState } from 'react'
import { Box, Stepper, Step, StepLabel, StepContent, Button, Typography, Alert } from '@mui/material'
import type { Ctx } from './App'
import { api, setToken } from './api'

type Props = { ctx: Ctx; setTab: (n: number) => void; setMode: (m: any) => void; close: () => void }

export default function Guide({ ctx, setTab, setMode, close }: Props) {
  const [step, setStep] = useState(0)
  const login = async (u: string) => { const r = await api('/api/auth/login', { method: 'POST', json: { username: u, password: u + '123' } }); setToken(r.token); location.reload() }
  const steps = [
    { label: 'NER-wide picture', text: 'Risk heatmap for all 8 NE states (0.05° cells). Toggle "Susceptibility" to show the ML model output.',
      act: () => { setMode('susceptibility'); ctx.fly([92.9, 26.2], 5.4); setTab(0) } },
    { label: 'Drill into Sikkim pilot', text: 'Finer 0.02° grid, OSM road network, district HQ connectivity. Purple rings = NASA GLC landslides.',
      act: () => { setMode('risk'); ctx.fly([88.5, 27.4], 8.6) } },
    { label: 'Explain a cell', text: 'Click any cell: SHAP factors, rainfall vs local percentiles, 14-day rain chart.',
      act: () => ctx.selectCell('S_88.610_27.320') },
    { label: 'Simulate heavy rainfall', text: 'Log in as officer/admin, then +150 mm/day × 3 days on the NH10 corridor. Risk rises, alerts fire.',
      act: async () => {
        if (!ctx.user) { await login('admin'); return }
        await api('/api/simulate', { method: 'POST', json: { target: 'nh10', mm_per_day: 150, days: 3 } }); await ctx.refresh(); setTab(0)
      } },
    { label: 'Real-time sensor storm', text: 'Live tab: start the simulated storm feed. Three gauges report every 5 s; the map, district levels and alerts update by themselves within ~1 s of each reading (SSE push, no reload).',
      act: async () => {
        if (!ctx.user) { await login('admin'); return }
        await api('/api/sim-feed', { method: 'POST', json: { enabled: true, mm: 180 } }); setTab(1); ctx.fly([88.55, 27.25], 8.6)
      } },
    { label: 'Alert in chosen language', text: 'Switch the language selector (top bar) – alert text changes. Mock SMS outbox is under System.', act: () => setTab(0) },
    { label: 'Roads flagged & rerouted', text: 'Red dashed = blocked segments; district HQs show CONNECTED / DETOUR / CUT OFF.', act: () => { setTab(3); ctx.fly([88.5, 27.25], 9.2) } },
    { label: 'Officer road report', text: 'Roads tab → "Report a road…", click a road: mark it blocked (debris seen) or open. Ground truth overrides the model; routes and village priority recompute at once. Reports expire and are ignored in replays.',
      act: () => { setTab(3); ctx.fly([88.55, 27.25], 10) } },
    { label: 'Did the model warn? (past landslides)', text: 'Simulate tab → "Past landslides": all 112 documented Sikkim-pilot events with backtest HIT / miss. Replay one to see the real rain of that day; the event gets a ring on the map.',
      act: async () => {
        if (!ctx.user) { await login('admin'); return }
        setTab(2); const e = ctx.events.find((x: any) => x.date === '2010-08-19'); await ctx.replayEvent('2010-08-19', e?.lon, e?.lat)
      } },
    { label: 'Village priority', text: 'Ranked settlements: risk × population × isolation × hospital access.', act: () => setTab(4) },
    { label: 'Offline field report', text: 'Turn on "Force offline" (or DevTools → Network → Offline), submit a report with photo → queued. Turn offline off → "Sync now". Admin approves → appears on map.',
      act: () => setTab(5) },
    { label: 'Reset', text: 'System tab → Reset demo (admin).', act: () => setTab(6) },
  ]
  return (
    <Box sx={{ p: 2 }}>
      <Alert severity="info" sx={{ mb: 2 }}>5–7 minute walkthrough. Each step has a "Do it" button.</Alert>
      <Stepper activeStep={step} orientation="vertical">
        {steps.map((s, i) => (
          <Step key={s.label}>
            <StepLabel onClick={() => setStep(i)} sx={{ cursor: 'pointer' }}>{s.label}</StepLabel>
            <StepContent>
              <Typography variant="body2" sx={{ mb: 1 }}>{s.text}</Typography>
              <Button size="small" variant="contained" onClick={async () => { try { await s.act() } catch (e: any) { ctx.notify(e.message, 'error') } if (i === 0 || i === 3) close() }}>Do it</Button>
              <Button size="small" onClick={() => setStep(i + 1)} sx={{ ml: 1 }}>Next</Button>
            </StepContent>
          </Step>))}
      </Stepper>
    </Box>)
}
