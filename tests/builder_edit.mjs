// Offline Studio event flow with the real New York workloads and Python clearing engine.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import fs from "node:fs";
import vm from "node:vm";

const market=JSON.parse(fs.readFileSync("examples/market.json","utf8"));
const html=fs.readFileSync("worldbranch/static/index.html","utf8");
const js=[...html.matchAll(/<script src="([\w-]+\.js)"><\/script>/g)].map(([,file])=>
  fs.readFileSync("worldbranch/static/"+file,"utf8")).join("\n").split("start().catch(error);")[0];
const nodes={"#book":{textContent:JSON.stringify({market})}},listeners={},files={};
const node=s=>nodes[s]??={focus(){},scrollIntoView(){},setAttribute(){}};
const context=vm.createContext({
  files,document:{querySelector:node,querySelectorAll:s=>[node(s)],body:{classList:{toggle(){}}},
    addEventListener:(type,fn)=>listeners[type]=fn},
  window:{innerWidth:390,scrollTo(){},addEventListener(){},removeEventListener(){}},
  FormData:class{constructor(form){return Object.entries(form.values)}}
});
const run=code=>vm.runInContext(code,context);
const state=key=>JSON.parse(run("JSON.stringify("+key+")"));
const click=(name,entry)=>listeners.click({target:{dataset:{do:name,entry},closest(){return this}}});
const edit=(key,value)=>listeners.input({target:{id:"mw-"+key,value}});
const submit=(values={})=>listeners.submit({target:{id:"market-world",values},preventDefault(){}});
const view=()=>node("#view").innerHTML,note=()=>node("#notice").innerHTML;
await run(js+`
  chrome=()=>{};refreshNote=()=>$("#notice").innerHTML="";download=(name,text)=>files[name]=text;
  cat={};data={};page="World builder";render();`);

await click("marketEdit");
assert.match(view(),/form id="market-world"/);
assert.match(view(),/aria-label="Agent 1 capacity"/);
await edit("a0-name","Desk");
await edit("a0-capacity","17100");
await edit("a0-rush_cents","1250");
await edit("title","Should <Desk> reserve?");
await edit("evidence","Trial <script> & source");
await click("marketCouncil");
assert.match(note(),/Cancel edits/);
await click("marketEditDropAgent","1");
assert.match(note(),/Reassign/);
await click("marketEditAddAgent");
await edit("a5-name","Local");
await edit("a5-capacity","3500");
await edit("a5-rush_cents","1400");
await submit();
assert.match(note(),/Workload/);
await edit("a5-load","1200");
await click("marketEditAddRoute");
await edit("r4-units","103");
await edit("r4-cost_cents","50");
await edit("r4-price_cents","1300");
await submit();
assert.match(note(),/Trade price/);
await edit("r4-price_cents","220");
await submit({"mw-issued":"2024-01-01T00:00"});
assert.match(note(),/released by issue time/);
await submit({"mw-issued":"2025-02-07T14:00"});
assert.match(view(),/NY becomes Desk/);
assert.match(view(),/Add Local with load 1,200/);
assert.doesNotMatch(view(),/<script>|<Desk>/);
assert.deepEqual(state("marketSpec"),market);
await edit("r0-units","310");
await click("marketEditApply");
assert.match(note(),/Preview the current changes/);
await submit();
await click("marketEditApply");
const applied=state("marketSpec");
assert.equal(applied.buyer,"Desk");
assert.equal(applied.issued,"2025-02-07T14:00:00Z");
assert.deepEqual(applied.agents[0],{name:"Desk",capacity:17100,rush_cents:1250});
assert.deepEqual(applied.links[0],{...market.links[0],customer:"Desk",units:310});
assert.deepEqual(applied.links[4],{seller:"Local",customer:"Desk",units:103,cost_cents:50,price_cents:220});
assert.deepEqual(applied.scenarios,market.scenarios.map(x=>({...x,load:[...x.load,1200]})));
assert.match(view(),/weight,Desk,NJ,CT,PA,MA,Local/);
await click("marketRun");
const saved=files["market-run.json"],{result}=JSON.parse(saved);
const code="import json,sys; from worldbranch.market import simulate; print(json.dumps(simulate(json.load(sys.stdin))))";
const py=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B","-c",code],{input:JSON.stringify(applied)}));
assert.deepEqual(result.branches,py.trace.branches);
assert.deepEqual(result.worlds,py.worlds);

await click("marketEdit");
await click("marketEditDropRoute","0");
await click("marketEditDropAgent","1");
await submit();
assert.match(view(),/Remove NJ and its 26 loads/);
assert.deepEqual(state("marketEditor.preview.spec.scenarios"),applied.scenarios.map(x=>({...x,load:x.load.filter((_,i)=>i!==1)})));
await click("marketEditClose");
assert.deepEqual(state("marketSpec"),applied);
await click("marketUndo");
assert.deepEqual(state("marketSpec"),market);
await listeners.change({target:{id:"market-file",files:[{size:saved.length,text:async()=>saved}]}});
assert.match(view(),/Replay matched/);
await click("marketCouncil");
assert.equal(run("page"),"Agent council");
assert.deepEqual(state("councilSource"),applied);
assert.equal(run("councilResult.linked.profiles.length"),64);
console.log("World edits, preserved workloads, Python parity, replay and council handoff passed.");
