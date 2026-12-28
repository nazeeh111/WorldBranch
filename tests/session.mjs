// Exercise browser event logic against the Python HTTP handler and the offline book.
// DOM methods are test doubles. This checks requests, state and downloads, not pixels.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import {createInterface} from "node:readline";
import vm from "node:vm";

const html=fs.readFileSync(process.argv[2]||"output/casebook.html","utf8");
const payload=html.match(/<script type="application\/json" id="book">(.+?)<\/script>/s)[1];
const output=process.argv[3];
if(output)fs.mkdirSync(output);
const source=["stockroom.js","measurement.js","spins.js","council.js","reversals.js","market.js","noise.js","studio.js"].map(name=>fs.readFileSync("worldbranch/static/"+name,"utf8")).join("\n");
for(const name of ["stockroom.js","measurement.js","spins.js","council.js","reversals.js","market.js","noise.js","studio.js"])assert.ok(html.includes(fs.readFileSync("worldbranch/static/"+name,"utf8").trim()));
const endpoint=spawn(process.env.PYTHON||"python3",["-m","tests.session"],{stdio:["pipe","pipe","inherit"]});
const responses=createInterface({input:endpoint.stdout})[Symbol.asyncIterator]();
const queue=[];
let requestCount=0;
function fetch(path,opts){
  requestCount++;
  const req={path,body:opts?.body};
  const reply=new Promise((resolve,reject)=>queue.push({resolve,reject}));
  endpoint.stdin.write(JSON.stringify(req)+"\n");
  return reply;
}
const reader=(async()=>{
  for await(const line of responses){
    const {status,text}=JSON.parse(line);
    const item=queue.shift();
    assert.ok(item);
    item.resolve({ok:status===200,json:async()=>JSON.parse(text)});
  }
  if(queue.length)for(const entry of queue)entry.reject(Error("handler exited"));
})();

async function flow(offline){
  const nodes=new Map(),listeners={},files={},blobs=new Map();
  let held=null,blocked="",responseError="",wrongPool=false;
  function element(selector){
    if(selector==="#book"&&!offline)return null;
    if(!nodes.has(selector))nodes.set(selector,{
      id:selector.slice(1),dataset:{},innerHTML:"",textContent:selector==="#book"?payload:"",
      setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]},
      scrollIntoView(){},querySelector(){return null},focus(){},closest(){return this}
    });
    return nodes.get(selector);
  }
  const document={
    body:{classList:{toggle(){},contains(){return false}}},
    querySelector:element,
    createElement:tag=>{assert.equal(tag,"a");return {click(){files[this.download]=blobs.get(this.href)}}},
    addEventListener:(type,fn)=>{listeners[type]=fn}
  };
  const context=vm.createContext({
    document, Blob,
    FormData:class { constructor(form){return Object.entries(form.values)} },
    window:{innerWidth:1230,scrollTo(){},addEventListener(){}},
    URL:{createObjectURL(blob){const id=String(blobs.size);blobs.set(id,blob);return id},revokeObjectURL(){}},
    setTimeout:()=>{},
    fetch:(route,opts)=>{
      assert.ok(!offline,"offline run attempted a network request");
      if(route===responseError){
        responseError="";
        return Promise.resolve({ok:false,json:async()=>({error:"request failed during the test"})});
      }
      if(wrongPool&&route==="/api/pool"){
        wrongPool=false;
        return fetch(route,opts).then(async response=>{
          const result=await response.json();
          return {ok:true,json:async()=>({...result,state:"XX"})};
        });
      }
      if(route===blocked){
        blocked="";
        return new Promise((resolve,reject)=>{held=fail=>fail?reject(Error("older reply failed")):resolve(fetch(route,opts))});
      }
      return fetch(route,opts);
    }
  });
  const inspect=expression=>vm.runInContext(expression,context);
  await inspect(source.replace("start().catch(error);","start();"));
  const click=dataset=>listeners.click({target:{dataset,closest(){return this}}});
  const change=(id,value)=>listeners.change({target:{id,value}});
  const form=(id,values)=>listeners.submit({target:{id,values},preventDefault(){}});
  const view=()=>element("#view").innerHTML;
  const note=()=>element("#notice").innerHTML;
  const ticket="784f448f6c1523e0fe23218217611d4b16fe10910c1e9d164f103eab71a98a53";
  assert.equal(inspect("data.id"),ticket);
  assert.match(view(),/135\.02/);
  await click({world:"acs15"});
  assert.match(view(),/7\.30/);
  assert.equal(inspect("data.checkpoint.forecast.action"),"reserve");
  assert.equal(inspect("first().id"),ticket);
  await click({do:"score"});
  assert.equal(inspect("settled.forecast_id"),ticket);
  assert.match(note(),/5,671/);
  assert.match(note(),/different scenario/);
  for(const which of ["issue","original","trace","save","report"])await click({do:which});
  const read=async name=>files["worldbranch-2026-07-02-WA"+name].text();
  const original=await read("-original.json"), lock=await read("-lock.json");
  assert.equal(JSON.parse(original).forecast_id,ticket);
  assert.equal(JSON.parse(lock).forecast_id,inspect("data.id"));
  assert.equal(JSON.parse(await read("-replay.json")).forecast_id,inspect("data.id"));
  assert.equal(JSON.parse(await read("-world.json")).graph,"acs15");
  assert.match(await read(".md"),/No outcome/);
  await click({world:"acs20"});
  await click({do:"report"});
  assert.match(await read(".md"),/5,671/);
  await click({go:"Branches"});
  await click({shock:"12"});
  assert.equal(inspect("shot"),12);
  for(const page of ["Network","Timeline","Evidence","Experiments","Service pool","Circuit lab"]){
    await click({go:page});
    assert.equal(element("#page").textContent,page);
    assert.doesNotMatch(view(),/NaN|undefined|Infinity/);
    if(page==="Experiments"){
      assert.match(view(),/First call only/);
      assert.match(view(),/Flagged width/);
      assert.match(view(),/230 additional local calls/);
      assert.match(view(),/216\.37/);
    }
    if(page==="Timeline")assert.match(view(),/Same flag/);
    if(page==="Service pool"){
      await change("aid","shuffle");
      assert.equal(inspect("pool.graph"),"shuffle");
      await click({do:"trades"});
    }
  }
  if(offline)await change("preset-q","4");
  else await form("quantum-edit",{phase:1.3,correction:1.3,sigma:.3,dephase:.5,fee:.12,shots:16,seed:17});
  assert.equal(inspect("quantum.recommended"),"leave");
  await click({do:"shots"});
  await click({go:"Agent council"});
  assert.equal(inspect("councilSelection().world.profiles.length"),32);
  await click({council:"offer",councilValue:"1"});
  assert.equal(inspect("councilSelection().run.price_cents"),775);
  assert.match(view(),/532\.04/);
  assert.match(view(),/575\.96/);
  await click({council:"download"});
  await click({council:"flip",councilValue:"0"});
  assert.equal(inspect("councilSelection().profile.key"),"10000");
  await click({council:"network",councilValue:"disconnected"});
  assert.equal(inspect("councilSelection().profile.key"),"10000");
  await change("council-office","3");
  assert.equal(inspect("councilSelection().agent.id"),"PA");
  await click({council:"reset"});
  assert.equal(inspect("councilSelection().profile.key"),"00000");
  assert.equal(inspect("councilSelection().run.price_cents"),775);
  assert.equal(inspect("councilState.network"),"disconnected");
  assert.equal(inspect("councilSelection().agent.id"),"PA");
  await click({council:"network",councilValue:"linked"});
  assert.match(view(),/nearest price with a stable minimum is \$7\.96/);
  await click({council:"align",councilValue:"796,00000"});
  assert.equal(inspect("councilSelection().run.price_cents"),796);
  assert.equal(inspect("councilSelection().profile.key"),"00000");
  assert.ok(inspect("councilSelection().profile.nash"));
  await form("council-edit",{"council-price":"752","council-percent":"15"});
  assert.equal(inspect("councilSelection().world.cheapest[0]"),"10000");
  await click({council:"example"});
  assert.equal(inspect("councilSelection().run.price_cents"),802);
  await click({go:"Stockroom"});
  assert.equal(inspect("stockroomResult.value.gain_cents"),1200);
  await click({stock:"day",stockValue:"3"});
  await click({stock:"branch",stockValue:"late_reroute"});
  await click({stock:"axis",stockValue:"delivery"});
  await click({stock:"save"});
  assert.doesNotMatch(view(),/NaN|undefined|Infinity/);
  assert.ok(element("#context").hidden);
  await click({go:"Quantum network"});
  assert.ok(inspect("spinResult.convergence.gain_interval[1]<0"));
  await click({spin:"leave"});
  await change("spin-frame","4");
  assert.equal(inspect("spinFrame"),4);
  await click({spin:"site",spinSite:"3"});
  assert.match(element("#spin-trace-title").textContent,/Spin 3/);
  await click({spin:"flip"});
  assert.equal(inspect("spinBranch"),"flip");
  await click({spin:"save"});
  if(offline)await change("spin-case","2");
  else await form("spin-edit",{"spin-graph":"off"});
  assert.ok(inspect("Math.abs(spinResult.gain)<1e-12"));
  if(offline)await change("spin-case","3");
  else await form("spin-edit",{"spin-sites":"4","spin-time":"5","spin-steps":"50"});
  assert.ok(inspect("spinResult.gain>.55&&spinResult.convergence.gain_interval[0]>0"));
  if(offline)await change("spin-case","4");
  else await form("spin-edit",{"spin-sites":"4","spin-time":"5","spin-steps":"4","spin-field":2,"spin-coupling":2});
  assert.ok(inspect("spinResult.convergence.gain_interval[0]<0&&spinResult.convergence.gain_interval[1]>0"));
  if(!offline){
    await click({spin:"refine"});
    assert.equal(inspect("spinResult.parameters.steps"),8);
  }
  assert.doesNotMatch(note(),/class="error"/);
  await click({go:"Paired errors"});
  assert.match(view(),/Decision reverses/);
  assert.match(view(),/5.00%/);
  assert.ok(element("#context").hidden);
  await click({do:"noiseFile"});
  await click({do:"noiseProgram"});
  if(offline){
    await change("noise-case","2");
  }else{
    const program=JSON.parse(await files["noise.json"].text());
    const {qubits,prepare,wires,errors,target,decode,budget,...params}=program;
    await form("noise-edit",{...params,channel:JSON.stringify({qubits,prepare,wires,errors,target,decode:[]})});
  }
  assert.match(view(),/cannot distinguish/);
  assert.equal(inspect("pairRun.invariant"),true);
  assert.doesNotMatch(view(),/NaN|undefined|Infinity/);
  assert.doesNotMatch(note(),/class="error"/);
  await click({go:"Reversals"});
  assert.equal(inspect("filteredReversals().rows.length"),47);
  await change("compare-network","older");
  assert.equal(inspect("filteredReversals().rows.length"),2);
  await click({choice:"2026-07-02/WA"});
  assert.doesNotMatch(view(),/5,671/);
  await click({do:"saveSwitch"});
  assert.equal(JSON.parse(await files["switch-2026-07-02-WA.json"].text()).case.settled,undefined);
  await click({do:"revealSwitches"});
  assert.match(view(),/5,671/);
  await click({month:"2025-07"});
  assert.equal(inspect("filteredReversals().rows.length"),1);
  await change("compare-office","AK");
  assert.match(view(),/No disagreements/);
  await click({do:"resetSwitches"});
  await click({go:"World builder"});
  assert.equal(inspect("marketResult.reversal"),true);
  assert.match(view(),/159\.16/);
  await click({omit:"0"});
  assert.equal(inspect("marketResult.worlds.linked.buyer.action"),"reserve");
  await click({do:"marketUndo"});
  assert.equal(inspect("marketResult.worlds.linked.buyer.action"),"wait");
  await form("market-knobs",{buyer:"NY",slot_cents:"770",block:"2560"});
  assert.equal(inspect("marketResult.worlds.linked.buyer.action"),"reserve");
  await change("market-shock","4");
  assert.equal(inspect("marketIndex"),4);
  await click({do:"marketSave"});
  await click({do:"marketRun"});
  await click({do:"marketCouncil"});
  assert.equal(inspect("page"),"Agent council");
  assert.equal(inspect("councilSelection().run.price_cents"),770);
  await form("council-edit",{"council-price":"731","council-percent":"17"});
  await click({council:"download"});
  await click({go:"World builder"});
  assert.equal(inspect("marketSpec.slot_cents"),770);
  const spec=JSON.parse(await files["market.json"].text());
  spec.title="<script>never execute</script>";
  await form("market-spec",{spec:JSON.stringify(spec)});
  assert.doesNotMatch(view(),/<script>/);
  assert.match(view(),/&lt;script&gt;/);
  spec.issued="2024-01-01T00:00:00Z";
  await form("market-spec",{spec:JSON.stringify(spec)});
  assert.match(note(),/released by issue time/);
  assert.equal(inspect("marketSpec.issued"),"2025-02-06T13:30:00Z");
  await click({do:"marketReset"});
  assert.doesNotMatch(note(),/class="error"/);
  await click({case:"2026-12-23/NH"});
  assert.match(view(),/105\.24/);
  await click({go:"Network"});
  assert.match(view(),/Check MA → NH/);
  await click({audit:"price",price:"25"});
  assert.match(view(),/Check VT → NH/);
  assert.match(view(),/1\.26/);
  await click({audit:"hit"});
  assert.equal(inspect("auditTrail.length"),1);
  assert.match(view(),/66\.67%/);
  await click({audit:"undo"});
  assert.equal(inspect("auditTrail.length"),0);
  await click({audit:"download"});
  for(let i=0;i<27&&inspect("auditStep(auditPlans.get(auditKey())).decision")==="sample";++i)await click({audit:"miss"});
  assert.equal(inspect("auditStep(auditPlans.get(auditKey())).decision"),"wait");
  await click({audit:"clear"});
  await click({audit:"price",price:"100"});
  assert.match(view(),/No route justifies/);
  await click({audit:"price",price:"5"});
  await click({go:"Decision"});
  await click({world:"half"});
  await click({world:"none"});
  const removed=inspect("data.id");
  await click({world:"acs20"});
  await click({world:"none"});
  assert.equal(inspect("data.id"),removed);
  await click({world:"half"});
  assert.match(view(),/90\.47/);
  await click({do:"score"});
  assert.match(note(),/Open forecast/);
  assert.equal(inspect("settled.status"),"open");
  await click({case:"2026-07-02/WA"});
  assert.match(note(),/5,671/);
  await click({case:"2026-07-02/ID"});
  await click({go:"Network"});
  assert.match(view(),/7.33%/);
  for(const level of ["relative","survey","rectangle"]){
    await click({transport:level});
    assert.equal(inspect("data.checkpoint.forecast.action"),"wait");
    assert.match(view(),/Reassigned workers/);
    assert.equal(inspect("first().id===data.id"),false);
    await click({do:"undoTransport"});
    assert.equal(inspect("data.checkpoint.forecast.action"),"reserve");
    assert.equal(inspect("first().id===data.id"),true);
  }
  await click({case:"2026-07-02/WA"});
  if(!offline){
    await click({go:"Offices"});
    assert.equal(inspect("portfolio.length"),51);
    await click({office:"ID"});
    await click({go:"Network"});
    assert.match(view(),/446/);
    await click({case:"2026-12-23/NH"});
    await click({drop:"MA/NH"});
    assert.equal(inspect("data.checkpoint.forecast.action"),"wait");
    await click({restore:"MA/NH"});
    assert.equal(inspect("data.checkpoint.forecast.action"),"reserve");
    // Reorder the two real HTTP replies. The earlier date must not win.
    blocked="/api/run";
    const slow=click({case:"2026-07-02/WA"});
    assert.ok(held);
    await click({case:"2025-07-03/TN"});
    held();
    await slow;
    assert.equal(inspect("data.checkpoint.state"),"TN");
    assert.equal(inspect("first().id"),inspect("data.id"));
    // A slow score must not reopen a hidden result or replace another case.
    blocked="/api/settle";
    const delayed=click({do:"score"});
    assert.equal(blocked,"");
    const requestsBeforeDup=requestCount;
    await click({do:"score"});
    assert.equal(requestCount,requestsBeforeDup);
    await click({do:"hide"});
    held();
    await delayed;
    assert.equal(inspect("settled"),null);
    assert.equal(element("#score").disabled,false);
    blocked="/api/bands";
    const timeline=click({go:"Timeline"});
    assert.equal(blocked,"");
    await click({go:"Decision"});
    held(true);
    await timeline;
    assert.doesNotMatch(note(),/class="error"/);
    assert.equal(element("#page").textContent,"Decision");
    await click({go:"Service pool"});
    assert.equal(inspect("pool.state"),"TN");
    wrongPool=true;
    await change("aid","none");
    assert.equal(inspect("pool"),null);
    assert.match(note(),/does not match/);
    await click({do:"trades"});
    assert.match(note(),/Recalculate this pool/);
    responseError="/api/pool";
    await click({do:"retryPage"});
    assert.match(view(),/Could not load/);
    await click({do:"retryPage"});
    assert.equal(inspect("pool.graph"),"none");
    await click({case:"2025-01-08/NH"});
    await click({go:"Offices"});
    assert.ok(inspect("portfolio.some(r=>r.state==='NH'&&[r.half,r.older,r.full].every(g=>(g>0)===(r.gain>0))&&(r.local>0)!==(r.gain>0))"));
    assert.match(view(),/New Hampshire · flips/);
    // Legal world files may grow beyond 32 KiB when indented.
    const big=JSON.parse(inspect("JSON.stringify(cat.world)"));
    const states=Object.keys(inspect("cat.states"));
    big.edges=states.flatMap(s=>states.filter(t=>s!==t).map(t=>[s,t,0.5])).slice(0,1070);
    const pretty=new Blob([JSON.stringify(big,null,2)]);
    assert.ok(pretty.size>32768);
    const upload=files=>listeners.change({target:{id:"file",files}});
    await upload([pretty]);
    assert.equal(inspect("world.edges.length"),1070);
    const hash=inspect("data.id");
    await click({do:"save"});
    const compact=files["worldbranch-2025-01-08-NH-world.json"];
    assert.ok(compact.size<31000);
    await click({do:"reset"});
    await upload([compact]);
    assert.equal(inspect("data.id"),hash);
    await click({go:"Circuit lab"});
    await form("program",{gates:'[["h",0],["cx",0,1]]',qubits:2});
    assert.ok(Math.abs(inspect("reg.probabilities[3]")-.5)<1e-12);
    assert.doesNotMatch(note(),/class="error"/);
  }
  if(output)for(const [name,blob] of Object.entries(files)){
    fs.writeFileSync(path.join(output,(offline?"book-":"session-")+name),await blob.text(),{flag:"wx"});
  }
  return [original,lock,await read("-replay.json")];
}
try{
  const portable=await flow(true);
  assert.equal(requestCount,0);
  const served=await flow(false);
  assert.deepEqual(portable,served);
  console.log("Both session flows passed. Serialized HTTP requests",requestCount);
}finally{
  endpoint.stdin.end();
  await reader;
}
