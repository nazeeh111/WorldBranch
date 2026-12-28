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
const source=["reversals.js","market.js","noise.js","studio.js"].map(name=>fs.readFileSync("worldbranch/static/"+name,"utf8")).join("\n");
for(const name of ["reversals.js","market.js","noise.js","studio.js"])assert.ok(html.includes(fs.readFileSync("worldbranch/static/"+name,"utf8").trim()));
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
  let held=null,blocked=false;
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
      if(blocked&&route==="/api/run"){
        blocked=false;
        return new Promise(resolve=>{held=()=>resolve(fetch(route,opts))});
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
    }
    if(page==="Timeline")assert.match(view(),/Same flag/);
    if(page==="Service pool"){
      await change("aid","shuffle");
      assert.equal(inspect("pool.graph"),"shuffle");
    }
  }
  if(offline)await change("preset-q","4");
  else await form("quantum-edit",{phase:1.3,correction:1.3,sigma:.3,dephase:.5,fee:.12,shots:16,seed:17});
  assert.equal(inspect("quantum.recommended"),"leave");
  await click({do:"shots"});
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
    blocked=true;
    const slow=click({case:"2026-07-02/WA"});
    assert.ok(held);
    await click({case:"2025-07-03/TN"});
    held();
    await slow;
    assert.equal(inspect("data.checkpoint.state"),"TN");
    assert.equal(inspect("first().id"),inspect("data.id"));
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
