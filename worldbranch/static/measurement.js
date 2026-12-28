// A hypothetical measurement policy for the original issued case.
// Only the hit count is retained. No individual records are accepted or sent.
let auditPrice=5, auditTrail=[];
const auditPlans=new Map();
const auditKey=()=>scope()+"/"+auditPrice;
const auditName=route=>route?route.join(" → "):"No sample";
const auditActions={wait:"Wait",reserve:"Reserve",sample:"Read one more record",impossible:"Outside both models"};

function auditStep(plan){
  const n=auditTrail.length, hits=auditTrail.reduce((a,b)=>a+b,0);
  const decision=plan.policy[n].rule.find(x=>x.from<=hits&&hits<=x.through).action;
  function logLike(rate){
    return (hits?hits*Math.log(rate):0)+(n>hits?(n-hits)*Math.log1p(-rate):0);
  }
  const left=Math.log(plan.prior_selected)+logLike(plan.best.selected_rate);
  const right=Math.log1p(-plan.prior_selected)+logLike(plan.best.other_rate);
  const weight=decision==="impossible"?null:1/(1+Math.exp(right-left));
  return {n,hits,decision,weight};
}
function auditPanel(){
  if(data.id!==first()?.id)return panel(`<h2>Plan an observation</h2><p>Return to the original forecast to compare the cost of finding out which network fits better.</p>${button("Restore original","reset")}`);
  const plan=auditPlans.get(auditKey());
  const controls=[5,25,100].map(price=>`<button data-audit="price" data-price="${price}" aria-pressed="${price===auditPrice}">${usd(price/100)}</button>`).join(" ");
  if(!plan)return "";
  const header=`<h2>Should we pay for evidence?</h2>
    <p>Give 2016–20 flows and ${presets[plan.alternative]} equal prior weight. Without a sample, <b>${action(plan.without_sample).toLowerCase()}</b>. Knowing the network perfectly would be worth ${usd(plan.best_possible)}.</p>
    <p class="kicker">Assumed cost per record</p><div class="row">${controls}</div>`;
  const caveat=`<p class="hint">Hypothetical design. Pick one route, then draw independent excess filings until the rule stops. Each network keeps its expected contract savings. No personal data enter this exercise.</p>
    <button type="button" data-audit="download">Save measurement plan</button>`;
  const b=plan.best,f=plan.best_fixed;
  if(!b)return panel(`${header}<p class="divide">No route justifies this price within the sample cap. Keep the decision above.</p>${caveat}`);
  const {n,hits,decision,weight}=auditStep(plan);
  const step=decision==="sample";
  const labels=plan.policy[n].rule.map(r=>`${r.from}${r.from===r.through?"":"–"+r.through} linked → ${auditActions[r.action].toLowerCase()}`);
  return panel(`${header}
    <p class="divide"><strong>Check ${auditName(b.route)}</strong> · At most ${b.cap} records. Linked rates are ${pct(b.selected_rate,3)} and ${pct(b.other_rate,3)} respectively.</p>
    ${table(["Plan","Records¹","Net value"],[["Stop early",num(b.expected_records,1),usd(b.net_value)],["Best fixed",num(f.records),usd(f.net_value)],["No sample","0",usd(0)]])}
    <small>¹ Expected count before sampling. The best fixed plan ${f.route?"checks "+auditName(f.route):"buys no records"}. Value includes collection costs.</small>
    <div class="divide"><h3>Try hypothetical observations</h3>
    <p aria-live="polite">${num(hits)} linked in ${n} records · ${usd(n*plan.cost_cents/100)} spent. ${weight===null?"":`Updated weight on 2016–20 flows is ${pct(weight,2)}.`} <strong>${auditActions[decision]}.</strong></p>
    ${step?' <button data-audit="hit">Linked</button> <button data-audit="miss">Other</button>':""}
    ${n?' <button data-audit="undo">Undo</button> <button data-audit="clear">Restart</button>':""}
    <p class="note">${labels.join(" · ")}</p></div>${caveat}`);
}
async function runAudit(a){
  const plan=auditPlans.get(auditKey());
  if(!plan||data.id!==plan.forecast_id)return;
  if(a.audit==="download")return download(`measurement-${day}-${office}-${auditPrice}.json`,JSON.stringify(plan,null,2));
  if(a.audit==="price"){auditPrice=Number(a.price);auditTrail=[]}
  else if(a.audit==="clear")auditTrail=[];
  else if(a.audit==="undo")auditTrail.pop();
  else if(plan.best&&auditStep(plan).decision==="sample"&&["hit","miss"].includes(a.audit))auditTrail.push(Number(a.audit==="hit"));
  await render();
  if(page==="Network"){
    const target=a.audit==="price"?`[data-audit="price"][data-price="${auditPrice}"]`:`[data-audit="${a.audit}"]`;
    ($(target)||$('[data-audit="undo"]')||$('[data-audit="hit"]'))?.focus({preventScroll:true});
  }
}
