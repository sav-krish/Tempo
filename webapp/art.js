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

// Mozart's picture: Orchestra's own artwork at /brand/mozart.png when it is there, otherwise the drawn version.
const mzFace=()=>el('img',{src:'/brand/mozart.png',alt:'',class:'mz-face',onerror:e=>{e.target.onerror=null;e.target.src='/brand/mozart.svg'}});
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
const MZ_BODY='<path d="M44 400c6-82 56-134 124-146h60c70 10 116 64 124 146z" fill="#2b3a12" stroke="#2b3a12"/><path d="M174 252c-8 16 4 34 22 34 4 14 30 18 40 2 18 2 28-16 18-32" fill="#dff5cf" stroke-width="6"/><g fill="#dff5cf"><path d="M104 194c-30-8-40-46-18-70-16-36 16-72 54-60 16-34 72-38 92-6 36-8 66 22 56 56 26 20 18 60-14 68"/><path d="M100 196c-24 16-20 54 8 58-8 26 18 46 42 30" stroke-width="7"/><path d="M146 92c20-10 44-12 62-4" stroke-width="5"/></g><path d="M140 136c36-34 104-28 128 12 18 30 12 72-14 92-30 24-84 22-110-6-22-26-24-70-4-98z" fill="#dff5cf"/><path d="M240 180c14-8 36-6 46 6 6 10-2 22-18 24-16 2-30-4-32-14" fill="#dff5cf"/><ellipse cx="276" cy="184" rx="9" ry="7" fill="#2b3a12" stroke="none"/><ellipse class="mz-eye" cx="226" cy="164" rx="6" ry="7.5" fill="#2b3a12" stroke="none"/><path d="M212 146c8-6 20-6 28 0" stroke-width="5"/><path d="M230 210c10 6 22 6 30-2" stroke-width="5"/><path d="M152 156c-10 12-10 30 0 42" stroke-width="6"/><path d="M246 330c-26-20-24-56 2-68 14-6 22 0 32-8 16-12 42-6 50 12 8 16 2 30 8 44 10 16 2 40-20 46-16 4-26-4-40 2-16 6-30-2-32-28z" fill="#dff5cf"/><path d="M300 268l58-108" stroke-width="10"/><circle cx="364" cy="148" r="13" fill="#dff5cf"/><path d="M346 182l-14-8M354 168l-14-8" stroke-width="5"/><path d="M262 300c-4 8 0 14 6 16M318 296c4 8 0 14-6 16" stroke-width="4"/><path d="M330 216c12-8 26-2 26 10 0 12-12 16-22 10" fill="#dff5cf" stroke-width="6"/>';
function bowSound(ac,freq,start,dur,vol){if(!ac)return;try{const t0=ac.currentTime+start,o1=ac.createOscillator(),o2=ac.createOscillator(),f=ac.createBiquadFilter(),g=ac.createGain(),lfo=ac.createOscillator(),lg=ac.createGain();
 o1.type='sawtooth';o2.type='sawtooth';o1.frequency.value=freq;o2.frequency.value=freq*1.004;f.type='lowpass';f.frequency.value=2300;f.Q.value=1.2;
 lfo.frequency.value=5.6;lg.gain.setValueAtTime(0,t0);lg.gain.linearRampToValueAtTime(freq*.006,t0+.35);lfo.connect(lg);lg.connect(o1.frequency);lg.connect(o2.frequency);   // vibrato arrives after the attack, like a player's
 g.gain.setValueAtTime(0,t0);g.gain.linearRampToValueAtTime(vol,t0+.12);g.gain.setValueAtTime(vol,t0+dur-.25);g.gain.exponentialRampToValueAtTime(.0001,t0+dur);
 o1.connect(f);o2.connect(f);f.connect(g);g.connect(ac.destination);[o1,o2,lfo].forEach(o=>{o.start(t0);o.stop(t0+dur+.05)})}catch(e){}}
function pluck(role,name,go,ac){
 if(matchMedia('(prefers-reduced-motion:reduce)').matches){location.href=go;return}
 const staff=role!=='vendor',NS='http://www.w3.org/2000/svg',W=1000,H=600,OX=300,OY=150;   // Mozart's drawing sits at (OX,OY) in the scene
 const svgEl=document.createElementNS(NS,'svg');svgEl.setAttribute('viewBox',`0 0 ${W} ${H}`);svgEl.setAttribute('class','pl-svg');svgEl.setAttribute('preserveAspectRatio','xMidYMid slice');
 svgEl.innerHTML=`<g id="cam"><circle cx="${OX+200}" cy="${OY+210}" r="235" fill="#ebfedc" opacity=".14"/><circle cx="${OX+200}" cy="${OY+210}" r="200" fill="#ebfedc"/>
  <g transform="translate(${OX},${OY})" stroke="#2b3a12" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" fill="none">${MZ_BODY}<g id="strs"></g><g id="bow"><path d="M176 372L384 284" stroke-width="6"/><path d="M182 382L386 296" stroke-width="2.5" stroke="#5a6e3a"/><path d="M172 366l12 20" stroke-width="8"/></g><g id="dust"></g>
  <path d="M200 362c10-14 32-14 42 0 8 12-2 26-18 26-18 0-30-12-24-26z" fill="#dff5cf"/></g></g>`;
 const q=s=>svgEl.querySelector(s),cam=q('#cam'),bow=q('#bow'),strs=q('#strs'),dust=q('#dust'),eye=q('.mz-eye');
 const S0=[262,322],S1=[346,166],L=Math.hypot(S1[0]-S0[0],S1[1]-S0[1]),nx=-(S1[1]-S0[1])/L,ny=(S1[0]-S0[0])/L;   // the strings run up the neck; (nx,ny) is across them
 const str=[-4.5,-1.5,1.5,4.5].map(o=>{const p=document.createElementNS(NS,'path');p.setAttribute('stroke-width','1.6');p.setAttribute('stroke','#2b3a12');strs.append(p);return o});
 const paths=[...strs.children];const BX=208/226,BY=-88/226;          // along the bow
 const F=[OX+290,OY+316];                                              // where bow meets strings: the close-up's focus
 const first=(name||'').split(' ')[0];
 const ov=el('div',{class:'pluck','aria-hidden':'true'},svgEl,el('div',{class:'pl-text'},el('div',{class:'pl-hi'},first?(staff?'Welcome back, ':'Welcome, ')+first:'Welcome'),el('div',{class:'pl-sub'},staff?'Opening your Tempo workspace':'Opening your invoices')));
 document.body.append(ov);requestAnimationFrame(()=>ov.classList.add('on'));
 const notes=staff?[[440,.3,1.0],[659.25,1.25,1.15]]:[[523.25,.3,1.6]];notes.forEach(([f,t,d])=>bowSound(ac,f,t,d,.05));
 try{fetch(go,{credentials:'same-origin'})}catch(e){}                  // warm the next page while the scene plays
 const ease=x=>x<0?0:x>1?1:x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2,T1=1.15,T2=2.05,END=3.0;let done=false,t0=performance.now(),motes=[];
 (function frame(now){const t=(now-t0)/1000;
  const z=ease((t-T1)/(T2-T1)),k=4.4+(.8-4.4)*z,cx=F[0]+(W/2-F[0])*z,cy=F[1]+(H/2+110-F[1])*z;        // shot 1 holds the close-up, shot 2 pulls back
  cam.setAttribute('transform',`translate(${W/2},${H/2}) scale(${k}) translate(${-cx},${-cy})`);
  const s=t<T1?-70+140*ease(t/T1):70*Math.cos((t-T1)*5.2);                                     // one long down-bow, then steady bowing
  bow.setAttribute('transform',`translate(${BX*s},${BY*s})`);
  const amp=(t>.2?1.6:0)*(1+.4*Math.sin(t*9));
  paths.forEach((p,i)=>{const o=str[i],w=amp*Math.sin(t*95+i*1.7)*(i===1||i===2?1:.5),mx=(S0[0]+S1[0])/2+nx*(o+w),my=(S0[1]+S1[1])/2+ny*(o+w);
   p.setAttribute('d',`M${S0[0]+nx*o},${S0[1]+ny*o} Q${mx},${my} ${S1[0]+nx*o},${S1[1]+ny*o}`)});
  if(t<T2&&Math.random()<.5){const c=document.createElementNS(NS,'circle');c.setAttribute('r',.8+Math.random()*1.4);c.setAttribute('fill','#ebfedc');c.setAttribute('stroke','none');dust.append(c);motes.push({c,x:290+Math.random()*8,y:314,vx:(Math.random()-.5)*14,vy:-8-Math.random()*16,b:t})}   // rosin in the light
  motes=motes.filter(m=>{const a=t-m.b;if(a>.9){m.c.replaceWith();return false}m.c.setAttribute('cx',m.x+m.vx*a);m.c.setAttribute('cy',m.y+m.vy*a);m.c.setAttribute('opacity',1-a/.9);return true});
  if(eye)eye.setAttribute('ry',(t>2.3&&t<2.42)?1:7.5);                                          // Mozart blinks at you
  if(t>T2-.1)ov.classList.add('talk');if(t>END-.45)ov.classList.add('out');
  if(t<END)requestAnimationFrame(frame);else if(!done){done=true;location.href=go}})(t0);
 ov.onclick=()=>{if(!done){done=true;location.href=go}}}
