"use strict";
// The default offers come from the SDK. Edited worlds reuse the local clearing rule.
// Keep the current orders fixed when comparing a price or changing the network.
let councilResult=null;
const councilInitial={offer:0,network:"linked",key:null,office:0,start:"reserve"};
const councilState={...councilInitial};
const councilOffers=()=>[councilResult,...(councilResult.offers||[])];
const councilCash=cents=>cents!==0&&Math.abs(cents)<1?num(cents,4)+"¢":usd(cents/100);
const councilSaving=cents=>(cents>0?"+":"")+councilCash(cents);
const councilProfile=(world,key)=>world.profiles.find(p=>p.key===key);
function councilOrders(p){
  if(!p.reserve.length)return "Everyone waits";
  if(p.reserve.length===p.offices.length)return "Everyone reserves";
  return p.reserve.join(", ")+(p.reserve.length===1?" reserves":" reserve");
}
function councilSelection(){
  const s=councilState,run=councilOffers()[s.offer],world=run[s.network];
  const profile=councilProfile(world,s.key||world.baseline);
  return {run,world,profile,agent:profile.offices[s.office]};
}
function councilButton(label,command,value="",active=null,cl=""){
  const pressed=active===null?"":` aria-pressed="${active}"`;
  return `<button type="button" class="${active?"primary":cl}" data-council="${command}" data-council-value="${esc(value)}"${pressed}>${esc(label)}</button>`;
}
function councilOptions(run){
  const s=councilState;
  const prices=councilOffers().map((o,i)=>councilButton(councilCash(o.price_cents),"offer",i,s.offer===i));
  return `<div class="row wrap">
    <div class="actions" role="group" aria-label="Reservation price per slot">
      <span class="kicker">Price per slot</span>${prices.join("")}
    </div>
    <div class="actions" role="group" aria-label="Trade routes">
      ${councilButton("Linked","network","linked",s.network==="linked")}
      ${councilButton("Isolated","network","disconnected",s.network==="disconnected")}
      ${councilButton("Reset orders","reset","",null,"text")}
    </div>
  </div><p class="hint">Each block covers about ${pct(run.block_ratio,0)} of an office’s regular capacity. Change price or block size under Where incentives agree.</p>`;
}
function councilImpact(run,world,p,agent){
  const i=councilState.office,office=run.offices[i],name=esc(agent.id);
  const total=(group,from)=>(from.weighted_cost_cents-councilProfile(group,from.offices[i].alternative).weighted_cost_cents)/run.weight;
  const combined=total(world,p);
  const amounts=[[name,agent.gain_cents],["Other offices",agent.externality_cents],["All offices",combined]];
  const limit=Math.max(1,...amounts.map(([,g])=>Math.abs(g)));
  const bars=amounts.map(([label,gain])=>{
    const width=100*Math.abs(gain)/limit;
    const tone=gain>0?"teal":gain<0?"gold":"";
    return `<span>${label}</span>
      <svg aria-hidden="true" viewBox="0 0 200 28" preserveAspectRatio="none" width="100%" height="28">
        <rect x="0" y="6" width="200" height="16" fill="var(--raised)"/>
        <rect x="${gain<0?100-width:100}" y="6" width="${width}" height="16" fill="var(--${tone||"line"})"/>
        <path d="M100 0V28" stroke="var(--muted)" stroke-width="1" vector-effect="non-scaling-stroke"/>
      </svg><strong class="${tone}" style="text-align:right">${councilSaving(gain)}</strong>`;
  }).join("");
  const alternate=councilState.network==="linked"?"disconnected":"linked";
  const other=run[alternate],same=councilProfile(other,p.key);
  const otherGain=same.offices[i].gain_cents;
  const effect=x=>x===0?"has the same bill":(x>0?"saves ":"pays an extra ")+councilCash(Math.abs(x));
  const verb=agent.reserve?"cancels":"reserves";
  const limitText=n=>n===null?"at no positive price":"up to <strong>"+councilCash(n)+"</strong> per slot";
  const limits=agent.private_limit_cents===null&&agent.system_limit_cents===null?
    `No positive slot price makes this block cheaper than waiting for ${name} or the group.`:
    `With other orders fixed, reserving beats waiting for ${name} ${limitText(agent.private_limit_cents)} and for the group ${limitText(agent.system_limit_cents)}.`;
  return panel(`<div class="row wrap"><h2 id="council-impact" style="scroll-margin-top:68px">If ${name} ${verb} ${num(office.block)} slots</h2>
    <select id="council-office" aria-label="Office to inspect">${run.offices.map((o,j)=>opt(j,o.name,i===j)).join("")}</select></div>
    <p>With everyone else holding their orders, ${name} ${effect(agent.gain_cents)}.
    The group ${effect(combined)}.</p>
    <figure class="chart"><div style="display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:5px 10px;align-items:center">${bars}</div>
    <figcaption>Expected savings from this switch. Left of zero means a higher bill. The first two rows add up to the last.</figcaption></figure>
    <div class="actions divide">
      ${councilButton(agent.reserve?"Cancel "+agent.id+" block":"Reserve for "+agent.id,"flip",i,null,"primary")}
      <span>${name} bill &nbsp;${councilCash(agent.cost_cents)} → ${councilCash(agent.alternative_cents)}</span>
    </div>
    <p class="hint">${alternate==="linked"?"With routes":"In isolation"}, the same switch means ${name} ${effect(otherGain)} and the group ${effect(total(other,same))}.</p>
    <p class="hint divide">${limits}</p>`);
}
function councilOffices(run,world,p){
  const picker=world.profiles.map(q=>opt(q.key,councilOrders(q)+(q.nash?" · Nash":"")+
    (q.loss_cents===0?" · lowest cost":""),q.key===p.key)).join("");
  const rows=p.offices.map((o,i)=>{
    const selected=i===councilState.office;
    return `<button type="button" class="rail-option" data-council="inspect" data-council-value="${i}" aria-pressed="${selected}">
      <strong class="${selected?"teal":""}">${esc(o.id)} · ${o.reserve?"Reserve":"Wait"}${selected?" ✓":""}</strong>
      <strong class="right ${o.gain_cents>0?"teal":""}">${councilSaving(o.gain_cents)}</strong>
      <small>${num(run.offices[i].block)} slots · bill ${councilCash(o.cost_cents)}</small>
      <small class="right">${o.gain_cents>0?(o.reserve?"Cancel":"Reserve"):o.gain_cents===0?"Tie":"Keep order"}</small>
    </button>`;
  }).join("");
  return panel(`<h2>Who would switch?</h2>
    <div class="field"><label for="council-profile">Joint orders · ${num(world.profiles.length)} combinations</label>
      <select id="council-profile">${picker}</select></div>
    <p class="hint">Select an office to inspect its switch. A positive saving means that office can lower its own bill by changing alone.</p>
    ${row('<span class="kicker">Office and current order</span>','<span class="kicker">Private saving</span>',"divide")}
    ${rows}
    <p class="note">A negative bill is net income from selling idle capacity. Offices cannot lend purchased slots.</p>
    <div class="actions divide">${p.actors.length?councilButton("Apply all replies","reply","",null,"primary"):""}
      <span>${p.nash?"No office can save by switching alone.":esc(p.actors.join(", "))+" would switch."}</span>
    </div>`);
}
function councilBenchmarks(world,p){
  const line=(label,key)=>{
    const q=councilProfile(world,key);
    return `<div class="listrow"><div><strong>${label}</strong><small>${esc(councilOrders(q))}</small>
      ${councilCash(q.cost_cents)}</div>${councilButton("Show "+label.toLowerCase(),"load",key,p.key===key)}</div>`;
  };
  const nash=world.nash.map((key,i)=>line("Equilibrium"+(world.nash.length>1?" "+(i+1):""),key)).join("");
  const best=world.cheapest.filter(key=>!world.nash.includes(key)).map((key,i)=>
    line("Lowest cost"+(world.cheapest.length>1?" "+(i+1):""),key)).join("");
  const first=councilProfile(world,world.nash[0]);
  const verdict=world.nash.length===1?(first.loss_cents?
    `The equilibrium costs ${councilCash(first.loss_cents)} more than the cheapest joint orders.`:
    "The equilibrium also minimizes total cost."):"";
  return panel(`<h2>Private vs. system cost</h2>
    <p class="hint">At a pure Nash equilibrium, no office can lower its own bill by switching alone. The lowest cost counts everyone’s bill.</p>
    ${nash||"<p>No pure Nash equilibrium exists at this offer.</p>"}${best}
    ${verdict?`<p class="divide">${verdict}</p>`:""}`);
}
function councilTrajectory(world,p){
  const reserve=councilState.start==="reserve",path=reserve?world.from_reserve:world;
  const steps=path.trajectory.map(({key,actors},j)=>{
    const q=councilProfile(world,key);
    return `<button type="button" class="rail-option" data-council="round" data-council-value="${key}" aria-pressed="${p.key===key}">
      <strong class="${p.key===key?"teal":""}">${j?"Round "+j:"Start"}${p.key===key?" ✓":""}</strong>
      <span class="right">${councilCash(q.cost_cents)}</span>
      <small>${esc(councilOrders(q))}</small><small class="right">${actors.length?esc(actors.join(", "))+(actors.length===1?" switches next":" switch next"):"Stable"}</small>
    </button>`;
  }).join("");
  return panel(`<h2>Response path</h2>
    <p class="hint">Each office checks its own savings. All offices with a better option switch together. Ties keep their order.</p>
    <div class="field"><label for="council-start">Starting orders</label>
      <select id="council-start">${opt("reserve","Everyone reserves",reserve)}${opt("wait","Everyone waits",!reserve)}</select></div>
    ${steps}
    <p class="note">${path.cycle_start===null?"Choose a step to inspect those orders.":`This path repeats from ${path.cycle_start?"round "+path.cycle_start:"the start"}. Other paths may settle.`}</p>`);
}
function councilLedger(run,p){
  const effect=n=>n===0?"pay the same":(n>0?"save ":"pay an extra ")+councilCash(Math.abs(n));
  const comparison=p.reserve.length&&p.reserve.length<p.offices.length?
    `Compared with everyone waiting, offices that reserve ${effect(p.coalition_gain_cents)}. The others ${effect(p.spillover_cents)}.`:
    p.reserve.length?`Compared with everyone waiting, the offices together ${effect(p.gain_cents)}.`:"";
  const costs=[["Reservations",p.reservation_cents],["Rush capacity",p.rush_cents],
    ["Trade handling",p.handling_cents],["Total",p.cost_cents]];
  const routes=run.routes.map((r,i)=>[esc(r.seller)+" → "+esc(r.customer),num(r.units),
    num(p.trade_units[i],1),councilCash(r.price_cents),councilCash(r.cost_cents)]);
  return panel(`<h2>Where the money goes</h2>
    <p class="hint">Average system bill for the selected orders. A payment between offices cancels out across the group. Handling still costs money.</p>
    ${table(["Expense","Expected cost"],costs.map(([name,cost])=>[name,councilCash(cost)]))}
    ${comparison?`<p class="hint">${comparison}</p>`:""}
    ${routes.length?`<h3 class="divide">Capacity trades</h3>
      ${table(["Route","Limit","Mean slots","Price / slot","Cost / slot"],routes)}
      <p class="note">Only spare regular capacity can be sold, in route order. Isolation turns off all trades.</p>`:""}`);
}
function councilView(){
  const {run,world,profile:p,agent}=councilSelection();
  const summary=strip(cell("Total expected cost",councilCash(p.cost_cents),esc(councilOrders(p)),"teal"),
    cell("Above minimum",councilCash(p.loss_cents),"Extra cost to the group"),
    cell("Would switch",num(p.actors.length)+" of "+num(run.offices.length),p.nash?"Nash equilibrium":"Lower private bill"));
  const evidence=panel(`<h2>Scenario limits</h2>
    <p class="hint">${esc(run.title)} · ${dateText(run.issued)}. Both networks use the same ${num(run.scenarios)} workloads and weights. These are hypothetical trades and orders.</p>
    <p class="note">${esc(run.evidence)}</p>
    <p class="note">${num(run.calls)} evaluations at ${councilCash(run.price_cents)} per slot. Bills are weighted averages rounded for display.</p>
    ${councilButton("Download this offer","download")}`);
  return title("Agent council",esc(run.title)+" · Each office decides before demand is known. Change an order to see who pays.",tag("Conditional scenario"))+
    councilOptions(run)+`<span id="council-status" role="status" style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)"></span>
    <div class="layout after">
      ${stack(`<div id="council-orders" tabindex="-1" style="scroll-margin-top:68px">${summary}</div>`,councilImpact(run,world,p,agent),councilOffices(run,world,p),councilLedger(run,p))}
      ${stack(councilBenchmarks(world,p),councilAlignment(run,world,p),councilTrajectory(world,p),evidence)}
    </div>`;
}
async function councilRefresh(selector,scrollTo){
  await render();
  const status=$("#council-status");
  if(!status)return;
  $(selector)?.focus({preventScroll:true});
  if(scrollTo)$(scrollTo)?.scrollIntoView({block:"start"});
  const {run,profile:p,agent}=councilSelection();
  status.textContent=`${councilState.network==="linked"?"Linked":"Isolated"} at ${councilCash(run.price_cents)}. ${councilOrders(p)}. Group bill ${councilCash(p.cost_cents)}. ${agent.id} switch saving ${councilSaving(agent.gain_cents)}.`;
}
async function councilClick(a){
  const s=councilState,v=a.councilValue,{run,profile:p}=councilSelection();
  switch(a.council){
    case "offer":s.offer=Number(v);break;
    case "network":s.network=v;break;
    case "inspect":s.office=Number(v);break;
    case "flip":s.key=p.offices[Number(v)].alternative;break;
    case "reply":s.key=p.next_key;break;
    case "round":case "load":s.key=v;break;
    case "reset":s.key=null;break;
    case "example":return councilExamples();
    case "align":{
      const [price,key]=v.split(",");
      return councilReprice(price,Math.round(run.block_ratio*100),key);
    }
    case "download":{
      const {offers,...result}=run;
      const saved=councilSource?{world:councilSource,result}:result;
      return download("council-"+run.price_cents+".json",JSON.stringify(saved,null,2));
    }
    default:return;
  }
  if(a.council==="inspect")return councilRefresh("#council-office","#council-impact");
  if(a.council==="reply"||(["load","round"].includes(a.council)&&window.innerWidth<=880)){
    return councilRefresh("#council-orders","#council-orders");
  }
  await councilRefresh(`[data-council="${a.council}"][data-council-value="${v||""}"]`);
}
async function councilChange(el){
  switch(el.id){
    case "council-office":councilState.office=Number(el.value);break;
    case "council-profile":councilState.key=el.value;break;
    case "council-start":councilState.start=el.value;break;
    default:return;
  }
  await councilRefresh("#"+el.id);
}

// Clearing is shared with the one-buyer view. Only the orders change.
// All weighted bills are exact integers under the market size and value limits.
function solveCouncil(spec,price=spec.slot_cents,percent=15){
  const clear=marketKernel(spec), n=spec.agents.length;
  if(n>8)throw Error("Choose at most eight offices to run the council.");
  if(!Number.isInteger(percent)||percent<1||percent>100)throw Error("Use 1–100% for the block.");
  if(!Number.isInteger(price)||price<1||price>100000)throw Error("Use 1–100,000 cents per slot.");
  const offices=spec.agents.map(a=>{
    const x=a.capacity*percent,q=Math.floor(x/100),rem=x%100;
    const rounded=q+Number(rem>50||rem===50&&q%2===1);
    return {...a,id:a.name,block:Math.max(1,rounded)};
  });
  const weight=spec.scenarios.reduce((w,r)=>w+r.weight,0);
  const keys=Array.from({length:1<<n},(_,i)=>i.toString(2).padStart(n,"0"));
  const mean=x=>x/weight;
  const limit=(saving,units)=>Math.min(100000,Math.max(0,price+Math.floor((saving-1)/units)))||null;
  function bill(key,linked){
    const orders=offices.map((o,i)=>key[i]==="1"?o.block:0);
    const units=orders.reduce((a,b)=>a+b,0)*weight;
    const accounts=orders.map(()=>0),trades=spec.links.map(()=>0);
    let cost=0,rush=0;
    for(const r of spec.scenarios){
      const row=clear(r,orders,price,linked?-1:-2);
      cost+=r.weight*row.system;
      for(const [j,q] of row.trades)trades[j]+=q*r.weight;
      for(let i=0;i<n;i++){
        accounts[i]+=r.weight*row.accounts[i];
        rush+=r.weight*row.rush[i]*offices[i].rush_cents;
      }
    }
    const handling=trades.reduce((sum,q,j)=>sum+q*spec.links[j].cost_cents,0);
    if(!Number.isSafeInteger(cost)||cost!==units*price+rush+handling)throw Error("Group bills do not balance.");
    return {accounts,units,cost,rush,handling,trades};
  }
  function path(rows,start){
    const seen=new Map(),trajectory=[];
    let key=start;
    while(!seen.has(key)){
      const r=rows.get(key);
      seen.set(key,trajectory.length);trajectory.push({key,actors:r.actors});
      if(r.nash)return {trajectory,cycle_start:null};
      key=r.next_key;
    }
    return {trajectory,cycle_start:seen.get(key)};
  }
  function prices(constraints){
    let low=1,high=100000;
    for(const [slope,delta] of constraints){
      if(slope>0)high=Math.min(high,price+Math.floor(-delta/slope));
      else if(slope<0)low=Math.max(low,price+Math.ceil(-delta/slope));
      else if(delta>0)return null;
      if(low>high)return null;
    }
    return [low,high];
  }
  function evaluate(linked){
    const bills=new Map(keys.map(k=>[k,bill(k,linked)])),base=bills.get(keys[0]);
    const best=Math.min(...Array.from(bills.values(),b=>b.cost));
    const profiles=keys.map(key=>{
      const b=bills.get(key), reserve=[],actors=[],next=key.split(""),constraints=[];
      let coalition=0;
      const members=offices.map((o,i)=>{
        const bought=key[i]==="1", flip=bought?"0":"1";
        const alt=key.slice(0,i)+flip+key.slice(i+1),other=bills.get(alt);
        const own=b.accounts[i],saving=own-other.accounts[i],group=b.cost-other.cost;
        const sign=bought?-1:1,baseline=base.accounts[i]-own;
        if(bought){reserve.push(o.id);coalition+=baseline}
        if(saving>0){actors.push(o.id);next[i]=flip}
        constraints.push([b.units-other.units,saving]);
        return {id:o.id,reserve:bought,weighted_cost_cents:own,cost_cents:mean(own),
          baseline_gain_cents:mean(baseline),alternative:alt,alternative_cents:mean(other.accounts[i]),
          gain_cents:mean(saving),regret_cents:mean(Math.max(0,saving)),externality_cents:mean(group-saving),
          private_limit_cents:limit(sign*saving,o.block*weight),system_limit_cents:limit(sign*group,o.block*weight)};
      });
      const stable=prices(constraints),cheap=prices(Array.from(bills.values(),q=>[b.units-q.units,b.cost-q.cost]));
      let both=stable&&cheap?[Math.max(stable[0],cheap[0]),Math.min(stable[1],cheap[1])]:null;
      if(both&&both[1]<both[0])both=null;
      const gain=base.cost-b.cost;
      return {key,reserve,weighted_cost_cents:b.cost,cost_cents:mean(b.cost),loss_cents:mean(b.cost-best),
        gain_cents:mean(gain),coalition_gain_cents:mean(coalition),spillover_cents:mean(gain-coalition),
        reservation_cents:mean(price*b.units),rush_cents:mean(b.rush),handling_cents:mean(b.handling),
        trade_units:b.trades.map(mean),offices:members,nash:!actors.length,actors,next_key:next.join(""),
        price_ranges:{nash:stable,cheapest:cheap,both}};
    });
    const map=new Map(profiles.map(r=>[r.key,r]));
    return {baseline:keys[0],profiles,nash:profiles.filter(r=>r.nash).map(r=>r.key),
      cheapest:profiles.filter(r=>r.loss_cents===0).map(r=>r.key),...path(map,keys[0]),from_reserve:path(map,keys.at(-1))};
  }
  return {schema:"worldbranch.council/1",title:spec.title,issued:spec.issued,evidence:spec.evidence,
    block_ratio:percent/100,price_cents:price,weight,scenarios:spec.scenarios.length,calls:2*keys.length*spec.scenarios.length,
    offices,routes:spec.links,linked:evaluate(true),disconnected:evaluate(false)};
}

let councilSource=null,councilPresets=null;
async function councilFromMarket(spec){
  const run=solveCouncil(spec);
  councilSource=spec;
  councilResult=run;
  Object.assign(councilState,councilInitial);
  await visit("Agent council");
}
async function councilReprice(price,percent,key=councilState.key){
  const current=paint,source=councilSource||book?.referenceMarket||await api("market");
  if(page!=="Agent council"||paint!==current)return;
  const run=solveCouncil(source,Number(price),Number(percent));
  councilSource=source;
  councilResult=run;
  councilState.offer=0;councilState.key=key;
  await councilRefresh("#council-price","#council-orders");
}
async function councilExamples(){
  const current=paint,run=councilPresets||await api("council");
  if(page!=="Agent council"||paint!==current)return;
  councilPresets=run;councilResult=run;councilSource=null;
  Object.assign(councilState,councilInitial);
  await render();
}
function councilAlignment(run,world,p){
  const price=run.price_cents, range=p.price_ranges;
  function display(pair){
    if(!pair)return "None";
    return pair[0]===pair[1]?councilCash(pair[0]):pair.map(councilCash).join(" – ");
  }
  const closest=world.profiles.filter(q=>q.price_ranges.both).map(q=>{
    const [lo,hi]=q.price_ranges.both,value=Math.min(hi,Math.max(lo,price));
    return {value,key:q.key,delta:Math.abs(value-price),label:councilOrders(q)};
  }).sort((x,y)=>x.delta-y.delta||x.value-y.value)[0];
  const verdict=!closest?"No price aligns a stable order with minimum group cost.":
    closest.delta===0?"At this price, at least one equilibrium also minimizes the group bill.":
    `The nearest price with a stable minimum is ${councilCash(closest.value)}. ${esc(closest.label)}. ${councilButton("Try this offer","align",closest.value+","+closest.key)}`;
  return panel(`<h2>Where incentives agree</h2>
    <p class="hint">Price ranges for the selected orders · ${esc(councilOrders(p))}. Both endpoints count. A tie keeps the order in place.</p>
    ${table(["Condition","Per slot"],[["Stable",display(range.nash)],["Lowest group bill",display(range.cheapest)],["Both",display(range.both)]])}
    <p>${verdict}</p><p class="note">Whole cents between $0.01 and $1,000. Only the reservation fee moves. Each load and trade rule stays fixed.</p>
    <form id="council-edit" class="divide">
      <div class="twocol">${field("Price · cents","council-price",price,1,1,100000)}${field("Block · %","council-percent",Math.round(run.block_ratio*100),1,1,100)}</div>
      <div class="actions divide"><button class="primary">Recalculate offers</button>${councilSource?councilButton("Restore New York","example"):""}</div></form>
    <p class="note">${go("World builder","World builder")} can send a new market with two to eight offices here.</p>`);
}
