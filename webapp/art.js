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

// ---- Welcome tour: a few slides with pictures. Shown once per account, and any time someone asks Harmony for it.
const TOURS={
 vendor:n=>[['track','Welcome'+(n?', '+n:'')+'!','Vendors used to email Orchestra to ask “where’s my payment?” and wait for someone to reply. Tempo fixes that: you can see the answer yourself, any time.'],
  ['records','Every invoice, one page','Each invoice shows its stage, from Received to Paid, with the invoice date, the due date and the payment date once one exists.'],
  ['person','See why it says that','Open any invoice to see the reasons behind its status and the email we send at that stage. Every line comes from our payment records.'],
  ['bell','Hear from us first','Turn on email updates for the stages you care about and you never need to ask. Messages we send you also appear here, under Messages.'],
  ['mail','Ask Harmony','Harmony, the helper at the bottom right, answers questions and looks up your invoices. Ask it for “the tour” to see this again.']],
 employee:n=>[['mail','Welcome'+(n?', '+n:'')+'!','Invoices sit waiting for approval, so nobody can give the vendor a date, so the vendor emails. Tempo fixes that by showing you exactly what is waiting on you.'],
  ['person','Approve in one click','My approvals lists your invoices, most urgent first. Approve one, or tick several. The vendor and Accounts Payable see it as Approved straight away.'],
  ['track','Open any invoice','See where it stands, its details, and any emails the vendor has already sent about it.'],
  ['records','Read the emails that involve you','My emails shows each email with a clear verdict, the reply being sent, and the proof behind it.'],
  ['bell','Ask Harmony','Harmony, at the bottom right, explains any step and looks up invoices waiting on you. Ask it for “the tour” to see this again.']],
 ap:n=>[['mail','Welcome'+(n?', '+n:'')+'!','“Where’s my payment?” emails pile up because invoices are stuck waiting for approval. Tempo answers the emails with proof and clears the approvals behind them.'],
  ['records','An inbox that is already worked out','Every email has a verdict, a reply written by Gemini from the payment records, and a checklist showing why. Nothing in a reply can differ from the records.'],
  ['person','You approve, then you send','Edit if you like, then press Approve and send. The vendor gets it in Tempo, and by email when email is connected. Tempo never sends on its own.'],
  ['track','Fix the cause','Approvals shows who is holding which invoices. Approvers sign in, see their own list, and approve there.'],
  ['bell','Fewer emails next month','Automations builds daily reminders for approvers and stage updates for vendors, so fewer people need to ask.'],
  ['team','Ask Harmony','Harmony, at the bottom right, answers how-to questions and looks up any invoice. Ask it for “the tour” to see this again.']]};
function tour(role,name,key,force){let seen=false;try{seen=localStorage.getItem(key)==='1'}catch(e){}if(seen&&!force)return;const S=(TOURS[role]||TOURS.vendor)((name||'').split(' ')[0]);let i=0;
 const ov=el('div',{class:'ov',role:'dialog','aria-modal':'true','aria-label':'Welcome tour'}),close=()=>{ov.remove();try{localStorage.setItem(key,'1')}catch(e){}};
 const draw=()=>{const[a,t,d]=S[i];ov.replaceChildren(el('div',{class:'card'},art(a),el('div',{class:'muted',style:'font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;margin-bottom:6px'},i?`Step ${i} of ${S.length-1}`:'What Tempo is for'),el('h3',{style:'font-size:22px'},t),el('p',{class:'muted',style:'font-size:15px;min-height:92px'},d),el('div',{class:'dots'},...S.map((_,j)=>el('i',{class:j===i?'on':''}))),el('div',{class:'row',style:'justify-content:center'},i?el('button',{class:'btn sec',onclick:()=>{i--;draw()}},'Back'):el('button',{class:'btn sec',onclick:close},'Skip'),el('button',{class:'btn',onclick:()=>{if(++i<S.length)draw();else close()}},i<S.length-1?(i?'Next':'Show me around'):'Get started'))))};
 draw();document.body.append(ov)}

// ---- Harmony: the helper at the bottom right, on every signed-in page.
function harmony(o){let started=false;
 const log=el('div',{class:'chat'}),chips=el('div',{class:'chips',style:'margin-top:14px'}),inp=el('input',{placeholder:'Ask Harmony, or type an invoice number','aria-label':'Your question'});
 const drawer=el('aside',{class:'drawer',role:'dialog','aria-label':'Harmony, the Tempo helper','aria-hidden':'true'},el('div',{class:'hd'},el('h3',{},'Harmony'),el('button',{class:'x','aria-label':'Close Harmony',onclick:()=>close()},'×')),el('div',{class:'bd'},log,chips),el('div',{class:'ft'},inp,el('button',{class:'btn sm',onclick:()=>ask()},'Ask')));
 const scrim=el('div',{class:'scrim',style:'background:transparent',onclick:()=>close()}),fab=el('button',{class:'fab','aria-haspopup':'dialog','aria-label':'Ask Harmony',title:'Ask Harmony',onclick:()=>drawer.classList.contains('on')?close():open()},svg(IC.robot));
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

// ---- Sign-in moment: a player plucks the strings. Staff strum a rising chord across the strings; a vendor plucks one string twice.
// The strings are drawn live: each is a curve whose middle swings with a decaying vibration, like a real plucked string.
// The sound is synthesised in the browser (Karplus-Strong: a burst of noise fed through a short, slowly fading delay line), kept quiet.
function pluckSound(ac,freq,when,vol){if(!ac)return;try{const sr=ac.sampleRate,len=Math.floor(sr*1.6),buf=ac.createBuffer(1,len,sr),d=buf.getChannelData(0),N=Math.round(sr/freq);
 for(let i=0;i<N;i++)d[i]=(Math.random()*2-1)*(1-i/N*.3);for(let i=N;i<len;i++)d[i]=.4985*(d[i-N]+d[i-N-1]);
 const s=ac.createBufferSource(),g=ac.createGain(),f=ac.createBiquadFilter();f.type='lowpass';f.frequency.value=3200;g.gain.value=vol;s.buffer=buf;s.connect(f).connect(g).connect(ac.destination);s.start(ac.currentTime+when)}catch(e){}}
function pluck(role,name,go,ac){
 if(matchMedia('(prefers-reduced-motion:reduce)').matches){location.href=go;return}
 const staff=role!=='vendor',W=1000,H=600,NS='http://www.w3.org/2000/svg',xs=[230,320,410,500,590,680,770];
 const notes=staff?[[2,220,0],[3,277.18,.16],[4,329.63,.32],[5,440,.48]]:[[3,329.63,0],[3,329.63,.62]];      // [string, pitch, start time]
 const svgEl=document.createElementNS(NS,'svg');svgEl.setAttribute('viewBox',`0 0 ${W} ${H}`);svgEl.setAttribute('class','pl-svg');
 const paths=xs.map((x,i)=>{const p=document.createElementNS(NS,'path');p.setAttribute('stroke','#ebfedc');p.setAttribute('stroke-width',i%2?2:2.8);p.setAttribute('fill','none');p.setAttribute('stroke-linecap','round');svgEl.append(p);return p});
 const pegs=xs.map(x=>{const g=document.createElementNS(NS,'g');g.innerHTML=`<circle cx="${x}" cy="70" r="6" fill="#ebfedc" opacity=".55"/><circle cx="${x}" cy="530" r="6" fill="#ebfedc" opacity=".55"/>`;svgEl.append(g);return g});
 const tip=document.createElementNS(NS,'circle');tip.setAttribute('r',13);tip.setAttribute('fill','#ebfedc');tip.setAttribute('opacity','0');svgEl.append(tip);
 const glow=document.createElementNS(NS,'circle');glow.setAttribute('r',8);glow.setAttribute('fill','none');glow.setAttribute('stroke','#ebfedc');glow.setAttribute('opacity','0');svgEl.append(glow);
 const first=(name||'').split(' ')[0];
 const ov=el('div',{class:'pluck','aria-hidden':'true'},svgEl,el('div',{class:'pl-text'},el('div',{class:'pl-hi'},first?(staff?'Welcome back, ':'Welcome, ')+first:'Welcome'),el('div',{class:'pl-sub'},staff?'Opening your Tempo workspace':'Opening your invoices')));
 document.body.append(ov);requestAnimationFrame(()=>ov.classList.add('on'));
 const hits=notes.map(([s,f,t])=>({s,t:.35+t,f}));hits.forEach(h=>pluckSound(ac,h.f,h.t,staff?.22:.26));
 const t0=performance.now(),END=staff?2.05:2.0;let done=false;
 try{fetch(go,{credentials:'same-origin'})}catch(e){}       // warm the next page while the animation plays
 const A=34,PULL=.22;
 (function frame(now){const t=(now-t0)/1000;
  xs.forEach((x,i)=>{let off=0;
   hits.forEach(h=>{const dt=t-h.t,d=Math.abs(i-h.s);
    if(h.s===i&&dt>-PULL&&dt<0)off-=A*(1+dt/PULL);                                   // the finger draws the string aside
    if(dt>=0){const amp=(d===0?A:d===1?6:2)*Math.exp(-dt*(d===0?2.4:4)),w=2*Math.PI*(d===0?10:7.5);off+=(d===0?-amp:amp)*Math.cos(w*dt)}});   // release: it rings, neighbours hum
   paths[i].setAttribute('d',`M${x},70 Q${x+off*2},300 ${x},530`)});
  const cur=hits.find(h=>t-h.t>-PULL-.18&&t-h.t<.18);
  if(cur){const dt=t-cur.t,x=xs[cur.s];let cx,op;
   if(dt<-PULL){cx=x+30*(-dt-PULL)/.18-14;op=.95*(1-(-dt-PULL)/.18)}            // finger arrives on the string
   else if(dt<0){cx=x-A*(1+dt/PULL)-14;op=.95}                                     // and pulls it
   else{cx=x-A-14-60*dt;op=Math.max(0,.95-dt*6)}                                  // the string slips free; the finger moves on
   tip.setAttribute('cx',cx);tip.setAttribute('cy',300);tip.setAttribute('opacity',op)}else tip.setAttribute('opacity',0);
  const last=hits.filter(h=>t>=h.t).pop();if(last){const dt=t-last.t;glow.setAttribute('cx',xs[last.s]);glow.setAttribute('cy',300);glow.setAttribute('r',8+dt*260);glow.setAttribute('opacity',Math.max(0,.5-dt*.85))}
  if(t>END-.45)ov.classList.add('out');
  if(t<END)requestAnimationFrame(frame);else if(!done){done=true;location.href=go}})(t0);
 ov.onclick=()=>{if(!done){done=true;location.href=go}}}
