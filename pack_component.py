"""The pack opening: a sealed pack you rip by dragging across the top, then a stack of
cards you flip and swipe away one at a time. Runs in the visitor's browser."""
import json

TEMPLATE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Bungee&family=Nunito:wght@400;700;800&display=swap" rel="stylesheet">
__CSS__
<style>
html,body{margin:0;background:transparent;color:#F3EFE6;font-family:'Nunito',sans-serif;overflow:hidden;user-select:none}
#stage{position:relative;height:__H__px;display:flex;align-items:center;justify-content:center;touch-action:none}
.hint{position:absolute;bottom:8px;width:100%;text-align:center;font-size:15px;color:#c9c3b6}
.hint b{color:#F2B544}
#counter{position:absolute;top:6px;right:14px;font-family:'Bungee',cursive;font-size:14px;color:#F2B544}
/* sealed pack */
#pack{position:absolute;width:250px;height:380px;cursor:grab;transition:transform .5s,opacity .5s}
#pack .body{position:absolute;inset:0;border-radius:14px;overflow:hidden;
 background:linear-gradient(135deg,#3b2a6b 0%,#1f4f7a 35%,#c8901f 55%,#3b2a6b 75%,#1f4f7a 100%);background-size:300% 300%;
 animation:foil 4s ease-in-out infinite;box-shadow:0 18px 40px rgba(0,0,0,.55)}
@keyframes foil{0%,100%{background-position:0% 50%}50%{background-position:100% 50%}}
#pack .logo{position:absolute;top:120px;width:100%;text-align:center;font-family:'Bungee',cursive;font-size:34px;line-height:1.05;color:#fff;
 text-shadow:0 3px 0 #101624,0 0 18px rgba(242,181,68,.8)}
#pack .sub{position:absolute;top:215px;width:100%;text-align:center;font-weight:800;letter-spacing:2px;font-size:12px;color:#fff}
#pack .top{position:absolute;left:0;right:0;top:0;height:62px;border-radius:14px 14px 0 0;background:rgba(255,255,255,.12);
 border-bottom:3px dashed rgba(255,255,255,.65);transition:transform .7s cubic-bezier(.2,.8,.2,1),opacity .7s}
#tear{position:absolute;left:0;top:59px;height:5px;width:0;background:#fff;box-shadow:0 0 12px #fff;border-radius:3px}
#pack.ripped .top{transform:translate(160px,-160px) rotate(35deg);opacity:0}
#pack.gone{transform:translateY(420px);opacity:0}
/* card stack */
.slot{position:absolute;width:240px;height:400px;perspective:1100px;transition:transform .45s cubic-bezier(.2,.8,.2,1),opacity .45s}
.flipper{position:relative;width:100%;height:100%;transform-style:preserve-3d;transition:transform .6s cubic-bezier(.2,.8,.2,1)}
.slot.flipped .flipper{transform:rotateY(180deg)}
.face{position:absolute;inset:0;backface-visibility:hidden;-webkit-backface-visibility:hidden}
.face.front{transform:rotateY(180deg)}
.face.front .cc-card{animation:none;margin:0}
.back{border-radius:16px;border:3px solid #39435e;background:repeating-linear-gradient(45deg,#1b2335 0 14px,#222c44 14px 28px);
 display:flex;align-items:center;justify-content:center;font-family:'Bungee',cursive;font-size:40px;color:#39435e;box-shadow:0 8px 24px rgba(0,0,0,.45)}
.back.glow{border-color:#F2B544;color:#F2B544;animation:glow 1.2s ease-in-out infinite}
.back.glow-epic{border-color:#B48CFF;color:#B48CFF}
@keyframes glow{50%{box-shadow:0 0 34px 8px rgba(242,181,68,.75)}}
.slot.out-left{transform:translateX(-140%) rotate(-24deg)!important;opacity:0}
.slot.out-right{transform:translateX(140%) rotate(24deg)!important;opacity:0}
#flash{position:absolute;inset:0;background:radial-gradient(circle,rgba(255,226,140,.9),transparent 65%);opacity:0;pointer-events:none}
#flash.go{animation:flash 1s ease-out}
@keyframes flash{0%{opacity:0}15%{opacity:1}100%{opacity:0}}
canvas{position:absolute;inset:0;pointer-events:none}
#summary{position:absolute;inset:0;overflow:hidden;padding:4px 0 0;display:none}
#summary .cc-row{zoom:.6;gap:14px;margin:6px auto 0;max-width:1700px}
#summary .cc-card{animation:cc-flip .5s cubic-bezier(.2,.8,.2,1) both}
#summary h3{text-align:center;font-family:'Bungee',cursive;color:#F2B544;margin:6px 0 0}
button.rip{position:absolute;bottom:40px;background:#F2B544;color:#101624;border:0;border-radius:10px;padding:9px 18px;font-weight:800;font-family:'Nunito';cursor:pointer}
</style></head><body>
<div id="stage">
 <div id="counter"></div>
 <div id="pack"><div class="body"><div class="logo">COUNTY<br>CLASH</div><div class="sub">7 CARDS INSIDE</div></div>
  <div class="top"></div><div id="tear"></div></div>
 <button class="rip" id="ripbtn">Tap to rip</button>
 <div id="flash"></div><canvas id="fx"></canvas>
 <div id="summary"></div>
 <div class="hint" id="hint"><b>Drag across the top</b> of the pack to rip it open</div>
</div>
<script>
const CARDS = __CARDS__;
const SOUND_ON = __SOUND_ON__;
const SND = __SOUNDS__;
function play(n){ if(!SOUND_ON) return; try{ new Audio('data:audio/wav;base64,'+SND[n]).play(); }catch(e){} }
const stage=document.getElementById('stage'), pack=document.getElementById('pack'), tear=document.getElementById('tear'),
 hint=document.getElementById('hint'), counter=document.getElementById('counter'), ripbtn=document.getElementById('ripbtn');
let ripped=false, startX=null, slots=[], idx=0;
function rip(){
  if(ripped) return; ripped=true; play('rip'); tear.style.width='100%'; pack.classList.add('ripped'); ripbtn.remove();
  setTimeout(()=>{ pack.classList.add('gone'); deal(); }, 650);
}
pack.addEventListener('pointerdown',e=>{ const r=pack.getBoundingClientRect(); if(e.clientY-r.top<110){ startX=e.clientX; pack.setPointerCapture(e.pointerId);} });
pack.addEventListener('pointermove',e=>{ if(startX===null||ripped) return; const r=pack.getBoundingClientRect();
  const p=Math.max(0,Math.min(1,Math.abs(e.clientX-startX)/r.width)); tear.style.width=(p*100)+'%'; if(p>0.55) rip(); });
pack.addEventListener('pointerup',()=>{ if(!ripped){ startX=null; tear.style.width='0'; } });
ripbtn.addEventListener('click',rip);
function deal(){
  CARDS.forEach((c,i)=>{
    const s=document.createElement('div'); s.className='slot';
    const glow = c.rarity==='Legendary' ? ' glow' : (c.rarity==='Epic' ? ' glow glow-epic' : '');
    s.innerHTML='<div class="flipper"><div class="face back'+glow+'">CC</div><div class="face front">'+c.html+'</div></div>';
    const off=(CARDS.length-1-i);
    s.style.transform='translate('+(off*3)+'px,'+(off*-3+600)+'px)'; s.style.zIndex=100-i;
    stage.appendChild(s); slots.push(s);
    setTimeout(()=>{ s.style.transform='translate('+(off*3)+'px,'+(off*-3)+'px)'; }, 80+i*90);
  });
  setTimeout(()=>{ hint.innerHTML='<b>Tap</b> to flip · <b>swipe</b> or tap again for the next card'; update(); }, 900);
  wire();
}
function update(){ counter.textContent = idx<CARDS.length ? ('Card '+(idx+1)+' of '+CARDS.length) : ''; }
function wire(){
  let sx=null, dx=0;
  stage.addEventListener('pointerdown',e=>{ if(idx>=slots.length||!ripped) return; sx=e.clientX; dx=0; });
  stage.addEventListener('pointermove',e=>{ if(sx===null) return; dx=e.clientX-sx; const s=slots[idx];
    if(s && s.classList.contains('flipped')) s.style.transform='translate('+dx+'px,0) rotate('+(dx/14)+'deg)'; });
  stage.addEventListener('pointerup',e=>{ if(sx===null) return; const s=slots[idx]; const moved=Math.abs(dx); sx=null;
    if(!s) return;
    if(!s.classList.contains('flipped')){ flip(s); return; }
    if(moved>70 || moved<8){ fling(s, dx<0?'out-left':'out-right'); } else { s.style.transform='translate(0,0)'; } });
}
function flip(s){ s.classList.add('flipped'); const c=CARDS[idx]; play('flip');
  if(c.rarity==='Legendary'){ setTimeout(()=>{ play('win'); document.getElementById('flash').classList.add('go'); confetti(); },350); }
  else if(c.rarity==='Epic'){ setTimeout(()=>play('win'),350); } }
function fling(s,dir){ s.classList.add(dir); idx++; update(); if(idx>=slots.length) setTimeout(summary,450); }
function summary(){ hint.textContent=''; const el=document.getElementById('summary');
  el.innerHTML='<h3>Your pulls</h3><div class="cc-row">'+CARDS.slice().reverse().map(c=>c.html).join('')+'</div>'; el.style.display='block'; }
function confetti(){ const cv=document.getElementById('fx'), ctx=cv.getContext('2d'); cv.width=stage.clientWidth; cv.height=stage.clientHeight;
  const cols=['#F2B544','#B48CFF','#5AB0FF','#36c28e','#ff8a5c']; const ps=[];
  for(let i=0;i<160;i++) ps.push({x:cv.width/2,y:cv.height/2,vx:(Math.random()-.5)*14,vy:Math.random()*-14-3,r:Math.random()*6+3,c:cols[i%5],a:Math.random()*6});
  let t=0; (function step(){ ctx.clearRect(0,0,cv.width,cv.height); ps.forEach(p=>{ p.vy+=.35; p.x+=p.vx; p.y+=p.vy; p.a+=.2;
    ctx.save(); ctx.translate(p.x,p.y); ctx.rotate(p.a); ctx.fillStyle=p.c; ctx.fillRect(-p.r/2,-p.r/2,p.r,p.r*1.6); ctx.restore(); });
    if(++t<150) requestAnimationFrame(step); else ctx.clearRect(0,0,cv.width,cv.height); })(); }
</script></body></html>"""


def pack_html(cards, css, sounds, sound_on, height=560):
    """cards: list of {"html": card markup, "rarity": tier}, in reveal order."""
    return (TEMPLATE.replace("__CSS__", css).replace("__H__", str(height))
            .replace("__CARDS__", json.dumps(cards)).replace("__SOUNDS__", json.dumps(sounds))
            .replace("__SOUND_ON__", "true" if sound_on else "false"))
