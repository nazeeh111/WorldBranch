// Run with node tests/market_ui.mjs. Use real example data and SDK interview answers.
// DOM stand-ins and the real HTTP handler use in-memory streams. No port is opened.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import fs from "node:fs";
import vm from "node:vm";

const spec=JSON.parse(fs.readFileSync("examples/market.json","utf8"));
const html=fs.readFileSync("worldbranch/static/index.html","utf8");
const source=[...html.matchAll(/<script src="([\w-]+\.js)"><\/script>/g)].map(([,name])=>
  fs.readFileSync("worldbranch/static/"+name,"utf8")).join("\n").split("start().catch(error);")[0];
function request(path,body){
  const input=JSON.stringify({path,body})+"\n";
  const response=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-B","-m","tests.session"],{input}));
  assert.equal(response.status,200,response.text);
  return JSON.parse(response.text);
}
const pack=request("/api/briefing",JSON.stringify(spec));
const header="id,observed,released,weight,NY,NJ,CT,PA,MA";
const row='","2025-01-01T00:00:00Z",2025-01-02T00:00:00Z,2,30000,11000,15,2,0';
const csv="\uFEFF"+header+'\r\n"desk, ""west"" <svg>'+row+'\r\n"second'+row+"\r\n";
const clone=x=>JSON.parse(JSON.stringify(x));
const file=text=>({size:Buffer.byteLength(text),text:async()=>text});

async function studio(offline){
  const listeners={},nodes={},files={},requests=[];
  let pending;
  const element=s=>{
    if(s==="#book"&&!offline)return null;
    return nodes[s]??={textContent:s==="#book"?JSON.stringify({market:spec,briefing:pack}):"",
      innerHTML:"",focus(){},scrollIntoView(){},setAttribute(){}};
  };
  const context=vm.createContext({
    document:{querySelector:element,addEventListener:(event,cb)=>listeners[event]=cb,
      body:{classList:{toggle(){}}}},
    window:{innerWidth:390,addEventListener:(event,cb)=>listeners[event]=cb,
      removeEventListener:event=>delete listeners[event]},
    FormData:class{constructor(form){return Object.entries(form.values)}},
    fetch:async(path,options)=>{
      assert.ok(!offline);
      if(path==="/api/market"){
        assert.equal(options?.method??"GET","GET");
        assert.equal(options?.body,undefined);
        return {ok:true,json:async()=>request(path)};
      }
      assert.equal(path,"/api/briefing");
      assert.equal(options.method,"POST");
      const world=JSON.parse(options.body);
      requests.push(world);
      const body=request(path,options.body);
      await pending;
      return {ok:true,json:async()=>body};
    },
    files
  });
  const run=code=>vm.runInContext(code,context);
  await run(source+`
    chrome=()=>{};refreshNote=()=>{$("#notice").innerHTML=""};
    download=(name,text)=>files[name]=text;
    cat={};data={};page="World builder";render();`);
  const input=(id,value)=>listeners.input({target:{id,value}});
  const submit=(id,values)=>listeners.submit({target:{id,values},preventDefault(){}});
  const click=(doName,extra={})=>listeners.click({target:{dataset:{do:doName,...extra},closest(){return this}}});
  const change=(id,value,files=[])=>listeners.change({target:{id,value,files}});
  const view=()=>element("#view").innerHTML;
  const note=()=>element("#notice").innerHTML;
  const current=()=>clone(run("marketSpec"));
  const preview=rows=>submit("market-csv",{rows,source:"<img src=x>"});

  assert.deepEqual(current(),spec);
  assert.match(view(),/159\.16/);
  assert.match(view(),/SIMULATED/);
  if(!offline){
    let release;
    pending=new Promise(resolve=>release=resolve);
    const old=click("marketInterview");
    await click(undefined,{omit:"0"});
    release();
    await old;
    assert.equal(run("marketBrief"),null);
    assert.doesNotMatch(view(),new RegExp(pack.trace_id.slice(0,12)));
    await click("marketUndo");
    await click("marketInterview");
    assert.deepEqual(requests.at(-1),spec);
  }
  assert.match(view(),new RegExp(pack.trace_id.slice(0,12)));
  await change("market-person","NJ");
  await change("market-question","pay");
  const answer=pack.participants.find(p=>p.id==="NJ").answers.pay;
  assert.ok(view().includes(run("esc("+JSON.stringify(answer.personal)+")")));
  await click("marketInspect");
  assert.equal(run("marketResult.branches.linked_wait[marketIndex].id"),answer.scenario);

  // CSV rows are an explicit draft, even after validation. A later keystroke voids the preview.
  await click("marketPaste");
  await input("market-rows",csv);
  assert.equal(element("#market-draft-csv").hidden,false);
  let prevented=false;
  listeners.beforeunload({preventDefault(){prevented=true}});
  assert.ok(prevented);
  await preview(csv);
  assert.deepEqual(current(),spec);
  assert.match(view(),/Preview · 2 workloads/);
  assert.match(view(),/desk, &quot;west&quot; &lt;svg&gt;/);
  assert.doesNotMatch(view(),/<img src=x>|<svg>/);
  await input("market-source","Revised");
  await click("marketApplyCSV");
  assert.match(note(),/Preview the current CSV/);
  assert.deepEqual(current(),spec);
  await preview(csv);
  await click("marketApplyCSV");
  const applied=current();
  assert.equal(listeners.beforeunload,undefined);
  assert.equal(applied.scenarios.length,2);
  assert.equal(applied.scenarios[0].id,'desk, "west" <svg>');
  assert.deepEqual(applied.scenarios[0].load,[30000,11000,15,2,0]);
  assert.equal(applied.evidence,"<img src=x>");
  assert.doesNotMatch(view(),new RegExp(pack.trace_id.slice(0,12)));
  assert.doesNotMatch(view(),/<img src=x>|<svg>/);
  if(!offline){
    await click("marketInterview");
    assert.deepEqual(requests.at(-1),applied);
    await change("market-question","pay");
    assert.doesNotMatch(view(),/<svg>/);
    assert.match(view(),/&lt;svg&gt;/);
  }
  await click("marketUndo");
  assert.deepEqual(current(),spec);
  for(const invalid of [
    csv.replace("NY,NJ","NJ,NY"),csv.replace("NY,NJ","NY,NY"),csv.replace("NY","ny"),
    csv.replace("11000",""),csv.replace("11000","1e3"),csv.replace("11000","-1"),
    csv.replace("11000","100001"),csv.replace("2,30000","0,30000"),csv.replace("2,30000","101,30000"),
    csv.replace("15,2,0","15,2"),csv.replace("15,2,0","15,2,0,1"),
    csv.replace("2025-01-02","2025-01-00"),csv.replace("2025-01-02","2025-02-09"),
    csv.replace("2025-01-02","2024-12-31"),csv.replace("2025-01-02","2025-02-30"),
    csv.replace("second",'desk, ""west"" <svg>'),csv.replace('"desk','desk'),csv.replace('"second','"sec"ond'),
    header,header+"\n"+'"too many'.concat(row,"\n").repeat(81),"x".repeat(64001)
  ]){
    element("#notice").innerHTML="";
    await preview(invalid);
    assert.equal(run("marketPreview"),null);
    assert.match(note(),/class="error"/);
    assert.deepEqual(current(),spec);
  }
  await click("marketClearCSV");
  assert.equal(listeners.beforeunload,undefined);

  await click("marketRun");
  const saved=files["market-run.json"],original=JSON.parse(saved);
  await click(undefined,{omit:"0"});
  const edited=current();
  for(const mutate of [
    d=>d.result.calls++,d=>d.result.cuts.reverse(),d=>d.result.worlds.linked.buyer.gain++,
    d=>d.result.branches.linked_wait[0].accounts[0]++,d=>d.result.branches.alone_reserve[0].weight++,
    d=>d.result.branches.linked_reserve[0].trades.push([0,1]),d=>d.result.branches.alone_wait.pop(),
    d=>d.result.extra=1,d=>delete d.result.threshold,d=>d.result=null,d=>delete d.result,d=>d.other=true,
    d=>d.world.slot_cents++
  ]){
    element("#notice").innerHTML="";
    const bad=clone(original);
    mutate(bad);
    await change("market-file","",[file(JSON.stringify(bad))]);
    assert.match(note(),/differs from the local replay|needs exactly world and result/);
    assert.deepEqual(current(),edited);
  }
  const reordered={result:Object.fromEntries(Object.entries(original.result).reverse()),world:spec};
  await change("market-file","",[file(JSON.stringify(reordered))]);
  assert.deepEqual(current(),spec);
  assert.match(view(),/Replay matched/);
  await click("marketUndo");
  assert.deepEqual(current(),edited);
  await submit("market-spec",{spec:saved});
  assert.deepEqual(current(),spec);
  assert.match(view(),/Replay matched/);

  // A redraw, an overlapping file read and an unrelated mutation all preserve unsaved fields.
  let finish;
  const slow=change("market-file","",[{size:10,text:()=>new Promise(resolve=>finish=resolve)}]);
  await input("market-json","</textarea><script>draft");
  finish(JSON.stringify(edited));
  await slow;
  assert.match(note(),/Discard JSON/);
  await change("market-shock","1");
  assert.match(view(),/&lt;\/textarea&gt;&lt;script&gt;draft/);
  assert.doesNotMatch(view(),/<script>/);
  const undo=run("marketUndo.length");
  await click("marketUndo");
  assert.equal(run("marketUndo.length"),undo);
  await input("block","90");
  await change("market-person","PA");
  assert.match(view(),/name="block"[^>]*value="90"/);
  await click("marketClearJSON");
  await click("marketReset");
  assert.match(note(),/Discard settings/);
  await click("marketClearOrder");
  await input("market-rows",csv);
  await click(undefined,{omit:"0"});
  assert.match(note(),/Clear CSV/);
  assert.deepEqual(current(),spec);
  await click("marketClearCSV");
  await change("market-file","",[file(JSON.stringify(edited))]);
  assert.deepEqual(current(),edited);

  // A valid 80-row saved run can exceed the size allowed for a bare world.
  const large={...spec,scenarios:Array.from({length:80},(_,i)=>({
    ...spec.scenarios[i%spec.scenarios.length],id:"a-long-workload-id-for-the-upper-bound-"+i
  }))};
  await submit("market-spec",{spec:JSON.stringify(large)});
  assert.deepEqual(current(),large);
  await click("marketRun");
  const bigFile=file(files["market-run.json"]);
  assert.ok(bigFile.size>64000);
  await click("marketReset");
  await change("market-file","",[bigFile]);
  assert.deepEqual(current(),large);
  assert.match(view(),/Replay matched/);
  await change("market-file","",[{size:1048577,text:()=>assert.fail("read oversized file")}]);
  assert.match(note(),/1 MiB/);
  assert.deepEqual(current(),large);
  await click("marketUndo");
  assert.deepEqual(current(),spec);
  if(offline)assert.equal(requests.length,0);
}

await studio(true);
await studio(false);
console.log("World builder passed offline and SDK checks for CSV, replay, drafts and interviews.");
