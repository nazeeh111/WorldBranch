"use strict";
// Both branches and both integration grids come from the SDK. Moving through
// a run only inspects its saved frames, even in the offline casebook.
let spinResult=null, spinFrame=null, spinSite=1, spinBranch="flip", spinRequest=0;
const spinGraphs={chain:"Open chain",ring:"Ring",off:"No links"};
const spinColor={leave:"#126a79",flip:"#926004"};
const spinP=z=>Math.max(0,Math.min(1,(1+z)/2));
const spinZero=x=>Math.abs(x)<1e-12?0:x;
const spinValue=x=>x===0?"0":Math.abs(x)<.001?x.toExponential(2):num(x,4);
const spinTime=x=>String(+x.toPrecision(4));
const spinPoints=x=>Math.abs(x)<.00005?spinValue(100*spinZero(x)):signed(100*x,2);

const spinStyle=`<style>
  .spin-switch{display:flex;gap:4px;padding:3px;border-radius:8px;background:var(--raised)}
  .spin-switch button{background:transparent;border:1px solid transparent;min-width:66px}
  .spin-switch button[aria-pressed=true]{background:white;border-color:var(--border);font-weight:600}
  #spin-map{position:relative;max-width:640px;height:262px;margin:14px auto;background:var(--raised);border-radius:7px}
  #spin-map.spin-small{height:128px}
  #spin-map>svg,.spin-site svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
  #spin-map .spin-site{position:absolute;transform:translate(-50%,-50%);width:58px;height:58px;min-height:0;padding:0;flex-direction:column;gap:0;line-height:1.1;border:0;border-radius:50%;background:white}
  .spin-site b{font-size:17px}
  .spin-site small{font-size:12px}
  #spin-map .spin-site[aria-pressed=true]{box-shadow:0 0 0 2px white,0 0 0 4px var(--ink)}
  #spin-map .spin-site:focus-visible{outline-offset:6px}
  #spin-map .spin-site:hover{background:var(--tint)}
  .spin-scale{display:flex;align-items:center;gap:12px;margin-top:8px}
  .spin-scale button{flex:none}
  #spin-frame{min-height:32px}
  #spin-data summary{cursor:pointer;font-weight:500;color:var(--ink)}
  #spin-data .scroller{margin-top:8px}
  #spin-data th,#spin-data td{padding-block:7px}
  .spin-keys i.muted{background:#73878b}
  .spin-keys i.dark{background:var(--ink)}
  .spin-keys i.negative{background:none;border-top:3px dashed var(--warn)}
  #spin-history .plot{max-width:720px;margin:auto}
  #spin-settings .field input,#spin-settings .field select{min-width:0}
  #spin-settings .pair{grid-template-columns:repeat(2,minmax(0,1fr))}
  #spin-settings,.spin-summary{scroll-margin-top:68px}
  .spin-summary .warning{margin-top:8px}
  @media(min-width:881px){button[data-spin=settings]{display:none}}
  @media(max-width:600px){
    #spin-map .spin-site{width:48px;height:48px}
    #spin-map .spin-site b{font-size:14px}
    #spin-map .spin-site small{font-size:11px}
    .spin-switch button,.spin-scale button,#spin-settings button,#spin-settings select,#spin-settings input{min-height:40px}
    #spin-frame{min-height:40px}
    #spin-history .plot{max-height:400px}
  }
</style>`;

function spinMap(r,frame){
  const n=r.parameters.sites, values=frame.connected[spinSite];
  // HTML buttons keep native focus and touch targets while the SVG stretches
  // to fit the available space. Sites 0 and 1 always share the upper edge.
  const positions=frame.z.map((_,i)=>{
    if(n===2)return [25+50*i,50];
    const angle=(2*i-1)*Math.PI/n;
    return [50+36*Math.sin(angle),50-34*Math.cos(angle)];
  });
  const edges=r.parameters.coupling===0?[]:r.edges;
  let links=edges.map(([i,j])=>l(...positions[i],...positions[j],
    'vector-effect="non-scaling-stroke" stroke="#73878b" stroke-width="3"')).join("");
  for(const [i,c] of values.entries()){
    if(i===spinSite||Math.abs(c)<.0005)continue;
    const pen=c>0?'stroke="#104e5b"':'stroke="#8b3c1c" stroke-dasharray="5 4"';
    const [x,y]=positions[spinSite],[u,v]=positions[i];
    // Bend correlations away from physical links so both remain visible.
    const pair=edges.some(e=>e.includes(i)&&e.includes(spinSite));
    const bend=pair?`Q ${.34*(x+u)+16} ${n===2?12:.34*(y+v)+16}`:"L";
    links+=`<path d="M ${x} ${y} ${bend} ${u} ${v}" vector-effect="non-scaling-stroke"
      fill="none" ${pen} stroke-width="${1.5+8*Math.abs(c)}"/>`;
  }
  const nodes=frame.z.map((z,i)=>{
    const [x,y]=positions[i],p=spinP(z);
    const role=i===0?"intervention, ":i===1?"target, ":"";
    const label=`Spin ${i}, ${role}${pct(p,2)} chance of zero. Inspect correlations and entropy.`;
    return `<button type="button" id="spin-site-${i}" class="spin-site" data-spin="site" data-spin-site="${i}"
        aria-pressed="${i===spinSite}" aria-label="${label}" title="${label}" style="left:${x}%;top:${y}%">
        <svg viewBox="0 0 60 60" aria-hidden="true" fill="none" stroke-width="4">
          <circle cx="30" cy="30" r="27" stroke="#dce6e7"/>
          <circle cx="30" cy="30" r="27" stroke="${spinColor[spinBranch]}" transform="rotate(-90 30 30)"
            pathLength="100" stroke-dasharray="${100*p} 100"/>
        </svg><b>${i}</b><small>${pct(p,0)}</small>
      </button>`;
  }).join("");
  return `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${links}</svg>${nodes}`;
}

function spinReadout(frame){
  const values=frame.connected[spinSite];
  const other=values.reduce((best,c,i)=>i!==spinSite&&Math.abs(c)>Math.abs(values[best])?i:best,spinSite===0?1:0);
  const strongest=Math.abs(values[other])<.0005?"This spin’s pair correlations round to zero.":
    `Strongest correlation with spin ${other} · <b>${signed(values[other],3)}</b>`;
  return `<p><b>Spin ${spinSite}</b> · ${pct(spinP(frame.z[spinSite]),2)} chance of 0 · ${num(frame.entropy[spinSite],3)} bits of entropy</p>
    <p class="hint">${strongest}</p>`;
}

function spinDetails(r,frame){
  return table(["Spin","Chance of 0","Mean Z","Mean X","Bits","Corr. with "+spinSite,"Field"],
    frame.z.map((z,i)=>[i,pct(spinP(z),2),num(spinZero(z),3),num(spinZero(frame.x[i]),3),
      num(frame.entropy[i],3),i===spinSite?"—":num(spinZero(frame.connected[spinSite][i]),3),num(r.fields[i],3)]));
}

function spinHistory(r,index){
  const w=isMobile()?324:566,h=294,left=43,right=w-18;
  const end=r.parameters.time, at=r.branches.leave.frames[index].time;
  const X=t=>end===0?(left+right)/2:left+(right-left)*t/end;
  let plot="",alt=`Spin ${spinSite} at time ${spinTime(at)}. `;
  for(const [top,label,read,format] of [
    [32,"Chance of 0",f=>spinP(f.z[spinSite]),v=>pct(v,1)],
    [163,"Entropy in bits",f=>f.entropy[spinSite],v=>num(v,3)]
  ]){
    const Y=v=>top+82*(1-v);
    plot+=txt(left,top-14,label,"start","label");
    for(const v of [0,.5,1]){
      plot+=l(left,Y(v),right,Y(v))+txt(left-7,Y(v)+4,top===32?pct(v,0):v,"end");
    }
    plot+=l(X(at),top,X(at),Y(0),'stroke="#75898d" stroke-dasharray="3 3"');
    for(const branch of ["leave","flip"]){
      const frames=r.branches[branch].frames, value=read(frames[index]);
      const leave=branch==="leave", color=spinColor[branch], name=leave?"Leave":"Flip";
      const d=path(frames.map(f=>[X(f.time),Y(read(f))]));
      plot+=`<path d="${d}" stroke="${color}" fill="none" stroke-width="2.4" ${leave?"":'stroke-dasharray="6 4"'}/>`;
      plot+=leave?`<circle cx="${X(at)}" cy="${Y(value)}" r="5" fill="white" stroke="${color}" stroke-width="2"/>`:
        `<rect x="${X(at)-3}" y="${Y(value)-3}" width="6" height="6" fill="${color}"/>`;
      const detail=name+" "+format(value);
      plot+=txt(right-(leave?84:0),top-14,detail,"end");
      alt+=label+", "+detail+". ";
    }
  }
  const ticks=end===0?[0]:[0,end/2,end];
  for(const t of ticks)plot+=txt(X(t),265,spinTime(t),t===end&&end>0?"end":t===0&&end>0?"start":"middle");
  plot+=txt((right+left)/2,287,"Simulation time");
  return svg(w,h,alt,plot);
}

function spinControls(r){
  const p=r.parameters;
  if(book)return panel(`<h2>Compare networks</h2>
    <div class="field"><label for="spin-case">Saved experiment</label>
      <select id="spin-case">${book.spins.map((entry,i)=>{
        const q=entry.parameters;
        return opt(i,`${i+1}. ${spinGraphs[q.graph]} · ${q.sites} spins · ${q.steps} steps`,r===entry);
      }).join("")}</select></div>
    <p>Coupling ${p.coupling} · field ${p.field} · spread ±${p.noise} · seed ${p.seed}</p>
    <p class="hint">Choose No links to isolate the effect of spin 0. Run the local studio to edit the model and step count.</p>`);
  const input=(label,name,min,max,step="any")=>field(label,"spin-"+name,p[name],step,min,max);
  return panel(`<h2>Change the model</h2>
    <form id="spin-edit">
      <div class="field"><label for="spin-graph">Connections</label>
        <select id="spin-graph" name="spin-graph">${Object.entries(spinGraphs).map(([k,label])=>opt(k,label,p.graph===k)).join("")}</select></div>
      <div class="pair">${input("Spins (2–8)","sites",2,8,1)}${input("Duration (0–5)","time",0,5)}</div>
      <div class="pair">${input("Coupling J","coupling",-2,2)}${input("Field h","field",0,2)}</div>
      <div class="pair">${input("Field spread ±","noise",0,.5)}${input("Seed","seed",0,2147483647,1)}</div>
      ${input("Base time steps (4–96)","steps",4,96,1)}
      <div class="actions divide"><button class="primary" type="submit" id="spin-run">Run both branches</button>
        <button type="button" class="text" data-spin="reset">Reset</button></div>
      <p class="hint" id="spin-progress" role="status">Try No links. Can flipping spin 0 still affect spin 1?</p>
    </form>`);
}

function spinWarning(r){
  const c=r.convergence;
  const switchSide=Math.sign(spinZero(c.coarse_gain))!==Math.sign(spinZero(r.gain));
  const warning=switchSide?"The preferred action changes or ties after refinement.":
    spinZero(r.gain)!==0&&Math.abs(r.gain)<=c.gain_change?"The change between grids is as large as the apparent advantage or larger.":
    c.gain_interval[0]<=0&&c.gain_interval[1]>=0&&c.gain_split_bound>0?"The time step bound includes zero. It leaves the direction of the effect open.":"";
  return warning?`<p class="warning">${warning}</p>`:"";
}
function spinChecks(r){
  const c=r.convergence;
  // Round the analytical endpoints outwards when displaying percentage points.
  const [low,high]=c.gain_interval.map((v,i)=>(i?Math.ceil(v*10000):Math.floor(v*10000))/100);
  const next=Math.min(96,c.steps*2);
  return panel(`<h2>Does the time step matter?</h2>
    <p class="hint">The plots use ${c.fine_steps} steps. Compare the final change at spin 1 in percentage points.</p>
    ${table(["Steps","Flip − leave"],[[c.steps,spinPoints(c.coarse_gain)],[c.fine_steps,spinPoints(r.gain)]])}
    <div class="linkcard"><h3>Time step bound</h3>
      <p>${signed(low||0,2)} to ${signed(high||0,2)} percentage points</p>
      <p class="hint">This analytical range assumes exact arithmetic and the chosen model. It excludes roundoff and uncertainty in the fields.</p></div>
    ${!book&&next>c.steps?`<button type="button" id="spin-refine" class="text" data-spin="refine">Run with ${next} base steps</button>`:""}
    <p class="hint">Largest changes between grids across the sampled times and both branches</p>
    ${table(["Quantity","Change"],[["Target (points)",spinValue(100*c.max_loss_change)],
      ["Mean Z",spinValue(c.max_z_change)],["Entropy (bits)",spinValue(c.max_entropy_change)],
      ["Z correlation",spinValue(c.max_connected_change)]])}
    <p class="note">Peak energy drift on the finer grid · ${spinValue(c.max_energy_drift)}. The observed changes alone cannot bound the error.</p>`);
}

function spinView(){
  const r=spinResult,p=r.parameters;
  const end=r.branches.leave.frames.length-1;
  if(spinFrame===null||spinFrame>end)spinFrame=end;
  if(spinSite>=p.sites)spinSite=1;
  const frame=r.branches[spinBranch].frames[spinFrame];
  const summary=strip(
    cell("Flip − leave",spinPoints(r.gain),"Percentage points at t = "+spinTime(p.time)),
    cell("Leave spin 0",pct(1-r.branches.leave.loss,2),"Spin 1 reads 0","teal"),
    cell("Flip spin 0",pct(1-r.branches.flip.loss,2),"Spin 1 reads 0","gold"));
  const toggles=`<div class="spin-switch" role="group" aria-label="Branch on the map">
    ${["leave","flip"].map(b=>`<button type="button" id="spin-${b}" data-spin="${b}" aria-pressed="${spinBranch===b}" class="${b==="flip"?"gold":"teal"}">${b==="flip"?"Flip":"Leave"}</button>`).join("")}</div>`;
  const network=panel(`${row(`<h2>${spinGraphs[p.graph]} · ${p.sites} spins</h2>`,toggles,"wrap")}
    <p class="hint">Each ring shows the chance of reading 0. Select a spin to follow its correlations and entropy.</p>
    <div id="spin-map" class="${p.sites===2?"spin-small":""}" role="group" aria-label="Select a spin">${spinMap(r,frame)}</div>
    <div class="legend spin-keys"><span><i class="muted"></i>Coupling</span><span><i class="dark"></i>Positive correlation</span><span><i class="negative"></i>Negative correlation</span></div>
    <div class="field"><div class="row"><label for="spin-frame">Simulation time</label><output id="spin-current" for="spin-frame">${spinTime(frame.time)} / ${spinTime(p.time)}</output></div>
      <div class="spin-scale"><button type="button" data-spin="start">Start</button>
        <input id="spin-frame" type="range" min="0" max="${end}" step="1" value="${spinFrame}" aria-valuetext="Time ${spinTime(frame.time)}">
        <button type="button" data-spin="end">End</button></div></div>
    <div class="divide" id="spin-readout" aria-live="polite">${spinReadout(frame)}</div>
    <details id="spin-data" class="divide"><summary>Inspect all spins</summary>
      <div id="spin-values">${spinDetails(r,frame)}</div>
      <p class="hint">A Z reading counts 0 as +1 and 1 as −1. Mean X uses the perpendicular axis. Thicker lines show stronger connected Z correlations. Subtract the product of the two mean Z values from the mean of their product. Correlations can extend beyond direct links.</p>
    </details>`);
  const history=panel(`<h2 id="spin-trace-title">Spin ${spinSite} over time</h2>
    ${legend(["Leave · solid line"],["Flip · dashed line","alt"])}
    <figure class="chart" id="spin-history">${spinHistory(r,spinFrame)}</figure>
    <p class="hint">Entropy measures how entangled this spin is with the rest of the pure state. It ranges from 0 to 1 bit. A correlation alone cannot establish entanglement.</p>`);
  const model=panel(`<h2>Inside the simulation</h2>
    <p>Both branches start from the same all-zero state. Flip applies a single X operation to spin 0 at time zero. Both then evolve under the same transverse-field Ising model.</p>
    <p class="mono">H = −J ∑ ZᵢZⱼ − ∑ hᵢ Xᵢ</p>
    <p class="hint">The first sum couples linked spins along Z with strength J. The second applies an X field to each site. Both branches share a single draw of fixed field offsets within the selected spread.</p>
    <p class="hint">A classical computer approximates each step with a half step of the field, a full coupling step and another half field step. Time and energy use model units with ℏ = 1. The readouts are simulated probabilities.</p>
    <p class="note mono">Checkpoint ${esc(r.checkpoint_id.slice(0,12))}</p>`);
  const actions=`<div class="actions"><button type="button" data-spin="settings">Model settings</button><button type="button" data-spin="save">Save run</button></div>`;
  return spinStyle+title("Quantum network","Does flipping spin 0 make spin 1 more likely to read 0?",actions)+
    `<div class="layout">${stack(`<div class="spin-summary" role="region" aria-label="Final probabilities for spin 1" tabindex="-1">${summary}${spinWarning(r)}</div>`,network,history)}
      ${stack(`<div id="spin-settings">${spinControls(r)}</div>`,spinChecks(r),model)}</div>`;
}

// Keep the slider, form and open disclosure mounted while the user inspects
// frames. In particular, a drag must not lose pointer capture or pending edits.
function spinRedraw(){
  const r=spinResult, frame=r.branches[spinBranch].frames[spinFrame];
  for(const b of ["leave","flip"])$("#spin-"+b).setAttribute("aria-pressed",String(spinBranch===b));
  $("#spin-frame").value=spinFrame;
  $("#spin-frame").setAttribute("aria-valuetext","Time "+spinTime(frame.time));
  $("#spin-current").textContent=spinTime(frame.time)+" / "+spinTime(r.parameters.time);
  $("#spin-map").innerHTML=spinMap(r,frame);
  $("#spin-readout").innerHTML=spinReadout(frame);
  $("#spin-values").innerHTML=spinDetails(r,frame);
  $("#spin-trace-title").textContent=`Spin ${spinSite} over time`;
  $("#spin-history").innerHTML=spinHistory(r,spinFrame);
}
function spinShowRun(){
  const summary=$(".spin-summary"), stacked=window.innerWidth<=880;
  (stacked?summary:$(book?"#spin-case":"#spin-run"))?.focus({preventScroll:true});
  summary?.scrollIntoView({block:stacked?"start":"nearest"});
}
async function spinChange(el){
  if(el.id==="spin-case"){
    spinResult=book.spins[+el.value];spinFrame=null;
    await render();
    spinShowRun();
  }else if(el.id==="spin-frame"&&spinFrame!==+el.value){
    spinFrame=+el.value;
    spinRedraw();
  }else if(!book&&Object.hasOwn(spinResult.parameters,el.id.slice(5))){
    ++spinRequest;
    const refine=$("#spin-refine");
    if(refine)refine.disabled=true;
    $("#spin-progress").textContent="Settings changed. Run both branches to update the plots.";
  }
}
async function spinClick(a){
  if(a.spin==="save")return download("spin-network.json",spinResult.file||JSON.stringify(spinResult,null,2));
  if(a.spin==="settings"){
    $("#spin-settings").scrollIntoView({block:"start"});
    $(book?"#spin-case":"#spin-graph").focus({preventScroll:true});return;
  }
  if(a.spin==="reset")return spinSubmit({});
  if(a.spin==="refine"){
    const p=spinResult.parameters;
    return spinSubmit({...p,steps:Math.min(96,p.steps*2)});
  }
  if(a.spin==="site")spinSite=+a.spinSite;
  else if(a.spin==="flip"||a.spin==="leave")spinBranch=a.spin;
  else if(a.spin==="start")spinFrame=0;
  else if(a.spin==="end")spinFrame=spinResult.branches.leave.frames.length-1;
  else return;
  spinRedraw();
  if(a.spin==="site")$("#spin-site-"+spinSite)?.focus({preventScroll:true});
}
async function spinSubmit(values){
  if(book)return;
  const settings={};
  for(const [name,value] of Object.entries(values)){
    const key=name.replace(/^spin-/,"");
    settings[key]=key==="graph"?value:Number(value);
  }
  const request=++spinRequest, currentPage=page, form=$("#spin-edit");
  const stale=()=>request!==spinRequest||currentPage!==page||form!==$("#spin-edit");
  $("#spin-progress").textContent="Evolving both branches…";
  let result;
  try{
    result=await api("spins",settings);
  }catch(e){
    if(stale())return;
    $("#spin-progress").textContent="The previous run is still shown.";
    throw e;
  }
  if(stale())return;
  if(!Object.keys(settings).length){spinSite=1;spinBranch="flip"}
  spinResult=result;spinFrame=null;
  await render();
  spinShowRun();
}
