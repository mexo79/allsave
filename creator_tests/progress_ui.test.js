// Optional browser-side logic test, run with: node --test creator_tests/progress_ui.test.js
const test=require('node:test'),assert=require('node:assert/strict');
const {readFileSync}=require('node:fs'),vm=require('node:vm'),{webcrypto}=require('node:crypto');
const html=readFileSync(require('node:path').join(__dirname,'../static/creator.html'),'utf8');
const source=html.slice(html.indexOf('// Poll server snapshots'),html.indexOf('async function request(path,body,json=false)'));
function setup(fetch){
    const elements=new Map(),timeouts=new Map(),intervals=new Map();
    let id=0,writes=0,now=0,paused=false;
    const $=name=>{
        if(!elements.has(name)){
            const attrs=new Map();let value='';
            elements.set(name,{dataset:{},style:{},hidden:true,get textContent(){return value},set textContent(v){writes++;value=v},getAttribute:k=>attrs.get(k)??null,hasAttribute:k=>attrs.has(k),setAttribute:(k,v)=>attrs.set(k,v),removeAttribute:k=>attrs.delete(k)});
        }
        return elements.get(name);
    };
    const ctx=vm.createContext({$,video:{pause(){paused=true}},crypto:webcrypto,performance:{now:()=>++now},Date,AbortController,Blob,fetch,document:{hidden:false},
        setTimeout:(f,ms)=>{timeouts.set(++id,{f,ms});return id},clearTimeout:i=>timeouts.delete(i),
        setInterval:(f,ms)=>{intervals.set(++id,{f,ms});return id},clearInterval:i=>intervals.delete(i)});
    vm.runInContext(source,ctx);
    return {ctx,$,timeouts,intervals,writes:()=>writes,paused:()=>paused,run:code=>vm.runInContext(code,ctx)};
}
test('polling is spaced out and clock is separate; unchanged progress does not rewrite text',async()=>{
    const x=setup(async()=>({ok:true,json:async()=>({stage:'Video hazırlanıyor',percent:30,eta:6})}));
    x.run("beginProgress('Başlıyor')");
    assert(x.paused());assert.equal([...x.timeouts.values()][0].ms,750);assert.equal([...x.intervals.values()][0].ms,1000);
    const timer=[...x.timeouts.values()][0];x.timeouts.clear();await timer.f();
    assert.equal(x.$('progressPercent').textContent,'30%');assert.equal(x.$('progressFill').style.transform,'scaleX(0.3)');
    assert.equal([...x.timeouts.values()][0].ms,1500);
    const writes=x.writes();x.run("setPhase('Video hazırlanıyor',30,6)");assert.equal(x.writes(),writes);
    x.run('endProgress(true)');assert.equal(x.timeouts.size,0);assert.equal(x.intervals.size,0);assert.equal(x.$('progressPercent').textContent,'100%');
});
test('transfer cancels polling and ignores late responses',async()=>{
    let finish,signal;
    const x=setup((_,opts)=>{signal=opts.signal;return new Promise(resolve=>{finish=resolve})});
    x.run("beginProgress('Başlıyor')");const timer=[...x.timeouts.values()][0];x.timeouts.clear();const pending=timer.f();
    x.run("beginTransfer('Aktarım')");assert(signal.aborted);assert.equal(x.timeouts.size,0);
    finish({ok:true,json:async()=>({stage:'Eski durum',percent:40,eta:5})});await pending;
    assert.equal(x.$('progressStage').textContent,'Aktarım');assert.equal(x.timeouts.size,0);
    x.run("setPhase('Aktarım',70,1);endProgress(false)");
    assert.equal(x.$('progressPercent').textContent,'70%');assert.equal(x.$('progressBar').dataset.state,'failed');
    assert.equal(x.intervals.size,0);
});
test('many chunks use sampled UI updates and verify final byte count',async()=>{
    const x=setup(()=>{throw Error('Unexpected poll')});
    x.run("beginProgress('Başlıyor')");
    let count=0;
    x.ctx.response={headers:{get:k=>k==='Content-Length'?'2000':'video/mp4'},body:{getReader:()=>({read:async()=>count++<2000?{value:new Uint8Array([1])}:{done:true}})}};
    const writes=x.writes();const blob=await x.run('readTransfer(response)');
    assert.equal(blob.size,2000);
    assert(x.writes()-writes<30,'a burst of chunks must not cause thousands of text updates');
    assert.equal(x.$('progressPercent').textContent,'100%');x.run('endProgress(true)');
});
