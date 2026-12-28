"use strict";
// The editable market works with local files even in the offline casebook.
// The integer clearing algorithm is cross-checked against worldbranch.market.
function simulateMarket(spec,budget=8000){
  const check=(p,msg)=>{if(!p)throw Error(msg)};
  const keys=(x,names)=>check(x&&typeof x==="object"&&!Array.isArray(x)&&
    Object.keys(x).sort().join("\0")===names.split(" ").sort().join("\0"),"Expected fields "+names);
  const text=(x,n,max)=>check(typeof x==="string"&&x.trim()&&x.length<=max&&/^[ -~]+$/.test(x),"Use printable ASCII for "+n);
  const nat=(x,n,min=0,max=100000)=>check(Number.isSafeInteger(x)&&min<=x&&x<=max,n+" must be a whole number between "+min+" and "+max);
  const array=(x,name,min,max)=>check(Array.isArray(x)&&x.length>=min&&x.length<=max,"Check "+name+" length");
  const stamp=x=>check(typeof x==="string"&&/^[1-9]\d{3}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(x)&&
    Number.isFinite(Date.parse(x))&&new Date(x).toISOString()===x.slice(0,-1)+".000Z","Use valid UTC timestamps with seconds and Z.");
  keys(spec,"schema title evidence issued buyer agents links scenarios block slot_cents seed");
  check(spec.schema==="worldbranch.market/1","Unknown world format.");
  text(spec.title,"title",80);text(spec.evidence,"evidence",400);stamp(spec.issued);
  nat(spec.block,"Block",1);nat(spec.slot_cents,"Price",1);nat(spec.seed,"Seed",0,4294967295);
  const agents=spec.agents, links=spec.links, rows=spec.scenarios;
  array(agents,"agents",2,12);array(links,"links",0,48);array(rows,"scenarios",1,80);
  const index=new Map(), pairs=new Set(), scenarios=new Set();
  agents.forEach((a,i)=>{
    keys(a,"name capacity rush_cents");text(a.name,"name",16);
    check(/^[A-Za-z][A-Za-z0-9_-]{0,15}$/.test(a.name)&&!index.has(a.name),"Use unique short names beginning with a letter.");
    nat(a.capacity,"Capacity");nat(a.rush_cents,"Rush cents",1);index.set(a.name,i);
  });
  check(index.has(spec.buyer),"Buyer must be in the agent list.");
  const buyer=index.get(spec.buyer);
  links.forEach(edge=>{
    keys(edge,"seller customer units price_cents cost_cents");
    const key=edge.seller+"/"+edge.customer;
    check(index.has(edge.seller)&&index.has(edge.customer)&&edge.seller!==edge.customer&&!pairs.has(key),"Use unique directed links between agents.");
    pairs.add(key);nat(edge.units,"Route units");nat(edge.cost_cents,"Cost");
    nat(edge.price_cents,"Trade price",edge.cost_cents+1,agents[index.get(edge.customer)].rush_cents-1);
  });
  rows.forEach(x=>{
    keys(x,"id observed released weight load");text(x.id,"scenario",48);stamp(x.observed);stamp(x.released);
    check(!scenarios.has(x.id),"Two scenarios have the same ID.");
    scenarios.add(x.id);
    check(x.observed<=x.released&&x.released<=spec.issued,"All scenarios must be observed and released by issue time.");
    nat(x.weight,"Weight",1,100);
    array(x.load,"scenario load",agents.length,agents.length);x.load.forEach(q=>nat(q,"Workload"));
  });
  const calls=(4+2*links.length)*rows.length;
  nat(budget,"Budget",1,100000);
  check(calls<=budget,"This world requires "+calls+" branch evaluations.");
  function settle(x,buy,omit){
    const cash=agents.map((a,i)=>i===buyer&&buy?spec.block*spec.slot_cents:0);
    const spare=agents.map((a,i)=>Math.max(0,a.capacity-x.load[i]));
    const rush=agents.map((a,i)=>Math.max(0,x.load[i]-a.capacity-(buy&&i===buyer?spec.block:0)));
    const trades=[];
    let cost=cash[buyer];
    if(omit!==-2)links.forEach((l,k)=>{
      if(k===omit)return;
      const i=index.get(l.seller),j=index.get(l.customer);
      const units=Math.min(spare[i],rush[j],l.units);
      if(!units)return;
      spare[i]-=units;rush[j]-=units;
      cash[i]-=units*(l.price_cents-l.cost_cents);
      cash[j]+=units*l.price_cents;cost+=units*l.cost_cents;
      trades.push([k,units]);
    });
    cash.forEach((v,i)=>{const c=rush[i]*agents[i].rush_cents;cash[i]+=c;cost+=c});
    check(cost===cash.reduce((a,b)=>a+b,0),"Accounts did not reconcile.");
    return {id:x.id,weight:x.weight,accounts:cash,buyer:cash[buyer],system:cost,rush,trades};
  }
  const ordered=rows.map((_,i)=>rows[(spec.seed+i)%rows.length]);
  const total=rows.reduce((s,x)=>s+x.weight,0);
  const mean=fn=>ordered.reduce((s,x,i)=>s+fn(i)*x.weight,0)/total;
  const branches={};
  function pair(key,omit){
    const a=ordered.map(x=>settle(x,false,omit)),b=ordered.map(x=>settle(x,true,omit));
    if(key){branches[key+"_wait"]=a;branches[key+"_reserve"]=b}
    const out={};
    for(const field of ["buyer","system"]){
      const gain=i=>a[i][field]-b[i][field],g=mean(gain);
      out[field]={wait:mean(i=>a[i][field]),reserve:mean(i=>b[i][field]),gain:g,action:g>0?"reserve":"wait",
        probability:mean(i=>Number(gain(i)>0)),regret_wait:mean(i=>Math.max(0,gain(i))),regret_reserve:mean(i=>Math.max(0,-gain(i)))};
    }
    out.agents=agents.map((_,k)=>mean(i=>a[i].accounts[k]-b[i].accounts[k]));
    return out;
  }
  const worlds={linked:pair("linked",-1),alone:pair("alone",-2)};
  const cuts=links.map((_,link)=>{
    const {gain,action}=pair(null,link).buyer;
    return {link,gain,action,flips:action!==worlds.linked.buyer.action};
  });
  const {linked,alone}=worlds;
  const a=linked.buyer.gain,b=alone.buyer.gain,reversal=(a>0)!==(b>0);
  return {worlds,cuts,reversal,calls,threshold:reversal?-b/(a-b):null,
          max_slot_cents:spec.slot_cents+a/spec.block,branches};
}

let marketSpec=null,marketExample=null,marketResult=null,marketIndex=0,marketBuffer=null;
const cashFmt=v=>usd(v/100);
function stageMarket(spec,original=false){
  const current=simulateMarket(spec);
  marketSpec=spec;marketResult=current;marketIndex=0;marketBuffer=null;
  if(original)marketExample=JSON.stringify(spec);
}
function marketPlot(m,r){
  const sorted=r.cuts.slice().sort((a,b)=>Math.abs(b.gain-r.worlds.linked.buyer.gain)-Math.abs(a.gain-r.worlds.linked.buyer.gain));
  const rows=[["All routes",r.worlds.linked.buyer.gain],["Isolated",r.worlds.alone.buyer.gain],
    ...sorted.slice(0,6).map(z=>{const x=m.links[z.link];return ["− "+x.seller+" → "+x.customer,z.gain]})];
  const w=isMobile()?312:610,h=rows.length*34+36;
  const left=isMobile()?100:186,right=w-(isMobile()?83:104),center=(left+right)/2;
  const far=Math.max(1,...rows.map(t=>Math.abs(t[1])));
  let art=txt(center,12,"0","middle")+l(center,19,center,h-7,'stroke="#889899"');
  rows.forEach(([label,g],i)=>{
    const y=i*34+36,d=(right-left)*g/(2*far);
    const cap=isMobile()?13:25, short=label.length>cap?label.slice(0,cap-1)+"…":label;
    art+=txt(2,y+4,short,"start","label")+txt(w-1,y+4,Math.abs(g)>1e8?usd(g/100,0):cashFmt(g),"end");
    art+=`<rect x="${Math.min(center,center+d)}" y="${y-6}" width="${Math.max(.8,Math.abs(d))}" height="12" fill="${g>0?"#126a79":"#946004"}"><title>${esc(label)} · ${cashFmt(g)}</title></rect>`;
  });
  return svg(w,h,"Buyer savings for all links, isolation and up to six single deletions",art);
}
function marketView(){
  const m=marketSpec,r=marketResult,b=r.worlds.linked.buyer,s=r.worlds.linked.system;
  const a=r.worlds.alone.buyer,price=r.max_slot_cents/100;
  const now=r.branches.linked_wait[marketIndex],then=r.branches.linked_reserve[marketIndex];
  const chosen=m.scenarios.find(v=>v.id===now.id);
  const summary=strip(cell("With routes",action(b.action),cashFmt(Math.abs(b.gain))+" lower expected cost","teal"),
    cell("Isolated",action(a.action),cashFmt(Math.abs(a.gain))+" advantage"),
    cell("All agents",action(s.action),"Includes lender costs"));
  const plot=panel(`<h2>Which routes matter?</h2><p class="hint">Expected saving from a block for ${esc(m.buyer)}. Positive favors reserving. Each minus sign removes just one route.</p>
    <figure class="chart">${marketPlot(m,r)}</figure>
    <p class="divide">${r.reversal?`The two networks break even at ${pct(r.threshold,2)} weight on linked service. This is an assumption about the two complete worlds.`:"The linked and isolated worlds favor the same action."}</p>
    <p class="hint">At the current block size, reserving is strictly cheaper below ${usd(price,4)} per slot in the linked world.</p>`);
  const routeRows=r.cuts.map(z=>{
    const t=m.links[z.link];
    return [esc(t.seller)+" → "+esc(t.customer),num(t.units),cashFmt(z.gain),action(z.action)+(z.flips?" · flips":""),`<button data-omit="${z.link}">Remove</button>`];
  });
  const audit=panel(`<h2>Remove one connection</h2>${routeRows.length?table(["Seller → buyer","Limit","Saving if cut","Choice","Edit"],routeRows):"<p>No active routes. Edit the world or restore the example.</p>"}
    <p class="note">Routes are served from top to bottom. Idle regular slots can be sold once. A purchased block stays with its buyer. Removing a route changes the current working copy.</p>`);
  const cash=panel(`<h2>Track the money</h2>${table(["Account","Wait","Reserve","Gain"],[["Buyer",cashFmt(b.wait),cashFmt(b.reserve),cashFmt(b.gain)],["All agents",cashFmt(s.wait),cashFmt(s.reserve),cashFmt(s.gain)]])}
    <p class="hint">All agents include the buyer. Each trade is a debit for the customer and a credit for the seller. Only handling costs remain after transfers cancel.</p>`);
  const timeline=panel(`<h2>Inspect one shared workload</h2><div class="field"><label for="market-shock">Scenario · weight ${chosen.weight}</label>
    <select id="market-shock">${r.branches.linked_wait.map((v,i)=>opt(i,v.id,i===marketIndex)).join("")}</select></div>
    <p class="hint">Observed ${esc(chosen.observed)} · available ${esc(chosen.released)}</p>
    ${table(["Agent","Load","Capacity","Rush if wait","If reserved","Mean gain"],m.agents.map((t,i)=>[esc(t.name),num(chosen.load[i]),num(t.capacity),num(now.rush[i]),num(then.rush[i]),cashFmt(r.worlds.linked.agents[i])]))}
    <p class="note">The last column averages all weighted scenarios. An individual gain can be negative even when total cost falls.</p>`);
  const knobs=panel(`${row("<h2>Order settings</h2>",button("Reset","marketReset","text"))}
    <form id="market-knobs"><div class="field"><label for="buyer">Buyer</label><select id="buyer" name="buyer">${m.agents.map(t=>opt(t.name,t.name,t.name===m.buyer)).join("")}</select></div>
    <div class="pair">${field("Block size","block",m.block,1,1,100000)}${field("Price · cents","slot_cents",m.slot_cents,1,1,100000)}</div>
    <div class="divide actions"><button class="primary">Recalculate</button>${button("Undo","marketUndo","text")}</div></form>
    <p class="hint">${m.scenarios.length} shared scenarios · ${r.calls} branch evaluations including link removals · seed ${m.seed}.</p>`);
  const editor=panel(`<h2>Bring your own world</h2>
    <p class="hint">Use one row per agent. Give each scenario one integer load per agent, in the same order. Costs are in cents. No file is sent to a model.</p>
    <form id="market-spec"><div class="field"><label for="market-json">World JSON</label>
      <textarea name="spec" id="market-json" rows="11" spellcheck="false">${esc(marketBuffer??JSON.stringify(m,null,2))}</textarea></div>
      <div class="actions divide"><button class="primary">Apply JSON</button>${button("Load file","marketOpen","text")}</div>
      <input hidden id="market-file" type="file" accept=".json,application/json"></form>
    <div class="actions divide">${button("Save world","marketSave")}${button("Save run","marketRun")}</div>
    <p class="note">Downloads include the last valid applied world. Unapplied text is separate.</p>`);
  const evidence=panel(`<h2>Evidence and assumptions</h2>
    <p class="hint">Issued ${esc(m.issued)}. ${esc(m.evidence)}</p>
    <p class="note">Source text is supplied by the world author. Dates are checked for ordering. Costs, rules and outcomes are conditional.</p>`);
  return title("World builder",esc(m.title)+" · "+m.agents.length+" agents · "+m.links.length+" routes",tag("Local scenario"))+
    `<div class="layout">${stack(summary,plot,cash,audit,timeline)}${stack(knobs,editor,evidence)}</div>`;
}
const marketUndo=[];
async function editMarket(spec,remember=true){
  const prev=JSON.stringify(marketSpec);
  stageMarket(spec);
  if(remember){marketUndo.push(prev);if(marketUndo.length>24)marketUndo.shift()}
  if(page==="World builder")await render();
}
async function marketAction(a){
  if(a.omit!==undefined)return editMarket({...marketSpec,links:marketSpec.links.filter((_,i)=>i!==Number(a.omit))});
  switch(a.do){
    case "marketReset":return editMarket(JSON.parse(marketExample));
    case "marketUndo":if(marketUndo.length)return editMarket(JSON.parse(marketUndo.pop()),false);return;
    case "marketOpen":$("#market-file").click();return;
    case "marketRun":return download("market-run.json",JSON.stringify({world:marketSpec,result:marketResult},null,2));
    case "marketSave":return download("market.json",JSON.stringify(marketSpec,null,2));
  }
}
async function marketForm(id,values){
  if(id==="market-spec"){
    if(values.spec.length>64000)throw Error("Use at most 64,000 characters.");
    return editMarket(JSON.parse(values.spec));
  }
  return editMarket({...marketSpec,buyer:values.buyer,block:Number(values.block),slot_cents:Number(values.slot_cents)});
}
