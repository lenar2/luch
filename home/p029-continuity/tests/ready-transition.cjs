'use strict';
// Run against frontend/recovery-tasks.js from the actual Home tree, with only
// offline fixtures. No account data, provider calls, consent or stored grants.
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');
const assert = require('node:assert/strict');
const script = fs.readFileSync(process.argv[2], 'utf8');
const settle = () => new Promise(resolve => setImmediate(resolve));
const readOnly = {goal_workspace_ready:true,session_ready:false};
const connected = {goal_workspace_ready:true,session_ready:true};
const scope = 'test-scope';
const feed = available => ({scope, tasks:[], available,
  task_gate:{connected:available,blocked:{}}, telegram_history_available:false});
class Box extends Map {
  get length(){return this.size}
  key(i){return [...this.keys()][i]}
  getItem(k){return this.get(k)??null}
  setItem(k,v){this.set(k,v)}
  removeItem(k){this.delete(k)}
}
function open(replies) {
  const window = {localStorage:new Box(), sessionStorage:new Box(), addEventListener(){}};
  const items = Object.create(null);
  const el = key => items[key] ??= {value:'', addEventListener(name,fn){this[name]=fn}, replaceChildren(){}};
  const document = {visibilityState:'visible', getElementById:el};
  const calls = [];
  let user = 'first';
  const request = async (path, body) => {
    calls.push([path,JSON.stringify(body)]);
    const answer = replies.shift();
    if (answer instanceof Error) throw answer;
    if (!answer) throw Error('Unexpected request');
    return answer;
  };
  vm.runInNewContext(script,{window,document, sessionStorage:window.sessionStorage,
    TextEncoder, setTimeout:()=>0, clearTimeout(){}});
  const panel = window.createHomeRecoveryTasks(request,(en,ru)=>ru,()=>user,
    {selected:()=>null,openTask(){},update(){}});
  const lines=el('core-task-lines'), button=el('core-task-submit');
  return {sync:view=>panel.sync(view), switchUser(next){user=next}, lines, button, calls,
    type(draft){lines.value=draft;lines.input()},
    assertReads(count){assert.deepEqual(calls,Array(count).fill(['core/tasks/history','{}']))}};
}
test('session becomes available while workspace stays open, then drops back to read-only',async()=>{
  const ui=open([feed(false),feed(true),feed(false)]);
  ui.sync(readOnly); await settle();
  assert.equal(ui.button.disabled,true);
  ui.type('сохранённая мысль');
  ui.sync(connected); await settle();
  assert.equal(ui.lines.value,'сохранённая мысль');
  assert.equal(ui.lines.disabled,false);
  assert.equal(ui.button.disabled,false);
  ui.sync(connected); await settle();
  ui.assertReads(2);
  ui.sync(readOnly); await settle();
  assert.equal(ui.button.disabled,true);
  assert.equal(ui.lines.disabled,false);
  assert.equal(ui.lines.value,'сохранённая мысль');
  ui.assertReads(3);
});
test('a fresh valid session snapshot can restore scope after an interrupted binding',async()=>{
  const ui=open([Object.assign(Error('no binding'),{status:403}),feed(true)]);
  ui.sync(connected); await settle();
  assert.equal(ui.lines.disabled,true);
  ui.sync(connected); await settle();
  assert.equal(ui.lines.disabled,false);
  ui.type('one');
  assert.equal(ui.button.disabled,false);
  ui.assertReads(2);
});
test('a readiness change during a history read causes one read, never a submission',async()=>{
  let finish;
  const ui=open([new Promise(r=>finish=r),feed(true)]);
  ui.sync(readOnly); ui.sync(connected); ui.sync(connected);
  ui.assertReads(1);
  finish(feed(false)); await settle();
  ui.type('never submit');
  assert.equal(ui.button.disabled,false);
  ui.assertReads(2);
});
test('deferred read from a previous identity cannot affect the new session',async()=>{
  let finish;
  const ui=open([new Promise(r=>finish=r),{...feed(false),scope:'other'}]);
  ui.sync(readOnly); ui.sync(connected);
  ui.switchUser('second'); ui.sync(readOnly); await settle();
  ui.type('draft b');
  finish(feed(true)); await settle();
  ui.assertReads(2);
  assert.equal(ui.lines.value,'draft b');
  assert.equal(ui.button.disabled,true);
});
test('catalogue changes on the same connection are reflected by a fresh gate decision',async()=>{
  const catalogue=available=>({...connected,catalog:{tools:[
    {name:'task_submit',available},{name:'task_status',available}
  ]}});
  // The actual history endpoint, not the catalogue display, controls availability.
  const ui=open([feed(false),feed(false),feed(true)]);
  ui.sync(catalogue(false)); await settle();
  ui.type('keep this');
  ui.sync(catalogue(true));await settle();
  assert.equal(ui.button.disabled,true);
  ui.sync(catalogue(false));await settle();
  assert.equal(ui.button.disabled,false);
  assert.equal(ui.lines.value,'keep this');
  ui.assertReads(3);
});
