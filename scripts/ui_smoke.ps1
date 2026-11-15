# UI smoke test through the real browser UI (server must be running: .\make demo)
# Logs in as admin, clicks Simulate -> Run simulation, checks an alert appears, resets the demo.
$py = ".venv\Scripts\python.exe"
$out = "$env:TEMP\lews_ui_smoke.png"
function Click($t) { "(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='$t'); if(!b) return 'MISSING $t'; b.click(); return 'clicked $t'})()" }
& $py scripts\cdp.py "http://localhost:8000/?tab=0" $out 8 `
  "fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'admin',password:'admin123'})}).then(r=>r.json()).then(r=>{window.__lews.setToken(r.token); return 'login ok'})" `
  "@reload" `
  (Click 'Simulate') `
  (Click 'Run simulation') `
  (Click 'Overview') `
  "(()=>{const t=document.body.innerText; return {simulated_badge: t.includes('SIMULATED DATA'), alerts: (t.match(/LANDSLIDE (SEVERE|HIGH) ALERT/g)||[]).length}})()" `
  "fetch('/api/demo/reset',{method:'POST',headers:{Authorization:'Bearer '+localStorage.getItem('lews_token')}}).then(r=>r.json())"
Write-Host "screenshot: $out"
