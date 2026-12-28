// node tests/stockroom_ui.mjs [path/to/casebook.html]
// Exercise the studio event handlers against SDK records, without a browser.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import fs from "node:fs";
import vm from "node:vm";

const read=name=>fs.readFileSync("worldbranch/static/"+name,"utf8");
const files=[...read("index.html").matchAll(/<script src="([\w-]+\.js)"><\/script>/g)].map(m=>m[1]);
const source=files.map(read).join("\n").split("start().catch(error);")[0];
const samples=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B","-c",`
import json
from worldbranch.stockroom import presets
from worldbranch.server import present_circuit
print(json.dumps([present_circuit(run) for run in presets()]))
`]));
let offlineRuns=samples;
if(process.argv[2]){
  const html=fs.readFileSync(process.argv[2],"utf8");
  assert.ok(html.includes(read("stockroom.js").trim()),"the casebook should embed the current stockroom");
  offlineRuns=JSON.parse(html.match(/<script type="application\/json" id="book">(.+?)<\/script>/s)[1]).stockroom;
  assert.deepEqual(offlineRuns.map(r=>r.id),samples.map(r=>r.id));
}

async function exercise(offline){
  const nodes={},listeners={},downloads={},requests=[];
  let pending;
  const element=selector=>{
    if(selector==="#book"&&!offline)return null;
    return nodes[selector]??={
      innerHTML:"",textContent:selector==="#book"?JSON.stringify({stockroom:offlineRuns}):"",
      setAttribute(){},focus(){},scrollIntoView(){}
    };
  };
  const context=vm.createContext({
    document:{querySelector:element,addEventListener:(event,fn)=>listeners[event]=fn,body:{classList:{toggle(){}}}},
    window:{innerWidth:1280,addEventListener(){}},downloads,
    FormData:class{constructor(form){return Object.entries(form.values)}},
    fetch:async(path,options)=>{
      assert.ok(!offline,"offline stockroom tried to use the network");
      assert.equal(path,"/api/stockroom");
      assert.equal(options.method,"POST");
      const params=JSON.parse(options.body);
      requests.push(params);
      const sample=samples.find(r=>Object.entries(params).every(([k,v])=>r.params[k]===v));
      await pending;
      return {ok:!!sample,json:async()=>sample||{error:"No matching test record"}};
    }
  });
  const run=text=>vm.runInContext(text,context);
  await run(source+`
    chrome=()=>{};refreshNote=()=>{$("#notice").innerHTML=""};
    download=(name,text)=>downloads[name]=text;
    cat={};data={};page="Stockroom";render();`);
  const click=(stock,value)=>listeners.click({target:{dataset:{stock,stockValue:String(value)},closest(){return this}}});
  const change=(id,value)=>listeners.change({target:{id,value:String(value)}});
  const submit=values=>listeners.submit({target:{id:"stock-edit",values},preventDefault(){}});
  const view=()=>element("#view").innerHTML;
  const inspector=()=>element("#stock-inspect").innerHTML;
  assert.match(view(),/<h1>Stockroom<\/h1>/);
  assert.match(view(),/\$12\.00/);
  assert.match(view(),/66\.67%/);
  assert.match(view(),/\$18\.00/);
  assert.match(view(),/192 possible remaining order sequences/);
  assert.match(view(),/Sending adds <b>\$24\.00/);
  assert.equal(run("stockroomResult.id"),samples[0].id);
  const initialRequests=requests.length;
  await click("step",-1);
  assert.equal(run("stockroomDay"),3);
  assert.match(inspector(),/Sending saves <b>\$48\.00/);
  assert.match(inspector(),/first differ on day 3/);
  await click("axis","delivery");
  assert.match(inspector(),/first differ on day 4/);
  assert.match(inspector(),/bills are equal/);
  await click("day",4);
  assert.match(inspector(),/delay adds <b>\$108\.00/);
  await click("branch","keep");
  assert.match(inspector(),/delay adds <b>\$36\.00/);
  await click("axis","policy");
  await click("day",5);
  assert.match(inspector(),/Sending saves <b>\$48\.00/);
  await click("day",2);
  assert.match(inspector(),/bills are equal/);
  assert.equal(requests.length,initialRequests,"stepping through a trace must reuse saved events");
  await click("save");
  assert.equal(downloads["stockroom.json"],samples[0].file);

  if(offline){
    for(const [i,r] of offlineRuns.entries()){
      await change("stock-case",i);
      assert.equal(run("stockroomResult.id"),r.id);
      for(const width of [320,390,768,1440]){
        const html=run("window.innerWidth="+width+";stockroomView()");
        assert.doesNotMatch(html,/undefined|NaN|Infinity|<script/);
        assert.equal((html.match(/data-stock="day"/g)||[]).length,5);
        assert.equal((html.match(/data-stock="branch"/g)||[]).length,r.params.limit?4:2);
      }
      for(const key of Object.keys(r.branches)){
        await click("branch",key);
        for(const axis of ["policy","delivery"]){
          await click("axis",axis);
          for(let day=1;day<=5;day++){
            await click("day",day);
            assert.match(inspector(),new RegExp("Day "+day+" of 5"));
            assert.doesNotMatch(inspector(),/undefined|NaN|Infinity/);
          }
        }
      }
      if(i===1)assert.match(view(),/−\$9\.60/);
      if(i===2)assert.match(view(),/policies tie at every delay/);
      if(i===3)assert.match(view(),/\$30\.00/);
      if(i===4)assert.match(view(),/sends 5 kits/);
    }
    assert.equal(requests.length,0);
  }else{
    const ids=[...view().matchAll(/ id="([^"]+)"/g)].map(m=>m[1]);
    assert.equal(new Set(ids).size,ids.length);
    assert(ids.every(id=>id.startsWith("stock-")));
    const fields=Object.fromEntries([...view().matchAll(/<input [^>]*name="([^"]+)"[^>]*value="([^"]+)"/g)].map(m=>[m[1],m[2]]));
    await submit({...fields,"stock-hill_rush":"6.00"});
    assert.deepEqual(requests.at(-1),samples[3].params);
    assert.equal(run("stockroomResult.id"),samples[3].id);
    let release;
    pending=new Promise(resolve=>release=resolve);
    const old=submit({...fields,"stock-delay_percent":"80"});
    pending=null;
    await submit({...fields,"stock-limit":"0"});
    release();await old;
    assert.equal(run("stockroomResult.id"),samples[2].id);
    await submit({...fields,"stock-limit":"7"});
    assert.match(element("#notice").innerHTML,/No matching test record/);
    assert.equal(run("stockroomResult.id"),samples[2].id);
    await click("reset");
    assert.equal(run("stockroomResult.id"),samples[0].id);
  }
}
await exercise(true);
await exercise(false);
console.log("Stockroom passed matched timeline, pricing, late replies, downloads and offline preset checks.");
