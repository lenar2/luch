import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {executeOfficeArtifact, OFFICE_ARTIFACT_NAMES, OFFICE_ARTIFACT_REQUIREMENTS, OFFICE_ARTIFACT_SKILLS, OFFICE_ARTIFACT_DESCRIPTORS} from "../app/core_office_artifacts_e7.mjs";
const create="office_presentation_create", edit="office_presentation_edit";
const shape=text=>({kind:"text",x:60,y:50,w:880,h:120,text,size:30,color:"143C43"});
const series=(name,values)=>({name,values});
const chart=(chart_type,series,number_format="general")=>({kind:"chart",x:80,y:200,w:840,h:650,chart_type,categories:["Jan","Feb","Mar"],series,number_format});
const deck={slides:[{shapes:[shape("Cedar SaaS · Quarterly business review")]},{shapes:[shape("Quarter: revenue 370k | costs 275k | profit 95k USD")]},{shapes:[shape("Monthly revenue and expenses"),chart("column",[series("Revenue",[100,120,150]),series("Expenses",[80,90,105])])]},{shapes:[shape("Operating margin trend"),chart("line",[series("Operating margin",[.2,.25,.3])],"percent")]},{shapes:[shape("Customer counts"),chart("line",[series("Customers",[400,450,500])])]},{shapes:[shape("Decision: review revenue concentration before increasing recurring spend.")]}]};
function bytes(reply){
 assert.equal(reply.ok,true,JSON.stringify(reply));
 assert.deepEqual(reply.requirement_ids,["F224"]);
 const x=reply.result.export;
 assert.equal(x.status,"export_bytes_prepared");
 assert.equal(x.artifact.media_type,"application/vnd.openxmlformats-officedocument.presentationml.presentation");
 assert.equal(x.delivery.tool,"files_write");assert.equal(x.delivery.readback_tool,"files_read");assert.equal(x.delivery.write_performed,false);
 const b=Buffer.from(x.artifact.content,"base64");
 assert.equal(b.length,x.artifact.bytes);
 assert.equal(createHash("sha256").update(b).digest("hex"),x.artifact.sha256);
 assert.equal(x.delivery.expected_sha256,x.artifact.sha256);
 return b;
}
const a=await executeOfficeArtifact(create,deck);const before=bytes(a);assert.deepEqual(a.result.editable_source,deck);
const next=structuredClone(deck);
next.slides[1].shapes[0].text="Quarter: revenue 380k | costs 275k | profit 105k USD";
next.slides[2].shapes[1].series[0].values[2]=160;
next.slides[3].shapes[1].series[0].values[2]=55/160;
let retained=a.result.editable_source,b;
for(const i of [1,2,3]){
 b=await executeOfficeArtifact(edit,{spec:retained,index:i,slide:next.slides[i]});
 bytes(b);retained=b.result.editable_source;
}
assert.deepEqual(retained,next);const after=bytes(b);
assert.notDeepEqual(before,after);
const out=execFileSync("python3",["-B","-E","-S","-c","import json,zipfile,io,sys,base64,xml.etree.ElementTree as E; data=json.load(sys.stdin); a=zipfile.ZipFile(io.BytesIO(base64.b64decode(data['before'])));b=zipfile.ZipFile(io.BytesIO(base64.b64decode(data['after']))); assert a.testzip() is None and b.testzip() is None; assert all(a.read(n)==b.read(n) for n in a.namelist() if not any(k in n for k in ('slide2.xml','chart3_3','chart4_3'))); ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}; r=E.fromstring(b.read('ppt/charts/chart3_3.xml')); vals=[float(v.text) for v in r.findall('.//c:ser/c:val/c:numRef/c:numCache/c:pt/c:v',ns)]; assert vals==[100,120,160,80,90,105]; assert len([n for n in b.namelist() if n.startswith('ppt/charts/chart') and n.endswith('.xml')])==3; assert len([n for n in b.namelist() if n.endswith('.xlsx')])==3; print(json.dumps({'native_charts':3,'embedded_workbooks':3,'untouched_parts_match':True,'revised_chart_values':vals}))"],{encoding:"utf8",input:JSON.stringify({before:before.toString("base64"),after:after.toString("base64")})});
assert.equal((await executeOfficeArtifact(create,{...deck,path:"unexpected"})).error,"unknown_argument");
const wrong=structuredClone(deck);wrong.slides[2].shapes[1].series[0].values=[1,2];assert.equal((await executeOfficeArtifact(create,wrong)).error,"invalid_office_source_data");
const unknown=structuredClone(deck);unknown.slides[2].shapes[1].destination="unexpected";assert.equal((await executeOfficeArtifact(create,unknown)).error,"invalid_argument");
assert.equal((await executeOfficeArtifact(edit,{spec:deck,index:19,slide:deck.slides[0]})).error,"invalid_office_source_data");
for(const name of [create,edit]){assert.equal(OFFICE_ARTIFACT_NAMES.filter(x=>x===name).length,1);assert.deepEqual(OFFICE_ARTIFACT_REQUIREMENTS[name],["F224"]);assert.equal(OFFICE_ARTIFACT_SKILLS[name],"luch-office-intelligence");assert.equal(OFFICE_ARTIFACT_DESCRIPTORS.find(x=>x.name===name).inputSchema.additionalProperties,false);}
console.log(JSON.stringify({ok:true,created:b.result.export.artifact.file_name,sha256:b.result.export.artifact.sha256,bytes:after.length,strict_input_rejections:4,...JSON.parse(out),write_performed:false}));
