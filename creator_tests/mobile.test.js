const test=require('node:test');
const assert=require('node:assert/strict');
const {detect,pastedText,creditFor,withCredit}=require('../mobile/links');
const {mergeMedia}=require('../mobile/media');
const fs=require('node:fs'),path=require('node:path');

test('detect supported posts and handles without invented attributions',()=>{
  for(const [url,platform,name] of [
    ['https://instagram.com/real.name/reels/ABC/?igsh=x','Instagram','real.name'],
    ['https://instagram.com/share/reel/abc','Instagram',null],
    ['https://www.instagram.com/p/Ab-1','Instagram',null],
    ['www.tiktok.com/@media.1/photo/123','TikTok','media.1'],
    ['https://vm.tiktok.com/AA/','TikTok',null],
    ['https://x.com/user_1/status/223/video/1','X / Twitter','user_1'],
    ['https://twitter.com/i/web/status/123/photo/2','X / Twitter',null],
    ['https://web.facebook.com/groups/abc/posts/xyz','Facebook',null],
    ['https://m.facebook.com/photo.php?fbid=123','Facebook',null],
    ['fb.watch/abc/','Facebook',null],
    ['facebook.com/watch/?v=123','Facebook',null],
  ]){
    const d=detect(url);
    assert.equal(d?.platform,platform,url);
    assert.equal(d.username,name,url);
  }
});
test('only a single supported post can be extracted from share text',()=>{
  const link='https://www.tiktok.com/@creator/video/123';
  assert.equal(pastedText('İzle: ('+link+').'),link);
  assert.equal(detect(pastedText(link+'\n'+link)),null);
  for(const bad of ['instagram.com/abc','instagram.com/stories/u/1','https://youtu.be/AbCdEf123_-',
    'http://x.com/u/status/1','https://x.com:443/u/status/1','https://user@x.com/u/status/1',
    'https://x.com.evil.com/u/status/1','https://x.com/../u/status/1','https://x.com/u/status/1\\@evil.com',
    'facebook.com/watch?v=1&v=2','facebook.com/watch?v=abc','facebook.com/share/','file:///etc/hosts',
    'https://instagram.com/p/ABC/?x=https://evil.com','https://x.com/u/status/1'+link]){
    assert.equal(detect(pastedText(bad)),null,bad);
  }
});
test('editable credit, caption line endings and duplicate credit',()=>{
  const post=detect('x.com/user_1/status/12');
  const cr=creditFor(post,'@actual');
  assert.equal(cr,'cr : @actual (twitter user)');
  assert.equal(creditFor(post),'cr : @user_1 (twitter user)');
  for(const bad of ['@','foo bar','..','@@user'])assert.equal(creditFor(post,bad),'');
  const caption='Açıklama\n#video';
  assert.equal(withCredit(caption,cr),caption+'\n\n'+cr);
  assert.equal(withCredit(caption+'\r\n'+cr,cr),caption+'\r\n'+cr);
});
test('picker preserves order and distinct files with identical names',()=>{
  const picked=mergeMedia([{uri:'file:///1',assetId:'old'}],[
    {uri:'file:///1',name:'a.jpg'},{uri:'file:///2',fileName:'a.jpg',assetId:'old'},
    {uri:'file:///3',name:'a.jpg',size:32},{uri:'file:///4',name:'a.jpg',size:32},
    {uri:'file:///5',fileName:'v.mov',type:'video',fileSize:400,assetId:'new'},
    {uri:'file:///6',name:'empty.jpg',size:0},{uri:'file:///7',name:'note.txt'}]);
  assert.deepEqual([picked.added,picked.duplicates,picked.invalid],[3,2,2]);
  assert.deepEqual(picked.files.map(f=>f.uri),['file:///3','file:///4','file:///5','file:///1']);
  assert.equal(picked.files[2].kind,'video');
  assert.equal(picked.files[2].size,400);
});
test('web scripts parse, use shared links and resolve referenced IDs',()=>{
  for(const page of ['index','creator']){
    const html=fs.readFileSync(path.join(__dirname,'../static',page+'.html'),'utf8');
    const source=html.split('<script>').pop().split('</script>')[0];
    new Function(source);
    assert.ok(html.includes('src="/links.js"'));
    const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
    assert.equal(ids.length,new Set(ids).size);
    for(const [,id] of source.matchAll(/\$\('([^']+)'\)/g))assert.ok(ids.includes(id),id);
  }
});
