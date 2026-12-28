"use strict";
// Presentation for exact conditional risks and the four paired simulation traces.
// The same result schema comes from a local request or an exported casebook.
let pairRun=null, pairIndex=0, pairRequest=0;
const policyLabel=p=>({protect:"Protect",leave:"Leave",impossible:"Impossible"})[p];

function dependencePlot(r){
  const w=isMobile()?328:570, h=213, left=58, right=w-22;
  const [lo,hi]=r.feasible, [min,max]=r.gain_range;
  const span=Math.max(1e-5,Math.abs(min),Math.abs(max))*1.15;
  const X=q=>hi===lo?(left+right)/2:left+(right-left)*(q-lo)/(hi-lo);
  const Y=g=>92-70*g/span;
  if(hi===lo)return `<p class="hint">The two marginal rates permit a single joint rate of ${pct(lo,2)}.</p>`;
  let art="";
  for(const v of [-span,0,span]){
    art+=l(left,Y(v),right,Y(v),v?'class="grid"':'stroke="#536264" stroke-width="1"');
    art+=txt(left-8,Y(v)+4,signed(v,3),"end");
  }
  for(let k=0;k<=4;k++){
    const p=lo+(hi-lo)*k/4;
    art+=txt(X(p),181,pct(p,1));
  }
  art+=txt((left+right)/2,207,"Probability of both errors");
  if(r.switch!==null){
    const x=X(r.switch), leftward=x>(left+right)/2;
    art+=l(x,20,x,166,'stroke="#536264" stroke-dasharray="4 3"');
    art+=txt(x+(leftward?-6:6),12,"Break-even "+pct(r.switch,2),leftward?"end":"start","label");
  }
  art+=l(left,Y(r.endpoints[0].gain),right,Y(r.endpoints[1].gain),'stroke="#126a79" stroke-width="2.7"');
  for(const [k,radius,color] of [["independent",7,"#126a79"],["alternative",5,"#946000"]]){
    const m=r.worlds[k];
    art+=`<circle cx="${X(m.joint)}" cy="${Y(m.gain)}" r="${radius}" fill="${color}" stroke="white" stroke-width="1.8"/>`;
  }
  return svg(w,h,`Expected saving from protection ranges from ${num(min,4)} to ${num(max,4)}. Positive favors protection.`,art);
}

function noiseControls(r){
  const c=r.program;
  if(book)return panel(`<h2>Choose a circuit</h2>
    <div class="field"><label for="noise-case">Experiment</label>
    <select id="noise-case">${book.noise.map((t,i)=>opt(i,t.name,i===pairIndex)).join("")}</select></div>
    <p>Each wire has a ${pct(c.first)} error rate. Protection costs ${num(c.fee,2)} units. A failed read costs one.</p>
    <p class="hint">Try removing the decoder. Run the local studio to change the actual gates, probabilities, seed and number of trials.</p>`);

  const {qubits,prepare,decode,wires,errors,target}=c;
  const circuit={qubits,prepare,decode,wires,errors,target};
  return panel(`<h2>Edit the two worlds</h2>
    <form id="noise-edit">
      <div class="pair">${field("Error A rate","first",c.first,"any",0,1)}${field("Error B rate","second",c.second,"any",0,1)}</div>
      <div class="pair">${field("Both together","joint",c.joint,"any",0,1)}${field("Protection fee","fee",c.fee,"any",0,1)}</div>
      <p id="noise-range" class="hint" role="status">Use a joint rate from ${num(r.feasible[0],4)} to ${num(r.feasible[1],4)}. The independent case is calculated automatically.</p>
      <details>
        <summary>Gate sequence and trial settings</summary>
        <div class="field"><label for="channel">Circuit JSON</label>
          <textarea id="channel" rows="10" name="channel" spellcheck="false">${esc(JSON.stringify(circuit,null,1))}</textarea></div>
        <p class="note">Wire 0 is the rightmost bit. Choose any two distinct wires and two Pauli letters x, y or z. Angles are in radians. Use an empty decode list for a direct read.</p>
        <div class="pair">${field("Trials","draws",c.draws,1,2,1024)}${field("Seed","seed",c.seed,1,0,4294967295)}</div>
        <div class="pair">${field("Probe size","samples",c.samples,1,1,1000)}${field("Prior on independence","prior",c.prior,"any",0,1)}</div>
      </details>
      <div class="controls divide"><button class="primary">Compare worlds</button>${button("Reset","resetNoise","text")}</div>
    </form>`);
}

function pairExperiment(){
  const r=pairRun,c=r.program,p=r.probe;
  const base=r.worlds.independent,other=r.worlds.alternative;
  const summary=strip(cell("Independent",policyLabel(base.action),signed(base.gain,4)+" gain","teal"),
                      cell("Alternative",policyLabel(other.action),signed(other.gain,4)+" gain","gold"),
                      cell("Break-even",r.switch===null?"None":pct(r.switch,2),"Joint error rate"));
  const protection=panel(`<h2>When does protection pay?</h2>
    <p class="hint">A missed target costs one unit. Pay ${num(c.fee,3)} to suppress error A perfectly, or leave both wires alone. The two worlds keep each error rate fixed. Only their frequency of occurring together changes.</p>
    ${legend(["Independent · "+pct(base.joint,2)],["Alternative · "+pct(other.joint,2),"alt"])}
    <figure class="chart">${dependencePlot(r)}</figure>
    <div class="divide"><p>Positive savings favor protection. ${r.invariant?"Every feasible joint rate gives the same action.":"The individual rates alone cannot settle this decision."}</p>
    <p class="note">The least worst-case regret among fixed actions comes from ${r.minimax==="protect"?"protecting":"leaving the circuit alone"}. Its largest loss against the better choice is ${num(r.max_regret[r.minimax],4)} units.</p></div>`);
  const risks=panel(`<h2>Where the difference comes from</h2>
    <p class="hint">A is ${esc(c.errors[0].toUpperCase())} on wire ${c.wires[0]}. B is ${esc(c.errors[1].toUpperCase())} on wire ${c.wires[1]}. The last two columns show the chance of missing ${esc(c.target)} when each pattern occurs.</p>
    ${table(["Errors","Independent","Alternative","Leave","Protect"],["Neither","B only","A only","Both"].map((v,i)=>[v,pct(base.weights[i],2),pct(other.weights[i],2),pct(r.checkpoint.risk.leave[i],2),pct(r.checkpoint.risk.protect[i],2)]))}
    <p class="hint">${r.slope===0?"The expected saving is constant as the joint rate changes.":`Each extra percentage point of joint errors changes expected savings by ${signed(r.slope/100,4)}.`}</p>`);
  const measurement=panel(`<h2>What would distinguish them?</h2>
    <p>With no protection, the two worlds predict failure rates of <b>${pct(base.risk.leave,2)}</b> and <b>${pct(other.risk.leave,2)}</b>.</p>
    ${p.distinct?`<p class="hint">Suppose ${num(p.records)} independent calibration trials precede one decision. Give independence ${pct(c.prior,1)} prior weight. Count misses of ${esc(c.target)}.</p>
      ${table(["Misses","Choose"],p.rule.map(v=>[v.from===v.through?v.from:v.from+"–"+v.through,policyLabel(v.action)]))}
      <p class="note">Gross information value ${num(p.gross_value,5)} loss units. Assume the same channel within each world throughout calibration and use.</p>`:
      `<p class="hint">${Math.abs(base.joint-other.joint)<1e-12?"The selected worlds have the same joint rate.":"This readout cannot distinguish these worlds. Choose another decoder or measure the joint errors separately."}</p>`}`);
  const runs=panel(`${row("<h2>Check against simulated trials</h2>",button("Download run","noiseFile","text"),"wrap")}
    ${table(["World","Exact gain","Paired mean","Std. error"],[base,other].map((v,i)=>[i?"Alternative":"Independent",signed(v.gain,4),signed(v.simulated_gain,4),num(v.paired_se,4)]))}
    <p class="note">${num(c.draws)} trials per branch · seed ${c.seed}. Both actions share errors and the readout draw. The standard error measures finite trial noise. Exact means determine the recommendation.</p>`);
  const gates=panel(`${row("<h2>Circuit</h2>",button("Save program","noiseProgram","text"))}
    <p class="hint">${c.qubits} qubits · read ${esc(c.target)} · conditional simulation on a classical CPU. No hardware calibration.</p>
    <div class="mono program-path">${esc(c.prepare.map(g=>g.join(" ")).join(" → ")||"|0⟩")}<br><b>${esc(c.errors.toUpperCase())}</b> error sites<br>${esc(c.decode.map(g=>g.join(" ")).join(" → ")||"No decoder")} → read</div>
    <p class="note">State ${r.prepared_id.slice(0,12)} · program ${r.program_id.slice(0,12)}</p>
    ${go("Try phase correction","Circuit lab")}`);
  return title("Paired errors","Same marginal rates · different joint noise",tag(r.reversal?"Decision reverses":"Same action"))+
    `<div class="layout">${stack(summary,protection,risks,runs)}${stack(noiseControls(r),measurement,gates)}</div>`;
}

async function runNoise(settings){
  const request=++pairRequest;
  const result=await api("noise",settings);
  if(request!==pairRequest)return;
  pairRun=result;
  await render();
}

function editNoise(values){
  const circuit=JSON.parse(values.channel);
  if(!circuit||typeof circuit!=="object"||Array.isArray(circuit))throw Error("Use a circuit object.");
  const keys=["qubits","prepare","decode","wires","errors","target"];
  if(Object.keys(circuit).length!==keys.length||!keys.every(k=>Object.hasOwn(circuit,k)))throw Error("Supply qubits, prepare, decode, wires, errors and target.");
  delete values.channel;
  return runNoise({...circuit,...Object.fromEntries(Object.entries(values).map(([k,v])=>[k,Number(v)]))});
}
function showRange(){
  const a=+$("#first").value,b=+$("#second").value;
  $("#noise-range").textContent=`Choose a joint rate from ${num(Math.max(0,a+b-1),4)} to ${num(Math.min(a,b),4)}. Independence gives ${num(a*b,4)}.`;
}
