"use strict";
// This document can be hosted by the SDK or exported with a finite casebook.
const $ = s => document.querySelector(s);
const root = $("#view");
const book = $("#book") ? JSON.parse($("#book").textContent) : null;
const iconPaths = {
  Decision:"M3 12h6c5 0 4-7 9-7h3m-4-3 4 3-4 3M7 12c7 0 5 7 11 7h3m-4-3 4 3-4 3",
  Reversals:"M3 6h5l9 12h4m-4-3 4 3-4 3M3 18h5L17 6h4m-4-3 4 3-4 3",
  Stockroom:"M3 7l9-4 9 4-9 4-9-4v10l9 4 9-4V7M12 11v10M8 5l9 4v5",
  "Agent council":"M4 6h16M4 18h16M8 6v12m8-12v12M4 12h16",
  "Quantum network":"M3 12h4m10 0h4M7 7l10 10M7 17 17 7M7 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0m14 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0M7 19a2 2 0 1 1-4 0 2 2 0 1 1 4 0m14 0a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  "Service pool":"M3 8h18m-5-5 5 5-5 5M21 16H3m5-5-5 5 5 5",
  Network:"M7 6h10M6 8l5 9m7-9-5 9M7 5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0m15 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0m-7.5 14a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  Branches:"M5 4v16m0-8c15 0 14-2 14-8m-14 8c15 0 14 2 14 8M16 4h6m-6 16h6",
  Timeline:"M3 5h18v16H3zM8 3v5m8-5v5M3 11h18m-14 5h3m4 0h3",
  Offices:"M3 20h18M4 18V9h4v9m2 0V3h4v15m2 0v-6h4v6",
  Evidence:"M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h4",
  Experiments:"M9 3h6m-5 0v7L4 20q0 1 2 1h12q2 0 2-1l-6-10V3M8 14h8",
  "World builder":"M4 6h16M4 12h16M4 18h16M8 4v4m8 2v4m-5 2v4",
  "Paired errors":"M4 7h3l3 4 4-7 4 6h3M4 17h3l3-4 4 7 4-6h3",
  "Circuit lab":"M3 7h4m0-3h6v6H7zM13 7h8M3 17h18M16 7v10m3 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0"
};
const presets = {acs20:"2016–20 flows",acs15:"2011–15 flows",half:"Half transfers",none:"No links",shuffle:"Shuffled links"};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${iconPaths[name]}"/></svg>`;
const esc = s => String(s).replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const num = (n,d=0) => Number(n).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const pct=(p,d=1)=>num(p*100,d)+"%";
const usd=(n,d=2)=>(n<0?"−":"")+"$"+num(Math.abs(n),d);
const signed=(n,d=1)=>(n>0?"+":"")+num(n,d);
const dateText=(s,year=true)=>new Date(s.slice(0,10)+"T12:00:00Z").toLocaleDateString("en-US",{timeZone:"UTC",month:"short",day:"numeric",year:year?"numeric":undefined});
const link=(url,text)=>`<a href="${esc(url)}" target="_blank" rel="noreferrer">${esc(text)} ↗</a>`;
const action=a=>a==="reserve"?"Reserve":"Wait";
const panel=(content,cl="")=>`<section class="panel ${cl}">${content}</section>`;
const stack=(...blocks)=>`<div class="stack">${blocks.join("")}</div>`;
const row=(left,right,cl="")=>`<div class="row ${cl}">${left}${right}</div>`;
const go=(label,dest,cl="text")=>`<button class="${cl}" data-go="${dest}">${esc(label)}</button>`;
const button=(label,fn,cl="")=>`<button type="button" class="${cl}" data-do="${fn}">${esc(label)}</button>`;
const cell=(name,val,desc,cl="")=>`<div><span class="kicker">${name}</span><span class="value ${cl}">${val}</span><small>${desc}</small></div>`;
const strip=(...cells)=>`<div class="strip">${cells.join("")}</div>`;
const table=(names,rows)=>`<div class="scroller"><table><thead><tr>${names.map(x=>`<th scope="col">${x}</th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${x}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
const opt=(key,text,selected)=>`<option value="${esc(key)}" ${selected?"selected":""}>${esc(text)}</option>`;
const field=(label,name,value,step=1,min=0,max=1000000)=>`<div class="field"><label for="${name}">${label}</label><input type="number" id="${name}" name="${name}" step="${step}" required min="${min}" max="${max}" value="${value}"></div>`;
const legend=(...items)=>`<div class="legend">${items.map(([name,c])=>`<span><i class="${c||""}"></i>${name}</span>`).join("")}</div>`;
const path=points=>points.map(([x,y],i)=>`${i?"L":"M"}${x.toFixed(2)} ${y.toFixed(2)}`).join(" ");
const l=(x,y,X,Y,attrs='class="grid"')=>`<line x1="${x}" y1="${y}" x2="${X}" y2="${Y}" ${attrs}/>`;
const txt=(x,y,t,anchor="middle",cl="")=>`<text x="${x}" y="${y}" text-anchor="${anchor}" class="${cl}">${esc(t)}</text>`;
const svg=(w,h,alt,body)=>`<svg class="plot" role="img" aria-label="${esc(alt)}" viewBox="0 0 ${w} ${h}">${body}</svg>`;
let cat, data, settled=null, office="WA", day="2026-07-02", world, key="acs20", page="Decision";
let revision=0, shot=0, study=null, portfolio=[], quantum=null, variant=1, program=[["h",0],["cx",0,1]], qubits=2, reg=null;
let qSettings={phase:1.3,correction:1.3,sigma:.3,dephase:.08,fee:.12,shots:256,seed:1701};
let cases=["2026-07-02/WA","2026-12-23/NH","2026-07-02/ID","2025-02-06/NY","2025-07-03/TN"];
let loading=false, paint=0, editNumber=0, programNumber=0;
let pool=null, poolGraph="acs20", fee=1002, extra=null;
const originals=new Map(),scores=new Map(),priorBands=new Map(),pendingScores=new Map();
const scope=()=>day+"/"+office;
const first=()=>originals.get(scope());
const input=()=>({state:office,date:day,world,id:data?.id});
const tag=label=>`<span class="tag">${label}</span>`;
const isMobile=()=>window.innerWidth<600;
const title=(heading,note,detail="")=>`<div class="titleline"><div><h1>${heading}</h1><p class="sub">${note}</p></div>${detail}</div>`;
const idLine=()=>`<span class="note mono" title="${data.id}">Lock ${data.id.slice(0,12)}</span>`;
const nameFor=w=>w.worker_changes?.length?"Reassigned workers":w.graph==="acs20" && w.strength===.5 && !w.edges.length ? presets.half :
   (w.edges.length||w.strength!==1&&w.graph!=="none")?"Custom links":presets[w.graph];
const activeKey=()=>Object.keys(presets).find(k=>nameFor(world)===presets[k]);
async function api(route,body){
  if(book){
    if(route==="catalog")return book.catalog;
    if(route==="extra")return book.extra||{};
    if(route==="pool")return book.cases[day+"/"+office].pool[poolGraph];
    if(route==="study")return book.study||{status:"pending"};
    if(route==="bell")return book.bell[variant];
    if(route==="switches")return book.switches;
    if(route==="audit-design")return book.audit[auditKey()];
    if(route==="bands")return book.bands[scope()]||{status:"warming up"};
    if(route==="market")return book.market;
    if(route==="council")return book.council;
    if(route==="stockroom")return book.stockroom[0];
    if(route==="spins")return book.spins[0];
    if(route==="briefing")return book.briefing;
    if(route==="noise")return book.noise[pairIndex].run;
    const pack=book.cases[day+"/"+office]?.[route==="settle"?first().key:key];
    if(!pack)throw Error("This world needs the self-hosted SDK.");
    return route==="report"?{text:body.reveal?pack.scored_report:pack.report}:pack[route];
  }
  const res=await fetch("/api/"+route,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const out=await res.json();
  if(!res.ok)throw Error(out.error||"Request failed");
  return out;
}
function error(e){
  $("#notice").innerHTML=`<div class="error">${esc(e.message||String(e))} ${button("Reload","reload","text")}</div>`;
  $("#notice").scrollIntoView({block:"nearest"});
}
function download(name,text,type="application/json"){
  const a=document.createElement("a"),url=URL.createObjectURL(new Blob([text],{type}));
  a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
}
function chrome(){
  $("#mode").textContent=book?"Offline casebook":cat.updated?"Local archive":"Local session";
  const menu=[
    ["Claims desk","Decision","Branches","Network","Timeline","Evidence","Offices","Reversals","Experiments"],
    ["Simulation","World builder","Agent council","Service pool","Stockroom"],
    ["Quantum","Quantum network","Paired errors","Circuit lab"],
  ];
  $("#nav").innerHTML=menu.map(([section,...pages])=>`<div class="group">${section}</div>`+
    pages.filter(v=>!book||v!=="Offices").map(v=>
      `<button data-go="${v}" ${page===v?'aria-current="page"':""}>${icon(v)}${v}</button>`).join("")).join("");
  $("#page").textContent=page;
  $("#cases").innerHTML=cases.map(v=>{
    const [d,s]=v.split("/");
    return `<button data-case="${v}">${esc(cat.states[s])}<small>${dateText(d)}</small></button>`;
  }).join("");
  const dates=book?[...new Set(cases.map(v=>v.slice(0,10)))].sort():cat.dates.map(v=>v.released_at.slice(0,10));
  $("#office").innerHTML=Object.entries(cat.states).filter(([s])=>!book||cases.includes(day+"/"+s)).map(([s,name])=>opt(s,name,s===office)).join("");
  $("#date").innerHTML=dates.slice().reverse().map(d=>opt(d,dateText(d),d===day)).join("");
  $("#prev").disabled=dates.indexOf(day)<=0;$("#next").disabled=dates.indexOf(day)>=dates.length-1;
  $("#score").disabled=Boolean(settled)||pendingScores.has(scope());$("#score").textContent=settled?(settled.status==="open"?"Unresolved":"Scored"):"Score original";
  $("#context").hidden=["Experiments","Reversals","Stockroom","Quantum network","Agent council","World builder","Paired errors","Circuit lab"].includes(page);
  $("#score").hidden=["Offices","Service pool"].includes(page);
  $("#save").hidden=page==="Service pool";
  $('[data-do="open"]').hidden=!!book;
  document.title="WorldBranch · "+page+($("#context").hidden?"":" · "+office);
}
function settlement(){
  if(!settled)return "";
  if(settled.status==="open")return `<div class="warning">${row("<strong>Open forecast</strong>",button("Hide","hide","text"))}No release for the exact following week is in this archive. The original stays unscored.</div>`;
  const {source,result:r}=settled.settlement;
  return `<div class="settled">${row(`<strong>${num(r.observed)} claims · ${link(source.url,dateText(source.released_at))}</strong>`,button("Hide","hide","text"))}Original ${esc(settled.forecast_id.slice(0,8))} · <b>${action(r.action)}</b> · Brier ${num(r.brier,4)} · Conditional regret ${usd(r.regret)}. Scored before ingestion.${settled.forecast_id!==data.id?" You are viewing a different scenario.":""}</div>`;
}
function refreshNote(){
  $("#notice").innerHTML=["Experiments","Reversals","Stockroom","Quantum network","Agent council","World builder","Paired errors","Circuit lab","Offices","Service pool"].includes(page)?"":settlement();
}
async function load(newWorld=world){
  const rev=++revision, origin=scope(), requestedKey=key;
  pendingScores.clear();auditTrail=[];
  loading=true;
  $("#notice").textContent="Reconstructing the release…";
  $("#score").disabled=true;
  root.setAttribute("aria-busy","true");
  try {
    const fresh=await api("run",{date:day,state:office,world:newWorld});
    if(rev!==revision)return;
    // Commit the selected case only after its original is also available.
    // This keeps an edited forecast from becoming its own scoring target.
    if(!originals.has(origin)){
      const edited=JSON.stringify(fresh.checkpoint.world)!==JSON.stringify(cat.world);
      const baseline=book?book.cases[origin].acs20.run:
          (edited?await api("run",{state:office,date:day,world:cat.world}):fresh);
      if(rev!==revision)return;
      originals.set(origin,{id:baseline.id,world:baseline.checkpoint.world,key:"acs20",file:baseline.files.lock});
    }
    data=fresh;world=fresh.checkpoint.world;shot=0;key=requestedKey;
    settled=scores.get(origin)||null;
    await render();
  } catch(e){
    if(rev===revision){
      if(data){office=data.checkpoint.state;day=data.checkpoint.origin.released_at.slice(0,10);world=data.checkpoint.world;key=activeKey()||"acs20";chrome()}
      error(e);
    }
  } finally{if(rev===revision){loading=false;root.removeAttribute("aria-busy")}}
}
function costAt(d,x){
  const t=d.terms,ys=d.scenarios;
  return ys.reduce((sum,v)=>sum+t.rush_cents*Math.min(t.block,Math.max(0,v.local+x-t.capacity))-t.price_cents*t.block,0)/(ys.length*100);
}
function crossing(d,c){
  const w=isMobile()?318:630,h=isMobile()?228:244, left=isMobile()?63:84,right=w-25;
  const alt=c.worlds[c.compare],f=d.forecast,root=d.switch_shift;
  const anchor1=d.net,anchor2=alt.net;
  const extent=Math.max(15,Math.abs(anchor1-anchor2),d.terms.block*.05);
  const far=Math.abs(root-anchor1)>extent*4;
  const lo=Math.min(anchor1,anchor2,far?anchor1:root)-extent*.35,hi=Math.max(anchor1,anchor2,far?anchor1:root)+extent*.35;
  const min=Math.min(0,costAt(d,lo)),max=Math.max(0,costAt(d,hi)),range=(max-min)||1;
  const X=v=>left+(right-left)*(v-lo)/(hi-lo), Y=v=>h-43-(h-76)*(v-min)/range;
  let art="";
  for(let j=0;j<=4;j++){
    const v=min+range*j/4;
    art+=l(left,Y(v),right,Y(v))+txt(left-8,Y(v)+4,usd(v,0),"end");
  }
  art+=l(left,Y(0),right,Y(0),'stroke="#56696d" stroke-dasharray="3 3"');
  const points=Array.from({length:101},(_,i)=>{const a=lo+(hi-lo)*i/100;return [X(a),Y(costAt(d,a))]});
  if(!far){
    art+=l(X(root),26,X(root),h-38,'stroke="#435c62" stroke-dasharray="3 4"');
    const leftward=X(root)>(w+left)/2;
    art+=txt(X(root)+(leftward?-5:5),16,"Switch "+signed(root),leftward?"end":"start","label");
  }else art+=txt(left,16,"Switch "+signed(root)+" outside view","start","label");
  art+=`<path d="${path(points)}" fill="none" stroke="#126a79" stroke-width="2.8" stroke-linejoin="round"/>`;
  for(const [v,g,col] of [[anchor2,alt.gain,"#946000"],[anchor1,f.gain,"#126a79"]]){
    art+=`<circle cx="${X(v)}" cy="${Y(g)}" r="6" fill="${col}" stroke="white" stroke-width="2"/>`;
  }
  const ticks=isMobile()?3:5;
  for(let j=0;j<ticks;j++){
    const v=lo+(hi-lo)*j/(ticks-1);
    art+=txt(X(v),h-23,signed(v,0));
  }
  art+=txt((left+right)/2,h-3,"Net shift in records");
  return svg(w,h,"Expected saving from reserving crosses zero above "+signed(root)+" net records.",art);
}
function comparePanel(d,c){
  return panel(`<h2>Change the network</h2><p class="hint">Select a world to replay it with the same local evidence and prices.</p>`+
    Object.entries(presets).map(([k,name])=>{
      const r=c.worlds[k],active=k===activeKey();
      return `<button class="rail-option" data-world="${k}" aria-pressed="${active}"><span class="${active?"teal":""}">${name}${active?" ✓":""}</span><strong class="right ${r.flips?"gold":""}">${action(r.action)}</strong><small>${signed(r.net)} records</small><small class="right">${usd(r.gain)}</small></button>`;
    }).join("")+`<p class="note">Dollar values are expected savings from buying the block. Negative values favor waiting.</p>`);
}
function observation(c){
  const a=c.observation;
  if(!a)return panel("<h2>What to measure</h2><p>No differing active corridor in this comparison. Try another date or route.</p>");
  return panel(`<h2>What to measure</h2><p>Count excess filings linked from ${cat.states[a.work]} liability to ${cat.states[a.home]} residence.</p>
    <div class="linkcard">${row("Selected network",`<b>${num(a.selected_count,1)}</b>`)}${row(presets[c.compare],`<b>${num(a.other_count,1)}</b>`)}</div>
    <p class="hint">Compare with matched ordinary weeks. These are implied transfers. Aggregate totals cannot verify the route.</p>
    ${c.probe?`<div class="divide"><h3>Is a sample worth collecting?</h3><p class="hint">With equal prior weights, a hypothetical sample of ${c.probe.records} independent excess records is worth ${usd(c.probe.gross_value)} before collection cost. The sample updates network weights only. Expected savings within each network must stay fixed.</p>
     <p class="hint">${c.probe.rule.map(v=>num(v.from)+"–"+num(v.through)+" linked → "+v.action).join(" · ")}</p></div>`:""}`);
}
function decision(){
  const d=data.checkpoint,c=data.challenge,f=d.forecast,t=d.terms,r=d.origin,alt=c.worlds[c.compare],a=c.alternative;
  const lead=a?`${presets[a]} favor ${alt.action==="wait"?"waiting":"reserving"} by <b>${usd(Math.abs(alt.gain))}</b>.`:"No tested Census or half-rate alternative changes the preferred action.";
  const hero=strip(cell("Preferred action",action(f.action),usd(Math.abs(f.gain))+" less in expectation","teal"),
      cell("Median workload",num(f.median,1),num(f.lo)+"–"+num(f.hi)+" · central 80%"),
      cell("Block pays off",pct(f.probability),num(d.cutoff)+" or more records"));
  const plot=panel(`${row("<h2>When does the choice change?</h2>",a?tag("Reversal"):tag("Sensitivity"),"wrap")}
      <p class="hint">Expected savings from reserving, in dollars. Above zero, reserve.</p>
      ${legend([nameFor(world)+" · "+usd(f.gain)], [presets[c.compare]+" · "+usd(alt.gain),"alt"])}
      <figure class="chart">${crossing(d,c)}</figure>
      <div class="divide"><p>${lead}</p><p class="hint">${a?`A mixture breaks even at ${pct(c.mixture_break_even,2)} weight on the selected world. This threshold does not estimate the probability of that world.`:`The break-even shift is ${signed(d.switch_shift,2)} records.`}</p></div>`);
  const compare=panel(`${row("<h2>Matched branches</h2>",go("Inspect shocks","Branches"))}
      ${table(["Action","Extra slots","Mean cost"],[["Wait for demand","0",usd(f.wait)],["Reserve a block",num(t.block),usd(f.reserve)]])}
      <p class="note">Both actions use the same ${d.scenarios.length} shocks and ${num(t.capacity)} regular slots. ${usd(t.price_cents/100)} per slot booked, ${usd(t.rush_cents/100)} for rush cover.</p>`);
  const info=panel(`${row("<h2>Evidence at issue</h2>",go("Timeline","Timeline"))}
      <p>${link(r.url,dateText(day))} · ${num(d.advance)} advance filings by liable state. We forecast the next count by residence for that same week.</p>
      ${d.zero_fallback?'<p class="warning">Published zero. Using prior residence counts.</p>':d.estimate_marker?'<p class="hint">The source flags this advance estimate.</p>':""}
      <p class="hint">Conditional staffing scenario. Record costs are assumed. Employee or claimant outcomes were never measured.</p>`);
  return title(d.name+" workforce reserve","Week ending "+dateText(r.week)+" · "+nameFor(world),idLine())+
    `<div class="layout">${stack(hero,plot,compare)}${stack(comparePanel(d,c),info,book?"":go("Edit costs and links","Network",""))}</div>`;
}

function flowPlot(d){
  const edges=d.effects.filter(e=>Math.abs(e.impact)>.005).slice(0,6);
  if(!edges.length)return '<p class="hint">No active excess transfers in this world. Choose a connected network to inspect the routes.</p>';
  const w=isMobile()?318:624,h=edges.length*44+64;
  const cx=w*.68,cy=h/2+5,L=isMobile()?60:126;
  let art=txt(4,14,"Other office","start")+txt(w-4,14,"Net change","end");
  edges.forEach((e,j)=>{
    const y=48+j*44,x=cx-29,sy=cy+(j-(edges.length-1)/2)*8;
    const incoming=e.home===office;
    const col=incoming?"#126a79":"#946004";
    const partner=incoming?e.work:e.home;
    const thick=1+Math.sqrt(Math.abs(e.impact/edges[0].impact))*10;
    art+=`<path d="M${L} ${y} C${L+(x-L)*.5} ${y} ${x-(x-L)*.55} ${sy} ${x} ${sy}" stroke="${col}" fill="none" stroke-width="${thick}" opacity=".68"><title>${e.work} to ${e.home} · ${signed(e.impact,2)}</title></path>`;
    art+=txt(4,y+4,isMobile()?partner:cat.states[partner],"start","label")+txt(w-4,y+4,signed(e.impact,2),"end",incoming?"focus":"label");
    const a=incoming?x-7:L+7;
    art+=`<path d="M${a} ${(incoming?sy:y)-4}l${incoming?7:-7} 4 ${incoming?-7:7} 4Z" fill="${col}"/>`;
  });
  art+=`<rect x="${cx-29}" y="${cy-29}" width="58" height="58" fill="#e1f2f2" rx="8"/>`+txt(cx,cy+5,office,"middle","focus");
  return svg(w,h,"Largest modeled incoming and outgoing transfers for "+d.name,art);
}
function editor(){
  if(book)return comparePanel(data.checkpoint,data.challenge);
  return panel(`${row("<h2>Edit this world</h2>",button("Reset","reset","text"))}
    <form id="editor">
      <div class="field"><label for="graph">Work to home network</label><select name="graph" id="graph">${Object.keys(presets).filter(k=>k!=="half").map(k=>opt(k,presets[k],k===world.graph)).join("")}</select></div>
      <div class="field">${row('<label for="strength">Transfer strength</label>',`<output id="strength-out">${pct(world.strength,0)}</output>`)}
        <input type="range" name="strength" id="strength" value="${world.strength}" min="0" max="1" step=".01"></div>
      <div class="pair">${field("Capacity factor","capacity_scale",world.capacity_scale,.01,.1,3)}${field("Block fraction","block_share",world.block_share,.01,.01,1)}</div>
      <div class="pair">${field("Book · cents","price_cents",world.price_cents,1,1)}${field("Rush · cents","rush_cents",world.rush_cents,1,2)}</div>
      ${field("Shuffle and tape seed","seed",world.seed,1,0,4294967295)}
      <div class="divide actions"><button class="primary" type="submit">Recalculate</button>${button("Export JSON","save")}</div>
    </form><p class="hint">Edits preserve published counts. Removed mass stays at the liable office.</p>`);
}
function transportControls(c){
  if(world.worker_changes?.length){
    const edits=world.worker_changes.slice().sort((a,b)=>Math.abs(b[2])-Math.abs(a[2]));
    return panel(`<h2>Reassigned workers</h2>
       <p>${num(edits.length)} routes changed. All home, workplace and within-state counts stay fixed. These edits test sensitivity to the survey network.</p>
       <details><summary>Inspect all changed counts</summary>${table(["Work → home","Worker change"],edits.map(([u,v,n])=>[u+" → "+v,signed(n,0)]))}</details>
       <div class="actions divide">${button("Export edited world","save")}${go("Inspect the choice","Decision")}${button("Original network","undoTransport","text")}</div>`);
  }
  if(!c.transport)return "";
  const rows=Object.entries(c.transport).map(([k,v])=>{
    const label=k==="relative"?"Of each route count":"Of the survey scale";
    const cap=pct(v.ceiling/v.units_per_scale,0);
    const threshold=v.reversal?pct(v.level/v.units_per_scale,2):"None through "+cap;
    const apply=v.reversal?`<button data-transport="${k}">Apply edit</button>`:"—";
    return [label,threshold,apply];
  });
  return panel(`<h2>Change several routes together</h2>
     <p>Keep every workplace total, home total and within-state count fixed. How much must the route estimates move to reverse the choice?</p>
     ${table(["Allowance","First switch","Replay"],rows)}
     <p class="hint">The survey scale is the square root of summed squared county margins of error, per route. This is a sensitivity test. The changes have no assigned probability.</p>
     <p class="note">Each step is 0.01% of the indicated scale. Only existing routes can change. ${button("Download tests","bounds","text")}</p>`);
}
function network(){
  const d=data.checkpoint,c=data.challenge,del=c.deletion;
  const edges=d.effects.filter(e=>e.impact!==0);
  const top=panel(`${row("<h2>Excess filing routes</h2>",tag(signed(d.net,2)+" net"))}
    ${legend(["Inflow to "+office],["Outflow","alt"])}
    <figure class="chart">${flowPlot(d)}<figcaption>Up to six largest modeled routes. Width scales with the square root of the absolute change in records.</figcaption></figure>
    ${del?`<p class="divide">Removing ${del.size===1?"one link":del.size+" links"} can change the action to <b>${action(del.new.action)}</b>. ${del.remove.map(e=>e[0]+" → "+e[1]).join(", ")}.</p>${book?"":button("Apply this cut","cut") }`:'<p class="hint">Deleting active links alone cannot reverse this action at these prices.</p>'}`);
  const swap=c.exchange;
  const preservation=swap?panel(`<h2>Keep all worker totals fixed</h2><p>One four-cell exchange flips the action. It moves ${num(swap.workers_per_cell)} workers per cell without changing any state total or diagonal. Largest edit ${pct(swap.max_relative_edit,2)}.</p>
   ${table(["Work → home","Before","After"],swap.cells.map(e=>[e.work+" → "+e.home,num(e.before),num(e.after)]))}
   <p class="hint">Stress test only. Saving from reserving changes from ${usd(swap.gain_before)} to ${usd(swap.gain_after)}.</p><button data-transport="rectangle">Apply four-cell edit</button>`):"";
  const grid=panel(`<h2>Route weights</h2><p class="hint">Share of excess claims carried from a work state to a home state. Worker counts are survey estimates.</p>
   ${table(["Route","Workers","Rate","Impact",...(book?[]:["Edit"])],edges.map(e=>[e.work+" → "+e.home,e.workers===null?"—":num(e.workers),pct(e.rate,3),signed(e.impact,2),
     ...(book?[]:[`<button data-drop="${e.work}/${e.home}">Remove</button>`])]))}
   ${edges.length?"":'<p class="hint">No nonzero edges.</p>'}
   ${world.edges.map(([src,dst,f])=>row(`<span>${src} → ${dst} · ${pct(f,0)} retained</span>`,`<button data-restore="${src}/${dst}">Restore</button>`,"listrow")).join("")}`);
  return title("Network assumptions",d.name+" · "+dateText(day)+" · "+nameFor(world),go("Back to decision","Decision"))+
   `<div class="layout">${stack(top,transportControls(c),preservation,grid)}${stack(editor(),observation(c),auditPanel())}</div>`;
}
function branches(){
  const d=data.checkpoint,t=data.branches.trace,c=d.terms;
  const a=t.branches.wait,b=t.branches.reserve,one=a[shot],two=b[shot];
  const gain=a.map((x,i)=>x.cost-b[i].cost);
  const max=Math.max(1,...gain.map(Math.abs));
  const tape=panel(`${row("<h2>Matched shocks</h2>",tag(`Seed ${t.seed}`))}
     <p class="hint">Each bar represents one prior revision shock applied to both actions. Pick a bar to inspect its costs.</p>
     <div class="bars" style="grid-template-columns:repeat(${a.length},1fr)">${gain.map((g,i)=>`<button data-shock="${i}" aria-pressed="${i===shot}" title="${a[i].week} · ${usd(g)}" aria-label="Shock ${i+1}, saving ${usd(g)}"><i class="${g<0?"neg":""}" style="height:${Math.max(1,Math.abs(g)*48/max)}%"></i></button>`).join("")}</div>
     ${legend(["Reserve saves money"],["Wait saves money","muted"])}
     <div class="divide">${row(`<h3>Shock ${shot+1} of ${a.length}</h3>`,`<span>${dateText(one.week)}</span>`)}</div>
     ${table(["Workload","Wait","Reserve"],[["Demand",num(one.demand,1),num(two.demand,1)],["Regular slots used",num(one.regular,1),num(two.regular,1)],["Reserved slots used","0",num(two.used,1)],["Idle reserved slots","0",num(two.idle,1)],["Rush slots",num(one.rush,1),num(two.rush,1)],["Incremental cost",usd(one.cost),usd(two.cost)]])}
     <p>On this shock, <b>${gain[shot]>0?"reserving":"waiting"}</b> saves ${usd(Math.abs(gain[shot]))}.</p>`);
  return title("Replay both branches","One checkpoint · "+d.name+" · "+dateText(day),idLine())+
    `<div class="layout">${stack(tape,panel(`<h2>Shared checkpoint</h2><p class="mono">${t.checkpoint}</p><p class="hint">Changing the action does not change the count or the draw. These are conditional accounting comparisons.</p><div class="actions">${button("Download trace","trace")}${button("Export lock","issue")}</div>`))}
    ${stack(panel(`<h2>Contract</h2>${[["Regular capacity",num(c.capacity)],["Extra block",num(c.block)],["Price per extra slot",usd(c.price_cents/100)],["Rush per record",usd(c.rush_cents/100)]].map(([k,x])=>row(k,`<strong>${x}</strong>`,"listrow")).join("")}${go("Change scenario","Network")}`),
      panel(`<h2>All ${a.length} shocks</h2><div class="number">${usd(data.branches.gain)}</div><p>Mean saving from reserving</p><p class="hint">10th to 90th percentile of paired savings<br>${data.branches.gain_interval.map(x=>usd(x)).join(" to ")}</p>
      <p class="note">${t.calls} kernel calls. A complete pass uses every historical shock once.</p>`))}</div>`;
}
function series(d){
  const values=d.scenarios;
  const w=isMobile()?310:688,h=244,L=62,R=w-18;
  const mn=Math.min(...values.flatMap(r=>[r.advance,r.residence])),mx=Math.max(...values.flatMap(r=>[r.advance,r.residence]));
  const scale=Math.max(1,mx-mn),X=i=>L+(R-L)*i/(values.length-1);
  const Y=v=>h-38-(v-mn)*(h-56)/scale;
  let art="";
  for(let i=0;i<=4;i++){
    const v=mn+(mx-mn)*i/4;
    art+=l(L,Y(v),R,Y(v))+txt(L-6,Y(v)+4,num(v),"end");
  }
  for(const [k,col] of [["advance","#819195"],["residence","#126a79"]]){
    for(let i=0;i<values.length;i++){
      const item=values[i];
      if(i>0&&Date.parse(item.week)-Date.parse(values[i-1].week)===604800000)
        art+=l(X(i-1),Y(values[i-1][k]),X(i),Y(item[k]),`stroke="${col}" stroke-width="2"`);
      art+=`<circle cx="${X(i)}" cy="${Y(item[k])}" r="3" fill="${col}"><title>${item.week} · ${num(item[k])}</title></circle>`;
    }
  }
  for(const i of [0,Math.floor(values.length/2),values.length-1])art+=txt(X(i),h-12,dateText(values[i].week,false),i===0?"start":i===values.length-1?"end":"middle");
  return svg(w,h,"Historical advance and residence counts known at the selected origin",art);
}
function timeline(){
  const d=data.checkpoint,r=d.origin,events=d.scenarios.slice().reverse();
  const trail=panel(`<h2>Previous releases</h2>${legend(["Advance","muted"],["By residence"])}
    <figure class="chart">${series(d)}<figcaption>Weeks ending on Saturday. A gap means the following report was unavailable.</figcaption></figure>
    ${table(["Week ended","Advance","Residence","Known on"],events.map(e=>[dateText(e.week),num(e.advance),num(e.residence),link(d.sources.find(s=>s.released_at.startsWith(e.known_on)).url,dateText(e.known_on))]))}`);
  const chronology=panel(`<h2>Release clock</h2><div class="listrow">${dateText(r.week)}<b>Week ends</b></div>
     <div class="listrow">${link(r.url,dateText(day))}<b>Advance</b></div>
     <div class="listrow">${dateText(day)}<b>08:30 Eastern</b></div>
     <p>${settled?.settlement?link(settled.settlement.source.url,"Residence release"):settled?"Exact next report unavailable.":"Next report hidden at issue."}</p>
     <p class="hint">Advance claims are assigned by liability. The next report uses residence and can also correct counts.</p>`);
  return title("Evidence timeline",d.name+" · Available at "+r.released_at.replace("T"," ").replace("Z"," UTC"),idLine())+
    `<div class="layout">${stack(trail)}${stack(chronology,panel(`<h2>What is frozen?</h2><p>The last ${events.length} complete pairs determine the uncertainty distribution. No later residence count enters the estimate.</p><p class="hint">Missing weeks are skipped. The clock never assigns a later publication to an earlier week.</p>${go("View source links","Evidence")}`))}</div>`;
}
function evidence(){
  const d=data.checkpoint,c=data.challenge;
  const reports=panel(`<h2>Decision record</h2><p>${esc(d.name)} · ${dateText(day)}. The Markdown export includes the decision, contract, reversal, sources and any outcome revealed for the original. Reports for edits remain conditional.</p>
   <div class="actions">${button("Download report","report","primary")}${button("Export scenario","issue")}${button("Export original","original")}${button("Replay JSON","trace")}</div>
   <p class="note">Forecast identifier</p><code>${data.id}</code>`);
  return title("Evidence and exports",d.name+" · "+dateText(day),idLine())+
    `<div class="layout">${stack(reports,panel(`<h2>Published observations</h2>
     <p>${link(d.references["2020"],"ACS 2016–20")} · ${link(d.references["2015"],"ACS 2011–15")}</p>
     <p>${link(d.references.wage,"BLS eligibility interviewers")} · May 2022</p>
     <p class="hint">The reference contract uses twenty minutes at $24.05 per hour, rounded to cents per slot. Rush cover costs 1.5 times as much. Your edits override these assumptions.</p>
     ${table(["Release","Week ended","Table digest"],d.sources.slice().reverse().map(s=>[link(s.url,dateText(s.released_at)),dateText(s.week),`<code title="${s.table}">${s.table.slice(0,12)}</code>`]))}`))}
     ${stack(observation(c),...data.interviews.map(v=>panel(`<h2>${v.role==="planner"?"Planner":"Auditor"}</h2><small>${esc(v.label)}</small><p>${esc(v.text)}</p>`)))}</div>`;
}
function offices(){
  const changed=r=>[r.older,r.half,r.full,r.local].some(g=>(g>0)!==(r.gain>0));
  const sorted=portfolio.slice().sort((a,b)=>Number(changed(b))-Number(changed(a))||Math.abs(a.gain)-Math.abs(b.gain));
  return title("All offices",dateText(day)+" · "+nameFor(world))+
    panel(`<h2>${sorted.filter(changed).length} of ${sorted.length} offices change action in an alternative world</h2>
      <p class="hint">Sorted by reversals, then by expected dollar margin. Every column after capacity shows savings from reserving.</p>${table(["Office","Advance","Capacity","Selected","2011–15","2016–20","Half","No links"],sorted.map(r=>[
        `<button class="text" data-office="${r.state}">${esc(cat.states[r.state])}${changed(r)?" · flips":""}</button>`,num(r.advance),num(r.capacity),
        ...[r.gain,r.older,r.full,r.half,r.local].map(g=>`<span class="${g>0?"teal":""}">${usd(g)}</span>`)]))}`);
}
function intervalPanel(){
  const q=priorBands.get(scope());
  if(!q?.models)return panel("<h2>Past errors</h2><p>Waiting for 26 completed historical pairs.</p>");
  const x=q.models.network;
  const lines=[["raw","Original"],["office","Same office"],["pooled","All offices"],["status","Same flag"]];
  const ref=x.history.status;
  return `<div class="after">${panel(`<h2>How much uncertainty did earlier errors suggest?</h2>
    <p>Reference 2016–20 transfers · ${num(q.reports)} earlier scored dates · ${esc(x.quality)} advance. These diagnostic intervals leave the original probability and decision unchanged.</p>
    ${table(["Historical errors","Past cases","Low","High","Span"],lines.map(([k,label])=>[label,k==="raw"?"—":num(x.history[k].count),num(x[k][0],1),num(x[k][1],1),num(x[k][1]-x[k][0],1)]))}
    <p class="hint">The target is 80% coverage. ${ref.count<4?"Fewer than four same-flag cases are available, so that row keeps the raw range.":"Same flag pools offices by marked, plain or zero advance."} These are historical adjustments. Future coverage is uncertain. ${go("Check performance","Experiments")}</p>`)}</div>`;
}
function intervalStudy(){
  if(!extra?.bands)return "";
  const models=extra.bands;
  const names={raw:"Original",office:"Same office",pooled:"All offices",status:"Same flag"};
  const stats=[];
  for(const [k,label] of [["network","Full"],["local","Local"]]){
    for(const rule of Object.keys(names)){
      const x=models[k][rule],m=x.all;
      stats.push([label+" · "+names[rule],pct(m.covered,2),num(m.width,1),num(m.score,1),pct(x.marked.covered,1),num(x.marked.width,1)]);
    }
  }
  return panel(`<h2>Do later forecasts learn from earlier misses?</h2>
    <p class="hint">Adjust the original 80% interval with earlier forecast errors. The interval score adds ten times the distance of any miss to the width. Lower is better.</p>
    ${table(["Correction","Coverage","Width","Score","Flagged coverage","Flagged width"],stats)}
    <p class="note">The 55 starred cases come from 30 report dates. Adjusting for the flag substantially widened those ranges. These post-study calculations do not change the reported original scores.</p>`);
}
function experiments(){
  if(!study?.main)return title("Experiments","No study is bundled in this build.")+panel("Run the evaluation described in the repository.");
  const methods={raw_exact:"Raw routing, exact",excess_agents:"Excess cohorts",network:"Full transfers",local:"Local only",history:"Past residence",agents:"Cohort agents",older:"2011–15 flows",half:"Half transfers",shuffle:"Shuffled",unclipped:"No clipping"};
  const s=study;
  const scoreTable=panel(`<h2>Forecasts and decisions</h2><p class="hint">Mean absolute error in records. Coverage is the fraction inside the central 80% interval. Regret is extra cost versus the cheaper action in hindsight.</p>
   ${table(["Model","Brier ↓","Error ↓","Coverage","Regret ↓","vs wait"],Object.entries(methods).map(([k,n])=>{
     const v=s.main[k];return [n,num(v.brier,4),num(v.absolute,1),pct(v.covered),usd(v.regret),usd(v.saving)];
   }))}<p class="note">The score measures the event that the block strictly pays off. Costs are conditional, per office and week.</p>`);
  const controls=panel(`<h2>Where to spend extra simulations</h2><p class="hint">Lower regret is better. Integration loss measures disagreement with fully enumerating the model, valued under that model.</p>
   ${table(["Policy","Weekly evaluations","Regret","Integration loss"],Object.entries(s.allocation).map(([k,v])=>[k,num(v.weekly_evaluations),usd(v.regret,3),usd(v.integration_loss,3)]))}`);
  const groups=panel(`<h2>Subgroup error</h2><p class="hint">High means over 5% of workers in the state live across its border. Errors are in records.</p>
   ${table(["Offices","Cases","Full","Local"],["high","low","marked","zero","plain"].map(k=>[k,num(s.groups[k].network.n),num(s.groups[k].network.absolute,1),num(s.groups[k].local.absolute,1)]))}`);
  const calib=panel(`<h2>Calibration</h2><p class="hint">Full transfers. Compare each bin’s mean probability with the observed frequency.</p>
     ${table(["Forecast","Observed","Cases"],s.main.network.bins.map(b=>[b.n?pct(b.p):"—",b.n?pct(b.rate):"—",num(b.n)]))}`);
  return title("Held-out results","Published study · "+num(s.main.network.n)+" office decisions · "+s.weeks+" dates · "+dateText(s.start)+" to "+dateText(s.end))+
    stack(scoreTable,`<div class="twocol">${calib}${groups}</div>`,intervalStudy(),controls,additional());
}

function additional(){
  if(!extra?.interviews)return "";
  const x=extra.interviews, z=extra.screening["3978"], a=study.audit;
  const diagnostic=panel(`<h2>What changes under scrutiny?</h2>
    <p>The range-only rule made exactly the same selections as the interaction rule in all ${num(a.identical)} runs. Only ${num(a.positive)} of ${num(a.picks)} selections had positive pilot information value.</p>
    <p>Screening with exact bounds reproduced ${num(z.certified)} decisions at ${num(z.spent,1)} detailed cost evaluations per week on average. The weekly maximum was ${num(z.max_spent)}. Screening itself takes work. This was a later experiment.</p>
    <p class="note">The zero row is a single case. Marked means a starred advance. The high and low groups split the full sample by cross-state employment.</p>`);
  const pair=extra.matched, audit=pair.review;
  const voice=panel(`<h2>Simulated model interviews</h2>
    <p class="hint">${x.n} decisions across ${x.dates} dates. All methods see the same rounded evidence. Each pair gets two local Qwen3-0.6B calls. The MiroFish and OASIS component shares a post and omits feed ranking and report generation.</p>
    ${table(["Method","Brier","Error","Regret"],[["local","State only"],["shift","Full shift"],["independent_agents","Record moves"],["first","First call only"],["direct","Direct pair"],["padded","Padded direct"],["miro","Shared post"]].map(([k,label])=>{const m=pair.methods[k];return [label,num(m.brier,5),num(m.absolute,2),usd(m.regret)]}))}
    <p>The second answer matched the first in ${audit.second_equals_first.miro} of ${x.n} shared cases and ${audit.second_equals_first.direct} direct cases. Communication changed ${x.changed_second_answer} estimates and ${x.changed_action} actions. The first call alone reproduced every shared forecast.</p>
    <p class="hint">All language-model regret came from Maryland on November 5, 2026. Padding matches the shared run’s input and decoding counts by reusing 48 direct first calls and adding 48 new answers.</p>`);
  const counts=extra.opinions, choices=counts.direct;
  const opinions=panel(`<h2>Does a second opinion help?</h2>
    <p>Give all eight offices a first forecast and two offices a second direct estimate on each of six dates. Allocating the extra calls by interaction sensitivity and by fixed rotation spent identical totals of ${num(choices.interaction.input_tokens)} input tokens and ${num(choices.interaction.decode_steps)} decoding steps.</p>
    ${table(["Who gets a second call","Total calls","Count error","Brier","Regret"],[["one","Nobody"],["interaction","Interaction"],["margin","Small margin"],["rotation","Fixed rotation"],["random","Random average"],["all","Everyone"]].map(([k,label])=>{const m=choices[k];return [label,m.calls,num(m.absolute,3),num(m.brier,6),usd(m.regret)]}))}
    <p>Every policy made the same purchases. Among ${num(counts.matched.n)} random schedules with the interaction policy’s exact token counts, ${pct(counts.matched.strictly_lower_mae,1)} achieved lower mean count error.</p>
    <small>Exploratory replay of saved responses. Random averages include all ${num(counts.schedules)} schedules. Conditioning on actual token use is a retrospective check. The main study above allocates numerical simulations.</small>`);
  return stack(`<div class="twocol">${diagnostic}${voice}</div>`,opinions,boundaryPanel(extra.boundary));
}
function boundaryPanel(b){
  if(!b)return "";
  const results=panel(`<h2>Closer to the decision boundary</h2>
    <p>On ${b.dates} historical dates, match each of ${b.pairs} offices where network assumptions change the purchase to a stable office on the same day. The prompts and rules were frozen before ${b.completed_calls} additional local calls. Outcomes had already been studied.</p>
    ${table(["Estimate","Brier","Mean error¹","Regret"],[["local","State only"],["mix","Equal mix"],["records","Record moves"],["first","First call"],["direct","Direct pair"],["miro","Shared post"],["padded","Padded pair"]].map(([k,label])=>{const r=b.overall[k];return [label,num(r.brier,5),num(r.absolute,2),usd(r.regret)]}))}
    <small>¹ Absolute count error. A direct answer of 100,000 for Idaho was kept. One large miss accounts for 37% of the direct pair’s total error.</small>`);
  const policies=panel(`<h2>One extra call per pair</h2>
    <p>All ${b.cases} offices get an initial estimate. Only one per pair gets a second. Values are mean conditional regret. Lower is better.</p>
    ${table(["Recipient","Direct","Shared","Padded"],[["sensitive","Sensitive"],["stable","Stable"],["margin","Small margin"],["fixed","Fixed"],["random","Random mean"]].map(([k,label])=>[label,...["direct","miro","padded"].map(arm=>usd(b.allocation[arm][k]))]))}
    <p>The shared answer repeated the first estimate ${b.agreement.miro} times out of ${b.cases}. Neither sharing nor a second direct call changed a purchase. Only the prompt-length control changed actions, in three offices. Its best allocation tied a simple margin rule.</p>
    <small>Simulated interviews · ${num(b.inference.input_tokens)} input tokens · ${num(b.inference.decode_steps)} decoding steps. The match is approximate. Model training may overlap the sample.</small>`);
  return `<div class="twocol">${results}${policies}</div>`;
}
function service(){
  const p=pool,a=p.paired[shot],r=p.individual_effect,solo=p.without_exchange;
  const graphName=p.graph==="none"?"No transfers":presets[p.graph];
  const controls=panel(`<h2>Who can lend capacity?</h2><div class="field"><label for="aid">Eligibility network</label>
    <select id="aid">${["acs20","acs15","none","shuffle"].map(k=>opt(k,presets[k],k===poolGraph)).join("")}</select></div>
    ${book?"":`<form id="aid-fee">${field("Borrowing price · cents","service-price",fee,1,803,1202)}<div class="divide"><button>Recalculate</button></div></form>`}
    <p class="hint">A lender spends $8.02 on handling and receives ${usd(p.price_cents/100)}. A buyer would otherwise pay $12.03. Only unused regular capacity can be lent.</p>`);
  const terms=panel(`<h2>Fixed workloads</h2><p>All 51 offices face the same demand in both branches. Only ${cat.states[office]} chooses whether to book a block. Other offices wait. The exchange clears again after each choice.</p>
    <p class="hint">This scenario always uses the original 2016–20 workload forecast and reference contract, independently of edits in Decision. The service routes are hypothetical. No actual trades were observed.</p>
    <div class="note mono">Workload ${p.workload_id.slice(0,12)}</div>${button("Export trades","trades","text")}`);
  const inspect=panel(`${row("<h2>Inspect a paired shock</h2>",tag(dateText(a.week)))}
    <input id="trade-shot" type="range" min="0" max="${p.paired.length-1}" value="${shot}" aria-label="Service shock">
    ${table(["Focal office","Wait","Reserve"],[["Workload",num(a.workload,1),num(a.workload,1)],["Borrow",num(a.wait.received,1),num(a.reserve.received,1)],["Lend",num(a.wait.sent,1),num(a.reserve.sent,1)],["Rush",num(a.wait.rush,1),num(a.reserve.rush,1)],["Net cost",usd(a.wait.private),usd(a.reserve.private)]])}
    <p class="hint">${a.wait.trades.length} routes while waiting · ${a.reserve.trades.length} after reserving</p>`);
  return title("Service pool",cat.states[office]+" · "+dateText(day)+" · "+graphName,tag("Conditional exchange"))+
  `<div class="layout">${stack(strip(cell("With pooling",action(p.action),usd(Math.abs(r))+" lower expected cost","teal"),cell("Alone",solo>0?"Reserve":"Wait",usd(Math.abs(solo))+" advantage"),cell("Other offices",usd(p.others_gain),"Gain from this purchase")),
   panel(`<h2>${p.changed?"Access to spare slots reverses the choice":"The action survives this comparison"}</h2>
    <p>Reserving changes the focal office’s expected cost by ${usd(-r)}. Across all offices the change is ${usd(-p.system_gain)} after internal transfers cancel.</p>`),inspect)}
   ${stack(controls,terms)}</div>`;
}
function circuits(){
  const q=quantum,x=q.original,t=q.trace;
  const pairs=t.branches.leave.map((v,i)=>[v,t.branches.correct[i]]);
  const rate=i=>pairs.filter(p=>p[i].outcome==="00").length/pairs.length;
  const controls=book?panel(`<h2>Phase-flip probability</h2><div class="field"><label for="preset-q">Noise level</label><select id="preset-q">${book.bell.map((v,i)=>opt(i,pct(v.original.dephase,0),i===variant)).join("")}</select></div>
    <p class="hint">${t.draws} shots · ${x.phase} rad phase · ${x.sigma} rad drift scale · correction fee ${x.fee}.</p>`)
    :panel(`<h2>Edit the experiment</h2><form id="quantum-edit">
      <div class="pair">${field("Phase · rad","phase",x.phase,"any",-6.28,6.28)}${field("Correction · rad","correction",x.correction,"any",-6.28,6.28)}</div>
      <div class="pair">${field("Drift · rad","sigma",x.sigma,"any",0,4)}${field("Flip probability","dephase",x.dephase,"any",0,.5)}</div>
      ${field("Correction fee","fee",x.fee,"any",0,1)}
      <div class="pair">${field("Shots","shots",t.draws,1,2,8192)}${field("Seed","seed",t.seed,1,0,4294967295)}</div>
      <div class="divide"><button type="submit" class="primary">Run both circuits</button></div></form>`);
  const gauge=panel(`<h2>Decode an entangled pair</h2><p>Prepare the Bell state (|00⟩ + |11⟩) / √2. A drift on one qubit changes the relative phase. Pay to undo a fixed angle or leave it alone. Decode and test for 00.</p>
    <div class="linkcard mono">H 0 → CX 0,1 → phase + drift → possible Z<br>Leave or rotate back → CX 0,1 → H 0 → read</div>
    <p class="hint">A failed read costs one unit. Correction always adds ${num(x.fee,3)}. A single draw of drift, phase flip and readout is shared by both branches.</p>
    ${table(["Action","Exact pass","Measured in simulation","Mean loss¹"],["leave","correct"].map((k,i)=>[i?"Correct":"Leave",pct(q.exact[k].pass_probability,2),pct(rate(i),2),num(q.exact[k].loss,4)]))}
    <p class="note">¹ Exact mean loss from the phase model. The estimated paired saving is ${num(q.mean_gain,4)} with standard error ${num(q.paired_se,4)}.</p>`);
  const dots=panel(`${row("<h2>Paired readouts</h2>",button("Download shots","shots","text"))}
    <p class="hint">First ${Math.min(8,t.draws)} of ${t.draws} trials. The ideal output is 00. A flip applies a Z gate.</p>
    ${table(["Shot","Drift","Flip","Leave","Correct"],pairs.slice(0,8).map(([a,b],i)=>[i+1,signed(a.drift,3),a.flipped?"Yes":"No",a.outcome,b.outcome]))}`);
  const custom=book?"":panel(`<h2>State vector</h2><p class="hint">Qubit 0 is the rightmost bit. Enter a list of gates. Use lowercase names and radians.</p>
    <form id="program">${field("Qubits","qubits",qubits,1,1,12)}<div class="field"><label for="gates">Circuit JSON</label><textarea rows="4" name="gates" id="gates">${esc(JSON.stringify(program))}</textarea></div>
    <button type="submit">Evaluate state</button></form>
    ${reg?table(["State","Probability"],reg.probabilities.map((p,i)=>[i.toString(2).padStart(qubits,"0"),p]).filter(x=>x[1]>1e-12).sort((a,b)=>b[1]-a[1]).slice(0,12).map(([s,p])=>[s,pct(p,3)]))+"<small>Up to 12 most likely states.</small>":""}
    <p>${go("Test correlated errors","Paired errors")}</p><p class="note">X, Y, Z, H, S, T, RX, RY, RZ, CX, CZ, SWAP. Up to 12 qubits and 256 gates.</p>`);
  return title("Circuit lab","Classical state-vector simulation · separate from the workforce model",tag("Conditional"))+
    `<div class="layout">${stack(strip(cell("Action",q.recommended==="leave"?"Leave":"Correct","Exact expected loss","teal"),
    cell("Fee ceiling",num(q.break_even_fee,3),"Break-even cost"),cell("Matched trials",num(t.draws),"Seed "+t.seed)),gauge,dots)}${stack(controls,custom)}</div>`;
}
async function render(){
  const request=revision,p=page,tick=++paint;
  const stale=()=>request!==revision||p!==page||tick!==paint;
  chrome();
  refreshNote();
  try{
  if(p==="Stockroom"&&!stockroomResult){
    const result=await api("stockroom",{});
    if(stale())return;
    stockroomResult=result;
  }else if(p==="Network"&&data.id===first()?.id&&!auditPlans.has(auditKey())){
    const plan=await api("audit-design",{date:day,state:office,cost_cents:auditPrice});
    if(stale())return;
    if(plan?.forecast_id!==data.id||plan.cost_cents!==auditPrice)throw Error("The measurement plan and original forecast differ.");
    auditPlans.set(auditKey(),plan);
  }else if(p==="Agent council"&&!councilResult){
    const result=await api("council");
    if(stale())return;
    councilPresets=result;councilResult=result;
  }else if(p==="Quantum network"&&!spinResult){
    const result=await api("spins",{});
    if(stale())return;
    spinResult=result;
  }else if(p==="Reversals"&&!reversalData){
    const d=await api("switches");
    if(stale())return;
    reversalData=d;
  }else if(p==="Timeline"&&!priorBands.has(scope())){
    const entry=await api("bands",{date:day,state:office});
    if(stale())return;
    if(entry.models&&entry.panel!==data.checkpoint.panel)throw Error("Interval history and original differ.");
    priorBands.set(scope(),entry);
  }else if(p==="Offices"){
    const list=await api("portfolio",input());
    if(stale())return;
    portfolio=list;
  }else if(p==="Experiments"&&!study){
    const tables=await Promise.all([api("study"),api("extra")]);
    if(stale())return;
    [study,extra]=tables;
  }else if(p==="World builder"&&!marketSpec){
    const body=await api("market");
    if(stale())return;
    stageMarket(body,true);
  }else if(p==="Paired errors"&&!pairRun){
    const guard=++pairRequest, result=await api("noise",{});
    if(stale()||guard!==pairRequest)return;
    pairRun=result;
  }else if(p==="Circuit lab"&&!quantum){
    const result=await api("bell",qSettings);
    if(stale())return;
    quantum=result;
  }else if(p==="Service pool"){
    pool=null;
    root.innerHTML="<h1>Service pool</h1><p>Clearing both choices…</p>";
    const rec=await api("pool",{state:office,date:day,graph:poolGraph,price:fee});
    if(stale())return;
    if(poolGraph!==rec.graph||fee!==rec.price_cents||rec.state!==office||rec.panel!==data.checkpoint.panel){
      throw Error("Pool response does not match the selected workload.");
    }
    pool=rec;
  }
  }catch(err){
    if(stale())return;
    root.innerHTML=`<h1>${esc(p)}</h1><p>Could not load this view for ${esc(office)}. ${button("Retry","retryPage","text")}</p>`;
    throw err;
  }
  const pages={Stockroom:stockroomView,"Quantum network":spinView,"Agent council":councilView,Reversals:reversalView,"World builder":marketView,"Paired errors":pairExperiment,"Service pool":service,Decision:decision,Network:network,Timeline:timeline,Branches:branches,Offices:offices,Evidence:evidence,Experiments:experiments,"Circuit lab":circuits};
  root.innerHTML=pages[page]()+ (page==="Timeline"?intervalPanel():"");
}
async function visit(dest){
  if(!Object.hasOwn(iconPaths,dest))return;
  page=dest;
  await render();
  window.scrollTo(0,0);
  root.focus({preventScroll:true});
}
function nav(open){
  document.body.classList.toggle("menu-open",open);
  $("#menu").setAttribute("aria-expanded",String(open));
}
async function selectDay(value,state){
  if(!value)return;
  day=value;
  office=state||(book?cases.find(v=>v.startsWith(day)).split("/")[1]:office);
  if(book&&!book.cases[day+"/"+office])throw Error("Case not available in this book.");
  if(book&&!Object.hasOwn(presets,key)){key="acs20";world=cat.world}
  await load();
}
async function reroute(edits){
  const adjusted=world.edges.filter(r=>!edits.some(e=>r[0]===e[0]&&r[1]===e[1]));
  await load({...world,edges:adjusted.concat(edits.filter(e=>e.length===3))});
}
async function handleClick(e){
  const el=e.target.closest("button");
  if(el?.dataset.do==="reload"){location.reload();return}
  if(!el||!cat||!data)return;
  if(el.id==="menu"){nav(!document.body.classList.contains("menu-open"));return}
  nav(false);
  const a=el.dataset;
  if(loading&&!a.case)return;
  if(a.go)return visit(a.go);
  if(a.do==="retryPage")return render();
  if(page==="Stockroom"&&a.stock)return stockroomClick(a);
  if(page==="Network"&&a.audit)return runAudit(a);
  if(page==="Agent council"&&a.council!==undefined)return councilClick(a);
  if(page==="Quantum network"&&a.spin)return spinClick(a);
  if(page==="World builder"&&(a.omit!==undefined||a.do?.startsWith("market")))return marketAction(a);
  if(page==="Reversals"&&(a.choice||a.month||["showMonths","saveSwitch","revealSwitches","resetSwitches"].includes(a.do)))return selectReversal(a);
  if(a.case){
    const [d,s]=a.case.split("/");
    key="acs20";world=cat.world;page="Decision";window.scrollTo(0,0);return selectDay(d,s);
  }
  if(a.office){page="Decision";window.scrollTo(0,0);return selectDay(day,a.office)}
  if(el.id==="prev"||el.id==="next"){
    const picker=$("#date"),step=el.id==="next"?-1:1;
    return selectDay(picker.options[picker.selectedIndex+step]?.value);
  }
  if(a.shock!==undefined){
    shot=+a.shock;await render();
    root.querySelector(`[data-shock="${shot}"]`)?.focus({preventScroll:true});return;
  }
  if(a.transport){
    const proposal=a.transport==="rectangle"?data.challenge.exchange:data.challenge.transport[a.transport];
    if(!proposal?.world)throw Error("No reversing edit in that comparison.");
    key=a.transport;
    return load(proposal.world);
  }
  if(a.world){
    key=a.world;
    return load(data.challenge.worlds[key].world);
  }
  if(a.drop)return reroute([[...a.drop.split("/"),0]]);
  if(a.restore)return reroute([a.restore.split("/")]);
  const filename="worldbranch-"+day+"-"+office;
  const saveJSON=(suffix,obj)=>download(filename+"-"+suffix+".json",JSON.stringify(obj,null,2));
  const current=data.id,currentRev=revision;
  switch(a.do){
    case "bounds":return saveJSON("transport",data.challenge.transport);
    case "undoTransport":key="acs20";return load(data.challenge.worlds.acs20.world);
    case "reset":key="acs20";return load(cat.world);
    case "score":{
      const origin=scope(),lock=first(),token={};
      if(pendingScores.has(origin)||settled)return;
      pendingScores.set(origin,token);
      $("#score").disabled=true;
      try{
        const outcome=await api("settle",{date:day,state:office,id:lock.id,world:lock.world});
        if(pendingScores.get(origin)!==token||origin!==scope()||currentRev!==revision)return;
        if(outcome.forecast_id!==lock.id)throw Error("Settlement does not match this forecast.");
        scores.set(origin,outcome);settled=outcome;
      }catch(err){
        if(pendingScores.get(origin)===token&&origin===scope()&&currentRev===revision)throw err;
        return;
      }finally{
        if(pendingScores.get(origin)===token)pendingScores.delete(origin);
        if(scope()===origin)$("#score").disabled=Boolean(settled)||pendingScores.has(origin);
      }
      return render();
    }
    case "hide":pendingScores.delete(scope());scores.delete(scope());settled=null;return render();
    case "cut":return reroute(data.challenge.deletion.remove);
    case "save":return download(filename+"-world.json",JSON.stringify(world));
    case "issue":return download(filename+"-lock.json",data.files.lock);
    case "original":return download(filename+"-original.json",first().file);
    case "trace":return download(filename+"-replay.json",data.files.replay);
    case "trades":
      if(!pool||pool.state!==office||pool.panel!==data.checkpoint.panel||pool.graph!==poolGraph||pool.price_cents!==fee)throw Error("Recalculate this pool before exporting.");
      return saveJSON("pool",{...pool,released_at:data.checkpoint.origin.released_at});
    case "noiseFile":return download("noise-trials.json",pairRun.file);
    case "noiseProgram":return download("noise.json",JSON.stringify(pairRun.program,null,2));
    case "resetNoise":return runNoise({});
    case "shots":return download("bell-trials.json",quantum.file);
    case "report":{
      const r=await api("report",{...input(),reveal:!!settled&&data.id===first().id});
      if(data.id===current)download(filename+".md",r.text,"text/markdown");
      return;
    }
    case "open":$("#file").click();return;
    case "reload":location.reload();return;
  }
}
async function submit(e){
  e.preventDefault();
  if(loading)return;
  const values=Object.fromEntries(new FormData(e.target));
  if(e.target.id==="council-edit")return councilReprice(values["council-price"],values["council-percent"]);
  if(e.target.id==="stock-edit")return stockroomSubmit(values);
  if(e.target.id==="spin-edit")return spinSubmit(values);
  if(["market-spec","market-knobs","market-csv","market-world"].includes(e.target.id))return marketForm(e.target.id,values);
  if(e.target.id==="noise-edit")return editNoise(values);
  if(e.target.id==="aid-fee"){
    fee=Number(values["service-price"]);shot=0;await render();
  }else if(e.target.id==="editor"){
    for(const k in values)if(k!=="graph")values[k]=Number(values[k]);
    await load({...world,...values,...(values.graph&&values.graph!=="acs20"?{worker_changes:[]}: {})});
  }else if(e.target.id==="quantum-edit"){
    for(const k in values)values[k]=Number(values[k]);
    const edit=++editNumber,run=await api("bell",values);
    if(edit!==editNumber)return;
    quantum=run;qSettings=values;await render();
  }else if(e.target.id==="program"){
    const n=Number(values.qubits),gates=JSON.parse(values.gates);
    const edit=++programNumber,outcome=await api("circuit",{qubits:n,gates});
    if(edit!==programNumber)return;
    qubits=n;program=gates;reg=outcome;await render();
  }
}
async function change(e){
  const el=e.target;
  if(el.id.startsWith("stock-"))return stockroomChange(el);
  if(el.id.startsWith("spin-"))return spinChange(el);
  if(el.id.startsWith("council-"))return councilChange(el);
  if(["market-person","market-question"].includes(el.id))return marketSelect(el);
  if(el.id.startsWith("compare-")){
    const name={"compare-year":"year","compare-office":"state","compare-network":"comparison"}[el.id];
    if(name){
      filters[name]=el.value;
      filters.selected="";filters.month="";
      await render();$("#"+el.id)?.focus({preventScroll:true});
    }
    return;
  }
  if(el.id==="market-shock"){
    marketIndex=Number(el.value);await render();$("#market-shock")?.focus({preventScroll:true});return;
  }
  if(el.id==="market-file"&&el.files.length){
    const f=el.files[0];el.value="";
    return marketLoadFile(f);
  }
  if(el.id==="file"&&el.files.length){
    const f=el.files[0];el.value="";
    if(f.size>131072)throw Error("Choose a world file under 128 KB.");
    const request=revision, imported=JSON.parse(await f.text());
    if(request!==revision)return;
    if(typeof imported!=="object"||!imported||Array.isArray(imported))throw Error("Expected a JSON world object.");
    if(new Blob([JSON.stringify(imported)]).size>31000)throw Error("The compact world exceeds 31 KB.");
    page="Network";await load(imported);
  }
  if(el.id==="aid"){poolGraph=el.value;shot=0;await render()}
  if(el.id==="trade-shot"){shot=+el.value;root.innerHTML=service();$("#trade-shot").focus({preventScroll:true})}
  if(el.id==="date")await selectDay(el.value);
  if(el.id==="office")await selectDay(day,el.value);
  if(el.id==="noise-case"){pairIndex=+el.value;await runNoise({})}
  if(el.id==="preset-q"){variant=+el.value;quantum=null;await render()}
}
function listen(type,fn){
  document.addEventListener(type,e=>Promise.resolve(fn(e)).catch(error));
}
listen("click",handleClick);
listen("submit",submit);
listen("change",change);
listen("input",e=>{
  if(page==="World builder")marketInput(e.target);
  if(e.target.id==="spin-frame")return spinChange(e.target);
  if(["first","second"].includes(e.target.id))showRange();
  if(e.target.id==="strength")$("#strength-out").value=pct(+e.target.value,0);
});
listen("keydown",e=>{if(e.key==="Escape")nav(false)});
let mobile=isMobile();
window.addEventListener("resize",()=>{if(data&&!loading&&isMobile()!==mobile){mobile=isMobile();render().catch(error)}});
async function start(){
  cat=await api("catalog");world=cat.world;
  if(!book){
    day=cat.default;
    const days=new Set(cat.dates.map(item=>item.released_at.slice(0,10)));
    cases=cases.filter(item=>days.has(item.slice(0,10)));
  }else{
    const rank=v=>cases.includes(v)?cases.indexOf(v):999;
    cases=Object.keys(book.cases).sort((a,b)=>rank(a)-rank(b));
    [day,office]=cases[0].split("/");
    if(book.openMarket)page="World builder";
  }
  await load();
}
start().catch(error);
