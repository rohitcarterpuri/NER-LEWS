# UI smoke test through the real browser UI (server must be running: .\make demo)
# Resets the demo, logs in as admin, clicks Simulate -> Run simulation, waits (max 20 s) for alerts in the feed.
$py = ".venv\Scripts\python.exe"
$out = "$env:TEMP\lews_ui_smoke.png"
function Click($t) { "(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='$t'); if(!b) return 'MISSING $t'; if(b.disabled) return 'DISABLED $t'; b.click(); return 'clicked $t'})()" }
$login = "fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'admin',password:'admin123'})}).then(r=>r.json())"
$reset = "$login.then(r=>fetch('/api/demo/reset',{method:'POST',headers:{Authorization:'Bearer '+r.token}})).then(()=>$login).then(r=>{window.__lews.setToken(r.token); return 'reset + login ok'})"
$waitAlerts = "new Promise(res=>{const t0=Date.now(); const f=()=>{const t=document.body.innerText; const n=(t.match(/LANDSLIDE (SEVERE|HIGH) ALERT/g)||[]).length; if(n>0||Date.now()-t0>20000) res({simulated_badge: t.includes('SIMULATED DATA'), alerts:n, waited_ms: Date.now()-t0}); else setTimeout(f,500)}; f()})"
& $py scripts\cdp.py "http://localhost:8000/app/?tab=0" $out 8 $reset "@reload" (Click 'Simulate') (Click 'Run simulation') (Click 'Overview') $waitAlerts
Write-Host "screenshot: $out"
