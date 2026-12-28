"use strict";
// These are the historical records selected for a disagreement. The total
// number of dates and offices is retained even when the selected set is empty.
let reversalData=null;
const filters={comparison:"local",year:"",state:"",month:"",reveal:false,selected:""};
const compareTitles={local:"No links",older:"2011–15 flows",half:"Half transfers",shuffle:"Shuffled links"};
const caseCode=x=>x.day+"/"+x.state;
function filteredReversals(){
  const a=reversalData,f=filters;
  const dates=a.dates.filter(d=>d.startsWith(f.year)&&d.startsWith(f.month));
  const rows=a.changes.filter(x=>x.comparisons.includes(f.comparison)&&dates.includes(x.day)&&(!f.state||f.state===x.state));
  const selected=rows.find(x=>caseCode(x)===f.selected)||rows[0];
  return {rows,selected,n:dates.length*(f.state?1:a.offices.length)};
}
function byMonth(){
  const a=reversalData,f=filters;
  const months=Array.from({length:24},(_,i)=>(2025+Math.floor(i/12))+"-"+String(i%12+1).padStart(2,"0")).filter(d=>d.startsWith(f.year));
  const tally=months.map(m=>a.changes.filter(x=>x.comparisons.includes(f.comparison)&&x.day.startsWith(m)&&(!f.state||f.state===x.state)).length);
  const height=Math.max(1,...tally);
  const groups=months.length>12?2:1;
  return panel(`${row("<h2>When did choices change?</h2>",button("All months","showMonths","text"))}
     <p class="hint">Select a month to narrow the list. Empty dates during the 2025 publication gap contribute no outcomes.</p>
     ${Array.from({length:groups},(_,i)=>`<div class="months">
       ${months.slice(12*i,12*(i+1)).map((m,j)=>{
          const n=tally[i*12+j],key=m+"-01",chosen=m===f.month,valid=a.dates.some(x=>x.startsWith(m));
          const label=new Date(key+"T12:00:00Z").toLocaleDateString("en-US",{timeZone:"UTC",month:"short"});
          return `<button data-month="${m}" aria-label="${label} ${m.slice(0,4)} · ${valid?n+" changes":"no resolved cases"}" aria-pressed="${chosen}" ${valid?"":"disabled"}>
             <span class="stick"><i style="height:${100*n/height}%"></i></span><b>${valid?n:"—"}</b><small>${label}</small></button>`
       }).join("")}</div><div class="year-label">${months[12*i].slice(0,4)}</div>`).join("")}`);
}
function reversalInfo(x){
  if(!x)return panel("<h2>No disagreements</h2><p>Try a different office, month or network.</p>");
  const k=filters.comparison;
  const offer=caseCode(x);
  const seen=book?!!book.cases[offer]:!cat.updated;
  const reveal=filters.reveal;
  const outcomes=reveal?x.settled:null;
  return panel(`${row("<h2>"+esc(cat.states[x.state])+"</h2>",tag(dateText(x.day)),"wrap")}
    <p>${link(x.origin,"Advance report")} · ${num(x.advance)} filings · week ending ${dateText(x.week)}.</p>
    <p class="hint">${num(x.capacity)} regular slots and a block of ${num(x.block)}. A block pays for itself at ${num(x.threshold)} records.</p>
    ${table(["World","Saving","Pays off"],["network",k].map(m=>[m==="network"?"2016–20":compareTitles[m],usd(x.gains[m]),pct(x.probabilities[m])]))}
    <p>Full transfers favor <strong>${action(x.gains.network>0?"reserve":"wait")}</strong>. The alternative favors <strong>${action(x.gains[k]>0?"reserve":"wait")}</strong>.</p>
    ${outcomes?`<div class="divide"><h3>Scored against ${num(outcomes.actual)} records</h3><p class="hint">${link(x.outcome,dateText(x.resolved))} · conditional saving of ${usd(outcomes.saving_from_switch)} for choosing full transfers over the alternative.</p>
      <p class="note">Brier ${num(outcomes.brier.network,5)} versus ${num(outcomes.brier[k],5)}.</p></div>`:""}
    <div class="actions divide">${seen?`<button class="primary" data-case="${offer}">Replay decision</button>`:""}${button("Save selection","saveSwitch","text")}</div>
    <p class="note">Terminal replay in the reference checkout</p>
    <pre>python3 -m worldbranch report ${x.day} ${x.state}${reveal?" --reveal":""}</pre>`);
}
function reversalView(){
  const f=filters,k=f.comparison,{rows,selected,n}=filteredReversals();
  const selections=panel(`<div class="switch-pickers">
    <div class="field"><label for="compare-network">Compare 2016–20 flows against</label>
      <select id="compare-network">${Object.entries(compareTitles).map(([key,label])=>opt(key,label,k===key)).join("")}</select></div>
    <div class="field"><label for="compare-office">Office</label>
      <select id="compare-office">${opt("","All offices",!f.state)+reversalData.offices.map(s=>opt(s,cat.states[s],f.state===s)).join("")}</select></div>
    <div class="field"><label for="compare-year">Year</label>
      <select id="compare-year">${["","2025","2026"].map(y=>opt(y,y||"Both",y===f.year)).join("")}</select></div>
    <button class="primary" data-do="revealSwitches" aria-pressed="${f.reveal}">${f.reveal?"Hide outcomes":"Show outcomes"}</button></div>`);
  let metrics;
  if(!f.reveal){
    const buy=rows.filter(x=>x.gains.network>0).length;
    metrics=strip(cell("Changed actions",num(rows.length),"Of "+num(n)+" decisions","teal"),
      cell("To reserve",num(buy),"With full transfers"),cell("To wait",num(rows.length-buy),"With full transfers"));
  }else{
    const wins=rows.filter(x=>x.settled.saving_from_switch>0).length;
    const losses=rows.filter(x=>x.settled.saving_from_switch<0).length;
    const sum=rows.reduce((s,x)=>s+x.settled.saving_from_switch,0);
    metrics=strip(cell("Saving per decision",n?usd(sum/n):"—","Across "+num(n)+" eligible cases","teal"),
      cell("Helped",num(wins),"By switching to full"),cell("Hurt",num(losses),num(rows.length-wins-losses)+" tied"));
  }
  const list=panel(`${row("<h2>"+(f.month?esc(f.month)+" · ":"")+rows.length+" changes</h2>",button("Reset filters","resetSwitches","text"),"wrap")}
    <p class="hint">Savings from purchasing a block in each model. ${f.reveal?"The last column compares choices on the later reported count. Positive favors full transfers.":"Select an office and date for evidence and the expected choice."}</p>
    <div class="switch-table">${table(["Office & date","2016–20",compareTitles[k],...(f.reveal?["Full vs other"]:[])],rows.map(x=>[
      `<button class="text" data-choice="${caseCode(x)}" aria-pressed="${x===selected}">${x.state} · ${dateText(x.day)}</button>`,
      usd(x.gains.network),usd(x.gains[k]),...(f.reveal?[usd(x.settled.saving_from_switch)]:[])]))}</div>`);
  return title("Reversals","Published study · 95 resolved dates · assumed contract · selected for disagreement",tag(f.reveal?"Retrospective scores":"Outcomes hidden"))+
    stack(selections,`<div class="layout">${stack(metrics,byMonth(),list)}${stack(reversalInfo(selected),
      panel(`<h2>How to read this</h2><p>Each office keeps the same advance, historical shocks and contract. Only the routing assumption changes.</p><p class="hint">This index contains historical results. Unresolved weeks are excluded. Viewing fewer figures does not blind the underlying files.</p>${go("All experiments","Experiments")}`))}</div>`);
}
async function selectReversal(a){
  if(a.choice)filters.selected=a.choice;
  if(a.month)filters.month=filters.month===a.month?"":a.month;
  if(a.do==="showMonths")filters.month="";
  if(a.do==="revealSwitches")filters.reveal=!filters.reveal;
  if(a.do==="resetSwitches")Object.assign(filters,{year:"",state:"",month:"",selected:"",reveal:false});
  if(a.do==="saveSwitch"){
    const {selected,n}=filteredReversals();
    const {settled,resolved,outcome,...other}=selected;
    download("switch-"+selected.day+"-"+selected.state+".json",JSON.stringify({
      denominator:n,comparator:filters.comparison,case:filters.reveal?selected:other
    },null,2));return;
  }
  await render();
  if(a.choice){
    const active=root.querySelector(".switch-table button[aria-pressed=true]");
    active?.focus({preventScroll:true});
    if(isMobile())root.querySelector(".layout>.stack:nth-child(2)")?.scrollIntoView({block:"start"});
  }
}
