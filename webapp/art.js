// Every page builds itself from parts; an empty part (null/false) is skipped instead of being printed as the word "null".
// skip empty parts
for(const m of ['append','prepend','replaceChildren','after','before']){const o=Element.prototype[m];Element.prototype[m]=function(...k){return o.apply(this,k.filter(x=>x!=null&&x!==false))}}
// Original illustrations, drawn as inline SVG so they follow the theme colors.
const ART={
 mail:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="40" y="34" width="160" height="96" rx="14" fill="#fff"/><path d="M48 46l72 50 72-50"/><circle cx="188" cy="36" r="20" fill="#ebfedc"/><path d="M188 26v12M188 46v.5"/></svg>',
 records:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="46" y="22" width="110" height="112" rx="12" fill="#fff"/><path d="M64 48h74M64 70h74M64 92h46"/><circle cx="160" cy="96" r="30" fill="#ebfedc"/><path d="M182 118l22 20"/><path d="M148 96l9 9 16-18"/></svg>',
 person:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="28" y="30" width="118" height="90" rx="12" fill="#fff"/><path d="M46 54h80M46 74h80M46 94h50"/><circle cx="182" cy="56" r="20" fill="#ebfedc"/><path d="M150 128c2-24 14-36 32-36s30 12 32 36"/><path d="M118 108l8 8 14-16" stroke-width="4"/></svg>',
 track:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M36 76h168" stroke-opacity=".25" stroke-width="6"/><path d="M36 76h112" stroke-width="6"/><circle cx="36" cy="76" r="12" fill="currentColor"/><circle cx="92" cy="76" r="12" fill="currentColor"/><circle cx="148" cy="76" r="14" fill="#ebfedc"/><circle cx="204" cy="76" r="12" fill="#fff"/><path d="M142 76l5 5 8-10"/></svg>',
 bell:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M88 104V72a32 32 0 0164 0v32l12 12H76z" fill="#fff"/><path d="M108 124a12 12 0 0024 0"/><circle cx="160" cy="46" r="16" fill="#ebfedc"/><path d="M160 39v8M160 53v.5"/><path d="M52 60c4-10 10-18 18-24M188 36"/></svg>',
 team:'<svg viewBox="0 0 240 150" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="34" y="26" width="172" height="104" rx="14" fill="#fff"/><path d="M34 52h172"/><rect x="50" y="68" width="60" height="46" rx="8" fill="#ebfedc"/><path d="M126 74h62M126 92h62M126 110h36"/><circle cx="50" cy="39" r="3" fill="currentColor"/><circle cx="62" cy="39" r="3" fill="currentColor"/></svg>',
 hero:'<svg viewBox="0 0 360 260" fill="none" stroke="#ebfedc" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><rect x="20" y="24" width="150" height="96" rx="14" stroke-opacity=".6"/><path d="M28 36l67 46 67-46" stroke-opacity=".6"/><path d="M172 72h44" stroke-dasharray="2 9"/><rect x="220" y="20" width="120" height="110" rx="14" fill="#ebfedc" fill-opacity=".1"/><path d="M238 48h84M238 70h84M238 92h50"/><path d="M280 132v34" stroke-dasharray="2 9"/><rect x="150" y="170" width="190" height="70" rx="14" fill="#ebfedc"/><path d="M172 206l12 12 22-26" stroke="#26330f" stroke-width="5"/><path d="M222 196h96M222 216h60" stroke="#26330f"/></svg>'
};
const IC={
 robot:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 8V4"/><circle cx="12" cy="3.2" r="1.2" fill="currentColor"/><circle cx="9" cy="13" r="1.3" fill="currentColor" stroke="none"/><circle cx="15" cy="13" r="1.3" fill="currentColor" stroke="none"/><path d="M9.5 16.5h5M2 12v3M22 12v3"/></svg>',
 inbox:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 13l3-8h12l3 8v6H3z"/><path d="M3 13h5l1 3h6l1-3h5"/></svg>',
 check:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/></svg>',
 bolt:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 3L5 14h6l-1 7 8-11h-6z"/></svg>',
 chat:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/></svg>',
 eye:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
 shield:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-5"/></svg>'
};
function svg(s){const d=document.createElement('div');d.innerHTML=s;return d.firstChild}
function el(t,a,...k){const e=document.createElement(t);for(const[n,v]of Object.entries(a||{})){if(n==='class')e.className=v;else if(n.startsWith('on'))e.addEventListener(n.slice(2),v);else if(v===true)e.setAttribute(n,'');else if(v!==false&&v!=null)e.setAttribute(n,v)}for(const c of k.flat())if(c!=null&&c!==false)e.append(c.nodeType?c:document.createTextNode(c));return e}
const api=(u,b)=>fetch(u,b?{method:'POST',body:JSON.stringify(b)}:{}).then(r=>r.json());
const art=k=>el('div',{class:'art'},svg(ART[k])), ico=k=>el('div',{class:'ico'},svg(IC[k]));
function tracker(steps,step){const st=el('div',{class:'steps'},...steps.map(s=>el('div',{},el('i'),s)));if(step!=null)[...st.children].forEach((c,i)=>i<=step&&setTimeout(()=>c.classList.add('done'),60+i*90));return st}

// Opening animation, once per browser session; any tap skips it.
// The Orchestra mark appears, the view pushes in through it, six blocks tumble out toward the edges, and the word Tempo lands in the middle.
function splash(){let seen=false;try{seen=sessionStorage.getItem('splash')==='1';sessionStorage.setItem('splash','1')}catch(e){}
 if(seen||matchMedia('(prefers-reduced-motion:reduce)').matches)return false;
 const P=[[-34,-27,160,-200],[33,-30,-190,150],[-43,5,210,170],[43,3,-150,-210],[-30,31,-170,190],[31,32,180,-160]];
 const cube=([x,y,rx,ry],i)=>el('div',{class:'cube',style:`--x:${x}vw;--y:${y}vh;--rx:${rx}deg;--ry:${ry}deg;animation-delay:${.62+.035*i}s`},...[0,1,2,3,4,5].map(()=>el('i')));
 const s=el('div',{class:'splash','aria-hidden':'true'},el('div',{class:'sp-logo'}),el('div',{class:'sp-stage'},...P.map(cube)),
  el('div',{class:'sp-mid'},el('div',{class:'sw-word'},...'Tempo'.split('').map((c,i)=>el('span',{style:`animation-delay:${1.25+.07*i}s`},c))),el('div',{class:'sw-beat'},...[0,1,2,3].map(i=>el('i',{style:`animation-delay:${1.7+.12*i}s`}))),el('div',{class:'sw-by'},'by Orchestra')));
 const done=()=>{if(s.classList.contains('out'))return;s.classList.add('out');setTimeout(()=>s.remove(),500)};s.onclick=done;document.body.append(s);setTimeout(done,2650);return true}
const SPLASH_MS=2700;

// ---- Welcome tour: a few slides with pictures. Shown once per account, and any time someone asks Mozart for it.
const TOURS={
 vendor:n=>[['track','Welcome'+(n?', '+n:'')+'!','This is where you check every invoice you have sent Orchestra.'],
  ['records','Every invoice, one page','Each invoice shows its stage, from Received to Paid, with the invoice date, the due date and the payment date once one exists.'],
  ['person','See why it says that','Open any invoice to see the reasons behind its status and the email we send at that stage. Every line comes from our payment records.'],
  ['bell','Hear from us first','Turn on email or text updates for the stages you care about. You can also text an invoice number to us any time and get its status back.'],
  ['mail','Ask Mozart','Mozart, the helper at the bottom right, answers questions and looks up your invoices. Ask it for “the tour” to see this again.']],
 employee:n=>[['mail','Welcome'+(n?', '+n:'')+'!','Here you approve the invoices that are waiting on you.'],
  ['person','Approve in one click','My approvals lists your invoices, most urgent first. Approve one, or tick several. The vendor and Accounts Payable see it as Approved straight away.'],
  ['track','Open any invoice','See where it stands, its details, and any emails the vendor has already sent about it.'],
  ['records','Read the emails that involve you','My emails shows each email with a clear verdict, the reply being sent, and the proof behind it.'],
  ['bell','Ask Mozart','Mozart, at the bottom right, explains any step and looks up invoices waiting on you. Ask it for “the tour” to see this again.']],
 ap:n=>[['mail','Welcome'+(n?', '+n:'')+'!','Your AP inbox, already sorted, with a reply drafted for each email.'],
  ['records','An inbox that is already worked out','Every email has a verdict, a reply written by Gemini from the payment records, and a checklist showing why. Nothing in a reply can differ from the records.'],
  ['person','You approve, then you send','Edit if you like, then press Approve and send. It goes back to the sender in the same email thread.'],
  ['track','Fix the cause','Approvals shows who is holding which invoices. Approvers sign in, see their own list, and approve there.'],
  ['bell','Fewer emails next month','Automations builds daily reminders for approvers and stage updates for vendors.'],
  ['person','Talk it through','Threads keep the conversation about an invoice in one place, with its approver in it. Discuss with the team starts one from any email.'],
  ['team','Ask Mozart','Mozart, at the bottom right, answers how-to questions and looks up any invoice. Ask it for “the tour” to see this again.']]};
function tour(role,name,key,force){let seen=false;try{seen=localStorage.getItem(key)==='1'}catch(e){}if(seen&&!force)return;const S=(TOURS[role]||TOURS.vendor)((name||'').split(' ')[0]);let i=0;
 const ov=el('div',{class:'ov',role:'dialog','aria-modal':'true','aria-label':'Welcome tour'}),close=()=>{ov.remove();try{localStorage.setItem(key,'1')}catch(e){}};
 const draw=()=>{const[a,t,d]=S[i];ov.replaceChildren(el('div',{class:'card'},art(a),el('div',{class:'muted',style:'font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;margin-bottom:6px'},i?`Step ${i} of ${S.length-1}`:'What Tempo is for'),el('h3',{style:'font-size:22px'},t),el('p',{class:'muted',style:'font-size:15px;min-height:92px'},d),el('div',{class:'dots'},...S.map((_,j)=>el('i',{class:j===i?'on':''}))),el('div',{class:'row',style:'justify-content:center'},i?el('button',{class:'btn sec',onclick:()=>{i--;draw()}},'Back'):el('button',{class:'btn sec',onclick:close},'Skip'),el('button',{class:'btn',onclick:()=>{if(++i<S.length)draw();else close()}},i<S.length-1?(i?'Next':'Show me around'):'Get started'))))};
 draw();document.body.append(ov)}

// Mozart's picture: Orchestra's own artwork, cropped to the head for small round spots.
const mzFace=()=>el('img',{src:'/brand/mozart-face.png',alt:'',class:'mz-face'});
// ---- Mozart: the helper at the bottom right, on every signed-in page.
function harmony(o){let started=false;
 const log=el('div',{class:'chat'}),chips=el('div',{class:'chips',style:'margin-top:14px'}),inp=el('input',{placeholder:'Ask Mozart, or type an invoice number','aria-label':'Your question'});
 const drawer=el('aside',{class:'drawer',role:'dialog','aria-label':'Mozart, the Tempo helper','aria-hidden':'true'},el('div',{class:'hd'},el('div',{class:'row',style:'gap:10px'},mzFace(),el('h3',{style:'margin:0'},'Mozart')),el('button',{class:'x','aria-label':'Close Mozart',onclick:()=>close()},'×')),el('div',{class:'bd'},log,chips),el('div',{class:'ft'},inp,el('button',{class:'btn sm',onclick:()=>ask()},'Ask')));
 const scrim=el('div',{class:'scrim',style:'background:transparent',onclick:()=>close()}),fab=el('button',{class:'fab','aria-haspopup':'dialog','aria-label':'Talk to Mozart',title:'Talk to Mozart',onclick:()=>drawer.classList.contains('on')?close():open()},mzFace(),el('span',{},'Talk to Mozart'));
 const say=(c,...k)=>{const m=el('div',{class:'msg '+c},...k);log.append(m);m.scrollIntoView({block:'nearest',behavior:'smooth'});return m};
 const chip=(t,f)=>el('button',{class:'btn sm sec',onclick:f||(()=>ask(t))},t);
 function open(q){drawer.classList.add('on');scrim.classList.add('on');drawer.setAttribute('aria-hidden','false');
  if(!started){started=true;say('bot',o.hello);chips.append(...o.chips.map(t=>chip(t)),chip('Replay the tour',()=>ask('Show me the tour again')))}
  if(q)ask(q);else setTimeout(()=>inp.focus(),350)}
 function close(){drawer.classList.remove('on');scrim.classList.remove('on');drawer.setAttribute('aria-hidden','true')}
 async function ask(q){q=(q||inp.value).trim();if(!q)return;inp.value='';say('me',q);
  if(/\b(tour|demo|walk ?-?through|show me around|replay|onboarding|get started|introduction|intro)\b/i.test(q)){say('bot','Starting the tour now.');setTimeout(()=>{close();o.tour()},700);return}
  const wait=say('bot','…');let r;try{r=await api(o.api,{q,...(o.extra?o.extra():{})})}catch(e){r={source:'none',answer:'I could not reach the server. Try again in a moment.'}}wait.remove();
  const rel=r.related&&r.related.length?el('div',{class:'chips',style:'margin-top:10px'},...r.related.map(x=>el('button',{class:'btn sm sec',style:'background:var(--card)',onclick:()=>ask(x)},x))):null;
  if(r.source==='faq')say('bot',el('b',{},r.title),el('ol',{},...r.steps.map(s=>el('li',{},s))),rel);
  else if(r.source==='records')say('bot',el('b',{},r.answer),...r.invoices.map(i=>el('div',{style:'margin-top:10px'},el('div',{class:'muted'},i.vendor),i.step!=null?tracker(r.steps_labels,i.step):null,el('div',{},i.line))));
  else say('bot',r.answer||'I do not have an answer for that.',rel)}
 inp.addEventListener('keydown',e=>e.key==='Enter'&&ask());document.addEventListener('keydown',e=>e.key==='Escape'&&close());
 document.body.append(fab,scrim,drawer);return{open,close,ask}}

// ---- A soft plucked note, used for thread pop-ups.
// The strings are drawn live: each is a curve whose middle swings with a decaying vibration, like a real plucked string.
// The sound is synthesised in the browser (Karplus-Strong: a burst of noise fed through a short, slowly fading delay line), kept quiet.
function pluckSound(ac,freq,when,vol){if(!ac)return;try{const sr=ac.sampleRate,len=Math.floor(sr*1.6),buf=ac.createBuffer(1,len,sr),d=buf.getChannelData(0),N=Math.round(sr/freq);
 for(let i=0;i<N;i++)d[i]=(Math.random()*2-1)*(1-i/N*.3);for(let i=N;i<len;i++)d[i]=.4985*(d[i-N]+d[i-N-1]);
 const s=ac.createBufferSource(),g=ac.createGain(),f=ac.createBiquadFilter();f.type='lowpass';f.frequency.value=3200;g.gain.value=vol;s.buffer=buf;s.connect(f).connect(g).connect(ac.destination);s.start(ac.currentTime+when)}catch(e){}}
// ---- Sign-in cutscene: Mozart plays you in.
// Shot 1: a close-up of the bow drawing across the strings, which shimmer, with a bowed note made in the browser.
// Shot 2: the camera pulls back to show Mozart playing. Shot 3: the welcome, then Tempo opens. A click skips it.
function bowSound(ac,freq,start,dur,vol){if(!ac)return;try{const t0=ac.currentTime+start,o1=ac.createOscillator(),o2=ac.createOscillator(),f=ac.createBiquadFilter(),g=ac.createGain(),lfo=ac.createOscillator(),lg=ac.createGain();
 o1.type='sawtooth';o2.type='sawtooth';o1.frequency.value=freq;o2.frequency.value=freq*1.004;f.type='lowpass';f.frequency.value=2300;f.Q.value=1.2;
 lfo.frequency.value=5.6;lg.gain.setValueAtTime(0,t0);lg.gain.linearRampToValueAtTime(freq*.006,t0+.35);lfo.connect(lg);lg.connect(o1.frequency);lg.connect(o2.frequency);   // vibrato arrives after the attack, like a player's
 g.gain.setValueAtTime(0,t0);g.gain.linearRampToValueAtTime(vol,t0+.12);g.gain.setValueAtTime(vol,t0+dur-.25);g.gain.exponentialRampToValueAtTime(.0001,t0+dur);
 o1.connect(f);o2.connect(f);f.connect(g);g.connect(ac.destination);[o1,o2,lfo].forEach(o=>{o.start(t0);o.stop(t0+dur+.05)})}catch(e){}}
function pluck(role,name,go,ac){
 if(matchMedia('(prefers-reduced-motion:reduce)').matches){location.href=go;return}
 // Mozart is Orchestra's artwork (/brand/mozart.png, 749 x 1002), drawn exactly as supplied. Only the bow and the
 // vibrating strings are added on top, positioned in the artwork's own pixel coordinates.
 const staff=role!=='vendor',NS='http://www.w3.org/2000/svg',W=1000,H=600,IW=749,IH=1002,SC=.56,OX=(W-IW*SC)/2,OY=26;
 const C=[515,795],V=[.94,.34],N=[.34,-.94],BR=[506,815];          // C: where the bow meets the strings; V: along the bow; N: up the strings toward the scroll; BR: the bridge
 const pt=(o,a,b)=>[C[0]+V[0]*a+N[0]*b,C[1]+V[1]*a+N[1]*b];
 const A0=-170,A1=250,[s1,s2]=[pt(0,A0,4),pt(0,A1,4)],[h1,h2]=[pt(0,A0+7,-8),pt(0,A1-7,-8)],fr=pt(0,A0,-5),tp=pt(0,A1,-1);
 // Mozart's lower hand (the artwork's own pixels, split out by brand/make_bowhand.py) holds the bow just past the frog.
 const HX=215,HY=852,HW=287,HH=150,G=[440,905],GP=pt(0,A0+40,2),D0=[GP[0]-G[0],GP[1]-G[1]],CUFF=[226,992],ELBOW=[150,1010];
 const svgEl=document.createElementNS(NS,'svg');svgEl.setAttribute('viewBox',`0 0 ${W} ${H}`);svgEl.setAttribute('class','pl-svg');svgEl.setAttribute('preserveAspectRatio','xMidYMid slice');
 svgEl.innerHTML=`<g id="cam"><circle cx="${W/2}" cy="${OY+IH*SC*.55}" r="300" fill="#ebfedc" opacity=".12"/><circle cx="${W/2}" cy="${OY+IH*SC*.55}" r="262" fill="#ebfedc"/>
  <g id="sway"><g transform="translate(${OX},${OY}) scale(${SC})"><mask id="mzsil" mask-type="alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="${IW}" height="${IH}"><image href="/brand/mozart-hd.png" width="${IW}" height="${IH}"/></mask>
  <image href="/brand/mozart-play.png" width="${IW}" height="${IH}"/>
  <g id="strs" stroke="#2b3a12" stroke-linecap="round" fill="none"></g>
  <g id="bow" stroke-linecap="round" stroke-linejoin="round">
   <path d="M${h1}L${h2}" stroke="#f4fbee" stroke-width="7"/><path d="M${s1}L${s2}" stroke="#2b3a12" stroke-width="9"/>
   <path d="M${s1}L${h1}M${s2}L${h2}" stroke="#2b3a12" stroke-width="6"/>
   <rect x="${fr[0]-22}" y="${fr[1]-13}" width="44" height="26" rx="9" fill="#2b3a12" transform="rotate(${Math.atan2(V[1],V[0])*180/Math.PI} ${fr[0]} ${fr[1]})"/>
   <circle cx="${tp[0]}" cy="${tp[1]}" r="9" fill="#2b3a12"/></g>
  <g mask="url(#mzsil)"><path id="sleeve" stroke="#2b3a12" stroke-width="96" stroke-linecap="round" fill="none"/></g>
  <g id="hand"><image href="/brand/mozart-bowhand.png" x="${HX}" y="${HY}" width="${HW}" height="${HH}"/></g>
  <g id="notes" fill="#2b3a12" stroke="none"></g></g></g></g>`;
 const q=s=>svgEl.querySelector(s),cam=q('#cam'),sway=q('#sway'),bow=q('#bow'),strs=q('#strs'),notesG=q('#notes'),hand=q('#hand'),sleeve=q('#sleeve');
 q('#bow').after(q('#sleeve').parentNode);q('#sleeve').parentNode.after(hand);   // order: strings, bow, sleeve, then the hand over the stick
 const top=pt(0,0,44),L=Math.hypot(top[0]-BR[0],top[1]-BR[1]),nx=-(top[1]-BR[1])/L,ny=(top[0]-BR[0])/L;   // the visible run of string, fingerboard to bridge
 const off=[-8,-2.7,2.7,8],paths=off.map(()=>{const p=document.createElementNS(NS,'path');p.setAttribute('stroke-width','2.4');strs.append(p);return p});
 const F=[OX+C[0]*SC,OY+C[1]*SC],first=(name||'').split(' ')[0];
 const ov=el('div',{class:'pluck','aria-hidden':'true'},svgEl,el('div',{class:'pl-text'},el('div',{class:'pl-hi'},first?(staff?'Welcome back, ':'Welcome, ')+first:'Welcome'),el('div',{class:'pl-sub'},staff?'Opening your Tempo workspace':'Opening your invoices')));
 document.body.append(ov);requestAnimationFrame(()=>ov.classList.add('on'));
 const tune=staff?[[440,.3,1.0],[659.25,1.25,1.15]]:[[523.25,.3,1.6]];tune.forEach(([f,t,d])=>bowSound(ac,f,t,d,.05));
 try{fetch(go,{credentials:'same-origin'})}catch(e){}                  // warm the next page while the scene plays
 const ease=x=>x<0?0:x>1?1:x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2,T1=.55,T2=1.25,END=2.5;let done=false,t0=performance.now(),fly=[],nextNote=T1;
 (function frame(now){const t=(now-t0)/1000;
  const z=ease((t-T1)/(T2-T1)),k=4.2+(.78-4.2)*z,cx=F[0]+(W/2-F[0])*z,cy=F[1]+(H/2+92-F[1])*z;          // shot 1: close on bow and strings; shot 2: pull back to Mozart
  cam.setAttribute('transform',`translate(${W/2},${H/2}) scale(${k}) translate(${-cx},${-cy})`);
  const b=t<T1?-110+220*ease(t/T1):110*Math.cos((t-T1)*4.6);                                   // one long down-bow, then steady bowing
  bow.setAttribute('transform',`translate(${V[0]*b},${V[1]*b})`);
  const hx=D0[0]+V[0]*b,hy=D0[1]+V[1]*b,wr=-3*Math.sin((t<T1?Math.PI*t/T1:(t-T1)*4.6+Math.PI/2));            // the hand travels with the bow and flexes at the wrist
  hand.setAttribute('transform',`translate(${hx},${hy}) rotate(${wr} ${G[0]} ${G[1]})`);
  sleeve.setAttribute('d',`M${ELBOW[0]},${ELBOW[1]} Q${ELBOW[0]+10+hx*.3},${(ELBOW[1]+CUFF[1]+hy)/2} ${CUFF[0]+hx+18},${CUFF[1]+hy-30}`);
  sway.setAttribute('transform',`rotate(${1.2*Math.sin(t*2.3)} ${W/2} ${OY+IH*SC})`);           // the whole figure leans with the music; the artwork itself is untouched
  const amp=(t>.15?2.2:0)*(1+.35*Math.sin(t*8));
  paths.forEach((p,i)=>{const o=off[i],w=amp*Math.sin(t*90+i*1.9)*(i===1||i===2?1:.6),mx=(BR[0]+top[0])/2+nx*(o+w),my=(BR[1]+top[1])/2+ny*(o+w);
   p.setAttribute('d',`M${BR[0]+nx*o},${BR[1]+ny*o} Q${mx},${my} ${top[0]+nx*o},${top[1]+ny*o}`)});
  if(t>nextNote&&t<END-.6){nextNote=t+.42;const g=document.createElementNS(NS,'g');g.innerHTML='<ellipse cx="0" cy="0" rx="13" ry="10" transform="rotate(-20)"/><rect x="9" y="-52" width="6" height="52"/><path d="M15-52c18 6 26 18 22 34-4-12-12-18-22-20z"/>';notesG.append(g);fly.push({g,b:t,x:600+Math.random()*50,dx:40+Math.random()*50})}
  fly=fly.filter(m=>{const a=t-m.b;if(a>1.5){m.g.remove();return false}m.g.setAttribute('transform',`translate(${m.x+m.dx*a},${300-120*a}) scale(${.8+a*.3})`);m.g.setAttribute('opacity',Math.min(1,a*4)*(1-a/1.5));return true});
  if(t>T2-.1)ov.classList.add('talk');if(t>END-.45)ov.classList.add('out');
  if(t<END)requestAnimationFrame(frame);else if(!done){done=true;location.href=go}})(t0);
 ov.onclick=()=>{if(!done){done=true;location.href=go}}}
