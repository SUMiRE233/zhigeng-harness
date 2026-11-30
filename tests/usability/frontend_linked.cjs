const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const dir=path.resolve(__dirname,'../web');
const prefix=fs.readFileSync(path.join(dir,'frontend_refresh.cjs'),'utf8').split('\n(async()=>{')[0];
const fixture=new Function('require','__dirname',prefix+'\nreturn fixture;')(require,dir);
(async()=>{
 const original=vm.createContext,calls=[];let revoked=false,pause=null;
 const refs=[{paragraph_id:'p1',version_id:'v1',source_key:{namespace:'local',upstream_source_id:'alpha'}},{paragraph_id:'p2',version_id:'v2',source_key:{namespace:'local',upstream_source_id:'beta'}}];
 const blocks=[{kind:'conclusion',text:'**原样结论** <img src=x onerror=bad()>',citation_indices:[2,1]},{kind:'gap',text:'仍需本人确认的边界',citation_indices:[1]}];
 const linked={status:'available',record_id:'new',project:'A',question:'原问题',answer:blocks.map(b=>b.text).join('\n\n'),answer_mode:'linked',blocks,citations:refs};
 vm.createContext=sandbox=>{
  const base=sandbox.fetch;
  sandbox.fetch=async(url,options={})=>{
   const data=options.body?JSON.parse(options.body):{};calls.push({url,data});
   if(url==='/api/ask')return {ok:true,json:async()=>data.answer_mode==='linked'?{...linked,status:'saved',model_calls:1}:{status:'saved',record_id:'new',project:'A',question:'legacy',answer:'未绑定旧正文',citations:refs,model_calls:1}};
   if(url==='/api/estimate')return {ok:true,json:async()=>({status:'ready',character_count:1000,character_limit:200000,model_calls:0})};
   if(url==='/api/answer')return {ok:true,json:async()=>linked};
   if(url==='/api/citation'){
    if(pause){const current=pause;pause=null;current.start();await current.response;}
    return {ok:true,json:async()=>revoked?{status:'unavailable'}:{status:'available',current_title:data.index===0?'来源Alpha':'来源Beta',current_identity:{publication_class:'personal_input',publisher_id:'本人合成'},source:{version_id:refs[data.index].version_id,paragraph:{id:refs[data.index].paragraph_id,text:data.index===0?'原文Alpha <script>no execution</script>':'原文Beta'},published_at:'t',effective_from:'t',ingested_at:'t'}}};
   }
   const response=await base(url,options);
   if(url!=='/api/state')return response;
   const value=await response.json();if(revoked){value.records=value.records.filter(r=>r.record_id==='old');value.issues[0].attempt_status='unavailable';}
   return {ok:true,json:async()=>value};
  };
  return original(sandbox);
 };
 let f;try{f=await fixture();}finally{vm.createContext=original;}
 // The fixture reads new IDs from production HTML. Presence must NOT opt in.
 assert.ok(f.elements.has('linked-mode'));assert.notEqual(f.elements.get('linked-mode').checked,true);
 f.elements.get('question').value='旧默认问题';await f.elements.get('ask').click();
 assert.ok(!('answer_mode' in calls.find(c=>c.url==='/api/ask').data));
 assert.match(f.elements.get('answer').textContent,/未推断结论与引用对应/);
 f.elements.get('linked-mode').checked=true;
 for(const handler of f.elements.get('linked-mode').handlers.change)await handler();
 f.elements.get('question').value='新分块问题';await f.elements.get('estimate-new').click();
 assert.equal(calls.find(c=>c.url==='/api/estimate').data.answer_mode,'linked');
 await f.elements.get('ask').click();
 assert.equal(calls.filter(c=>c.url==='/api/ask').at(-1).data.answer_mode,'linked');
 let sections=f.elements.get('answer').children.filter(el=>el.className==='answer-block');assert.equal(sections.length,2);
 assert.equal(f.elements.get('answer').textContent.split(blocks[0].text).length-1,1,'body rendered once');
 const buttons=section=>section.children.filter(el=>el.tagName==='BUTTON');
 await buttons(sections[0])[0].click();
 assert.equal(calls.filter(c=>c.url==='/api/citation').at(-1).data.index,1);
 assert.match(f.elements.get('citation').textContent,/结论 1 的引用 \[2\].*原样结论/s);
 assert.match(f.elements.get('citation').textContent,/来源Beta/);assert.equal(sections[0].className,'answer-block selected');
 await buttons(sections[1])[0].click();
 assert.equal(calls.filter(c=>c.url==='/api/citation').at(-1).data.index,0);
 assert.match(f.elements.get('citation').textContent,/来源Alpha/);assert.match(f.elements.get('citation').textContent,/<script>no execution<\/script>/);
 assert.equal(sections[0].className,'answer-block');assert.equal(sections[1].className,'answer-block selected');
 await f.elements.get('citation-close').click();assert.equal(f.elements.get('citation').textContent,'');assert.equal(sections[1].className,'answer-block');
 let start,release;const waiting=new Promise(resolve=>start=resolve),response=new Promise(resolve=>release=resolve);
 pause={start,response};const pending=buttons(sections[0])[0].click();await waiting;
 f.elements.get('linked-mode').checked=false;
 for(const handler of f.elements.get('linked-mode').handlers.change)await handler();
 release();await pending;f.emptyPanels();
 f.elements.get('records').value='new';await f.elements.get('view').click();
 sections=f.elements.get('answer').children.filter(el=>el.className==='answer-block');
 await buttons(sections[0])[1].click();revoked=true;
 await buttons(sections[0])[0].click();
 for(const id of ['answer','old-answer','new-answer','comparison-note'])assert.equal(f.elements.get(id).textContent,'');
 assert.equal(f.elements.get('citation').textContent,'当前无权展开引用');
 assert.ok(!f.elements.get('citation').textContent.includes('原文Alpha'));
 assert.equal(sections[0].className,'answer-block');assert.equal(f.elements.get('citation-close').hidden,true);
 console.log(JSON.stringify({passed:6,scenarios:['new-dom-not-auto-opt-in','explicit-prompt-mode-estimate','number-binding-multirefs-repeat','literal-untrusted-text-close','delayed-citation-after-switch-discarded','revocation-clears-linkage'],model_requests:0,network_requests:0}));
})().catch(error=>{console.error(error);process.exitCode=1;});
