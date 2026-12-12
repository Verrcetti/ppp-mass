// PPP.Mass offline cache. Bump VER on every release (matches APP_VER in index.html and version.json).
const VER='ppp-mass-v1.6-2';
const FILES=["./", "./index.html", "./palette.js", "./worker.js", "./tools/PPP-open-folder-setup.cmd", "./manifest.webmanifest", "./icons/icon-180.png", "./icons/icon-192.png", "./icons/icon-512.png", "./engine/eps.py", "./engine/mass.py", "./engine/raster.py", "./engine/check_mass.py", "./engine/app.py", "./engine/font.json", "./pyodide/numpy-2.0.2-cp312-cp312-pyodide_2024_0_wasm32.whl", "./pyodide/pyodide-lock.json", "./pyodide/pyodide.asm.js", "./pyodide/pyodide.asm.wasm", "./pyodide/pyodide.js", "./pyodide/python_stdlib.zip", "./pyodide/shapely-2.0.6-cp312-cp312-pyodide_2024_0_wasm32.whl", "./fonts/ibm-plex-sans-thai-latin-400-normal.woff2", "./fonts/ibm-plex-sans-thai-latin-500-normal.woff2", "./fonts/ibm-plex-sans-thai-latin-600-normal.woff2", "./fonts/ibm-plex-sans-thai-thai-400-normal.woff2", "./fonts/ibm-plex-sans-thai-thai-500-normal.woff2", "./fonts/ibm-plex-sans-thai-thai-600-normal.woff2"];
// New versions wait until the user taps "อัปเดตเลย" (message 'skip').
self.addEventListener('install',e=>{e.waitUntil(caches.open(VER).then(c=>c.addAll(FILES.map(u=>new Request(u,{cache:'reload'})))))});
self.addEventListener('message',e=>{if(e.data==='skip')self.skipWaiting()});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n.startsWith('ppp-mass-')&&n!==VER).map(n=>caches.delete(n)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(u.origin!==location.origin)return;if(u.pathname.endsWith('/version.json'))return;
 if(r.mode==='navigate'){e.respondWith(caches.open(VER).then(c=>c.match('./')).then(m=>m||fetch(r)));return}
 e.respondWith(caches.open(VER).then(c=>c.match(r,{ignoreSearch:true})).then(m=>m||fetch(r)))});
