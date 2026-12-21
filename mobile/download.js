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
function mediaUrls(platform,...sources){
  const urls=new Set();
  for(const source of sources){
    const candidates=Array.isArray(source)?source:typeof source==='string'?[source]:
      source?.urlList||source?.UrlList||source?.url_list||[source?.url];
    if(!Array.isArray(candidates))continue;
    for(const raw of candidates){
      if(typeof raw!=='string')continue;
      const url=(raw.startsWith('//')?'https:'+raw:raw).replace(/&(?:amp|#38);/gi,'&');
      if(allowedMedia(url,platform))urls.add(url);
      if(urls.size===2)return [...urls];
    }
  }
  return [...urls];
}
function pickUrl(platform,...sources){
  return mediaUrls(platform,...sources)[0]||null;
}
function result(platform,items,username,caption){
  if(items.length>MAX_ITEMS)fail('Tek seferde en fazla 30 dosya indirilebilir.');
  if(!items.length||items.some(item=>!allowedMedia(item.url,platform)))missing(platform);
  return {items,username:typeof username==='string'&&/^[\w.-]{1,100}$/.test(username)?username:'',
    caption:typeof caption==='string'?caption.slice(0,10000):''};
}
function* scripts(html,tiktokOnly=false){
  // Avoid a backtracking match over the entire hydration payload on Hermes.
  const start=/<script\b([^>]*)>/gi,end=/<\/script\s*>/gi;
  let m;
  while((m=start.exec(html))){
    const at=start.lastIndex;
    end.lastIndex=at;
    const close=end.exec(html);
    if(!close)break;
    start.lastIndex=end.lastIndex;
    const id=m[1].match(/\bid\s*=\s*["']([^"']+)["']/i)?.[1];
    if(tiktokOnly&&!['__UNIVERSAL_DATA_FOR_REHYDRATION__','SIGI_STATE','sigi-persisted-data','__NEXT_DATA__'].includes(id))continue;
    let content=html.slice(at,close.index).trim();
    if(!content.startsWith('{')&&!content.startsWith('['))continue;
    // Do not round unquoted 64-bit TikTok item identifiers through Number.
    if(tiktokOnly)content=content.replace(/("id"\s*:\s*)(\d{16,22})(?=\s*[,}])/g,'$1"$2"');
    let data;
    try{data=JSON.parse(content)}catch{continue}
    yield {id,data};
  }
}
function checkAccess(item){
  if(item?.privateItem||item?.is_private||item?.author?.privateAccount||item?.owner?.is_private||item?.user?.is_private||
    item?.isContentClassified||item?.downloadDisabled||item?.downloadable===false||item?.allowDownload===false||
    item?.itemControl?.can_download===false||item?.itemControl?.canDownload===false||item?.video?.downloadDisabled||
    item?.video?.allowDownload===false||item?.can_download===false||item?.canDownload===false||
    item?.item_control?.can_download===false||item?.video?.download_disabled)
    fail('Bu gönderi özel veya indirmeye kapalı. Başka bir gönderi dene.');
}
function tiktok(html,expectedId){
  for(const {id,data} of scripts(html,true)){
    let item;
    if(id==='__UNIVERSAL_DATA_FOR_REHYDRATION__'){
      const scope=data?.__DEFAULT_SCOPE__;
      item=scope?.['webapp.video-detail']?.itemInfo?.itemStruct||scope?.['webapp.photo-detail']?.itemInfo?.itemStruct;
    }else if(id==='__NEXT_DATA__'&&expectedId){
      item=data?.props?.pageProps?.itemInfo?.itemStruct;
    }else if((id==='SIGI_STATE'||id==='sigi-persisted-data')&&expectedId){
      item=data?.ItemModule?.[expectedId];
    }
    if(!item||!item.id||!/^\d+$/.test(String(item.id))||(expectedId&&String(item.id)!==expectedId))continue;
    checkAccess(item);
    const photos=item.imagePost?.images;
    let items;
    if(Array.isArray(photos)&&photos.length){
      items=photos.map(p=>({kind:'image',url:pickUrl('TikTok',p?.imageURL,p?.imageUrl,p?.displayImage)}));
    }else{
      const video=item.video;
      const [url,alternate]=mediaUrls('TikTok',video?.downloadAddr,video?.download_addr,video?.download);
      if(!url)missing('TikTok');
      items=[alternate?{kind:'video',url,alternate}:{kind:'video',url}];
    }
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
  if(bytes instanceof ArrayBuffer)bytes=new Uint8Array(bytes);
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

function httpStatus(error){
  // Native Expo errors can contain a signed URL. Only surface an HTTP status.
  const code=Number(error?.status||error?.statusCode||
    String(error?.message||'').match(/(?:response has status|status(?: code)?|http(?:\/\d(?:\.\d)?)?)[:\s=]+([45]\d\d)\b/i)?.[1]);
  return Number.isInteger(code)&&code>=400&&code<=599?code:0;
}
function checkHttp(status,platform,subject){
  if(!status)return;
  if(status===429)fail(platform+' istek sınırına ulaştı (429). Biraz sonra yeniden dene.');
  if([401,403,451].includes(status))fail(platform+' '+subject+' erişim vermedi ('+status+'). Gönderiyi açıp kaydetme seçeneklerini kontrol et.');
  if(status===404||status===410)fail(platform+' üzerinde '+(subject==='gönderiye'?'gönderi':'medya dosyası')+' bulunamadı ('+status+').');
  fail(platform+(subject==='gönderiye'?' gönderisi açılamadı':' dosyası indirilemedi')+' (HTTP '+status+'). Tekrar dene.');
}
function diskError(error){
  return /ENOSPC|no space left|not enough (?:disk )?space|disk (?:is )?full|NSCocoaErrorDomain Code=640/i.test(
    String(error?.code||'')+' '+String(error?.message||''));
}

// Fall back to the same HTTP transport that fetched the public page when
// the native transfer fails. Never put a complete large video in JS memory.
async function fetchParts(url,dest,request,options,remaining,check){
  const chunk=4*1024*1024;
  let start=0,total=0,etag='';
  do{
    check();
    const last=Math.min(start+chunk,remaining,total||remaining)-1;
    if(last<start)fail('Toplam indirme sınırı 200 MB.');
    const headers={...options.headers,Range:'bytes='+start+'-'+last};
    if(etag)headers['If-Range']=etag;
    const r=await request(url,{headers,credentials:'omit',signal:options.signal});
    check();
    if(!r.ok)checkHttp(r.status||500,'TikTok','dosyaya');
    if(r.url&&!allowedMedia(r.url,'TikTok'))fail('TikTok dosya bağlantısı başka bir siteye yönlendirildi.');
    const header=key=>r.headers?.get?.(key)||'';
    const nextTag=header('etag');
    if(etag&&nextTag&&etag!==nextTag)fail('İndirme sırasında dosya değişti. Yeniden dene.');
    if(!start&&nextTag&&!/^W\//i.test(nextTag))etag=nextTag;
    let length;
    if(r.status===206){
      const m=header('content-range').match(/^bytes (\d+)-(\d+)\/(\d+)$/i);
      if(!m||Number(m[1])!==start||Number(m[2])!==Math.min(last,Number(m[3])-1)||
         Number(m[2])<start||(total&&total!==Number(m[3])))fail('TikTok eksik dosya gönderdi. Yeniden dene.');
      total=Number(m[3]);
      length=Number(m[2])-start+1;
    }else if(r.status===200&&!start){
      total=length=Number(header('content-length'));
      if(!Number.isSafeInteger(total)||total<=0||total>chunk)
        fail('TikTok bu dosyayı parçalar hâlinde göndermedi. Gönderiyi açıp kaydetme seçeneklerini kontrol et.');
    }else fail('Dosya aktarımı kesildi. Yeniden dene.');
    if(total>remaining)fail('Toplam indirme sınırı 200 MB.');
    const bytes=await r.arrayBuffer();
    check();
    if(bytes.byteLength!==length)fail('Dosya eksik geldi. Tekrar dene.');
    if(!start)mediaType(new Uint8Array(bytes,0,Math.min(32,length)),'video');
    try{await dest.write(bytes,{append:start>0})}
    catch(e){
      if(diskError(e))throw e;
      fail('Video geçici dosyaya yazılamadı. Cihazdaki boş alanı kontrol et.');
    }
    check();
    start+=length;
    options.onProgress({bytesWritten:start,totalBytes:total});
  }while(start<total);
}

async function downloadPost(input,{File,Paths,request,signal,onProgress=()=>{}}){
  const post=detect(input);
  if(!post)fail('Önce tek bir gönderi bağlantısı gir.');
  const controller=new AbortController(), staged=[];
  let reason='',timer,finished=false,phase='page';
  function interrupt(note){
    if(!controller.signal.aborted){reason=note;controller.abort()}
  }
  function check(){if(reason)fail(reason)}
  function cancel(){interrupt('İndirme iptal edildi.')}
  function limit(ms){
    clearTimeout(timer);
    timer=setTimeout(()=>interrupt(phase==='page'?'Gönderi zamanında açılmadı. Tekrar dene.':'Dosya aktarımı zaman aşımına uğradı. Tekrar dene.'),ms);
  }
  if(signal?.aborted)cancel();
  signal?.addEventListener('abort',cancel);
  try{
    check();
    onProgress({stage:'Gönderi kontrol ediliyor…'});
    limit(13000);
    const pageOptions={signal:controller.signal,credentials:'omit',
      headers:{Accept:'text/html,application/xhtml+xml'}};
    let response;
    try{response=await request(post.url,pageOptions)}
    catch(error){
      check();
      if(post.platform!=='TikTok'||httpStatus(error))throw error;
      onProgress({stage:'TikTok bağlantısı yeniden deneniyor…'});
      response=await request(post.url,pageOptions);
    }
    check();
    if(!response.ok)checkHttp(response.status||500,post.platform,'gönderiye');
    if(Number(response.headers?.get?.('content-length'))>MAX_HTML)missing(post.platform);
    const page=await response.text();
    check();
    phase='parse';
    onProgress({stage:'Gönderideki medya aranıyor…'});
    const parsed=parsePost(post.url,response.url,page);
    const source=new URL(response.url||post.url);
    const referer=source.protocol+'//'+source.hostname+source.pathname;
    const assets=[],batch=Date.now()+'-'+Math.random().toString(36).slice(2,9);
    let complete=0;
    for(const [index,item] of parsed.items.entries()){
      check();
      const name='AllSave-'+batch+'-'+(index+1);
      phase='prepare';
      const dest=new File(Paths.cache,name+'.part');
      staged.push(dest);
      let stage=parsed.items.length===1?'İndiriliyor':(index+1)+' / '+parsed.items.length+' indiriliyor';
      onProgress({stage});
      let last=0,bytes=0,expected=0;
      limit(18000);
      phase='transfer';
      const transfer={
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
      };
      try{
        await File.downloadFileAsync(item.url,dest,transfer);
      }catch(error){
        check();
        if(error instanceof MediaError||diskError(error))throw error;
        const status=httpStatus(error);
        const alternate=item.alternate;
        const expired=status===404||status===410;
        if(post.platform!=='TikTok'||item.kind!=='video'||
          (status&&status<500&&(!expired||!alternate))||
          (!alternate&&typeof dest.write!=='function'))throw error;
        phase='prepare';
        if(dest.exists)dest.delete();
        last=bytes=expected=0;
        stage='TikTok videosu yeniden indiriliyor';
        onProgress({stage});
        phase='transfer';
        limit(18000);
        if(alternate)await File.downloadFileAsync(alternate,dest,transfer);
        else await fetchParts(item.url,dest,request,transfer,MAX_BYTES-complete,check);
      }
      check();
      phase='verify';
      const size=dest.size;
      if(!dest.exists||!Number.isFinite(size)||size<32||(expected>0&&size!==expected))
        fail('Dosya eksik geldi. Tekrar dene.');
      if(complete+size>MAX_BYTES)fail('Toplam indirme sınırı 200 MB.');
      const handle=dest.open('r');
      let header;
      try{header=typeof handle.readBytesSync==='function'?handle.readBytesSync(32):await handle.readBytes(32)}
      finally{handle.close()}
      check();
      const [ext,mimeType]=mediaType(header,item.kind);
      phase='rename';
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
    if(diskError(e))fail('Cihazda yeterli boş alan yok. Yer açıp tekrar dene.');
    const platform=post.platform;
    if(phase==='page'||phase==='transfer')checkHttp(httpStatus(e),platform,phase==='page'?'gönderiye':'dosyaya');
    const messages={
      page:platform+' gönderisine bağlanılamadı. İnternet bağlantını kontrol edip tekrar dene.',
      parse:platform+' gönderisi açıldı ancak medya bilgileri okunamadı.',
      prepare:'Cihazda geçici dosya oluşturulamadı. Boş alanı kontrol et.',
      transfer:platform+' gönderisi açıldı ama dosya aktarımı kesildi. Tekrar dene.',
      verify:'İndirilen dosya cihazda okunamadı. Tekrar dene.',
      rename:'İndirilen dosya cihazda kayda hazırlanamadı. Boş alanı kontrol et.',
    };
    fail(messages[phase]);
  }finally{
    finished=true;
    clearTimeout(timer);
    signal?.removeEventListener('abort',cancel);
  }
}

module.exports={allowedMedia,parsePost,mediaType,MediaError,downloadPost,MAX_HTML,MAX_BYTES};
