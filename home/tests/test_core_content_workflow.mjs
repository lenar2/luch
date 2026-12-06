import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,unlink,rmdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {CONTENT_NAMES,CONTENT_DESCRIPTORS,CONTENT_REQUIREMENTS,CONTENT_SKILL_BINDINGS,
  executeContent,registerContentPort} from "../app/core_content_workflow.mjs";

const sha = b => createHash("sha256").update(b).digest("hex");
const op = (name,args) => executeContent("instagram_content_"+name,args).result;
const nextAction={kind:"registration",label:"Записаться",target:"https://example.test/registration",success_event:"registration_completed"};
const key={name:"views",unit:"count",window:"7d"};
const metric=value=>({...key,value});
const source={id:"source-1",title:"Как выбрать курс",blocks:[
  {id:"fact-1",text:"Курс состоит из четырёх занятий."},
  {id:"fact-2",text:"Запись доступна после регистрации."}
]};
const signals=[
  {id:"q1",kind:"question",topic:"Выбор курса",product:"Курс",text:"Как выбрать курс?"},
  {id:"q2",kind:"objection",topic:"выбор курса",product:"Курс",text:"Подойдёт ли новичку?"},
  {id:"s1",kind:"confirmed_sale",topic:"Выбор курса",product:"Курс",text:"Заказ",source_ref:"fixture-order-1"},
  {id:"s2",kind:"confirmed_sale",topic:"Выбор курса",product:"Курс",text:"Дубликат",source_ref:"fixture-order-1"},
  {id:"s3",kind:"confirmed_sale",topic:"Нет доказательства",text:"Без ссылки"},
  {id:"q3",kind:"question",topic:"Регистрация",text:"Где записаться?"}
];
const published=[
  {id:"r1",format:"reel",published_at:"2026-11-01T10:00:00+07:00",metrics:[metric(20)]},
  {id:"r2",format:"reel",published_at:"2026-11-02T10:00:00+07:00",metrics:[metric(80)]},
  {id:"r3",format:"reel",published_at:"2026-11-05T10:00:00+07:00",metrics:[metric(100)],creative_pattern:"Прямой вопрос перед объяснением."},
  {id:"r4",format:"reel",published_at:"2026-11-12T10:00:00+07:00",metrics:[metric(2)]}
];
const planInput={locale:"ru",timezone:"Asia/Barnaul",start_date:"2026-12-07",count:4,signals,published,
  formats:["reel","carousel","story"],goal_metric:key,next_action:nextAction};
const draftInput={locale:"ru",source,question:{id:"q1",text:"Как выбрать курс?"},
  formats:["reel","carousel","story","post"],next_action:nextAction,past_content:published,goal_metric:key};
const exportBytes=(kind,format,document,extra={})=>{
  const result=op("export",{kind,format,document,...extra}),a=result.artifact;
  const bytes=Buffer.from(a.content,"base64");
  assert.equal(bytes.length,a.bytes);assert.equal(sha(bytes),a.sha256);
  assert.equal(result.delivery.write_performed,false);
  return {bytes,a,result};
};

test("six typed descriptors cover exactly ten canonical requirement IDs",()=>{
  assert.equal(CONTENT_NAMES.length,6);
  assert.equal(new Set(CONTENT_NAMES).size,6);
  assert.deepEqual([...new Set(Object.values(CONTENT_REQUIREMENTS).flat())].sort(),
    Array.from({length:10},(_,i)=>"F"+(278+i)));
  for(const d of CONTENT_DESCRIPTORS) {
    assert.ok(d.name.startsWith("instagram_content_"));
    assert.equal(d.inputSchema.additionalProperties,false);
    assert.equal(d.annotations.openWorldHint,false);
    assert.equal(d.annotations.readOnlyHint,true);
    for(const k of ["principal","token","account","path","provider","command"])
      assert.equal(Object.hasOwn(d.inputSchema.properties,k),false);
  }
  assert.equal(CONTENT_SKILL_BINDINGS["luch-instagram-intelligence"].tool_prefix,"instagram_");
  assert.throws(()=>op("brand",{brand:{name:"X",locale:"en"},token:"no"}),/content_unknown_argument/);
});

test("brand voice is editable, literal policy checks do not certify editorial style",()=>{
  const brand={name:"Fixture",locale:"ru",voice:["спокойно"],dictionary:[{term:"дёшево",preferred:"доступно"}],
    forbidden_claims:["гарантия результата"],editorial_policy:["Не придумывать факты"],
    examples:["Выберите свой путь."],tone_variants:[{name:"мягкая",guidance:"Без давления"}]};
  const r=op("brand",{brand,candidate_texts:[{id:"draft1",text:"Дёшево! Гарантия результата."}]});
  assert.deepEqual(r.profile,brand);
  assert.deepEqual(r.checks[0].forbidden_matches,["гарантия результата"]);
  assert.equal(r.checks[0].wording_suggestions[0].preferred,"доступно");
  assert.equal(r.checks[0].review,"literal_checks_only");
});

test("rubric audit reports exact and ambiguous labels, gaps, noncomparable windows",()=>{
  const r=op("audit",{content:[
    {id:"a",format:"reel",topic:"Курс",text:"Курс",metrics:[metric(0)]},
    {id:"b",format:"reel",text:"Курс и цена",metrics:[{...metric(21),window:"24h"}]},
    {id:"c",format:"story",rubric:"offer",topic:"Цена"},
    {id:"d",format:"post"}
  ],rubrics:[{id:"learn",label:"Обучение",keywords:["курс"],target_min:2},
    {id:"offer",label:"Предложение",keywords:["цена"],target_min:1},
    {id:"support",label:"Поддержка",keywords:["поддержка"],target_min:1}],
  desired_topics:["Курс","Регистрация"],desired_formats:["carousel","story"]});
  assert.deepEqual(r.classification.map(v=>[v.id,v.rubric,v.method]),[
    ["a","learn","keyword_match"],["b",null,"ambiguous_keywords"],["c","offer","supplied_rubric"],["d",null,"unclassified"]]);
  assert.deepEqual(r.rubrics.map(v=>[v.id,v.count,v.gap]),[["learn",1,1],["offer",1,0],["support",0,1]]);
  assert.deepEqual(r.missing_topics,["Регистрация"]);
  assert.deepEqual(r.missing_formats,["carousel"]);
  assert.equal(r.metric_groups.length,2);
  assert.equal(r.metric_groups[0].mean,0);
  assert.equal(r.missing_data.metrics,2);
});

test("calendar uses source signals and comparable observations, not invented sales or times",()=>{
  const raw=executeContent("instagram_content_plan",planInput);
  const r=raw.result;
  assert.deepEqual(r,op("plan",planInput));
  assert.equal(raw.input_sha256,executeContent("instagram_content_plan",Object.fromEntries(Object.entries(planInput).reverse())).input_sha256);
  assert.deepEqual(r.themes[0].source_ids,["q1","q2","s1"]);
  assert.equal(r.themes[0].supplied_confirmed_sales,1);
  assert.deepEqual(r.unverified_sale_ids,["s3"]);
  assert.deepEqual(r.duplicate_sale_ids,["s2"]);
  assert.equal(r.cadence.recommended_interval_days,2);
  assert.equal(r.cadence.comparison.sample_count,3);
  assert.deepEqual(r.cadence.comparison.selected_ids,["r3","r2"]);
  assert.deepEqual(r.plan.items.map(i=>i.date),["2026-12-07","2026-12-09","2026-12-11","2026-12-13"]);
  assert.deepEqual(r.plan.items.map(i=>i.hook),["Как выбрать курс?","Где записаться?","Подойдёт ли новичку?","Где записаться?"]);
  assert.equal(r.next_action.verification,"specified_not_executed");
  const fallback=op("plan",{...planInput,published:[],signals:[signals[0]]});
  assert.equal(fallback.cadence.recommended_interval_days,null);
  assert.equal(fallback.cadence.used_basis,"editorial_default_no_statistics");
  assert.equal(op("plan",{...planInput,signals:[]}).status,"insufficient_supplied_signals");
  assert.equal(op("plan",{...planInput,preferred_interval_days:5}).cadence.used_interval_days,5);
  assert.throws(()=>op("plan",{...planInput,start_date:"2026-02-31"}),/content_invalid_date/);
  assert.throws(()=>op("plan",{...planInput,signals:[signals[0],signals[0]]}),/content_duplicate_record/);
});

test("drafts preserve approved wording in every format and link only comparable past metrics",()=>{
  const r=op("draft",draftInput);
  assert.equal(r.bundle.drafts.length,4);
  for(const d of r.bundle.drafts){
    assert.deepEqual(d.sections.filter(s=>s.stage==="body").map(s=>s.screen_text),source.blocks.map(b=>b.text));
    assert.deepEqual(d.sections.flatMap(s=>s.approved_block_ids),["fact-1","fact-2"]);
    assert.equal(d.sections[0].source_ids[0],"q1");
    assert.equal(d.sections.at(-1).stage,"cta");
    assert.deepEqual(d.next_action,nextAction);
  }
  const first=r.bundle.drafts[0];
  assert.equal(first.sections.filter(s=>s.stage==="body")[0].narration,source.blocks[0].text);
  assert.equal(r.checks[0].creative_reference.id,"r3");
  assert.ok(first.sections[0].visual_direction.includes(published[2].creative_pattern));
  assert.equal(r.checks[1].creative_reference,null);
  assert.equal(r.checks[0].next_action.verification,"specified_not_executed");
  assert.equal(op("draft",{locale:"en",source,formats:["story"]}).checks[0].next_action.verification,"not_configured");
  const withVisual=op("draft",{...draftInput,formats:["reel"],source:{...source,blocks:[
    {...source.blocks[0],screen_text:"Четыре занятия",visual_brief:"Предоставленный кадр программы курса"},
    source.blocks[1]]}}).bundle.drafts[0].sections[1];
  assert.equal(withVisual.screen_text,"Четыре занятия");
  assert.equal(withVisual.narration,source.blocks[0].text);
  assert.ok(withVisual.visual_direction.includes("Предоставленный кадр программы курса"));
});

const asset={id:"v",type:"video",mime:"video/mp4",width:1080,height:1920,bytes:12345,duration_ms:12000,
  visual_description:"Обложка курса с заголовком"};
// Deliberately synthetic: these are supplied fixture constraints, not claimed Meta limits.
const policy={source_ref:"fixture-policy",format:"reel",available:true,min_items:1,max_items:1,
  media:[{type:"video",available:true,mime_types:["video/mp4"],min_width:720,max_width:1920,
    min_height:1280,max_height:3840,min_aspect:0.5,max_aspect:0.7,max_bytes:100000,
    min_duration_ms:1000,max_duration_ms:30000}],max_caption_chars:400,max_hashtags:3,max_alt_chars:200,requires_alt_text:true};

test("preflight verifies supplied physical metadata and prepares caption, tags and alt text",()=>{
  const r=op("preflight",{format:"reel",media:[asset],rules:policy,approved_caption_blocks:source.blocks.map(b=>b.text),
    hashtags:["#Курс","курс","Новый курс"],next_action:nextAction});
  assert.equal(r.status,"pass_on_supplied_metadata");
  assert.equal(r.provider_status,"provided_policy_not_live_verified");
  assert.equal(r.media_bytes_inspected,false);
  assert.equal(r.media[0].aspect_ratio,1080/1920);
  assert.equal(r.metadata.alt_text[0].text,asset.visual_description);
  assert.deepEqual(r.metadata.hashtags,["#Курс","#Новый_курс"]);
  assert.ok(r.metadata.caption.includes(nextAction.target));
  const bad=op("preflight",{format:"reel",media:[{...asset,mime:"image/jpeg",width:100,bytes:0,duration_ms:90000}],
    rules:policy,caption:"Fixture",hashtags:["#bad!"]});
  assert.equal(bad.status,"needs_correction");
  assert.ok(bad.media[0].checks.filter(c=>c.status==="fail").length>=4);
  const missing=op("preflight",{format:"reel",media:[{id:"x",type:"video"}]});
  assert.equal(missing.status,"not_configured");assert.equal(missing.provider_status,"not_configured");
  assert.equal(missing.metadata.alt_text[0].text,null);
  assert.throws(()=>op("preflight",{format:"story",media:[asset],rules:policy}),/content_format_policy_mismatch/);
});

test("editable plan, source scripts and report actually serialize to compatible file bytes",()=>{
  const plan=structuredClone(op("plan",planInput).plan);
  plan.items[0].title='=Тема, "правка"';
  plan.items[0].date="2026-12-08";
  const csv=exportBytes("plan","csv",plan);
  assert.ok(csv.bytes.toString().includes('"'+"'"+'=Тема, ""правка"""'));
  assert.ok(csv.bytes.toString().includes("2026-12-08"));
  const stamp={exported_at:"2026-12-07T00:00:00+07:00"};
  const ics=exportBytes("plan","ics",plan,stamp);
  assert.ok(ics.bytes.toString().includes("DTSTART;VALUE=DATE:20261208\r\n"));
  assert.ok(ics.bytes.toString().includes("DTSTAMP:20261206T170000Z\r\n"));
  assert.equal(ics.bytes.toString().match(/BEGIN:VEVENT/g).length,plan.items.length);
  assert.ok(ics.bytes.toString().split("\r\n").every(s=>Buffer.byteLength(s)<=75));
  assert.deepEqual(ics.bytes,exportBytes("plan","ics",plan,stamp).bytes);
  const json=exportBytes("plan","json",plan);
  assert.deepEqual(JSON.parse(json.bytes.toString()),plan);
  const bundle=op("draft",draftInput).bundle;
  const markdown=exportBytes("drafts","markdown",bundle).bytes.toString();
  assert.ok(markdown.includes(source.blocks[0].text));assert.ok(markdown.includes("Approved blocks: fact-1"));
  assert.deepEqual(JSON.parse(exportBytes("report","json",{audit:"проверка"}).bytes.toString()),{audit:"проверка"});
  assert.throws(()=>op("export",{kind:"plan",format:"ics",document:plan}),/content_missing_argument/);
});

// Use the runtime's actual injected z when it is available; local standalone
// smoke builds the same raw-shape contract without fetching dependencies.
function zodShapeFixture() {
  const node=(type,extra={})=>{
    const r={type,...extra};
    for(const key of ["min","max","regex","int","strict","passthrough","optional"])
      r[key]=(...args)=>{r[key+"_value"]=args.length?args[0]:true;return r;};
    return r;
  };
  return {object:shape=>node("object",{shape}),array:item=>node("array",{item}),
    string:()=>node("string"),number:()=>node("number"),boolean:()=>node("boolean"),enum:values=>node("enum",{values})};
}
test("same registrar composes into two normal wrapped Core registrars without changing grants",async()=>{
  const z=process.env.LUCH_ZOD_REFERENCE?(await import(pathToFileURL(process.env.LUCH_ZOD_REFERENCE))).z:zodShapeFixture();
  const jsonText=value=>({content:[{type:"text",text:JSON.stringify(value)}]});
  for(const port of [9253,9254]){
    const handlers=new Map(),disabled=new Set(["instagram_content_plan"]);
    const wrapped={registerTool(name,options,handler){handlers.set(name,{options,handler:args=>
      disabled.has(name)?Promise.resolve({isError:true,content:[{type:"text",text:"existing_not_authorized"}]}):handler(args)});}};
    registerContentPort(wrapped,{z,jsonText,appToolMeta:{fixture:true}});
    assert.deepEqual([...handlers.keys()],CONTENT_NAMES);
    assert.equal(handlers.get("instagram_content_plan").options.inputSchema.start_date!==undefined,true);
    assert.equal((await handlers.get("instagram_content_plan").handler(planInput)).isError,true);
    disabled.clear(); // fixture simulates a grant supplied only by the existing owner
    const reply=await handlers.get("instagram_content_plan").handler(planInput);
    assert.equal(JSON.parse(reply.content[0].text).result.plan.items[0].hook,"Как выбрать курс?",String(port));
    assert.equal((await handlers.get("instagram_content_plan").handler({...planInput,account:"forbidden"})).isError,true);
  }
});

// Optional exact historical files-provider.mjs from the canonical immutable
// repository. No paired device, remote path or account is touched.
test("artifact can be created/read back using the existing files-provider contract",{
  skip:!process.env.LUCH_FILES_PROVIDER_REFERENCE
},async()=>{
  const ref=await import(pathToFileURL(process.env.LUCH_FILES_PROVIDER_REFERENCE));
  const {a,result}=exportBytes("plan","csv",op("plan",planInput).plan);
  const dir=await mkdtemp(join(tmpdir(),"luch-e1-fixture-")),path=join(dir,a.file_name);
  try {
    const written=await ref.executeFiles("files_write",{...result.delivery.arguments,path,content:a.content});
    assert.equal(written.result.sha256,a.sha256);
    const read=await ref.executeFiles("files_read",{operation:"read",path,encoding:"base64"});
    assert.equal(read.result.data,a.content);assert.equal(read.result.sha256,a.sha256);
    assert.equal(read.result.truncated,false);
  }finally{await unlink(path).catch(()=>{});await rmdir(dir);}
});
