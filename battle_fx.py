"""The battle animation (battle_fx): two county cards fight one round per factor, runs in the visitor's browser.

Each round the losing card takes damage equal to the round's weight times the gap in percentile
scores, so the card left with more health is always the county with the higher fit power.
"""
import json

TEMPLATE = r"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Bungee&family=Nunito:wght@400;700;800&display=swap" rel="stylesheet">
__CSS__
<style>
html,body{margin:0;background:transparent;color:#F3EFE6;font-family:'Nunito',sans-serif;overflow:hidden;user-select:none}
#arena{position:relative;height:__H__px}
.side{position:absolute;top:56px;width:300px;transition:transform .25s cubic-bezier(.2,.8,.2,1)}
#left{left:calc(50% - 360px)} #right{right:calc(50% - 360px)}
.side .cc-card{animation:none;margin:0 auto;width:250px}
.hp{height:16px;border-radius:9px;background:#2b3550;overflow:hidden;margin:0 auto 8px;width:250px;border:2px solid #39435e}
.hp i{display:block;height:100%;width:100%;background:linear-gradient(90deg,#36c28e,#9be15d);transition:width .6s ease,background .6s}
.hpnum{position:absolute;top:-24px;width:100%;text-align:center;font-family:'Bungee',cursive;font-size:14px}
.val{height:30px;text-align:center;font-family:'Bungee',cursive;font-size:20px;color:#fff;opacity:0;transition:opacity .3s,transform .3s;transform:translateY(8px)}
.val.show{opacity:1;transform:none}
.val.win{color:#9be15d;text-shadow:0 0 12px rgba(155,225,93,.7)}
#center{position:absolute;left:50%;top:150px;transform:translateX(-50%);width:200px;text-align:center}
#vs{font-family:'Bungee',cursive;font-size:52px;color:#F2B544;text-shadow:0 0 18px rgba(242,181,68,.6)}
#round{opacity:0;transition:opacity .3s,transform .3s;transform:scale(.7)}
#round.show{opacity:1;transform:scale(1)}
#round .ic{font-size:54px}
#round .nm{font-family:'Bungee',cursive;font-size:18px}
#round .wt{font-size:13px;color:#c9c3b6}
#verdict{position:absolute;left:0;right:0;bottom:70px;text-align:center;font-size:17px;font-weight:800;min-height:26px;padding:0 20px}
#verdict b{color:#F2B544}
.lunge-r{transform:translateX(70px) rotate(4deg)!important}
.lunge-l{transform:translateX(-70px) rotate(-4deg)!important}
.shake{animation:shake .45s}
@keyframes shake{20%{transform:translateX(-10px) rotate(-2deg)}40%{transform:translateX(9px) rotate(2deg)}60%{transform:translateX(-6px)}80%{transform:translateX(4px)}}
.hit::after{content:"";position:absolute;inset:30px 20px 0;border-radius:16px;background:rgba(255,70,70,.35);animation:fade .5s forwards;pointer-events:none}
@keyframes fade{to{opacity:0}}
.dmg{position:absolute;top:120px;width:100%;text-align:center;font-family:'Bungee',cursive;font-size:34px;color:#ff6b6b;
 text-shadow:0 2px 0 #101624;animation:float 1s ease-out forwards;pointer-events:none}
@keyframes float{from{opacity:1;transform:translateY(0)}to{opacity:0;transform:translateY(-70px)}}
#facts{position:absolute;left:50%;transform:translateX(-50%);top:44px;width:620px;display:none}
.fact{display:grid;grid-template-columns:1fr 210px 1fr;align-items:center;gap:8px;background:#1b2335;border:2px solid #39435e;
 border-radius:10px;padding:4px 12px;margin:4px 0;font-size:14px;animation:pop .45s cubic-bezier(.2,.8,.2,1) both}
.fact .best{color:#9be15d;text-shadow:0 0 10px rgba(155,225,93,.6)}.fact .best::after{content:' ✓'}
#score{font-family:'Bungee',cursive;text-align:center;font-size:15px;color:#F2B544;margin-top:6px}
@keyframes pop{from{opacity:0;transform:rotateX(80deg)}to{opacity:1;transform:none}}
.fact .a{text-align:right;font-weight:800}.fact .b{text-align:left;font-weight:800}
.fact .l{text-align:center;font-size:12px;color:#c9c3b6}
#crown{position:absolute;left:0;right:0;top:4px;text-align:center;font-family:'Bungee',cursive;font-size:26px;color:#F2B544;
 text-shadow:0 0 18px rgba(242,181,68,.7);opacity:0;transition:opacity .4s}
.champ .cc-card{box-shadow:0 0 40px 10px rgba(242,181,68,.6)!important}
.ko{opacity:.35;filter:grayscale(.8);transition:opacity .6s,filter .6s}
#go{position:absolute;left:50%;bottom:18px;transform:translateX(-50%);background:#F2B544;color:#101624;border:0;border-radius:12px;
 padding:11px 26px;font-weight:800;font-family:'Bungee',cursive;font-size:17px;cursor:pointer;box-shadow:0 0 18px rgba(242,181,68,.5)}
#go:hover{filter:brightness(1.08)}
canvas{position:absolute;inset:0;pointer-events:none}
</style></head><body>
<div id="arena">
 <div id="crown"></div>
 <div class="side" id="left"><div class="hp"><i id="hpA"></i></div><div class="val" id="valA"></div><div id="cardA"></div></div>
 <div class="side" id="right"><div class="hp"><i id="hpB"></i></div><div class="val" id="valB"></div><div id="cardB"></div></div>
 <div id="center"><div id="vs">VS</div><div id="round"><div class="ic"></div><div class="nm"></div><div class="wt"></div></div></div>
 <div id="facts"></div>
 <div id="verdict">Press <b>Fight!</b> to start the battle</div>
 <button id="go">Fight!</button>
 <canvas id="fx"></canvas>
</div>
<script>
const D = __DATA__;
const SOUND_ON = __SOUND_ON__, SND = __SOUNDS__;
function play(n){ if(!SOUND_ON) return; try{ new Audio('data:audio/wav;base64,'+SND[n]).play(); }catch(e){} }
const $=id=>document.getElementById(id);
$('cardA').innerHTML=D.a.html; $('cardB').innerHTML=D.b.html;
const wait=ms=>new Promise(r=>setTimeout(r,ms));
let hpA=100, hpB=100, running=false;
function setHP(){ for(const [id,v] of [['hpA',hpA],['hpB',hpB]]){ const el=$(id); el.style.width=Math.max(0,v)+'%';
  el.style.background = v>60?'linear-gradient(90deg,#36c28e,#9be15d)':(v>30?'linear-gradient(90deg,#e0a43a,#f2c94c)':'linear-gradient(90deg,#d94b4b,#ff7b7b)'); } }
function reset(){ hpA=100; hpB=100; setHP(); $('facts').style.display='none'; $('facts').innerHTML='';
  for(const s of ['left','right']){ $(s).classList.remove('champ','ko'); $(s).style.display='block'; }
  $('crown').style.opacity=0; $('vs').style.display='block'; }
async function fight(){
  if(running) return; running=true; reset(); $('go').style.display='none';
  for(const r of D.rounds){
    const rd=$('round'); rd.querySelector('.ic').textContent=r.icon; rd.querySelector('.nm').textContent=r.name;
    rd.querySelector('.wt').textContent=r.weight+'% of your score'; $('vs').style.display='none'; rd.classList.add('show'); play('flip');
    $('verdict').innerHTML=''; await wait(650);
    const va=$('valA'), vb=$('valB'); va.textContent=r.va; vb.textContent=r.vb; va.className='val show'; vb.className='val show';
    await wait(700);
    if(r.winner!=='tie'){
      const w=r.winner==='a'?'left':'right', l=r.winner==='a'?'right':'left';
      (r.winner==='a'?va:vb).classList.add('win');
      $(w).classList.add(r.winner==='a'?'lunge-r':'lunge-l'); await wait(220);
      $(w).classList.remove('lunge-r','lunge-l'); $(l).classList.add('shake','hit');
      const d=document.createElement('div'); d.className='dmg'; d.textContent=r.dmg<0.05?'-0.0':'-'+r.dmg.toFixed(1); if(r.dmg>=0.05) $(l).appendChild(d);
      if(r.winner==='a') hpB-=r.dmg; else hpA-=r.dmg; setHP(); play('rip');
      setTimeout(()=>{ $(l).classList.remove('shake','hit'); d.remove(); },900);
    }
    $('verdict').innerHTML=r.verdict; await wait(1500);
    rd.classList.remove('show'); va.className='val'; vb.className='val'; await wait(300);
  }
  $('crown').textContent='Bonus round: the facts behind the cards'; $('crown').style.opacity=1;
  for(const s of ['left','right']) $(s).style.display='none';
  const f=$('facts'); f.style.display='block';
  f.innerHTML='<div class="fact" style="border-color:#F2B544"><div class="a">'+D.a.short+'</div><div class="l">vs</div><div class="b">'+D.b.short+'</div></div>';
  $('verdict').innerHTML='';
  let ba=0, bb=0; const sc=document.createElement('div'); sc.id='score';
  for(const x of D.facts){ const el=document.createElement('div'); el.className='fact';
    el.innerHTML='<div class="a'+(x.better==='a'?' best':'')+'">'+x.a+'</div><div class="l">'+x.label+'</div><div class="b'+(x.better==='b'?' best':'')+'">'+x.b+'</div>';
    f.appendChild(el); if(x.better==='a') ba++; if(x.better==='b') bb++; play('flip'); await wait(650); }
  sc.textContent='Bonus facts won: '+D.a.short+' '+ba+' · '+D.b.short+' '+bb+' (just for fun, the score is fit power)'; f.appendChild(sc);
  await wait(1600);
  await wait(1200); f.style.display='none'; for(const s of ['left','right']) $(s).style.display='block';
  const wside=D.champ==='a'?'left':'right', lside=D.champ==='a'?'right':'left';
  $(wside).classList.add('champ'); $(lside).classList.add('ko');
  $('crown').textContent='🏆 '+(D.champ==='a'?D.a.short:D.b.short)+' wins!'; $('crown').style.opacity=1;
  $('verdict').innerHTML='Health left: <b>'+Math.max(0,hpA).toFixed(1)+'</b> to <b>'+Math.max(0,hpB).toFixed(1)+'</b>. The gap equals the gap in fit power ('+D.a.fit+' vs '+D.b.fit+').';
  play('win'); confetti();
  $('go').textContent='Rematch'; $('go').style.display='block'; running=false;
}
$('go').addEventListener('click',fight);
function confetti(){ const cv=$('fx'), ctx=cv.getContext('2d'); cv.width=$('arena').clientWidth; cv.height=$('arena').clientHeight;
  const cols=['#F2B544','#B48CFF','#5AB0FF','#36c28e','#ff8a5c']; const ps=[]; const x0=D.champ==='a'?cv.width*0.3:cv.width*0.7;
  for(let i=0;i<160;i++) ps.push({x:x0,y:cv.height*0.45,vx:(Math.random()-.5)*14,vy:Math.random()*-14-3,r:Math.random()*6+3,c:cols[i%5],a:Math.random()*6});
  let t=0; (function step(){ ctx.clearRect(0,0,cv.width,cv.height); ps.forEach(p=>{ p.vy+=.35; p.x+=p.vx; p.y+=p.vy; p.a+=.2;
    ctx.save(); ctx.translate(p.x,p.y); ctx.rotate(p.a); ctx.fillStyle=p.c; ctx.fillRect(-p.r/2,-p.r/2,p.r,p.r*1.6); ctx.restore(); });
    if(++t<150) requestAnimationFrame(step); else ctx.clearRect(0,0,cv.width,cv.height); })(); }
</script></body></html>"""


def battle_html(data, css, sounds, sound_on, height=640):
    """data: {"a": {...}, "b": {...}, "rounds": [...], "facts": [...], "champ": "a" or "b"}."""
    return (TEMPLATE.replace("__CSS__", css).replace("__H__", str(height))
            .replace("__DATA__", json.dumps(data)).replace("__SOUNDS__", json.dumps(sounds))
            .replace("__SOUND_ON__", "true" if sound_on else "false"))
