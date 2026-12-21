// Pure post parsing. Request the chosen post only, never an account or a feed.
const {detect}=require('./links');
const MAX_HTML=12*1024*1024, MAX_ITEMS=30, MAX_BYTES=200*1024*1024;
const destinations={
  TikTok:['tiktokcdn.com','tiktokcdn-us.com','tiktokcdn-eu.com','tiktokv.com','tiktokv.us',
    'muscdn.com','ibytedtos.com','byteoversea.com','tiktok.com'],
  Instagram:['cdninstagram.com','fbcdn.net'],
  'X / Twitter':['video.twimg.com','pbs.twimg.com'],
  Facebook:['fbcdn.net'],
};

class MediaError extends Error {}
function fail(message){throw new MediaError(message)}
function missing(platform){
  if(platform==='TikTok')fail('TikTok bu gönderi için indirilebilir dosya vermedi. Gönderiyi açıp Paylaş menüsünde Videoyu kaydet veya Fotoğrafı kaydet seçeneğine bak.');
  fail(platform+' bu gönderi için doğrudan dosya sunmadı. Gönderiyi açıp kaydetme seçeneklerini kontrol et.');
}
function allowedMedia(url,platform){
  // Reject C0 characters before URL parsing can normalize them.
  // eslint-disable-next-line no-control-regex
  if(typeof url!=='string'||url.length>8192||!/^https:\/\/[a-z0-9.-]+\//i.test(url)||/[\s\\\x00-\x1f]/.test(url))return false;
  try{
    const target=new URL(url);
    return !target.username&&!target.password&&!target.port&&target.protocol==='https:'&&
      !!destinations[platform]?.some(d=>target.hostname===d||target.hostname.endsWith('.'+d));
  }catch{return false}
}
function pickUrl(platform,...sources){
  for(const source of sources){
    const candidates=typeof source==='string'?[source]:source?.urlList||source?.UrlList||source?.url_list||[source?.url];
    if(!Array.isArray(candidates))continue;
    const url=candidates.map(u=>typeof u==='string'&&u.startsWith('//')?'https:'+u:u)
      .find(u=>allowedMedia(u,platform));
    if(url)return url;
  }
  return null;
}
function result(platform,items,username,caption){
  if(items.length>MAX_ITEMS)fail('Tek seferde en fazla 30 dosya indirilebilir.');
  if(!items.length||items.some(item=>!allowedMedia(item.url,platform)))missing(platform);
  return {items,username:typeof username==='string'&&/^[\w.-]{1,100}$/.test(username)?username:'',
    caption:typeof caption==='string'?caption.slice(0,10000):''};
}
function* scripts(html){
  const re=/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi;
  let m;
  while((m=re.exec(html))){
    const content=m[2].trim();
    if(!content.startsWith('{')&&!content.startsWith('['))continue;
    let data;
    try{data=JSON.parse(content)}catch{continue}
    yield {id:m[1].match(/\bid\s*=\s*["']([^"']+)["']/i)?.[1],data};
  }
}
function checkAccess(item){
  if(item?.privateItem||item?.is_private||item?.author?.privateAccount||item?.owner?.is_private||item?.user?.is_private||
    item?.isContentClassified||item?.downloadDisabled||item?.downloadable===false||item?.allowDownload===false||
    item?.itemControl?.can_download===false||item?.itemControl?.canDownload===false||item?.video?.downloadDisabled||
    item?.video?.allowDownload===false||item?.can_download===false)
    fail('Bu gönderi özel veya indirmeye kapalı. Başka bir gönderi dene.');
}
function tiktok(html,expectedId){
  for(const {id,data} of scripts(html)){
    let item;
    if(id==='__UNIVERSAL_DATA_FOR_REHYDRATION__'){
      const scope=data?.__DEFAULT_SCOPE__;
      item=scope?.['webapp.video-detail']?.itemInfo?.itemStruct||scope?.['webapp.photo-detail']?.itemInfo?.itemStruct;
    }else if((id==='SIGI_STATE'||id==='sigi-persisted-data')&&expectedId){
      item=data?.ItemModule?.[expectedId];
    }
    if(!item||!item.id||!/^\d+$/.test(String(item.id))||(expectedId&&String(item.id)!==expectedId))continue;
    checkAccess(item);
    const photos=item.imagePost?.images;
    const items=Array.isArray(photos)&&photos.length
      ?photos.map(p=>({kind:'image',url:pickUrl('TikTok',p?.imageURL,p?.imageUrl,p?.displayImage)}))
      :[{kind:'video',url:pickUrl('TikTok',item.video?.downloadAddr,item.video?.download)}];
    return result('TikTok',items,item.author?.uniqueId||item.author,item.desc);
  }
  missing('TikTok');
}
function bestImageOrVideo(node){
  checkAccess(node);
  const video=node?.is_video||node?.media_type===2||node?.video_url||node?.video_versions||/GraphVideo$/.test(node?.__typename||'');
  const options=video?node?.video_versions:node?.image_versions2?.candidates||node?.display_resources;
  const area=x=>(Number(x?.width||x?.config_width)||0)*(Number(x?.height||x?.config_height)||0);
  const sources=Array.isArray(options)?[...options].sort((a,b)=>area(b)-area(a)).map(v=>v?.url||v?.src):[];
  return {kind:video?'video':'image',url:pickUrl('Instagram',...sources,video?node?.video_url:node?.display_url)};
}
function instagram(html,code,isReel){
  const matches=[];
  let left=180000;
  for(const {data} of scripts(html)){
    const stack=[data];
    while(stack.length&&left-->0){
      const n=stack.pop();
      if(n===null||typeof n!=='object')continue;
      if(n.shortcode===code||n.code===code){checkAccess(n);matches.push(n)}
      for(const value of Object.values(n))if(value&&typeof value==='object')stack.push(value);
    }
  }
  const albums=matches.filter(n=>n.carousel_media||n.edge_sidecar_to_children||n.media_type===8||/GraphSidecar$/.test(n.__typename||''));
  for(const node of albums.length?albums:matches){
    const side=node.edge_sidecar_to_children;
    const parts=albums.length?node.carousel_media||(Array.isArray(side?.edges)?side.edges.map(e=>e?.node):null):[node];
    const count=node.carousel_media_count||side?.count;
    if(!Array.isArray(parts)||!parts.length||(count&&parts.length!==Number(count)))continue;
    if(parts.length>MAX_ITEMS)fail('Tek seferde en fazla 30 dosya indirilebilir.');
    const items=parts.map(bestImageOrVideo);
    if(items.some(x=>!x.url)||isReel&&(items.length!==1||items[0].kind!=='video'))continue;
    return result('Instagram',items,node.owner?.username||node.user?.username,
      node.caption?.text||node.caption||node.edge_media_to_caption?.edges?.[0]?.node?.text);
  }
  missing('Instagram');
}
function publicCard(html,post,landed){
  // An HTML player link or a poster image is not a downloadable video.
  const tags={};
  for(const [tag] of html.matchAll(/<meta\s+[^>]*>/gi)){
    const key=tag.match(/\s(?:property|name)\s*=\s*["'](og:[\w:]+|twitter:player:stream)["']/i)?.[1]?.toLowerCase();
    const value=tag.match(/\scontent\s*=\s*["']([^"']+)["']/i)?.[1];
    if(key&&value&&!tags[key])tags[key]=value.replace(/&(?:amp|#38);/gi,'&');
  }
  const canonical=detect(tags['og:url']);
  if(!canonical||canonical.platform!==post.platform)missing(post.platform);
  const url=new URL(landed.url),path=url.pathname.replace(/\/$/,'');
  const target=new URL(canonical.url);
  const isX=post.platform==='X / Twitter';
  if(isX){
    const status=p=>p.match(/\/status\/(\d+)/)?.[1];
    if(!status(path)||status(path)!==status(target.pathname)||/\/(photo|video)\/(?!1$)\d+$/.test(new URL(post.url).pathname))missing(post.platform);
  }else if(path!==target.pathname.replace(/\/$/,'')||['v','fbid','story_fbid'].some(k=>url.searchParams.get(k)!==target.searchParams.get(k)))missing(post.platform);
  const photo=isX?/\/photo\/1\/?$/.test(new URL(post.url).pathname):url.searchParams.has('fbid');
  const media=photo?pickUrl(post.platform,tags['og:image:secure_url'],tags['og:image']):
    pickUrl(post.platform,tags['og:video:secure_url'],tags['og:video:url'],tags['og:video'],tags['twitter:player:stream']);
  return result(post.platform,[{kind:photo?'image':'video',url:media}],post.username,tags['og:description']);
}
function parsePost(input,finalUrl,html){
  const post=detect(input),landed=detect(finalUrl||input);
  if(!post||!landed||landed.platform!==post.platform)fail('Bağlantı bir gönderi açmadı. Giriş gerektirmeyen bir gönderi dene.');
  if(typeof html!=='string'||!html.length||html.length>MAX_HTML)missing(post.platform);
  const before=new URL(post.url).pathname,after=new URL(landed.url).pathname;
  const getId=p=>post.platform==='TikTok'?p.match(/\/(?:video|photo)\/(\d+)/)?.[1]:
    post.platform==='Instagram'?p.match(/\/(?:p|reel|reels|tv)\/([\w-]+)\/?$/)?.[1]:
    post.platform==='X / Twitter'?p.match(/\/status\/(\d+)/)?.[1]:null;
  const id=getId(before),nextId=getId(after);
  if(id&&id!==nextId&&!before.startsWith('/share/'))missing(post.platform);
  if(post.platform==='TikTok')return tiktok(html,nextId||id);
  if(post.platform==='Instagram'){
    if(!nextId)missing('Instagram');
    return instagram(html,nextId,/\/(?:reels?|tv)\//.test(after));
  }
  return publicCard(html,post,landed);
}

// Check the actual bytes before showing a downloaded file or passing it to iOS.
function mediaType(bytes,kind){
  const ascii=(at,n)=>String.fromCharCode(...bytes.slice(at,at+n));
  if(kind==='video'&&ascii(4,4)==='ftyp'&&!/^(avif|avis|heic|mif1|heix)/.test(ascii(8,4)))return ['mp4','video/mp4'];
  if(kind==='image'){
    if(bytes[0]===255&&bytes[1]===216&&bytes[2]===255)return ['jpg','image/jpeg'];
    if(bytes[0]===137&&ascii(1,3)==='PNG')return ['png','image/png'];
    if(ascii(0,4)==='RIFF'&&ascii(8,4)==='WEBP')return ['webp','image/webp'];
    if(ascii(0,3)==='GIF')return ['gif','image/gif'];
    if(ascii(4,4)==='ftyp'&&/^avi[fs]$/.test(ascii(8,4)))return ['avif','image/avif'];
  }
  fail('Platform geçerli bir medya dosyası göndermedi. Gönderiyi açıp kontrol et.');
}

async function downloadPost(input,{File,Paths,request,signal,onProgress=()=>{}}){
  const post=detect(input);
  if(!post)fail('Önce tek bir gönderi bağlantısı gir.');
  const controller=new AbortController(), staged=[];
  let reason='',timer,finished=false;
  function interrupt(note){
    if(!controller.signal.aborted){reason=note;controller.abort()}
  }
  function check(){if(reason)fail(reason)}
  function cancel(){interrupt('İndirme iptal edildi.')}
  function limit(ms){
    clearTimeout(timer);
    timer=setTimeout(()=>interrupt('Aktarım zaman aşımına uğradı. Tekrar dene.'),ms);
  }
  if(signal?.aborted)cancel();
  signal?.addEventListener('abort',cancel);
  try{
    check();
    onProgress({stage:'Gönderi kontrol ediliyor…'});
    limit(13000);
    const response=await request(post.url,{signal:controller.signal,credentials:'omit',
      headers:{Accept:'text/html,application/xhtml+xml'}});
    check();
    if(response.status===429)fail('Platform istek sınırına ulaştı. Biraz sonra yeniden dene.');
    if(response.status===401||response.status===403)fail('Platform bu gönderiye erişim vermedi. Gönderiyi açıp kontrol et.');
    if(!response.ok)fail('Gönderi açılamadı. Bağlantıyı kontrol et.');
    if(Number(response.headers?.get('content-length'))>MAX_HTML)missing(post.platform);
    const page=await response.text();
    check();
    const parsed=parsePost(post.url,response.url,page);
    const source=new URL(response.url||post.url);
    const referer=source.protocol+'//'+source.hostname+source.pathname;
    const assets=[],batch=Date.now()+'-'+Math.random().toString(36).slice(2,9);
    let complete=0;
    for(const [index,item] of parsed.items.entries()){
      check();
      const name='AllSave-'+batch+'-'+(index+1);
      const dest=new File(Paths.cache,name+'.part');
      staged.push(dest);
      const stage=parsed.items.length===1?'İndiriliyor':(index+1)+' / '+parsed.items.length+' indiriliyor';
      onProgress({stage});
      let last=0,bytes=0,expected=0;
      limit(18000);
      await File.downloadFileAsync(item.url,dest,{
        headers:{Referer:referer},signal:controller.signal,
        onProgress:({bytesWritten,totalBytes})=>{
          if(finished||reason)return;
          if(totalBytes>0)expected=Math.max(totalBytes,expected);
          if(complete+Math.max(bytesWritten,expected)>MAX_BYTES){
            interrupt('Toplam indirme sınırı 200 MB.');return;
          }
          if(bytesWritten>bytes){bytes=bytesWritten;limit(30000)}
          const now=Date.now();
          if(now-last<200&&bytesWritten!==totalBytes)return;
          last=now;
          onProgress({stage,bytes:bytesWritten,percent:totalBytes>0?Math.min(99,Math.floor(100*bytesWritten/totalBytes)):null});
        }
      });
      check();
      const size=dest.size;
      if(!dest.exists||!Number.isFinite(size)||size<32||(expected>0&&size!==expected))
        fail('Dosya eksik geldi. Tekrar dene.');
      if(complete+size>MAX_BYTES)fail('Toplam indirme sınırı 200 MB.');
      const handle=dest.open();
      let header;
      try{header=await handle.readBytes(32)}finally{handle.close()}
      check();
      const [ext,mimeType]=mediaType(header,item.kind);
      dest.rename(name+'.'+ext);
      assets.push({uri:dest.uri,type:item.kind,name:name+'.'+ext,mimeType,size});
      complete+=size;
    }
    check();
    return {assets,username:parsed.username,caption:parsed.caption};
  }catch(e){
    for(const file of staged){try{if(file.exists)file.delete()}catch{ /* Preserve the original transfer error. */ }}
    check();
    if(e instanceof MediaError)throw e;
    fail('Dosya alınamadı. Bağlantını kontrol et veya gönderiyi uygulamasında aç.');
  }finally{
    finished=true;
    clearTimeout(timer);
    signal?.removeEventListener('abort',cancel);
  }
}

module.exports={allowedMedia,parsePost,mediaType,MediaError,downloadPost,MAX_HTML,MAX_BYTES};
