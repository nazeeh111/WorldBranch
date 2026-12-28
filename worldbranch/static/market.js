"use strict";
// The editable market works with local files even in the offline casebook.
// The integer clearing algorithm is cross-checked against worldbranch.market.
function marketKernel(spec){
  const check=(p,msg)=>{if(!p)throw Error(msg)};
  const keys=(x,names)=>check(x&&typeof x==="object"&&!Array.isArray(x)&&
    Object.keys(x).length===names.split(" ").length&&names.split(" ").every(k=>Object.hasOwn(x,k)),"Expected fields "+names);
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
  rows.forEach((x,i)=>{
    try{
      keys(x,"id observed released weight load");text(x.id,"scenario",48);stamp(x.observed);stamp(x.released);
      check(!scenarios.has(x.id),"Two scenarios have the same ID.");
      scenarios.add(x.id);
      check(x.observed<=x.released&&x.released<=spec.issued,"All scenarios must be observed and released by issue time.");
      nat(x.weight,"Weight",1,100);
      array(x.load,"scenario load",agents.length,agents.length);x.load.forEach(q=>nat(q,"Workload"));
    }catch(e){throw Error("Scenario "+(i+1)+" · "+e.message)}
  });
  // Orders may differ across offices. Only regular capacity can be sold.
  function clear(x,orders,price,omit){
    const cash=orders.map(quantity=>quantity*price);
    const spare=agents.map((a,i)=>Math.max(0,a.capacity-x.load[i]));
    const rush=agents.map((a,i)=>Math.max(0,x.load[i]-a.capacity-orders[i]));
    const trades=[];
    let cost=cash.reduce((a,b)=>a+b,0);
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
  return clear;
}
function simulateMarket(spec,budget=8000){
  const clear=marketKernel(spec);
  const {agents,links,scenarios:rows}=spec;
  const calls=(4+2*links.length)*rows.length;
  if(!Number.isInteger(budget)||budget<1||budget>100000)throw Error("Invalid market budget.");
  if(calls>budget)throw Error("This world requires "+calls+" branch evaluations.");
  const wait=agents.map(()=>0), buy=agents.map(a=>a.name===spec.buyer?spec.block:0);
  const settle=(x,purchase,omit)=>clear(x,purchase?buy:wait,spec.slot_cents,omit);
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
let marketOrder={},marketRows="",marketSource="",marketPreview=null,marketReplayed=false;
let marketBrief=null,marketPerson="",marketQuestion="",marketRead=0;
let marketEditor=null;
const cashFmt=v=>usd(v/100);

// JSON object order is immaterial. Array order, types and every recorded value matter.
function marketEqual(a,b){
  if(a===b)return true;
  if(!a||!b||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b))return false;
  const keys=Object.keys(a);
  return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&marketEqual(a[k],b[k]));
}
function stageMarket(spec,original=false,recorded){
  const current=simulateMarket(spec);
  if(recorded!==undefined&&!marketEqual(current,recorded))throw Error("Saved run differs from the local replay. The applied world is unchanged.");
  marketSpec=spec;marketResult=current;marketIndex=0;marketBuffer=null;
  marketReplayed=recorded!==undefined;
  marketOrder={};marketRows="";marketSource="";marketPreview=null;
  marketEditor=null;
  marketBrief=null;marketPerson=spec.buyer;marketQuestion="";
  if(original)marketExample=JSON.stringify(spec);
}

const marketColumns=m=>["id","observed","released","weight",...m.agents.map(a=>a.name)];
function marketDrafts(){
  return {json:marketBuffer!==null,csv:!!(marketRows||marketSource),order:Object.keys(marketOrder).length>0,
    world:!!marketEditor?.dirty};
}
function marketUnload(event){
  event.preventDefault();
  event.returnValue=true;
}
function protectMarketDrafts(){
  // Keep the browser's leave-page warning active only while a form has unsaved changes.
  if(Object.values(marketDrafts()).some(Boolean))window.addEventListener("beforeunload",marketUnload);
  else window.removeEventListener?.("beforeunload",marketUnload);
}
function marketDiscard(kind,label,action){
  return `<span id="market-draft-${kind}" ${marketDrafts()[kind]?"":"hidden"}>${button(label,action,"text")}</span>`;
}

// Stable row IDs retain workload columns and route endpoints through renames and deletions.
function worldDraft(base){
  const id=name=>String(base.agents.findIndex(a=>a.name===name));
  const fields={title:base.title,issued:base.issued.slice(0,-1),evidence:base.evidence,buyer:id(base.buyer)};
  const agents=base.agents.map((a,i)=>{
    for(const k of ["name","capacity","rush_cents"])fields["a"+i+"-"+k]=String(a[k]);
    return String(i);
  });
  const links=base.links.map((l,i)=>{
    for(const k of ["seller","customer"])fields["r"+i+"-"+k]=id(l[k]);
    for(const k of ["units","price_cents","cost_cents"])fields["r"+i+"-"+k]=String(l[k]);
    return i;
  });
  return {base,fields,agents,links,nextAgent:agents.length,nextLink:links.length};
}
function worldCandidate({base,fields:f,agents,links}){
  const name=i=>f["a"+i+"-name"];
  const whole=k=>/^[0-9]+$/.test(f[k])?Number(f[k]):NaN;
  const issued=f.issued+(f.issued.length===16?":00Z":"Z");
  const spec={...base,title:f.title,evidence:f.evidence,issued,buyer:name(f.buyer),
    agents:agents.map(i=>({name:name(i),capacity:whole("a"+i+"-capacity"),rush_cents:whole("a"+i+"-rush_cents")})),
    links:links.map(i=>{
      const key="r"+i+"-";
      return {seller:name(f[key+"seller"]),customer:name(f[key+"customer"]),units:whole(key+"units"),
        price_cents:whole(key+"price_cents"),cost_cents:whole(key+"cost_cents")};
    }),
    scenarios:base.scenarios.map(x=>({...x,load:agents.map(i=>x.load[i]??whole("a"+i+"-load"))}))};
  return {spec,result:simulateMarket(spec)};
}
function worldReview(d){
  if(!d.preview)return "";
  const {spec,result}=d.preview,changes=[];
  d.base.agents.forEach((a,i)=>{
    const pos=d.agents.indexOf(String(i));
    if(pos<0)changes.push(`Remove ${a.name} and its ${spec.scenarios.length} loads.`);
    else if(spec.agents[pos].name!==a.name)changes.push(`${a.name} becomes ${spec.agents[pos].name} and keeps its loads.`);
  });
  d.agents.forEach((key,i)=>{
    if(!d.base.agents[key])changes.push(`Add ${spec.agents[i].name} with load ${num(spec.scenarios[0].load[i])} in every row.`);
  });
  if(spec.agents.length>8)changes.push("The agent council accepts up to eight agents.");
  const costs=(label,m,r)=>{
    const b=r.worlds.linked.buyer;
    return [label,esc(m.buyer),cashFmt(b.wait),cashFmt(b.reserve),action(b.action)];
  };
  return `<h2 class="divide">Preview · ${esc(spec.title)}</h2>
    <p class="hint">${spec.agents.length} agents · ${spec.links.length} routes · ${spec.scenarios.length} workloads · issued ${esc(spec.issued)}</p>
    <p>${esc(changes.join(" ")||"Every existing workload stays with its agent.")}</p>
    ${table(["Buyer cost","Buyer","Wait","Reserve","Choice"],[costs("Applied",d.base,marketResult),costs("Proposed",spec,result)])}
    <p class="note">${esc(spec.evidence)}</p>
    <div class="actions divide">${button("Apply world","marketEditApply","primary")}</div>`;
}
function worldSheet(d){
  const f=d.fields;
  const input=(key,label,attrs='inputmode="numeric" pattern="[0-9]+" size="7"')=>
    `<input id="mw-${key}" name="mw-${key}" aria-label="${label}" required ${attrs} value="${esc(f[key]??"")}">`;
  const select=(key,label)=>`<select id="mw-${key}" name="mw-${key}" aria-label="${label}" required>
    ${d.agents.map(i=>`<option value="${i}" data-market-agent="${i}" ${f[key]===i?"selected":""}>${esc(f["a"+i+"-name"]||"Unnamed agent")}</option>`).join("")}</select>`;
  const remove=(kind,i,n)=>`<button type="button" class="text" data-do="marketEditDrop${kind}" data-entry="${i}" aria-label="Remove ${kind} ${n+1}">Remove</button>`;
  const agents=d.agents.map((i,n)=>{
    const key="a"+i+"-",label="Agent "+(n+1)+" ";
    return [input(key+"name",label+"name",'maxlength="16" size="12"'),input(key+"capacity",label+"capacity"),
      input(key+"rush_cents",label+"rush price in cents"),
      d.base.agents[i]?"Keep "+esc(d.base.agents[i].name):input(key+"load",label+"load for every workload"),
      d.agents.length>2?remove("Agent",i,n):""];
  });
  const routes=d.links.map((i,n)=>{
    const key="r"+i+"-",label="Route "+(n+1)+" ";
    return [select(key+"seller",label+"seller"),select(key+"customer",label+"customer"),
      input(key+"units",label+"limit"),input(key+"cost_cents",label+"cost in cents"),
      input(key+"price_cents",label+"price in cents"),remove("Route",i,n)];
  });
  return title("Edit world","Preview changes before replacing the applied world.",button("Cancel edits","marketEditClose"))+
    panel(`<form id="market-world">
      <div class="field"><label for="mw-title">Decision question</label>${input("title","Decision question",'maxlength="80"')}</div>
      <div class="twocol"><div class="field"><label for="mw-issued">Issue time · UTC</label>${input("issued","Issue time in UTC",'type="datetime-local" step="1"')}</div>
      <div class="field"><label for="mw-buyer">Buyer</label>${select("buyer","Buyer")}</div></div>
      <div class="field"><label for="mw-evidence">Evidence note</label>${input("evidence","Evidence note",'maxlength="400"')}</div>
      <h2 class="divide">Agents</h2>
      <p class="hint">Use 2–12 unique names starting with a letter. Renaming keeps that row’s routes and loads. For each new agent, enter one load for all ${d.base.scenarios.length} workloads. Use Paste CSV after applying to vary loads by date.</p>
      ${table(["Name","Capacity","Rush · cents","Workload",""],agents)}
      ${agents.length<12?button("Add agent","marketEditAddAgent"):""}
      <h2 class="divide">Trade routes</h2>
      <p class="hint">Routes run from top to bottom. Use each seller and customer pair once. The price in whole cents must exceed handling cost and stay below the customer’s rush price.</p>
      ${routes.length?table(["Seller","Customer","Limit","Cost · cents","Price · cents",""],routes):"<p>No active routes.</p>"}
      ${routes.length<48?button("Add route","marketEditAddRoute"):""}
      <div class="actions divide"><button class="primary">Preview changes</button>${button("Cancel edits","marketEditClose","text")}</div>
    </form><div id="mw-preview" tabindex="-1" aria-live="polite">${worldReview(d)}</div>`);
}
function worldInput(id,value){
  const d=marketEditor,key=id.slice(3);
  if(!d||!id.startsWith("mw-")||!Object.hasOwn(d.fields,key)||d.fields[key]===value)return;
  d.fields[key]=value;d.dirty=true;d.preview=null;
  const preview=$("#mw-preview");
  if(preview)preview.innerHTML="";
  const match=/^a(\d+)-name$/.exec(key);
  if(match)for(const el of document.querySelectorAll(`[data-market-agent="${match[1]}"]`))el.textContent=value||"Unnamed agent";
}
async function worldEditAction({do:op,entry}){
  const d=marketEditor;
  let focus="#mw-title";
  if(op==="marketEdit"){
    guardMarketDrafts();
    marketEditor=worldDraft(marketSpec);
  }else if(!d)return;
  else if(op==="marketEditClose")marketEditor=null;
  else if(op==="marketEditApply"){
    if(!d.preview||d.base!==marketSpec)throw Error("Preview the current changes before applying.");
    await editMarket(d.preview.spec,true,"world");
    root.focus();
    return;
  }else{
    const f=d.fields;
    if(op==="marketEditAddAgent"&&d.agents.length<12){
      const i=String(d.nextAgent++);
      d.agents.push(i);
      for(const k of ["name","capacity","rush_cents","load"])f["a"+i+"-"+k]="";
      focus="#mw-a"+i+"-name";
    }else if(op==="marketEditDropAgent"&&d.agents.length>2){
      if(entry===f.buyer||d.links.some(i=>[f["r"+i+"-seller"],f["r"+i+"-customer"]].includes(entry)))
        throw Error("Reassign the buyer and any routes involving this agent before removing it.");
      d.agents=d.agents.filter(i=>i!==entry);
      focus='[data-do="marketEditAddAgent"]';
    }else if(op==="marketEditAddRoute"&&d.links.length<48){
      const free=(s,c)=>s!==c&&!d.links.some(j=>f["r"+j+"-seller"]===s&&f["r"+j+"-customer"]===c);
      const customer=[f.buyer,...d.agents].find(c=>d.agents.some(s=>free(s,c)));
      if(customer===undefined)throw Error("Every directed route is already present. Edit a route or add another agent.");
      const i=d.nextLink++,key="r"+i+"-";
      d.links.push(i);
      f[key+"seller"]=d.agents.findLast(s=>free(s,customer));f[key+"customer"]=customer;
      for(const k of ["units","cost_cents","price_cents"])f[key+k]="";
      focus="#mw-"+key+"seller";
    }else if(op==="marketEditDropRoute"){
      d.links=d.links.filter(i=>i!==Number(entry));
      focus='[data-do="marketEditAddRoute"]';
    }else return;
    d.dirty=true;d.preview=null;
  }
  await render();
  if(marketEditor)$(focus)?.focus();
  else root.focus();
}

function marketCSVLine(line,index){
  // Double quotes escape quotes inside a quoted field. IDs and all other cells are single-line.
  let value="",quoted=false,closed=false;
  const cells=[];
  for(let i=0;i<line.length;i++){
    const c=line[i];
    if(quoted){
      if(c!=='"')value+=c;
      else if(line[i+1]==='"'){value+='"';i++}
      else{quoted=false;closed=true}
    }else if(c===","){cells.push(value);value="";closed=false}
    else if(!closed&&c==='"'&&!value)quoted=true;
    else if(closed||c==='"')throw Error("CSV line "+(index+1)+" has a misplaced quote.");
    else value+=c;
  }
  if(quoted)throw Error("CSV line "+(index+1)+" has an unclosed quote.");
  return [...cells,value];
}
function previewWorkloads(text,source,m){
  if(text.length>64000)throw Error("Use at most 64,000 CSV characters.");
  const lines=text.replace(/^\uFEFF/,"").replace(/\r\n?/g,"\n").split("\n");
  if(lines.at(-1)==="")lines.pop();
  if(lines.length<2||lines.length>81)throw Error("Include a header and 1–80 CSV data rows.");
  const columns=marketColumns(m);
  if(!marketEqual(columns,marketCSVLine(lines[0],0)))throw Error("Required column order · "+columns.join(","));
  const scenarios=lines.slice(1).map((line,i)=>{
    const cells=marketCSVLine(line,i+1);
    if(cells.length!==columns.length)throw Error("CSV line "+(i+2)+" needs "+columns.length+" columns.");
    const [id,observed,released]=cells;
    const [weight,...load]=cells.slice(3).map((v,k)=>{
      if(!/^[0-9]+$/.test(v))throw Error("CSV line "+(i+2)+" needs a whole number for "+columns[k+3]+".");
      return Number(v);
    });
    return {id,observed,released,weight,load};
  });
  const evidence=source.trim()||"User-supplied workload CSV. Agents, prices and routes inherited from the applied world.";
  const spec={...m,scenarios,evidence};
  return {base:m,text,source,spec,result:simulateMarket(spec)};
}

function marketCSVPanel(m){
  const header=marketColumns(m).join(","),p=marketPreview;
  const sample=m.scenarios[0];
  const example=[`"${sample.id.replaceAll('"','""')}"`,sample.observed,sample.released,sample.weight,...sample.load].join(",");
  let detail="";
  if(p){
    const rows=p.spec.scenarios,b=p.result.worlds.linked.buyer;
    const loads=m.agents.map((a,i)=>[esc(a.name),num(rows[0].load[i]),num(Math.max(...rows.map(x=>x.load[i])))]);
    const impact=b.gain===0?"Both choices cost the same":(b.gain>0?"Reserving":"Waiting")+" saves "+marketAmount(b.gain);
    detail=`<div class="divide" role="status">
      <h3>Preview · ${rows.length} workload${rows.length===1?"":"s"}</h3>
      <p class="hint">${impact} for ${esc(m.buyer)} on average with all routes. Total weight ${num(rows.reduce((s,x)=>s+x.weight,0))}.</p>
      <p class="note">First row · ${esc(rows[0].id)} · released ${esc(rows[0].released)}</p>
      ${table(["Agent","First load","Peak load"],loads)}
      <p class="note">Applying replaces all ${m.scenarios.length} workloads and the evidence note. Agents, routes, prices and issue time stay the same.</p>
      <p class="note">New evidence · ${esc(p.spec.evidence)}</p>
      <div class="actions divide">${button("Apply workloads","marketApplyCSV","primary")}</div></div>`;
  }
  return panel(`<h2>Import workloads</h2>
    <p class="hint">Paste a CSV with this exact header. Give each agent its load in the order shown.</p>
    <p class="mono note">${esc(header)}</p>
    <p class="note">Use 1–80 rows with unique IDs. Give both times in UTC with seconds and Z. Each release must be at or after observation and no later than ${esc(m.issued)}. Weight 1–100, loads 0–100,000. Use whole numbers without thousands separators.</p>
    <form id="market-csv"><div class="field"><label for="market-rows">Dated workloads · CSV</label>
      <textarea id="market-rows" name="rows" rows="6" required spellcheck="false" placeholder="${esc(header+"\n"+example)}">${esc(marketRows)}</textarea></div>
      <div class="field"><label for="market-source">Evidence note (optional)</label>
      <input id="market-source" name="source" maxlength="400" placeholder="Where did the loads come from?" value="${esc(marketSource)}"></div>
      <div class="actions divide"><button class="primary">Preview CSV</button>${marketDiscard("csv","Clear CSV","marketClearCSV")}</div>
    </form><div id="market-preview" tabindex="-1">${detail}</div>`);
}
const marketAmount=g=>Math.abs(g)>0&&Math.abs(g)<1?"less than $0.01":cashFmt(Math.abs(g));
const marketPack=()=>book?(marketEqual(marketSpec,book.market)?book.briefing:null):marketBrief;
function marketInterview(m,r){
  // A packed interview belongs to one world. Other offline worlds use their own local accounts.
  const pack=marketPack();
  const questions=pack?.questions??[{id:"act",label:"Who saves if the buyer reserves?"},
    {id:"pay",label:"Who pays in the selected workload?"}];
  const current=questions.find(q=>q.id===marketQuestion)??questions[0];
  const i=m.agents.findIndex(a=>a.name===marketPerson);
  let answer;
  if(pack){
    answer=pack.participants.find(a=>a.id===marketPerson).answers[current.id];
  }else if(current.id==="pay"){
    const w=r.branches.linked_wait[marketIndex],b=r.branches.linked_reserve[marketIndex];
    answer={personal:`Net cost is ${cashFmt(w.accounts[i])} if ${m.buyer} waits and ${cashFmt(b.accounts[i])} if it reserves.`,
      joint:`Total cost is ${cashFmt(w.system)} if the buyer waits and ${cashFmt(b.system)} if it reserves.`,
      refs:[w.id,"Linked accounts for the selected workload"]};
  }else{
    const delta=g=>g===0?"costs the same":g>0?"saves "+marketAmount(g):"adds "+marketAmount(g)+" to costs";
    const linked=r.worlds.linked;
    answer={personal:`For ${marketPerson}, reserving ${delta(linked.agents[i])} on average.`,
      joint:`Across all accounts, reserving ${delta(linked.system.gain)} on average. ${m.buyer} decides based on its own cost.`,
      refs:[`All routes · ${m.scenarios.length} weighted workloads`]};
  }
  return panel(`${row("<h2>Ask an agent</h2>",tag("SIMULATED"))}
    <p class="hint">${pack?esc(pack.note):"Calculated from the applied world. No participant was interviewed."}</p>
    <div class="field"><label for="market-person">Agent</label>
      <select id="market-person">${m.agents.map(a=>opt(a.name,a.name,a.name===marketPerson)).join("")}</select></div>
    <div class="field"><label for="market-question">Question</label>
      <select id="market-question">${questions.map(q=>opt(q.id,q.label,q===current)).join("")}</select></div>
    <div class="linkcard divide" aria-live="polite">
      <p><strong>${esc(marketPerson)}</strong> · ${esc(answer.personal)}</p>
      <p><strong>All agents</strong> · ${esc(answer.joint)}</p>
      <p class="note">${answer.refs.map(esc).join(" · ")}</p>
      ${answer.scenario?button("Inspect this workload","marketInspect","text"):""}
    </div>
    ${!book&&!pack?`<p class="note">The local SDK can answer two more questions about the applied world. Drafts stay in this browser.</p>
      ${button("Load full interview","marketInterview")}`:""}`);
}

async function marketSelect(el){
  if(el.id==="market-person"&&marketSpec.agents.some(a=>a.name===el.value))marketPerson=el.value;
  if(el.id==="market-question")marketQuestion=el.value;
  await render();
  $("#"+el.id)?.focus({preventScroll:true});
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
  protectMarketDrafts();
  if(marketEditor)return worldSheet(marketEditor);
  const m=marketSpec,r=marketResult,b=r.worlds.linked.buyer,s=r.worlds.linked.system;
  const a=r.worlds.alone.buyer,price=r.max_slot_cents/100;
  const now=r.branches.linked_wait[marketIndex],then=r.branches.linked_reserve[marketIndex];
  const chosen=m.scenarios.find(v=>v.id===now.id);
  const advantage=g=>g===0?"Equal cost · wait on ties":marketAmount(g)+" lower expected cost";
  const summary=strip(cell("With routes",action(b.action),advantage(b.gain),"teal"),
    cell("Isolated",action(a.action),advantage(a.gain)),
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
    <form id="market-knobs"><div class="field"><label for="buyer">Buyer</label><select id="buyer" name="buyer">${m.agents.map(t=>opt(t.name,t.name,t.name===(marketOrder.buyer??m.buyer))).join("")}</select></div>
    <div class="pair">${field("Block size","block",esc(marketOrder.block??m.block),1,1,100000)}${field("Price · cents","slot_cents",esc(marketOrder.slot_cents??m.slot_cents),1,1,100000)}</div>
    <div class="divide actions"><button class="primary">Recalculate</button>${button("Undo","marketUndo","text")}${marketDiscard("order","Discard settings","marketClearOrder")}</div></form>
    <p class="hint">${m.scenarios.length} shared scenarios · ${r.calls} branch evaluations including link removals · seed ${m.seed}.</p>
    <h3 class="divide">Let every office decide</h3>
    ${m.agents.length<=8?`<p class="hint">Test all ${2**m.agents.length} order combinations on this world. Each office can buy 15% of its own capacity at the current price.</p>${button("Open in agent council","marketCouncil")}`:'<p class="hint">The council supports up to eight agents. This market stays available here.</p>'}`);
  const editor=panel(`<h2>Bring your own world</h2>
    <p class="hint">Load a world or a saved run. Runs are recalculated here and every result must match. Each workload lists one load per agent, in order. Costs are in cents.</p>
    ${marketReplayed?`<p class="linkcard" role="status">Replay matched all results, including trades and account balances. The file supplies the assumptions.</p>`:""}
    <form id="market-spec"><div class="field"><label for="market-json">World or run JSON</label>
      <textarea name="spec" id="market-json" rows="11" spellcheck="false">${esc(marketBuffer??JSON.stringify(m,null,2))}</textarea></div>
      <div class="actions divide"><button class="primary">Apply JSON</button>${button("Load file","marketOpen","text")}${marketDiscard("json","Discard JSON","marketClearJSON")}</div>
      <input hidden id="market-file" type="file" accept=".json,application/json"></form>
    <div class="actions divide">${button("Save world","marketSave")}${button("Save run","marketRun")}</div>
    <p class="note">Downloads include the last valid applied world. Unapplied text is separate.</p>`);
  const evidence=panel(`<h2>Evidence and assumptions</h2>
    <p class="hint">Issued ${esc(m.issued)}. ${esc(m.evidence)}</p>
    <p class="note">Source text is supplied by the world author. Dates are checked for ordering. Costs, rules and outcomes are conditional.</p>`);
  const tools=`<div class="actions">${tag(marketReplayed?"Replay matched":"Local scenario")}${button("Edit world","marketEdit","primary")}${button("Paste CSV","marketPaste")}${button("Open JSON","marketOpen")}</div>`;
  return title("World builder",esc(m.title)+" · "+m.agents.length+" agents · "+m.links.length+" routes",tools)+
    `<div class="layout">${stack(summary,plot,marketInterview(m,r),cash,audit,timeline)}${stack(knobs,marketCSVPanel(m),editor,evidence)}</div>`;
}
const marketUndo=[];
function clearMarketPreview(){
  marketPreview=null;
  const box=$("#market-preview");
  if(box)box.innerHTML="";
}
function marketInput(el){
  if(el.id.startsWith("mw-"))worldInput(el.id,el.value);
  else if(el.id==="market-json"){
    marketBuffer=el.value===JSON.stringify(marketSpec,null,2)?null:el.value;
  }else if(el.id==="market-rows"||el.id==="market-source"){
    if(el.id==="market-rows")marketRows=el.value;
    else marketSource=el.value;
    clearMarketPreview();
  }else if(["buyer","block","slot_cents"].includes(el.id)){
    if(el.value===String(marketSpec[el.id]))delete marketOrder[el.id];
    else marketOrder[el.id]=el.value;
  }
  protectMarketDrafts();
  for(const [kind,dirty] of Object.entries(marketDrafts())){
    const control=$("#market-draft-"+kind);
    if(control)control.hidden=!dirty;
  }
}
function guardMarketDrafts(applying){
  const drafts=marketDrafts();
  if(applying!=="world"&&drafts.world)throw Error("Apply world or choose Cancel edits before changing the world.");
  if(applying!=="json"&&drafts.json)throw Error("Apply JSON or choose Discard JSON before changing the world.");
  if(applying!=="csv"&&drafts.csv)throw Error("Apply workloads or choose Clear CSV before changing the world.");
  if(applying!=="order"&&drafts.order)throw Error("Recalculate or choose Discard settings before changing the world.");
}
async function editMarket(spec,remember=true,applying,recorded){
  guardMarketDrafts(applying);
  const prev=JSON.stringify(marketSpec);
  stageMarket(spec,false,recorded);
  if(remember){marketUndo.push(prev);if(marketUndo.length>24)marketUndo.shift()}
  if(page==="World builder")await render();
}
function importMarket(text,applying){
  if(text.length>1048576)throw Error("Use a saved run of at most 1 MiB.");
  const item=JSON.parse(text);
  if(item&&typeof item==="object"&&(Object.hasOwn(item,"world")||Object.hasOwn(item,"result"))){
    if(Object.keys(item).length!==2||!Object.hasOwn(item,"world")||!Object.hasOwn(item,"result"))
      throw Error("A saved run needs exactly world and result.");
    return editMarket(item.world,true,applying,item.result);
  }
  if(text.length>64000)throw Error("Use a world of at most 64,000 characters.");
  return editMarket(item,true,applying);
}
async function marketLoadFile(file){
  guardMarketDrafts();
  if(file.size>1048576)throw Error("Use a JSON file of at most 1 MiB.");
  const request=++marketRead,guard=paint,text=await file.text();
  if(request===marketRead&&page==="World builder"&&guard===paint)return importMarket(text);
}
async function marketAction(a){
  if(a.do?.startsWith("marketEdit"))return worldEditAction(a);
  if(a.omit!==undefined)return editMarket({...marketSpec,links:marketSpec.links.filter((_,i)=>i!==Number(a.omit))});
  switch(a.do){
    case "marketCouncil":
      guardMarketDrafts();
      return councilFromMarket(marketSpec);
    case "marketReset":return editMarket(JSON.parse(marketExample));
    case "marketUndo":
      guardMarketDrafts();
      if(marketUndo.length)return editMarket(JSON.parse(marketUndo.pop()),false);
      return;
    case "marketOpen":guardMarketDrafts();$("#market-file").click();return;
    case "marketPaste":$("#market-rows").focus();$("#market-rows").scrollIntoView({block:"center"});return;
    case "marketClearOrder":marketOrder={};return render();
    case "marketClearJSON":marketBuffer=null;return render();
    case "marketClearCSV":marketRows="";marketSource="";marketPreview=null;return render();
    case "marketApplyCSV":{
      const p=marketPreview;
      if(!p||p.base!==marketSpec||p.text!==marketRows||p.source!==marketSource)throw Error("Preview the current CSV before applying it.");
      await editMarket(p.spec,true,"csv");
      $("#market-shock")?.focus();
      return;
    }
    case "marketInterview":{
      if(book)return;
      const current=marketSpec,brief=await api("briefing",current);
      if(current!==marketSpec||page!=="World builder")return;
      if(brief.simulated!==true||brief.buyer!==current.buyer||
         !marketEqual(brief.participants?.map(p=>p.id),current.agents.map(a=>a.name)))
        throw Error("Interview participants differ from the applied world.");
      marketBrief=brief;
      return render();
    }
    case "marketInspect":{
      const pack=marketPack();
      if(!pack)return;
      const answer=pack.participants.find(p=>p.id===marketPerson).answers[marketQuestion||pack.questions[0].id];
      const index=marketResult.branches.linked_wait.findIndex(x=>x.id===answer.scenario);
      if(index<0)throw Error("Workload missing from the applied world.");
      marketIndex=index;
      await render();
      $("#market-shock")?.focus();
      return;
    }
    case "marketRun":return download("market-run.json",JSON.stringify({world:marketSpec,result:marketResult}));
    case "marketSave":return download("market.json",JSON.stringify(marketSpec,null,2));
  }
}
async function marketForm(id,values){
  if(id==="market-world"&&marketEditor){
    for(const [key,value] of Object.entries(values))worldInput(key,value);
    marketEditor.preview=worldCandidate(marketEditor);
    await render();
    $("#mw-preview")?.focus();
    return;
  }
  if(id==="market-spec")return importMarket(values.spec,"json");
  if(id==="market-csv"){
    marketRows=values.rows;marketSource=values.source??"";
    clearMarketPreview();
    marketPreview=previewWorkloads(marketRows,marketSource,marketSpec);
    await render();
    $("#market-preview")?.focus();
    return;
  }
  return editMarket({...marketSpec,buyer:values.buyer,block:Number(values.block),slot_cents:Number(values.slot_cents)},true,"order");
}
