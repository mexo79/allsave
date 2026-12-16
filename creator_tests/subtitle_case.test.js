const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),{readFileSync}=require('node:fs');
const html=readFileSync(require('node:path').join(__dirname,'../static/creator.html'),'utf8');
const fn=html.slice(html.indexOf('function subtitleText('),html.indexOf('function paint()'));
test('Turkish and English uppercase/lowercase use correct locale',()=>{
    let mode='upper';
    const context=vm.createContext({$:()=>({value:mode}),activeSubtitleLanguage:'tr'});
    vm.runInContext(fn,context);
    assert.equal(vm.runInContext("subtitleText('Filistin, İstanbul, Iğdır')",context),'FİLİSTİN, İSTANBUL, IĞDIR');
    mode='lower';
    assert.equal(vm.runInContext("subtitleText('FİLİSTİN, IĞDIR')",context),'filistin, ığdır');
    context.activeSubtitleLanguage='en';mode='upper';
    assert.equal(vm.runInContext("subtitleText('Palestine in English')",context),'PALESTINE IN ENGLISH');
    mode='normal';
    assert.equal(vm.runInContext("subtitleText('FiLiStIn')",context),'FiLiStIn');
});
test('initial audio analysis requests original text and separate translation',()=>{
    assert(html.includes("call('transcribe',{language:$('language').value,target:'original'"));
    assert(html.includes("request('translate-captions',"));
    assert(html.includes("if(ok&&canReuseTranscript()&&!requestedOriginal())await translateExisting()"));
});
test('case selection applies to preview, SRT and MP4',()=>{
    assert(html.includes("overlay.textContent=subtitleText("));
    assert(html.includes("subtitleText(r.text.trim())"));
    assert(html.includes("segments.map(r=>({...r,text:subtitleText(r.text)}))"));
});
