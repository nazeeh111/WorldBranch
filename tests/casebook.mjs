// Unit tests for generated HTML fragments. Does not start a browser.
import fs from "node:fs";
import vm from "node:vm";
import assert from "node:assert/strict";
const path = process.argv[2] || "output/casebook.html";
const html = fs.readFileSync(path, "utf8");
const script=fs.readFileSync("worldbranch/static/studio.js","utf8");
assert.ok(html.includes(script.trim()), "embed the current studio source");
assert.ok(!html.includes("<script src="));
assert.equal((html.match(/data:font\/woff2/g)||[]).length,4);
const payload=html.match(/<script type="application\/json" id="book">(.+?)<\/script>/s)[1];
const book=JSON.parse(payload);
const byId={"#book":{textContent:payload}};
const context=vm.createContext({
  document: {querySelector:s=>byId[s]??={},addEventListener:()=>{}},
  window:{innerWidth:1440,addEventListener:()=>{}},assert
});
const noiseScript=fs.readFileSync("worldbranch/static/noise.js","utf8");
assert.ok(html.includes(noiseScript.trim()));
const marketScript=fs.readFileSync("worldbranch/static/market.js","utf8");
assert.ok(html.includes(marketScript.trim()));
const switchesScript=fs.readFileSync("worldbranch/static/reversals.js","utf8");
assert.ok(html.includes(switchesScript.trim()));
const code=switchesScript+"\n"+marketScript+"\n"+noiseScript+"\n"+script.split('start().catch(error);')[0];
new vm.Script(code+`
cat=book.catalog;
study=book.study;extra=book.extra;
for (const caseName of Object.keys(book.cases)){
 [day,office]=caseName.split("/");
 for(key of Object.keys(book.cases[caseName])){
  if(key==="pool"){
    for(pool of Object.values(book.cases[caseName].pool))assert.ok(service().includes("Service pool"));
    continue;
  }
  data=book.cases[caseName][key].run;
  const record=book.cases[caseName][key].settle;
  assert.equal(data.id,record.forecast_id);
  world=data.checkpoint.world;
  const pair=data.branches.trace.branches;
  assert.equal(pair.wait.length,pair.reserve.length);
  assert.ok(pair.wait.every((v,i)=>v.demand===pair.reserve[i].demand));
  assert.ok(Math.abs(data.branches.gain-data.checkpoint.forecast.gain)<1e-6);
  for(const width of [390,768,1440]){
   window.innerWidth=width;
   for (const view of [decision,network,branches,timeline,evidence,experiments]){
     const content=view();
     assert.ok(content.includes("<h1>"),view.name);
     assert.doesNotMatch(content,/NaN|undefined|Infinity|--[0-9]+Z/);
   }
  }
  settled=record;
  assert.ok(settlement().includes(record.status==="open"?"Open forecast":"Brier"));
  settled=null;
 }
}
reversalData=book.switches;
for(filters.comparison of reversalData.comparators){
  for(filters.reveal of [false,true]){
    const html=reversalView();
    assert.doesNotMatch(html,/NaN|undefined|Infinity/);
    assert.equal(filteredReversals().rows.length,study.paired[filters.comparison].flips);
  }
}
stageMarket(book.market,true);
for(const width of [390,768,1440]){
 window.innerWidth=width;
 assert.match(marketView(),/New York overflow desk/);
 assert.doesNotMatch(marketView(),/NaN|undefined|Infinity/);
}
for(const [i,entry] of book.noise.entries()){
 pairIndex=i;pairRun=entry.run;
 for(const width of [390,768,1440]){
  window.innerWidth=width;
  const panel=pairExperiment();
  assert.ok(panel.includes("<h1>Paired errors"));
  assert.doesNotMatch(panel,/NaN|undefined|Infinity/);
 }
}
for(quantum of book.bell){
 assert.ok(circuits().includes("Matched trials"));
}
`).runInContext(context);
console.log(Object.keys(book.cases).length,"cases, 5 standard networks plus available stress cases, 3 widths and",book.bell.length,"Bell settings passed fragment checks");
