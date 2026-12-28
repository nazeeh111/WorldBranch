"use strict";
// The timeline follows one matched draw. The recommendation uses every
// continuation of the day-two checkpoint, valued by the SDK.
let stockroomResult=null, stockroomDay=4, stockroomBranch="late_reroute", stockroomAxis="policy", stockroomRequest=0;
const stockMoney=c=>c!==0&&Math.abs(c)<.5?num(c,5)+"¢":usd(c/100);
const stockKits=n=>n+(n===1?" kit":" kits");
const stockTotal=o=>o.account_cents.Bay+o.account_cents.Hill;
const stockOrders=r=>r.prefix.concat(r.branches.keep.events);
const stockStyle=`<style>
  #stock-summary,#stock-settings,#stock-inspect{scroll-margin-top:64px}
  #stock-summary .value{white-space:normal;overflow-wrap:anywhere}
  .stock-fork{display:grid;grid-template-columns:minmax(0,1fr) clamp(108px,27%,156px);gap:8px;margin:14px 0}
  .stock-days{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:2px}
  .stock-days button,.stock-paths button{display:flex;flex-direction:column;gap:2px;padding:4px 1px;font-size:13px;line-height:1.3}
  .stock-days button{min-height:48px;border-color:transparent}
  .stock-days button[aria-pressed=true],.stock-paths button[aria-pressed=true]{border-color:var(--teal);background:var(--tint);color:var(--ink)}
  .stock-paths button[aria-pressed=true] small{color:var(--ink)}
  .stock-paths{display:grid;grid-auto-rows:56px}
  .stock-paths button{width:100%;margin:2px 0}
  .stock-track{position:relative;border-radius:6px;overflow:hidden;background:var(--raised)}
  .stock-track svg{position:absolute;inset:0;width:100%;height:100%}
  .stock-lock{position:absolute;left:30%;top:50%;width:14px;height:14px;transform:translate(-50%,-50%) rotate(45deg);background:var(--ink);border:2px solid white}
  .stock-focus{position:absolute;top:0;height:100%;width:20%;background:#dbecee}
  .stock-cost{align-self:center;justify-self:center;text-align:center}
  #stock-inspect details,#stock-settings details{margin-top:12px}
  #stock-inspect summary,#stock-settings summary{cursor:pointer;color:var(--ink);font-weight:500}
  #stock-inspect .scroller{margin-top:8px}
  #stock-inspect td,#stock-inspect th{padding-block:7px}
  #stock-settings .pair{grid-template-columns:repeat(2,minmax(0,1fr))}
  .stock-axis{margin-top:12px}
  .stock-axis button[aria-pressed=true]{background:var(--tint);border-color:var(--teal)}
  .stock-sensitivity .plot{max-width:340px;margin:auto}
  @media(min-width:881px){button[data-stock=settings]{display:none}}
  @media(max-width:600px){
    .stock-fork{grid-template-columns:minmax(0,1fr) 98px;gap:6px}
    .stock-days button,.stock-days small,.stock-paths small{font-size:11px}
    .stock-days .stock-word{display:none}
    .stock-days b{font-size:14px}
    .stock-axis button,#stock-settings button,#stock-settings select,#stock-settings input{min-height:40px}
    #stock-inspect td,#stock-inspect th{font-size:12px;padding-inline:4px}
    #stock-summary .value{font-size:21px}
  }
</style>`;

function stockControl(text,command,value,pressed){
  return `<button type="button" data-stock="${command}" data-stock-value="${value}" aria-pressed="${pressed}">${text}</button>`;
}

function stockFork(r){
  const sent=r.branches.reroute.events[0].observation.moved;
  // Collapse identical policies if nothing moves. The two delivery dates
  // still create distinct histories when Hill's truck would arrive.
  const keys=sent?["keep","late_keep","reroute","late_reroute"]:["keep","late_keep"];
  const active=sent?stockroomBranch:stockroomBranch.replace("reroute","keep");
  const h=keys.length*56, mid=h/2;
  const line=(d,ink,width,dashed=false)=>`<path d="${d}" fill="none" stroke="${ink}" stroke-width="${width}"
    stroke-linecap="round" vector-effect="non-scaling-stroke" ${dashed?'stroke-dasharray="5 5"':""}/>`;
  const dot=(x,y,ink)=>line(`M${x} ${y}h0.01`,ink,9);
  const curve=(x,y,z)=>`M${x} ${y}c50 0 50 ${z-y} 100 ${z-y}`;
  let diagram=line(`M50 ${mid}H150`,"#536264",3)+dot(50,mid,"#536264");
  const buttons=keys.map((key,i)=>{
    const b=r.branches[key], chosen=active===key;
    const hue=b.reroute?"#926004":"#126a79", ink=sent?hue:"#536264";
    const y=28+i*56, split=sent?(b.reroute?168:56):mid;
    if(b.hill_day===4){
      diagram+=line(curve(150,mid,split),ink,3)+dot(250,split,ink);
    }
    diagram+=line(curve(250,split,y)+"H495",ink,chosen?4:2,b.hill_day===5);
    diagram+=dot(350,y,ink)+dot(450,y,ink);
    const name=sent?(b.reroute?"Send":"Keep")+" · day "+b.hill_day:"Truck day "+b.hill_day;
    return stockControl(`<small class="${b.reroute?"gold":"teal"}">${name}</small><b>${stockMoney(b.cost_cents)}</b>`,"branch",key,chosen);
  }).join("");
  const days=stockOrders(r).map(({tick,observation:o})=>{
    const title=`Day ${tick}. Bay orders ${o.orders.Bay}, Hill orders ${o.orders.Hill}.`;
    return `<button type="button" data-stock="day" data-stock-value="${tick}" aria-pressed="${stockroomDay===tick}" aria-label="${title}">
      <b><span class="stock-word">Day </span>${tick}</b><small>${o.orders.Bay}/${o.orders.Hill}</small></button>`;
  }).join("");
  const note=sent?`The paths split on day ${r.first_divergence.reroute} when Hill sends ${stockKits(sent)} to Bay.`:
    "No kits move, so both policies follow the same path for each delivery date.";
  return `<figure class="chart">
    <figcaption>Daily orders at Bay / Hill are identical across paths. Pick a day and a final bill.</figcaption>
    <div class="stock-fork">
      <div class="stock-days" role="group" aria-label="Day and matched orders">${days}</div>
      <small class="stock-cost">Hill delivery<br><b>Five-day bill</b></small>
      <div class="stock-track" aria-hidden="true">
        <span class="stock-focus" style="left:${(stockroomDay-1)*20}%"></span>
        <svg viewBox="0 0 500 ${h}" preserveAspectRatio="none">${diagram}</svg><i class="stock-lock"></i>
      </div>
      <div class="stock-paths" role="group" aria-label="Policy, Hill delivery and five-day cost">${buttons}</div>
    </div>
    <figcaption>${note} A delayed truck first changes inventory on day ${r.first_divergence.late_keep}. Dashed lines show the delay.</figcaption>
  </figure>`;
}

function stockPair(r){
  const focus=r.branches[stockroomBranch], policy=stockroomAxis==="policy";
  const prefix=focus.hill_day===5?"late_":"", rule=focus.reroute?"reroute":"keep";
  const keys=policy?[prefix+"keep",prefix+"reroute"]:[rule,"late_"+rule];
  const [a,b]=keys.map(k=>r.branches[k].events);
  const first=a.find((e,i)=>e.state_id!==b[i].state_id)?.tick;
  const labels=(policy?["Keep","Send"]:["On time","Late"]).map((text,i)=>
    keys[i]===stockroomBranch?`<b class="teal">${text}</b>`:text);
  const [x,y]=[a,b].map(events=>r.prefix.concat(events)[stockroomDay-1].observation);
  const held=policy?`Hill receives its truck on day ${focus.hill_day}.`:
    focus.events[0].observation.moved?`Hill sends ${stockKits(focus.events[0].observation.moved)} on day 3.`:"Hill keeps its spare kits.";
  const diff=stockTotal(y)-stockTotal(x);
  const effect=diff===0?"The combined bills are equal so far.":
    `${policy?"Sending":"A delay"} ${diff>0?"adds":"saves"} <b>${stockMoney(Math.abs(diff))}</b> by the end of day ${stockroomDay}.`;
  const rows=[
    ["Sent to Bay",x.moved,y.moved],
    ["Hill received",x.arrivals.Hill,y.arrivals.Hill],
    ["Bay rush kits",x.rush.Bay,y.rush.Bay],
    ["Hill rush kits",x.rush.Hill,y.rush.Hill],
    ["Bay stock",x.stock.Bay,y.stock.Bay],
    ["Hill stock",x.stock.Hill,y.stock.Hill],
    ["Bill so far",stockMoney(stockTotal(x)),stockMoney(stockTotal(y))]
  ].map(([name,v,w])=>[name,v,v===w?w:`<b>${w}</b>`]);
  const detail=["Bay","Hill"].flatMap(store=>[
    [store+" received",x.arrivals[store],y.arrivals[store]],
    [store+" in transit",x.truck[store],y.truck[store]],
    [store+" account",stockMoney(x.account_cents[store]),stockMoney(y.account_cents[store])]
  ]);
  const next=(label,n)=>`<button type="button" data-stock="step" data-stock-value="${n}"
    aria-label="${label} day" ${stockroomDay+n<1||stockroomDay+n>5?"disabled":""}>${label}</button>`;
  return `<div class="divide">
    ${row(`<h3>Day ${stockroomDay} of 5</h3>`,`<div class="actions">${next("Previous",-1)}${next("Next",1)}</div>`,"wrap")}
    <div class="actions stock-axis" role="group" aria-label="Compare one change at a time">
      ${stockControl("Keep vs send","axis","policy",policy)}${stockControl("Truck timing","axis","delivery",!policy)}</div>
    <p class="hint" role="status">${held} ${first?`These paths first differ on day ${first}.`:"These paths coincide."} ${effect}</p>
    ${table(["End of day "+stockroomDay,...labels],rows)}
    <details id="stock-ledger"><summary>Truck loads and store accounts</summary>
      ${table(["Kits or bill",...labels],detail)}
      <p class="note">The depot has ${x.depot} kits left. Bay pays Hill ${stockMoney(r.params.transfer_cents)} per kit sent. This debit and credit cancel in the combined bill.</p>
    </details>
  </div>`;
}

function stockPlot(r){
  const p=r.params,v=r.value,a=v.on_time.gain_cents,b=v.late.gain_cents;
  const span=Math.max(1,Math.abs(a),Math.abs(b));
  const X=q=>22+2.42*q, Y=g=>75-48*g/span;
  let plot=l(22,75,264,75,'stroke="#75888b" stroke-width="1"')+txt(17,79,"0","end");
  for(const q of [0,25,50,75,100])plot+=txt(X(q),163,q+"%");
  if(v.break_even_percent!==null){
    const x=X(v.break_even_percent);
    plot+=l(x,21,x,131,'stroke="#536264" stroke-dasharray="4 3"');
  }
  plot+=l(X(0),Y(a),X(100),Y(b),'stroke="#126a79" stroke-width="2.8"');
  for(const [q,g] of [[0,a],[100,b]])plot+=txt(X(q),Y(g)+(q&&a>b?19:-10),stockMoney(g),q?"end":"start","label");
  plot+=`<circle cx="${X(p.delay_percent)}" cy="${Y(v.gain_cents)}" r="6" stroke="white" stroke-width="2" fill="#926004"/>`;
  return svg(286,174,`Expected rerouting savings at 0% and 100% delay are ${stockMoney(a)} and ${stockMoney(b)}. At ${p.delay_percent}% the saving is ${stockMoney(v.gain_cents)}.`,plot);
}

function stockValuation(r){
  const v=r.value,fee=v.dispatch_break_even_cents,cut=v.break_even_percent;
  const tie=cut===null?(v.on_time.gain_cents===0&&v.late.gain_cents===0?"The policies tie at every delay probability.":"No delay probability makes the bills equal."):
    `The policies tie at about ${num(cut,2)}% delay risk.`;
  const feeText=fee===null?(r.params.limit===0?"No shipment means no dispatch fee.":"No nonnegative dispatch fee makes the bills equal."):
    `At ${r.params.delay_percent}% delay risk, a fixed dispatch fee of about <b>${stockMoney(fee)}</b> makes the policies tie.`;
  return panel(`<h2>What changes the choice?</h2>
    <p class="hint">Expected saving from sending kits, by probability of a late Hill delivery. Positive favors sending. Ties keep stock at Hill.</p>
    <figure class="chart">${stockPlot(r)}<figcaption>Gold marks the assumed delay risk of ${r.params.delay_percent}%. ${tie}</figcaption></figure>
    ${table(["Hill truck","Keep","Send"],[["Day 4",v.on_time],["Day 5",v.late],["Expected",v]].map(([s,q])=>[s,stockMoney(q.keep_cents),stockMoney(q.reroute_cents)]))}
    <p class="hint">${feeText}</p>
    <p class="note">These averages cover all ${num(v.paths)} possible remaining order sequences from day 2. The timeline shows one of them.</p>`,"stock-sensitivity");
}

function stockControls(r){
  const p=r.params;
  if(book){
    const base=book.stockroom[0].params;
    const choices=book.stockroom.map((entry,i)=>{
      const q=entry.params;
      const label=i===0?"Original prices and orders":q.delay_percent!==base.delay_percent?`${q.delay_percent}% delay risk`:
        q.limit!==base.limit?`Transfer cap · ${q.limit} kits`:q.hill_rush_cents!==base.hill_rush_cents?`Hill rush · ${stockMoney(q.hill_rush_cents)} per kit`:
        `Order sample · trial ${q.trial}`;
      return opt(i,label,r===entry);
    });
    return panel(`<h2>Change assumptions</h2><div class="field"><label for="stock-case">Saved experiment</label>
      <select id="stock-case">${choices.join("")}</select></div>
      <p class="hint">Use the local studio to set your own prices, transfer cap and delay probability.</p>`);
  }
  const price=(label,key)=>field(label,"stock-"+key,p[key+"_cents"]/100,.01,0,10000);
  return panel(`<h2>Change assumptions</h2>
    <form id="stock-edit">
      <div class="pair">${field("Delay risk (%)","stock-delay_percent",p.delay_percent,1,0,100)}${field("Kit cap (0–6)","stock-limit",p.limit,1,0,6)}</div>
      <div class="pair">${price("Bay rush ($/kit)","bay_rush")}${price("Hill rush ($/kit)","hill_rush")}</div>
      <div class="pair">${price("Dispatch ($)","dispatch")}${price("Courier ($/kit)","per_kit")}</div>
      <details><summary>Store payment and order sample</summary>
        ${price("Bay pays Hill ($/kit)","transfer")}
        <div class="pair">${field("Seed","stock-seed",p.seed,1,0,4294967295)}${field("Trial","stock-trial",p.trial,1,0,4294967295)}</div>
        <p class="hint">Changing the order sample can change the day 2 checkpoint. Prices and delay risk leave those orders intact.</p>
      </details>
      <div class="actions divide"><button class="primary" type="submit" id="stock-apply">Compare paths</button>
        <button type="button" class="text" data-stock="reset">Reset</button></div>
      <p class="hint" id="stock-progress" role="status">Delay risk is a hypothetical probability. It weights the two delivery dates.</p>
    </form>`);
}

function stockroomView(){
  const r=stockroomResult,v=r.value,p=r.params,s=r.checkpoint.state.stock;
  const head=title("Stockroom","Should Hill send spare meal kits to Bay before its own rush? All orders and prices are hypothetical.",
    `<div class="actions"><button type="button" data-stock="settings">Assumptions</button><button type="button" data-stock="save">Save run</button></div>`);
  const summary=strip(cell("Day 2 choice",v.decision==="reroute"?"Send":"Keep",`${p.delay_percent}% assumed delay risk`),
    cell("Expected saving",stockMoney(v.gain_cents),"From sending kits",v.gain_cents<0?"gold":"teal"),
    cell("Delay break-even",v.break_even_percent===null?"—":num(v.break_even_percent,2)+"%","Equal expected bills"));
  const trace=panel(`<h2>From the day 2 checkpoint</h2>
    <p>Every path starts day 3 with <b>${stockKits(s.Bay)} at Bay</b> and <b>${s.Hill} at Hill</b>. Hill fills local orders first. ${p.limit?`It can then send up to ${stockKits(p.limit)} to cover Bay’s shortage.`:"The cap prevents transfers."}</p>
    <div id="stock-inspect">${stockFork(r)}${stockPair(r)}</div>`);
  const terms=panel(`<h2>Hypothetical orders and prices</h2>
    <p>Each store independently draws a whole number of orders each day. All values in the stated ranges are equally likely. Hill’s delivery date is independent of orders.</p>
    ${table(["Day","Bay range","Hill range","Bay / Hill draw"],stockOrders(r).map(({tick,observation:o})=>[
      tick,...["Bay","Hill"].map(k=>r.order_ranges[k][tick-1].join("–")),o.orders.Bay+" / "+o.orders.Hill]))}
    <p class="hint">The depot ships 8 kits to Bay and 16 to Hill after day 3. Bay receives its load before day 4 orders. Hill receives its load before orders on day 4 or day 5.</p>
    <p class="hint">Rush kits cost ${stockMoney(p.bay_rush_cents)} at Bay and ${stockMoney(p.hill_rush_cents)} at Hill. A shipment costs ${stockMoney(p.dispatch_cents)} plus ${stockMoney(p.per_kit_cents)} per kit. Opening stock and regular trucks are prepaid. Leftovers expire without credit.</p>
    <p class="note">Seed ${p.seed} · trial ${p.trial} · ${r.calls} matched simulation steps · ${r.saved_calls} steps saved by sharing days 1 and 2</p>
    <p class="note mono">Checkpoint ${esc(r.checkpoint.id.slice(0,12))}</p>`);
  return stockStyle+head+`<div class="layout">
    ${stack(`<div id="stock-summary" tabindex="-1">${summary}</div>`,trace,terms)}
    ${stack(`<div id="stock-settings">${stockControls(r)}</div>`,stockValuation(r))}</div>`;
}

async function stockroomClick(a){
  const {stock,stockValue:v}=a;
  if(stock==="save")return download("stockroom.json",stockroomResult.file||JSON.stringify(stockroomResult,null,2));
  if(stock==="settings"){
    $("#stock-settings").scrollIntoView({block:"start"});
    $(book?"#stock-case":"#stock-delay_percent").focus({preventScroll:true});return;
  }
  if(stock==="reset")return stockroomSubmit({});
  if(stock==="day")stockroomDay=+v;
  else if(stock==="step")stockroomDay=Math.max(1,Math.min(5,stockroomDay+Number(v)));
  else if(stock==="branch")stockroomBranch=v;
  else if(stock==="axis")stockroomAxis=v;
  else return;
  // Keep the model form mounted, including any prices still being edited.
  const opened=$("#stock-ledger").open;
  $("#stock-inspect").innerHTML=stockFork(stockroomResult)+stockPair(stockroomResult);
  $("#stock-ledger").open=opened;
  const pressed=`[data-stock="${stock}"][data-stock-value="${v}"]:not(:disabled)`;
  ($(pressed)||$(`[data-stock="day"][data-stock-value="${stockroomDay}"]`))?.focus({preventScroll:true});
}
async function stockroomChange(el){
  if(el.id==="stock-case"){
    stockroomResult=book.stockroom[+el.value];
    await render();
    stockFocus();
  }else if(!book){
    ++stockroomRequest;
    $("#stock-progress").textContent="Compare paths to apply these changes.";
  }
}
function stockFocus(){
  const top=$("#stock-summary");
  (window.innerWidth<=880?top:$(book?"#stock-case":"#stock-apply"))?.focus({preventScroll:true});
  top?.scrollIntoView({block:"nearest"});
}
async function stockroomSubmit(values){
  if(book)return;
  const params={};
  for(const [key,text] of Object.entries(values)){
    const name=key.replace(/^stock-/,""),amount=Number(text);
    if(Object.hasOwn(stockroomResult.params,name+"_cents"))params[name+"_cents"]=Math.round(amount*100);
    else params[name]=amount;
  }
  const ticket=++stockroomRequest, form=$("#stock-edit"), current=page;
  const stale=()=>ticket!==stockroomRequest||current!==page||form!==$("#stock-edit");
  $("#stock-progress").textContent="Comparing both policies and delivery dates…";
  let fresh;
  try{fresh=await api("stockroom",params)}
  catch(e){
    if(stale())return;
    $("#stock-progress").textContent="The previous run is still shown.";
    throw e;
  }
  if(stale())return;
  stockroomResult=fresh;
  if(!Object.keys(params).length){stockroomDay=4;stockroomAxis="policy";stockroomBranch="late_reroute"}
  await render();
  stockFocus();
}
