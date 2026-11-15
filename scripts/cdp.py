"""Tiny Chrome DevTools Protocol driver for screenshots + scripted UI checks (dev/QA only).

usage: python scripts/cdp.py <url> <out.png> [wait_s] [js-to-eval-after-load ...]
Each JS snippet is evaluated in order (awaitPromise), with `wait_s` seconds between steps.
"""
import asyncio, base64, json, subprocess, sys, tempfile, time, urllib.request
import websockets

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


async def run(url, out, wait, scripts, w=1440, h=900, offline_steps=()):
    prof = tempfile.mkdtemp(prefix="cdp-")
    p = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=9333", f"--user-data-dir={prof}",
                          "--use-angle=swiftshader", "--enable-unsafe-swiftshader", f"--window-size={w},{h}", "about:blank"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json").read()); break
            except Exception:
                time.sleep(0.2)
        ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            n = 0

            async def call(method, **params):
                nonlocal n
                n += 1; mid = n
                await ws.send(json.dumps({"id": mid, "method": method, "params": params}))
                while True:
                    m = json.loads(await ws.recv())
                    if m.get("id") == mid:
                        return m.get("result", m.get("error"))
                    if m.get("method") == "Runtime.consoleAPICalled":
                        print("console:", " ".join(str(a.get("value", a.get("description", ""))) for a in m["params"]["args"])[:300])
                    if m.get("method") == "Log.entryAdded" and m["params"]["entry"]["level"] in ("error", "warning"):
                        print("LOG:", m["params"]["entry"]["text"][:300])
                    if m.get("method") == "Runtime.exceptionThrown":
                        print("EXCEPTION:", m["params"]["exceptionDetails"].get("exception", {}).get("description", "")[:300])

            await call("Runtime.enable"); await call("Page.enable"); await call("Network.enable"); await call("Log.enable")
            await call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=w < 600)
            await call("Page.navigate", url=url)
            await asyncio.sleep(wait)
            for i, js in enumerate(scripts):
                if js == "@reload":
                    await call("Page.reload", ignoreCache=False); print("reloaded")
                elif js.startswith("@offline"):
                    on = js.endswith("on")
                    await call("Network.emulateNetworkConditions", offline=on, latency=0, downloadThroughput=-1, uploadThroughput=-1)
                    print("network offline =", on)
                else:
                    r = await call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
                    print(f"step {i}:", json.dumps(r.get("result", r), default=str)[:400])
                await asyncio.sleep(wait / 2)
            shot = await call("Page.captureScreenshot", format="png")
            open(out, "wb").write(base64.b64decode(shot["data"]))
            print("wrote", out)
    finally:
        p.kill()


if __name__ == "__main__":
    url, out = sys.argv[1], sys.argv[2]
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 12
    size = (390, 844) if "--mobile" in sys.argv else (1440, 900)
    asyncio.run(run(url, out, wait, [a for a in sys.argv[4:] if a != "--mobile"], *size))
