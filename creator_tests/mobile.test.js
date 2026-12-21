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

const {allowedMedia,parsePost,downloadPost,mediaType,MAX_BYTES}=require('../mobile/download');
const short='https://vt.tiktok.com/Abc1234/';
const tiktok='https://www.tiktok.com/@example/video/123';
const clip='https://v16.tiktokcdn.com/media/test.mp4?sig=example';
function page(item){
  const data={__DEFAULT_SCOPE__:{'webapp.video-detail':{itemInfo:{itemStruct:{
    id:'123',author:{uniqueId:'example'},desc:'Açıklama',video:{downloadAddr:clip},...item
  }}}}};
  return '<script type="application/json" id="__UNIVERSAL_DATA_FOR_REHYDRATION__">'+JSON.stringify(data)+'</script>';
}
function response(html=page()){
  return {ok:true,status:200,url:tiktok,text:async()=>html};
}
test('short TikTok link resolves to the exact post and authorized download address',()=>{
  const p=parsePost(short,tiktok,page());
  assert.equal(p.username,'example');
  assert.equal(p.caption,'Açıklama');
  assert.deepEqual(p.items,[{url:clip,kind:'video'}]);
  assert.throws(()=>parsePost(short,tiktok,page({id:'124'})));
  assert.throws(()=>parsePost(tiktok,tiktok+'9',page()));
  assert.throws(()=>parsePost(short,'https://example.org/',page()));
  assert.throws(()=>parsePost(short,tiktok,page({video:{playAddr:clip}})));
  for(const bad of [{privateItem:true},{itemControl:{can_download:false}},{allowDownload:false}])
    assert.throws(()=>parsePost(short,tiktok,page(bad)),/özel|kapalı/);
  for(const u of ['file:///tmp/a','https://127.0.0.1/a','http://v.tiktokcdn.com/a',
    'https://v.tiktokcdn.com.evil.com/a','https://v.tiktokcdn.com:443/a','https://evil@v.tiktokcdn.com/a'])
    assert.equal(allowedMedia(u,'TikTok'),false);
});
test('photo post and mixed Instagram albums preserve file order and fail closed on missing media',()=>{
  const photos=['https://p1.tiktokcdn.com/a.jpg','https://p1.tiktokcdn.com/b.jpg'];
  const photoPage=page({imagePost:{images:photos.map(u=>({imageURL:{urlList:[u]}}))}});
  assert.deepEqual(parsePost(short,tiktok,photoPage).items.map(x=>x.url),photos);
  const ig='https://www.instagram.com/p/ABC/';
  const album={shortcode:'ABC',carousel_media_count:2,carousel_media:[
    {display_url:'https://s.cdninstagram.com/photo.jpg'},
    {media_type:2,video_versions:[{url:'https://s.fbcdn.net/video.mp4'}]}]};
  const render=()=>'<script>'+JSON.stringify({data:album})+'</script>';
  assert.deepEqual(parsePost(ig,ig,render()).items.map(x=>x.kind),['image','video']);
  album.carousel_media_count=3;
  assert.throws(()=>parsePost(ig,ig,render()));
  album.carousel_media_count=2;
  album.owner={is_private:true};
  assert.throws(()=>parsePost(ig,ig,render()));
});
test('public cards need matching canonical links and actual CDN media, never a poster as a video',()=>{
  for(const [post,src] of [['https://x.com/user/status/42','https://video.twimg.com/video.mp4'],
    ['https://www.facebook.com/watch/?v=42','https://v.fbcdn.net/video.mp4']]){
    const card='<meta property="og:url" content="'+post+'"><meta content="'+src+'" property="og:video">';
    assert.equal(parsePost(post,post,card).items[0].url,src);
    assert.throws(()=>parsePost(post,post,card.replace('42','43')));
    assert.throws(()=>parsePost(post,post,card.replace('og:video','og:image')));
  }
});
test('reject login HTML or a different file type even with an mp4 extension',()=>{
  assert.throws(()=>mediaType(Buffer.from('<!doctype html>'),'video'));
  assert.throws(()=>mediaType(Buffer.from([255,216,255]),'video'));
  assert.equal(mediaType(Buffer.from('....ftypisom'),'video')[1],'video/mp4');
});
function runtime(transfer,html=page()){
  const disk=new Map();
  class File {
    constructor(folder,name){this.uri=folder+name}
    get size(){return disk.get(this.uri)?.length}
    get exists(){return disk.has(this.uri)}
    rename(name){const bytes=disk.get(this.uri);this.delete();this.uri='cache/'+name;disk.set(this.uri,bytes)}
    delete(){disk.delete(this.uri)}
    open(){return {readBytes:async n=>disk.get(this.uri).subarray(0,n),close(){}}}
    static async downloadFileAsync(url,file,options){return transfer(url,file,options,disk)}
  }
  return {File,disk,Paths:{cache:'cache/'},request:async()=>response(html)};
}
test('download reports progress then makes a validated cache item available for saving',async()=>{
  const events=[];
  const api=runtime((url,file,{onProgress},disk)=>{
    assert.equal(url,clip);
    disk.set(file.uri,Buffer.from('....ftypisom'.padEnd(128)));
    onProgress({bytesWritten:64,totalBytes:128});
  });
  const {assets}=await downloadPost(short,{...api,onProgress:p=>events.push(p)});
  assert.equal(events.at(-1).percent,50);
  assert.equal(assets[0].size,128);
  assert.equal(assets[0].mimeType,'video/mp4');
  assert.ok(api.disk.has(assets[0].uri));
  assert.match(assets[0].uri,/\.mp4$/);
});
test('cancel, broken file, size cap and incomplete transfer leave no cached file',async()=>{
  for(const problem of ['cancel','html','large','partial']){
    const control=new AbortController();
    const api=runtime((url,file,{onProgress},disk)=>{
      disk.set(file.uri,Buffer.from((problem==='html'?'<html>':'....ftypisom').padEnd(128)));
      onProgress({bytesWritten:128,totalBytes:problem==='large'?MAX_BYTES+1:problem==='partial'?257:128});
      if(problem==='cancel')control.abort();
    });
    await assert.rejects(downloadPost(short,{...api,signal:control.signal}),
      {cancel:/iptal/,html:/geçerli/,large:/200 MB/,partial:/eksik/}[problem]);
    assert.equal(api.disk.size,0);
  }
});
test('failed second asset cleans up the whole album and rate limits never fetch media',async()=>{
  let requests=0;
  const html=page({imagePost:{images:[1,2].map(i=>({imageURL:{urlList:[clip+i]}}))}});
  const api=runtime((url,file,options,disk)=>{
    requests++;
    if(requests===2)throw Error('network');
    const png=Buffer.alloc(80);
    png.set([137,80,78,71]);
    disk.set(file.uri,png);
  },html);
  await assert.rejects(downloadPost(short,api));
  assert.equal(requests,2);
  assert.equal(api.disk.size,0);
  await assert.rejects(downloadPost(short,{...api,request:async()=>({ok:false,status:429})}),/sınır/);
  assert.equal(requests,2);
});

const {previewUrl}=require('../mobile/snack/launch');
test('iPhone preview can load all JS without optional Expo storage packages',()=>{
  const hash='a'.repeat(40),url=new URL(previewUrl(hash));
  const files=JSON.parse(url.searchParams.get('files'));
  const packages=new Set(['react','react-native',...url.searchParams.get('dependencies').split(',')]);
  assert.equal(url.searchParams.get('sdkVersion'),'58.0.0');
  assert.equal(files['storage.js'].url.endsWith('/mobile/snack/storage.js'),true);
  assert.ok(files['App.js']);
  for(const pkg of ['expo-file-system','expo-media-library'])assert.ok(!packages.has(pkg));
  for(const file of Object.values(files)){
    const prefix='https://raw.githubusercontent.com/mexo79/allsave/'+hash+'/mobile/';
    assert.ok(file.url.startsWith(prefix));
    const code=fs.readFileSync(path.join(__dirname,'../mobile',file.url.slice(prefix.length)),'utf8');
    for(const [,id] of code.matchAll(/(?:from\s+|require\(\s*|import\s*)['"]([^'"]+)['"]/g)){
      assert.ok(id.startsWith('./')?files[id.slice(2)+'.js']:packages.has(id),id);
    }
  }
});

function previewStorage(modules){
  const sandbox={module:{exports:{}}};
  if(modules)sandbox.expo={modules};
  const code=fs.readFileSync(path.join(__dirname,'../mobile/snack/storage.js'),'utf8');
  require('node:vm').runInNewContext(code,sandbox);
  return sandbox.module.exports;
}

test('preview startup, transfer and photo access are independent',async()=>{
  assert.equal(previewStorage().getStorage(),null);
  assert.equal(previewStorage({}).getPhotos(),null);
  const calls=[];
  const api=previewStorage({get ExpoMediaLibrary(){
    calls.push('lookup');
    return {
      requestPermissionsAsync:async writeOnly=>{calls.push(writeOnly);return {granted:true}},
      saveToLibraryAsync:async uri=>calls.push(uri),
    };
  }});
  assert.equal(api.getStorage(),null);
  assert.deepEqual(calls,[]);
  const photos=api.getPhotos();
  assert.ok((await photos.requestAccess()).granted);
  await photos.save('file:///cache/post.mp4');
  assert.deepEqual(calls,['lookup',true,'file:///cache/post.mp4']);
});

test('iPhone host adapter routes progress, validates bytes and detaches on success or cancel',async()=>{
  for(const cancel of [false,true]){
    const control=new AbortController(),events=[],aborted=[];
    let listener,transferId;
    const {File,disk}=runtime();
    class HostFile extends File{
      constructor(uri){super('',uri)}
    }
    const host={
      cacheDirectory:'file:///cache/',FileSystemFile:HostFile,
      addListener(event,fn){
        assert.equal(event,'downloadProgress');
        listener=fn;
        return {remove:()=>{listener=null}};
      },
      cancelDownloadAsync:id=>aborted.push(id),
      async downloadFileAsync(url,dest,options,id){
        transferId=id;
        assert.equal(url,clip);
        assert.equal(options.headers.Referer,tiktok);
        assert.ok(dest instanceof HostFile);
        assert.match(dest.uri,/^file:\/\/\/cache\/AllSave-[^/]+\.part$/);
        disk.set(dest.uri,Buffer.from('....ftypisom'.padEnd(128)));
        listener({uuid:'unrelated',data:{bytesWritten:98,totalBytes:128}});
        listener({uuid:id,data:{bytesWritten:64,totalBytes:128}});
        if(cancel){control.abort();throw Error('cancelled')}
      },
    };
    const api=previewStorage({FileSystem:host});
    const result=downloadPost(short,{...api.getStorage(),request:async()=>response(page()),
      signal:control.signal,onProgress:e=>{if(e.percent)events.push(e.percent)}});
    if(cancel){
      await assert.rejects(result,/iptal/);
      assert.equal(disk.size,0);
    }else{
      const {assets}=await result;
      assert.equal(assets[0].mimeType,'video/mp4');
      assert.ok(disk.has(assets[0].uri));
      control.abort();
    }
    assert.ok(transferId);
    assert.deepEqual(aborted,cancel?[transferId]:[]);
    assert.deepEqual(events,[50]);
    assert.equal(listener,null);
  }
});

test('TikTok handles 19-digit IDs, a leading dot, escaped handles and listed download mirrors',()=>{
  const id='7111111111111111123';
  const link='https://www.tiktok.com/@.demo/video/'+id;
  const backup='https://v19.tiktokcdn.com/file.mp4?x=1&y=2';
  const obj={id,video:{download_addr:{url_list:[clip,clip,'https://other.invalid/a',backup.replace('&','&amp;')]}}};
  const data=page(obj).replace('"'+id+'"',id);
  assert.equal(detect(link).username,'.demo');
  const t=parsePost(link,link.replace('@','%40'),data);
  assert.deepEqual(t.items,[{kind:'video',url:clip,alternate:backup}]);
  assert.throws(()=>parsePost(link,link,data.replace(id,'7111111111111111124')));
  assert.throws(()=>parsePost(link,link,page({...obj,item_control:{can_download:false}})),/kapalı/);
  assert.throws(()=>parsePost(link,link,page({...obj,video:{playAddr:clip}})));
  const large='<script>'+' '.repeat(500000)+'</script>'+data;
  assert.equal(parsePost(link,link,large).items[0].url,clip);
});
test('a broken download URL can use a second official TikTok URL without keeping partial bytes',async()=>{
  const mirror='https://v19.tiktokcdn.com/file.mp4',calls=[];
  const api=runtime((url,dest,options,disk)=>{
    calls.push(url);
    if(url===clip){
      disk.set(dest.uri,Buffer.alloc(17));
      options.onProgress({bytesWritten:17,totalBytes:1024});
      throw Error('response has status 410');
    }
    assert.equal(disk.size,0);
    disk.set(dest.uri,Buffer.from('....ftypisom'.padEnd(80)));
  },page({video:{downloadAddr:{urlList:[clip,mirror]}}}));
  const {assets}=await downloadPost(short,api);
  assert.deepEqual(calls,[clip,mirror]);
  assert.equal(assets[0].size,80);
  assert.equal(api.disk.size,1);
});
function rangeRuntime(problem=''){
  const ctl=new AbortController(),seen=[];
  const api=runtime((url,dest,options,disk)=>{
    disk.set(dest.uri,Buffer.alloc(10));
    throw Error(problem==='status'?'response has status 403':'transport disconnected');
  });
  const total=4*1024*1024+126;
  api.File.prototype.write=async function(value,{append}){
    const part=Buffer.from(value);
    if(!append)assert.equal(this.exists,false);
    api.disk.set(this.uri,append?Buffer.concat([api.disk.get(this.uri),part]):part);
  };
  api.request=async(url,options)=>{
    if(url===short)return response();
    assert.equal(url,clip);
    assert.equal(options.credentials,'omit');
    const [,first,last]=options.headers.Range.match(/^bytes=(\d+)-(\d+)$/).map(Number);
    seen.push(first);
    if(first)assert.equal(options.headers['If-Range'],'"v1"');
    const end=Math.min(last,total-1);
    const headers={'content-range':'bytes '+first+'-'+end+'/'+total,etag:'"v1"'};
    if(first&&problem==='offset')headers['content-range']='bytes 0-'+end+'/'+total;
    if(first&&problem==='changed')headers.etag='"v2"';
    if(first&&problem==='abort')ctl.abort();
    if(problem==='oversize')headers['content-range']='bytes 0-'+end+'/'+(MAX_BYTES+1);
    return {ok:true,status:206,url:problem==='foreign'?'https://example.org/media':clip,
      headers:{get:k=>headers[k]},arrayBuffer:async()=>{
        const part=new Uint8Array(end-first+1);
        if(!first)part.set(Buffer.from('....ftypisom'));
        return part.buffer;
      }};
  };
  return {...api,seen,signal:ctl.signal,total};
}
test('fallback uses bounded HTTP chunks and validates the final video',async()=>{
  const api=rangeRuntime();
  const {assets}=await downloadPost(short,api);
  assert.deepEqual(api.seen,[0,4*1024*1024]);
  assert.equal(assets[0].size,api.total);
  assert.equal(api.disk.size,1);
  assert.equal(assets[0].mimeType,'video/mp4');
});
test('fallback stops on access denial, changed or malformed ranges, redirects, size or cancellation',async()=>{
  for(const [problem,pattern] of Object.entries({
    status:/403/,offset:/eksik/,changed:/değişti/,foreign:/yönlendirildi/,oversize:/200 MB/,abort:/iptal/
  })){
    const api=rangeRuntime(problem);
    await assert.rejects(downloadPost(short,api),pattern);
    if(problem==='status')assert.deepEqual(api.seen,[]);
    assert.equal(api.disk.size,0);
  }
});
test('network, HTTP and storage failures are distinct and never reveal signed URLs',async()=>{
  const api=runtime(()=>{throw Error('ENOSPC '+clip)});
  await assert.rejects(downloadPost(short,api),/boş alan/);
  await assert.rejects(downloadPost(short,{...api,request:async()=>{throw Error('network '+clip)}}),
    e=>e.message.includes('bağlanılamadı')&&!e.message.includes('sig'));
  await assert.rejects(downloadPost(short,{...api,request:async()=>({ok:false,status:403})}),/gönderiye erişim vermedi \(403\)/);
  const result=runtime((url,dest,opts,disk)=>{
    disk.set(dest.uri,Buffer.from('....ftypisom'.padEnd(64)));
    dest.open=()=>{throw Error('iOS open error')};
  });
  await assert.rejects(downloadPost(short,result),/cihazda okunamadı/);
  assert.equal(result.disk.size,0);
});
