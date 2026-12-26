const vm=require('node:vm'), assert=require('node:assert/strict'), fs=require('node:fs');
const src=fs.readFileSync(process.argv[2],'utf8');
const script=src.match(/static let accountOverviewScript = """\n([\s\S]*?)\n    """/)[1].split('\n').map(l=>l.slice(4)).join('\n');
let count=0;
function run(opts, expected, clicks, scroll) {
 const log=[];
 const el=(name,shown=true,disabled=false)=>({shown,disabled,closest(){return this.shown?null:{}},getClientRects(){return this.shown?[{}]:[]},scrollIntoView(){log.push('scroll:'+name)},click(){log.push('click:'+name)},classList:{contains:s=>s==='nav-link'}});
 const work=el('workspace',!!opts.auth), pane=el('pane',!!opts.overview), card=el('card',!opts.noCard), balance=el('balance',!opts.noBalance), login=el('login',!!opts.login);
 work.querySelector=()=>pane; pane.querySelector=()=>opts.noCard?null:card; card.querySelector=()=>opts.noBalance?null:balance;
 const nav=el('nav',!opts.collapsed,!!opts.navDisabled); nav.click=()=>{log.push('click:nav');pane.shown=true};
 const shortcut=el('loginShortcut',!opts.noShortcut,!!opts.shortcutDisabled); shortcut.click=()=>{log.push('click:loginShortcut'); if(!opts.noReveal) login.shown=true};
 const doc={getElementById:id=>({workspace:work,'login-pane':login}[id]||null),querySelectorAll:s=>s.includes('data-go')?[nav]:[shortcut]};
 assert.equal(vm.runInNewContext(script,{document:doc}),expected);
 assert.deepEqual(log,[...clicks.map(x=>'click:'+x),...scroll.map(x=>'scroll:'+x)]); count++;
}
run({auth:true,overview:true},'account',[],['card']);
run({auth:true,collapsed:true},'account',['nav'],['card']);
run({auth:true,navDisabled:true},'unavailable',[],[]);
run({auth:true,overview:true,noCard:true},'unavailable',[],[]);
run({auth:true,overview:true,noBalance:true},'unavailable',[],[]);
run({login:true},'signin',[],['login']);
run({},'signin',['loginShortcut'],['login']);
run({noShortcut:true},'unavailable',[],[]);
run({shortcutDisabled:true},'unavailable',[],[]);
run({noReveal:true},'unavailable',['loginShortcut'],[]);
console.log(count+'/10 passed; no credentials, credit refresh or task submission');
