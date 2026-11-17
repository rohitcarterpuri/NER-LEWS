// Left icon rail (desktop): the brand mark, the seven sections with visible labels, then theme, guide and the user.
import { useState } from 'react'
import { Box, ButtonBase, Typography, Tooltip, IconButton, Avatar, Menu, MenuItem, ListItemText, Divider } from '@mui/material'
import DarkModeIcon from '@mui/icons-material/DarkModeOutlined'
import LightModeIcon from '@mui/icons-material/LightModeOutlined'
import MenuBookIcon from '@mui/icons-material/MenuBookOutlined'
import LoginIcon from '@mui/icons-material/LoginOutlined'
import { Logo, SECTIONS } from './common'
import { t } from '../i18n'
import type { Lang } from '../i18n'
import type { User } from '../App'

type Props = {
  lang: Lang; section: number; sheetOpen: boolean; onSection: (i: number) => void
  dark: boolean; onTheme: () => void; onGuide: () => void; user: User; onSignIn: () => void; onSignOut: () => void
}

export default function Rail(p: Props) {
  const [menu, setMenu] = useState<HTMLElement | null>(null)
  return (
    <Box component="nav" aria-label="Sections" sx={{ width: 76, flex: 'none', display: 'flex', flexDirection: 'column', alignItems: 'center',
      bgcolor: 'background.default', borderRight: '1px solid', borderColor: 'divider', py: 1.25, gap: 0.5, zIndex: 3 }}>
      <Tooltip title="NER LEWS project page" placement="right">
        <Box component="a" href="/" aria-label="NER LEWS project page" sx={{ display: 'grid', placeItems: 'center', width: 44, height: 44, borderRadius: 2, mb: 1,
          '&:hover': { bgcolor: 'action.hover' } }}><Logo size={24} /></Box>
      </Tooltip>
      {SECTIONS.map(({ key, Icon, hint }, i) => {
        const on = p.sheetOpen && p.section === i
        return (
          <Tooltip key={key} title={`${hint} · ${i + 1}`} placement="right" enterDelay={400}>
            <ButtonBase onClick={() => p.onSection(i)} aria-current={on ? 'page' : undefined}
              sx={{ position: 'relative', width: 64, py: 0.75, borderRadius: 2, flexDirection: 'column', gap: 0.25, color: on ? 'primary.main' : 'text.secondary',
                '&::before': { content: '""', position: 'absolute', left: -6, top: '22%', bottom: '22%', width: 3, borderRadius: 2, bgcolor: 'primary.main',
                  transform: on ? 'scaleY(1)' : 'scaleY(0)', transition: 'transform 220ms cubic-bezier(.2,.8,.2,1)' },
                bgcolor: on ? 'action.selected' : 'transparent', transition: 'background-color 150ms, color 150ms',
                '&:hover': { bgcolor: on ? 'action.selected' : 'action.hover', color: on ? 'primary.main' : 'text.primary' } }}>
              <Icon sx={{ fontSize: 22 }} aria-hidden="true" />
              <Typography component="span" sx={{ fontSize: 11, fontWeight: 500, lineHeight: 1.15, textAlign: 'center' }}>{t(key, p.lang)}</Typography>
            </ButtonBase>
          </Tooltip>)
      })}
      <Box sx={{ flex: 1 }} />
      <Tooltip title={p.dark ? 'Light theme · T' : 'Dark theme · T'} placement="right">
        <IconButton onClick={p.onTheme} aria-label={p.dark ? 'Switch to light theme' : 'Switch to dark theme'}>{p.dark ? <LightModeIcon /> : <DarkModeIcon />}</IconButton>
      </Tooltip>
      <Tooltip title={t('guide', p.lang)} placement="right">
        <IconButton onClick={p.onGuide} aria-label={t('guide', p.lang)}><MenuBookIcon /></IconButton>
      </Tooltip>
      <Divider flexItem sx={{ my: 0.5, mx: 1.5 }} />
      {p.user ? <>
        <Tooltip title={`${p.user.username} · ${p.user.role}`} placement="right">
          <IconButton onClick={e => setMenu(e.currentTarget)} aria-label={`Account: ${p.user.username}`} aria-haspopup="menu">
            <Avatar sx={{ width: 32, height: 32, fontSize: 14, fontWeight: 500, bgcolor: 'primary.main', color: 'primary.contrastText' }}>{p.user.username[0].toUpperCase()}</Avatar>
          </IconButton>
        </Tooltip>
        <Menu anchorEl={menu} open={!!menu} onClose={() => setMenu(null)} anchorOrigin={{ vertical: 'top', horizontal: 'right' }} transformOrigin={{ vertical: 'bottom', horizontal: 'left' }}>
          <MenuItem disabled sx={{ opacity: '1 !important' }}><ListItemText primary={p.user.full_name || p.user.username} secondary={`Role: ${p.user.role}`} /></MenuItem>
          <Divider />
          <MenuItem onClick={() => { setMenu(null); p.onSignOut() }}>{t('logout', p.lang)}</MenuItem>
        </Menu>
      </> : (
        <Tooltip title={t('login', p.lang)} placement="right">
          <IconButton onClick={p.onSignIn} aria-label={t('login', p.lang)}><LoginIcon /></IconButton>
        </Tooltip>)}
    </Box>
  )
}
