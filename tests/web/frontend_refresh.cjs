// Runs the actual app.js with a minimal DOM/fetch fixture; no browser or network.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const root = path.resolve(__dirname, "../..");
const source = fs.readFileSync(process.argv[2] || path.join(root,"src/byte_app/static/app.js"), "utf8");
const html = fs.readFileSync(path.join(root,"src/byte_app/static/index.html"),"utf8");

class Element {
  constructor(tag) { this.tagName=tag.toUpperCase(); this.children=[]; this.handlers={}; this._text=""; this.value=""; this.hidden=false; this.disabled=false; }
  set textContent(value) { this._text=String(value); this.children=[]; }
  get textContent() { return this._text+this.children.map(child=>child.textContent).join(""); }
  replaceChildren(...children) { this._text=""; this.children=[...children]; if(this.tagName==="SELECT")this.value=""; }
  append(...children) { this.children.push(...children); }
  addEventListener(type, callback) { (this.handlers[type] ||= []).push(callback); }
  scrollIntoView() {}
  async click() { assert.equal(this.disabled,false,"button unexpectedly disabled"); for(const fn of this.handlers.click || [])await fn(); }
}

async function fixture() {
  const elements=new Map(), all=[];
  for(const match of html.matchAll(/<([a-z]+)\b[^>]*\bid="([^"]+)"/gi)) {const el=new Element(match[1]);elements.set(match[2],el);all.push(el);}
  const old={status:"available",record_id:"old",question:"Allowed original question",answer:"ORIGINAL_ALLOWED_TEXT",citations:[{paragraph_id:"old-p",version_id:"v-old",source_key:{namespace:"synthetic",upstream_source_id:"original"}}]};
  const added={paragraph_id:"new-p",version_id:"v-new",source_key:{namespace:"synthetic",upstream_source_id:"supplement"}};
  const newer={...old,record_id:"new",answer:"REVOKED_NEW_ANSWER",citations:[...old.citations,added]};
  const scenario={revoked:false,failState:false,calls:[]};
  function currentState() {return {status:"available",token:"fake-local-token",workspace:"fixture",mode:"stub",reserved:2,remaining:null,
    records:(scenario.revoked?[old]:[old,newer]).map(r=>({record_id:r.record_id,question:r.question})),
    issues:[{issue_id:"issue",gap:"ALLOWED_ORIGINAL_GAP",question:old.question,input_status:"available",publication_status:scenario.revoked?"unavailable":"publication_linked",attempt_status:scenario.revoked?"unavailable":"completed"}]};}
  const context=vm.createContext({document:{getElementById:id=>elements.get(id),createElement:tag=>{const el=new Element(tag);all.push(el);return el;},querySelectorAll:()=>all.filter(el=>["BUTTON","SELECT"].includes(el.tagName))},
    window:{confirm:()=>true},fetch:async(url,options={})=>{
      scenario.calls.push({url,method:options.method || "GET"});
      let value;
      const data=options.body?JSON.parse(options.body):{};
      if(url==="/api/state") { if(scenario.failState)return {ok:false}; value=currentState(); }
      else if(url==="/api/confirm")value={status:"already_recorded"};
      else if(url==="/api/answer")value=data.record_id==="old"?old:scenario.revoked?{status:"unavailable"}:newer;
      else if(url==="/api/compare")value=scenario.revoked?{status:"unavailable"}:{status:"available",old,new:newer,added_citations:[added]};
      else if(url==="/api/citation")value=scenario.revoked?{status:"unavailable"}:{status:"available",current_title:"REVOKED_SOURCE_TITLE",current_identity:{publication_class:"personal_input",publisher_id:"personal"},source:{version_id:"v-new",paragraph:{id:"new-p",text:"REVOKED_SOURCE_TEXT"},published_at:"t",effective_from:"t",ingested_at:"t"}};
      else if(url==="/api/ask") {value={...newer,status:"saved",model_calls:1};scenario.revoked=true;}
      else if(url==="/api/resume") {value={status:"completed",answer:newer,model_calls:1};scenario.revoked=true;}
      else throw new Error("unexpected fetch: "+url);
      return {ok:true,json:async()=>structuredClone(value)};
    }});
  await vm.runInContext(source,context,{filename:"actual-app.js"});
  async function paint() {
    elements.get("records").value="new";
    await elements.get("view").click();
    assert.match(elements.get("answer").textContent,/REVOKED_NEW_ANSWER/);
    elements.get("issues").value="issue";
    await elements.get("compare").click();
    assert.match(elements.get("new-answer").textContent,/REVOKED_NEW_ANSWER/);
    const citation=elements.get("new-answer").children.filter(el=>el.tagName==="BUTTON").at(-1);
    await citation.click();
    assert.match(elements.get("citation").textContent,/REVOKED_SOURCE_TEXT/);
    assert.ok(elements.get("comparison-note").textContent);
  }
  function emptyPanels() {
    for(const id of ["answer","citation","old-answer","new-answer","comparison-note"])
      assert.equal(elements.get(id).textContent,"","stale read panel: "+id);
  }
  return {elements,scenario,paint,emptyPanels};
}

(async()=>{
  const results=[];
  for(const selected of ["old","new"]) {
    const f=await fixture();await f.paint();
    f.elements.get("records").value=selected;
    f.scenario.revoked=true;
    f.elements.get("statement").value="repeat same existing input";
    await f.elements.get("confirm").click();
    f.emptyPanels();
    assert.equal(f.elements.get("issues").value,"issue","original issue must survive");
    assert.match(f.elements.get("issue-state").textContent,/ALLOWED_ORIGINAL_GAP/);
    assert.match(f.elements.get("issue-state").textContent,/不可用/);
    assert.ok(!f.elements.get("records").children.some(el=>el.value==="new"));
    assert.ok(!f.scenario.calls.some(call=>["/api/ask","/api/resume","/api/publish"].includes(call.url)));
    f.elements.get("records").value="old";
    await f.elements.get("view").click();
    assert.match(f.elements.get("answer").textContent,/ORIGINAL_ALLOWED_TEXT/);
    assert.ok(![...f.elements.values()].some(el=>el.textContent.includes("REVOKED_")));
    results.push("repeat-confirm-refresh-selected-"+selected);
  }
  const failed=await fixture();await failed.paint();failed.scenario.failState=true;
  failed.elements.get("statement").value="repeat input";
  await failed.elements.get("confirm").click();failed.emptyPanels();
  results.push("failed-refresh-clears-panels");
  for(const action of ["ask","resume"]) {
    const f=await fixture();
    f.elements.get("issues").value="issue";f.elements.get("question").value="q";
    await f.elements.get(action).click();f.emptyPanels();
    assert.equal(f.scenario.calls.filter(c=>c.url==="/api/"+action).length,1);
    results.push(action+"-response-not-restored-after-revocation");
  }
  console.log(JSON.stringify({actual_script:"src/byte_app/static/app.js",passed:results.length,scenarios:results,external_requests:0,model_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
