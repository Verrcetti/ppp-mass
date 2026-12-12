/* PPP standard line colours — the same list in PPP.CNC and PPP.Mass.
   Clicking a swatch copies its hex code; the download is a CorelDRAW palette (.xml, RGB) so staff
   right-click a swatch in Corel and get the exact colour the apps read. */
(function(){
const PAL=[
 {h:'#57D669',n:'MDF6 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'ไม้ MDF 6 มม. · ดอก 2.5MM'},
 {h:'#0A7DB5',n:'MDF4 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'ไม้ MDF 4 มม. · ดอก 2.5MM'},
 {h:'#FF0000',n:'MDF9 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'ไม้ MDF 9 มม. · ดอก 3MM · R45 ใช้เส้นดำ'},
 {h:'#FF8C00',n:'PLY9 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'ไม้อัด 9 มม. · ดอก 3MM'},
 {h:'#FF00FF',n:'PLY5 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'ไม้อัด 5 มม. · ดอก 2.5MM'},
 {h:'#663333',n:'กระดาษอัด 2.5 ชิ้นงาน',g:'ชิ้นงาน (สีของชิ้นบอกชนิดไม้)',d:'กระดาษอัด 2.5 มม. · ดอก 2.5MM'},
 {h:'#FF0000',n:'R45 Chamfer',g:'คำสั่งตัด',d:'เส้นเปิดทับขอบชิ้น · ดอก R45 ลงครั้งเดียว'},
 {h:'#000000',n:'R45 บนไม้แดง / กรอบแผ่น',g:'คำสั่งตัด',d:'ชิ้นสีแดง (MDF9) ใช้เส้นดำทับขอบเป็น R45 · กรอบแผ่นก็ใช้สีดำ'},
 {h:'#FFFF00',n:'ตัดใน + tab',g:'คำสั่งตัด',d:'เส้นปิดในชิ้นงาน ตัดด้านในและเว้น tab'},
 {h:'#9900CC',n:'ตัดกลางเส้น + tab',g:'คำสั่งตัด',d:'ตัดทับกลางเส้นและเว้น tab'},
 {h:'#0000FF',n:'Pocket ลึก 1.3',g:'คำสั่งตัด',d:'กัดเป็นแอ่งลึก 1.3 มม.'},
 {h:'#650000',n:'ตัวอักษร ลึก 0.3',g:'คำสั่งตัด',d:'ตัวอักษร / เลขชิ้น ร่องลึก 0.3 มม.'},
 {h:'#8F6838',n:'ร่องดัดโค้ง (Kerf)',g:'คำสั่งตัด',d:'ร่องลึก หนาไม้ − 2 มม. สำหรับดัดโค้ง'}];
const css=`#palDlg{position:fixed;inset:0;z-index:70;background:rgba(16,18,20,.6);display:grid;place-items:center;padding:14px}
#palDlg[hidden]{display:none}
#palDlg .pbox{background:var(--panel);color:var(--ink);border:1px solid var(--acc);border-radius:16px;max-width:720px;width:100%;max-height:92vh;overflow:auto;padding:18px 20px;font-size:14px}
#palDlg h3{margin:0 0 4px;font-size:18px}#palDlg h4{margin:14px 0 6px;font-size:14px;color:var(--mute)}#palDlg p{margin:6px 0}
#palDlg .pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(205px,1fr));gap:8px}
#palDlg .psw{box-sizing:border-box;height:auto;line-height:1.35;width:100%;position:static;display:flex;gap:10px;align-items:center;text-align:left;border:1px solid var(--line);border-radius:12px;background:var(--bg,transparent);color:inherit;padding:8px 10px;min-height:56px;cursor:pointer;font:inherit}
#palDlg .psw:hover{border-color:var(--acc)}#palDlg .psw i{flex:none;width:30px;height:30px;border-radius:8px;border:1px solid rgba(128,128,128,.5)}
#palDlg .psw .tx{flex:1;min-width:0;position:static}#palDlg .psw b{display:block;font-size:13px}#palDlg .psw small{display:block;color:var(--mute);font-size:11.5px;line-height:1.3}#palDlg .psw code{font-size:11.5px}
#palDlg .psw.ok{border-color:#2f9e44}#palDlg ol{padding-left:20px;margin:6px 0}#palDlg li{margin:5px 0}
#palDlg .pact{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}#palDlg .pact .btn{min-height:44px}
#palDlg .warn{background:color-mix(in srgb,var(--acc) 14%,transparent);border-radius:10px;padding:8px 10px;margin-top:10px;font-size:13px}`;
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function xml(){const t=h=>[1,3,5].map(i=>(parseInt(h.slice(i,i+2),16)/255).toFixed(6)).join(',');
 const one=[];PAL.forEach(c=>{const o=one.find(x=>x.h===c.h);if(o)o.n+=' / '+c.n.split(' ')[0];else one.push({h:c.h,n:c.n})}); // one swatch per colour (red = MDF9 / R45)
 return `<?xml version="1.0"?>\n<palette name="PPP มาตรฐานสี" guid="6c1b8f8e-5d2a-4c1e-9a77-50505050a002">\n <colors>\n  <page>\n`+
  one.map(c=>`   <color cs="RGB" tints="${t(c.h)}" name="${esc(c.n.slice(0,29))}"/>`).join('\n')+`\n  </page>\n </colors>\n</palette>\n`}
function download(){const b=new Blob([xml()],{type:'application/xml'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='PPP-standard-colors-v2.xml';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),4000)}
function build(){if(document.getElementById('palDlg'))return;const st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
 const groups=[...new Set(PAL.map(c=>c.g))];const d=document.createElement('div');d.id='palDlg';d.hidden=true;d.setAttribute('role','dialog');d.setAttribute('aria-modal','true');
 d.innerHTML=`<div class="pbox"><h3>จานสีมาตรฐานของบริษัท</h3><p>สีเส้นที่ PPP.CNC และ PPP.Mass อ่านได้ตรง · คลิกช่องสีเพื่อคัดลอกรหัสสี</p>`+
  groups.map(g=>`<h4>${esc(g)}</h4><div class="pgrid">`+PAL.map((c,i)=>c.g!==g?'':`<div class="psw" role="button" tabindex="0" data-i="${i}"><i style="background:${c.h}"></i><div class="tx"><b>${esc(c.n)}</b><small>${esc(c.d)}</small><code>${c.h}</code></div></div>`).join('')+`</div>`).join('')+
  `<h4>ใช้ใน CorelDRAW (ตั้งครั้งเดียวต่อเครื่อง)</h4><ol>
   <li>กด <b>ดาวน์โหลดจานสีเข้า CorelDRAW</b> ด้านล่าง จะได้ไฟล์ <code>PPP-standard-colors-v2.xml</code></li>
   <li><b>ย้ายไฟล์ไปไว้ในโฟลเดอร์จานสีของ Corel</b> (ให้อยู่ถาวร ปิดเปิดโปรแกรมแล้วไม่หาย): <code>Documents\\Corel\\Corel Content\\Palettes</code> (ถ้าใช้ OneDrive จะอยู่ใน <code>OneDrive\\Documents\\Corel\\Corel Content\\Palettes</code>)</li>
   <li>ใน CorelDRAW เปิด <b>Window › Color Palettes › Palettes</b> (แผง Palettes) › <b>My Palettes</b> แล้วติ๊กถูกหน้า <b>PPP มาตรฐานสี</b> · แถบสีจะขึ้นข้างจอ</li>
   <li>ใช้งาน: เลือกเส้น แล้ว <b>คลิกขวา</b> ที่ช่องสี = เปลี่ยนสีเส้น · ชี้เมาส์ค้างที่ช่องสีจะขึ้นชื่อหน้าที่</li></ol>
  <div class="warn">⚠ คลิกซ้าย = เติมสีพื้นในชิ้น (ไม่ใช่สีเส้น) · ใช้แต่สีในจานนี้ อย่าผสมสีเอง · แดงชิ้นงาน MDF9 กับแดง R45 เป็นสีเดียวกัน แยกกันด้วยเส้นปิด (ชิ้นงาน) กับเส้นเปิดทับขอบ (R45) · ถ้าชิ้นเป็น MDF9 ให้ใช้ดำเป็น R45</div>
  <div class="pact"><button class="btn pri" id="palDl">ดาวน์โหลดจานสีเข้า CorelDRAW</button><button class="btn" id="palX">ปิด</button></div></div>`;
 document.body.appendChild(d);
 d.addEventListener('click',async e=>{if(e.target===d){d.hidden=true;return}const b=e.target.closest('.psw');if(!b)return;const c=PAL[+b.dataset.i],sm=b.querySelector('code');
  try{await navigator.clipboard.writeText(c.h);sm.textContent=c.h+' · คัดลอกแล้ว';b.classList.add('ok')}catch(_){sm.textContent=c.h+' · คัดลอกไม่ได้'}setTimeout(()=>{sm.textContent=c.h;b.classList.remove('ok')},1800)});
 d.querySelector('#palDl').onclick=download;d.querySelector('#palX').onclick=()=>d.hidden=true;
 document.addEventListener('keydown',e=>{if(e.key==='Escape')d.hidden=true});d.addEventListener('keydown',e=>{const b=e.target.closest&&e.target.closest('.psw');if(b&&(e.key==='Enter'||e.key===' ')){e.preventDefault();b.click()}})}
window.PPPPalette={open(){build();document.getElementById('palDlg').hidden=false},xml,list:PAL};
})();
