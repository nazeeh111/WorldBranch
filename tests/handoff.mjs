// Exercise just the scripts embedded in a custom export, with networking disabled.
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const html=fs.readFileSync(process.argv[2],"utf8");
const payload=html.match(/<script type="application\/json" id="book">(.+?)<\/script>/s)[1];
const book=JSON.parse(payload);
assert.equal(book.openMarket,true);
assert.doesNotMatch(payload,/<|<\/script>/);
const scripts=[...html.matchAll(/<script>(.+?)<\/script>/gs)].map(m=>m[1]).join("\n");
const listeners={},nodes=new Map();
function querySelector(name){
  if(!nodes.has(name))nodes.set(name,{
    id:name.slice(1),textContent:name==="#book"?payload:"",innerHTML:"",
    setAttribute(){},removeAttribute(){},scrollIntoView(){},focus(){},querySelector(){return null},
  });
  return nodes.get(name);
}
const app=vm.createContext({
  window:{innerWidth:1120,addEventListener(){},scrollTo(){}},
  document:{querySelector,querySelectorAll:()=>[],body:{classList:{toggle(){}}},
    addEventListener:(key,handler)=>listeners[key]=handler},
  fetch(){throw Error("Portable handoff used the network.")},
});
const run=s=>vm.runInContext(s,app);
const click=dataset=>listeners.click({target:{dataset,closest(){return this}}});
const noError=()=>assert.doesNotMatch(querySelector("#notice").innerHTML,/class="error"/);
const view=()=>querySelector("#view").innerHTML;
await run(scripts.replace("start().catch(error);","start();"));
noError();
assert.equal(run("page"),"World builder");
assert.deepEqual(JSON.parse(run("JSON.stringify(marketSpec)")),book.market);
assert.ok(view().includes(run("esc(marketSpec.title)")));
assert.doesNotMatch(view(),/<script>/);
assert.ok(run("Boolean(marketPack())"));
if(book.market.agents.length<=8){
  await click({do:"marketCouncil"});
  noError();
  assert.equal(run("page"),"Agent council");
  assert.equal(run("councilSelection().run.title"),book.market.title);
  assert.equal(run("councilSelection().world.profiles.length"),2**book.market.agents.length);
  await click({council:"example"});
  noError();
  await run("councilReprice(775,15)");
  assert.equal(run("councilSelection().run.title"),book.referenceMarket.title);
  assert.equal(run("councilSelection().world.profiles[0].offices[0].gain_cents"),53204);
  await click({go:"World builder"});
  assert.equal(run("marketSpec.title"),book.market.title);
}
await click({case:Object.keys(book.cases)[0]});
noError();
assert.equal(run("page"),"Decision");
assert.ok(run("first().id===data.id"));
console.log("Custom book opened, applied and restored the original claims decision offline.");
