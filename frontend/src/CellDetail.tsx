import { useEffect, useState } from 'react'
import { Card, CardContent, Typography, IconButton, Stack, Box, Table, TableBody, TableRow, TableCell, TableHead } from '@mui/material'
import CloseIcon from '@mui/icons-material/Close'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine, CartesianGrid, Legend } from 'recharts'
import { api } from './api'
import { LevelChip, SimChip, Num, tableSx, PanelSkeleton, EmptyState } from './ui'
import CloudOffIcon from '@mui/icons-material/CloudOffOutlined'
import { useTokens, MAP } from './theme'
import type { Lang } from './i18n'

const FEAT_LABEL: Record<string, string> = {
  elev_mean: 'Elevation (mean)', elev_std: 'Elevation variability', relief: 'Local relief', slope_mean: 'Slope (mean)',
  frac_slope30: 'Share of slopes >30°', frac_slope45: 'Share of slopes >45°', northness: 'North-facing', eastness: 'East-facing',
  curvature: 'Curvature', twi_mean: 'Wetness index (TWI)', lc_tree: 'Tree cover', lc_crop: 'Cropland', lc_built: 'Built-up',
  lc_bare: 'Bare / snow', lc_grass_shrub: 'Grass / shrub', rain_annual_mm: 'Annual rainfall', rain_max1d_mm: 'Typical max 1-day rain',
  rain_max3d_mm: 'Typical max 3-day rain',
}
const UP = '#EA580C', DOWN = MAP.route      // raises / lowers susceptibility (also labelled in text)

/** The cell's detail. `embedded`: shown inside the shell's sheet (which draws the title and the back button). */
export default function CellDetail({ cellId, onClose, embedded }: { cellId: string; lang: Lang; onClose: () => void; embedded?: boolean }) {
  const [d, setD] = useState<any>(null)
  useEffect(() => { setD(null); api(`/api/cell/${cellId}`).then(setD).catch(() => setD({ error: true })) }, [cellId])
  const body = !d ? <PanelSkeleton cards={2} /> : d.error ? <EmptyState icon={<CloudOffIcon fontSize="small" />} text="Cell details are not available offline." /> : <Body d={d} />
  if (embedded) return <Card sx={{ p: 1.75 }}>{body}</Card>
  return (
    <Card component="section" aria-label={`Cell ${cellId} details`} sx={{ mb: 1.5, borderColor: 'primary.main', boxShadow: 'var(--shadow)' }}>
      <CardContent sx={{ p: 1.75, '&:last-child': { pb: 1.75 } }}>
        <Stack direction="row" sx={{ alignItems: 'center' }}>
          <Typography variant="overline" component="h2" sx={{ flex: 1, color: 'text.secondary' }}>Grid cell · <Num weight={500}>{cellId}</Num></Typography>
          <IconButton size="small" onClick={onClose} aria-label="Close cell details"><CloseIcon fontSize="small" /></IconButton>
        </Stack>
        {body}
      </CardContent>
    </Card>)
}

function Body({ d }: { d: any }) {
  const { t: T } = useTokens()
  const axis = { fontSize: 10, fill: T.chartAxis }, tip = { background: T.surface, border: `1px solid ${T.border}`, borderRadius: 8, color: T.text, fontSize: 12 }
  const dy = d.dynamic, s = d.susceptibility
  const shap = (s.shap_top || []).map((x: any) => ({ name: FEAT_LABEL[x.feature] || x.feature, shap: x.shap, value: x.value }))
  const rain = d.rain_series.days.map((day: string, i: number) => ({
    day: day.slice(5), observed: Math.max(0, +(d.rain_series.mm[i] - d.rain_series.simulated_mm[i]).toFixed(1)), simulated: d.rain_series.simulated_mm[i] }))
  return (<>
    <Typography variant="subtitle1" sx={{ lineHeight: 1.3 }}>{d.district}<Typography component="span" variant="body2" color="text.secondary"> · {d.state}</Typography></Typography>
    <Typography variant="caption" color="text.secondary"><Num weight={500}>{d.lat.toFixed(3)}°N {d.lon.toFixed(3)}°E</Num></Typography>
    <Stack direction="row" spacing={1} sx={{ my: 1, alignItems: 'center', flexWrap: 'wrap' }}>
      <LevelChip l={dy.level} small={false} />
      <Typography variant="body2">score <Num>{dy.score.toFixed(2)}</Num> <Typography component="span" variant="caption" color="text.secondary">= √susceptibility × rain trigger × soil factor</Typography></Typography>
      {d.simulation && <SimChip />}
    </Stack>
    <Table size="small" sx={tableSx}>
      <TableBody>
        <TableRow><TableCell>Susceptibility</TableCell><TableCell><b>{s.class}</b> (rank {s.rank.toFixed(2)} of NER cells)</TableCell></TableRow>
        <TableRow><TableCell>Rain trigger</TableCell><TableCell>{dy.trigger_pct >= 0.999 ? '>99.9' : (dy.trigger_pct * 100).toFixed(1)}th percentile of local history (driven by {dy.dominant_window_days}-day total)</TableCell></TableRow>
        <TableRow><TableCell>Soil saturation</TableCell><TableCell>{dy.soil_saturation == null ? 'not available (neutral)' : dy.soil_saturation}</TableCell></TableRow>
      </TableBody>
    </Table>
    <Typography variant="caption" sx={{ fontWeight: 700, display: 'block', mt: 1 }}>Antecedent rainfall vs this pixel's IMD history (2005–2024)</Typography>
    <Table size="small" sx={tableSx}>
      <TableHead><TableRow><TableCell>Window</TableCell><TableCell align="right">Now (mm)</TableCell><TableCell align="right">95th pct</TableCell><TableCell align="right">99th pct</TableCell></TableRow></TableHead>
      <TableBody>{Object.keys(dy.antecedent_mm).map(k => (
        <TableRow key={k}><TableCell>{k}</TableCell>
          <TableCell align="right" sx={{ fontWeight: dy.antecedent_mm[k] >= dy.pct_thresholds_mm[k].p95 ? 700 : 400 }}>{dy.antecedent_mm[k]}</TableCell>
          <TableCell align="right">{dy.pct_thresholds_mm[k].p95}</TableCell><TableCell align="right">{dy.pct_thresholds_mm[k].p99}</TableCell></TableRow>))}</TableBody>
    </Table>
    <Typography variant="caption" sx={{ fontWeight: 700, display: 'block', mt: 1 }}>Daily rainfall, last 14 days (mm)</Typography>
    <Box sx={{ height: 140 }}>
      <ResponsiveContainer>
        <BarChart data={rain} margin={{ top: 4, right: 4, left: -20, bottom: 0 }}>
          <CartesianGrid stroke={T.chartGrid} vertical={false} />
          <XAxis dataKey="day" tick={axis} stroke={T.chartGrid} interval={2} />
          <YAxis tick={axis} stroke={T.chartGrid} />
          <Tooltip contentStyle={tip} cursor={{ fill: T.chartGrid, opacity: 0.4 }} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          <Bar dataKey="observed" stackId="a" fill={MAP.route} name="observed / model" />
          <Bar dataKey="simulated" stackId="a" fill="#B91C1C" name="simulated" radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </Box>
    {d.forecast && <Typography variant="caption" component="div">Forecast next days (mm): {d.forecast.rain.join(', ')} – {d.forecast.source}, fetched {d.forecast.fetched}</Typography>}
    {!d.forecast && <Typography variant="caption" color="text.secondary" component="div">Forecast: not cached (offline / API limit).</Typography>}
    {shap.length > 0 && <>
      <Typography variant="caption" sx={{ fontWeight: 700, display: 'block', mt: 1 }}>Why is susceptibility {s.class}? (SHAP, top 5 features)</Typography>
      <Box sx={{ height: 150 }}>
        <ResponsiveContainer>
          <BarChart data={shap} layout="vertical" margin={{ top: 0, right: 12, left: 4, bottom: 0 }}>
            <XAxis type="number" tick={axis} stroke={T.chartGrid} />
            <YAxis type="category" dataKey="name" width={140} tick={{ fontSize: 11, fill: T.muted }} stroke={T.chartGrid} />
            <ReferenceLine x={0} stroke={T.borderStrong} />
            <Tooltip contentStyle={tip} cursor={{ fill: T.chartGrid, opacity: 0.4 }} formatter={(v: any, _n: any, p: any) => [`${(+v).toFixed(3)} (feature value ${p.payload.value})`, 'SHAP']} />
            <Bar dataKey="shap" radius={3}>{shap.map((x: any, i: number) => <Cell key={i} fill={x.shap >= 0 ? UP : DOWN} />)}</Bar>
          </BarChart>
        </ResponsiveContainer>
      </Box>
      <Typography variant="caption" color="text.secondary">Orange raises susceptibility, blue lowers it (log-odds contribution).</Typography>
    </>}
  </>)
}
