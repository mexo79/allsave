import React, { useState } from 'react';
import { View, Text, TextInput, Pressable, ScrollView, KeyboardAvoidingView, Platform, StyleSheet, Linking, Image, StatusBar, Keyboard, Share, AccessibilityInfo, useColorScheme, useWindowDimensions, ActivityIndicator } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import * as Clipboard from 'expo-clipboard';
import * as DocumentPicker from 'expo-document-picker';
import * as Sharing from 'expo-sharing';
import * as ImagePicker from 'expo-image-picker';
import { useVideoPlayer, VideoView } from 'expo-video';
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
const { getStorage, getPhotos } = require('./storage');
const { downloadPost, MediaError } = require('./download');
const { detect, pastedText, creditFor, withCredit } = require('./links');
const { mergeMedia } = require('./media');

const light={bg:'#F4F4FA',card:'#FFFFFF',ink:'#1B1930',muted:'#605E75',line:'#D9D9E6',active:'#5534C9',accent:'#5030BB',soft:'#EFEBFF',ok:'#126348',error:'#A12A42',track:'#E6E6F0'};
const night={bg:'#101017',card:'#1D1E29',ink:'#FAF9FF',muted:'#C1BFD3',line:'#484858',active:'#6241CC',accent:'#C7B9FF',soft:'#342B53',ok:'#85E7BE',error:'#FFACB5',track:'#292937'};
const Theme=React.createContext(light);
function Action({title,onPress,disabled=false,primary=false,label,working=false,style}){
  const c=React.useContext(Theme);
  return <Pressable accessibilityRole="button" accessibilityLabel={label||title}
    accessibilityState={{disabled,busy:working}} disabled={disabled} onPress={onPress}
    style={({pressed})=>[s.action,{backgroundColor:primary?c.active:c.soft},style,disabled&&!working&&s.dim,pressed&&s.down]}>
    {working&&<ActivityIndicator color={primary?'white':c.accent}/>}
    <Text style={[s.buttonText,{color:primary?'white':c.accent}]}>{title}</Text>
  </Pressable>;
}
function Field(props){
  const c=React.useContext(Theme);
  const [focus,setFocus]=useState(false);
  return <TextInput autoCorrect={false} autoCapitalize="none" placeholderTextColor={c.muted}
    onFocus={()=>setFocus(true)} onBlur={()=>setFocus(false)} selectionColor={c.accent}
    style={[s.input,{borderColor:focus?c.accent:c.line,color:c.ink,backgroundColor:c.bg},props.multiline&&s.multiline]}
    {...props}/>;
}
function LocalVideo({item,creator,perform,disabled,tell,addCover}){
  const c=React.useContext(Theme);
  const player=useVideoPlayer(item.uri);
  const [error,setError]=useState(false);
  React.useEffect(()=>{
    const sync=()=>setError(player.status==='error');
    const listener=player.addListener('statusChange',sync);
    sync();
    return ()=>listener.remove();
  },[player]);
  function cover(){
    perform('cover',async()=>{
      player.pause();
      if(player.status!=='readyToPlay'||!(player.duration>0))return tell('Önce videonun yüklenmesini bekle.',true);
      const time=Math.max(0,Math.min(player.currentTime,player.duration-.04));
      const [frame]=await player.generateThumbnailsAsync([time]);
      if(!frame)throw Error();
      const image=await ImageManipulator.manipulate(frame).renderAsync();
      const {uri}=await image.saveAsync({format:SaveFormat.JPEG,compress:1});
      addCover({uri,name:'kapak-'+Math.round(time*1000)+'.jpg',mimeType:'image/jpeg'});
    },'Bu kare alınamadı. Videoyu farklı bir noktada durdurup tekrar dene.');
  }
  if(error)return <Text style={[s.note,{color:c.error}]}>Bu videonun ön izlemesi açılamadı. Dosyayı yine paylaşabilirsin.</Text>;
  return <>
    <VideoView player={player} style={s.preview} nativeControls contentFit="contain"/>
    {creator&&<Action title="Bu kareyi kapak olarak ekle" disabled={disabled} onPress={cover}/>}
  </>;
}
function Home(){
  const dark=useColorScheme()==='dark',c=dark?night:light;
  const {width,fontScale}=useWindowDimensions();
  const stack=width/fontScale<345;
  const [creator,setCreator]=useState(false);
  const [link,setLink]=useState(''),[manual,setManual]=useState(''),[caption,setCaption]=useState('');
  const [preview,setPreview]=useState(null);
  const [files,setFiles]=useState([]),[removed,setRemoved]=useState(null);
  const [busy,setBusy]=useState(''),[status,setStatus]=useState(null);
  const scroll=React.useRef(null),lock=React.useRef(false);
  const [transfer,setTransfer]=useState(null),[batch,setBatch]=useState(null);
  const [saved,setSaved]=useState([]);
  const active=React.useRef(null),owned=React.useRef(new Set());
  React.useEffect(()=>()=>active.current?.abort(),[]);
  React.useEffect(()=>{
    // Only delete files created by this downloader, and keep an undo available.
    const keep=new Set([...files,...(removed||[])].map(f=>f.uri));
    for(const uri of owned.current){
      if(keep.has(uri))continue;
      try{
        const storage=getStorage();
        if(storage){
          const f=new storage.File(uri);
          if(f.exists)f.delete();
        }
      }catch{ /* The OS can purge cache files first. */ }
      owned.current.delete(uri);
    }
    setSaved(old=>old.some(uri=>!keep.has(uri))?old.filter(uri=>keep.has(uri)):old);
  },[files,removed]);
  const post=detect(link),name=manual.trim()?manual.trim().replace(/^@/,''):post?.username;
  const cr=creditFor(post,manual),description=caption.trim();
  const recent=post&&batch?.url===post.url?files.filter(f=>batch.uris.includes(f.uri)):[];
  const unsaved=recent.filter(f=>!saved.includes(f.uri));
  const ink={color:c.ink},note=[s.note,{color:c.muted}],card=[s.card,{backgroundColor:c.card,borderColor:c.line}];
  const row=[s.row,stack&&s.column];
  function tell(text,error=false){
    setStatus({text,error});
    if(Platform.OS==='ios')AccessibilityInfo.announceForAccessibility(text);
  }
  function changeLink(value){
    const next=value.length>1?pastedText(value):value;
    if(next.trim()!==link.trim()){setCaption('');setManual('');setBatch(null)}
    setLink(next);setStatus(null);
  }
  function switchMode(next){
    if(next===creator)return;
    Keyboard.dismiss();setPreview(null);setStatus(null);setCreator(next);scroll.current?.scrollTo({y:0,animated:false});
  }
  async function perform(key,work,failure){
    if(lock.current)return;
    lock.current=true;Keyboard.dismiss();setStatus(null);setBusy(key);
    try{await work()}catch{tell(failure,true)}finally{lock.current=false;setBusy('')}
  }
  function copy(value,label){
    if(!creator||!value)return;
    perform('copy',async()=>{
      if(await Clipboard.setStringAsync(value)===false)throw Error();
      tell(label+' kopyalandı.');
    },'Kopyalanamadı. Metni seçip tekrar dene.');
  }
  function openPost(){
    if(post)perform('open',()=>Linking.openURL(post.url),'Gönderi açılamadı. Bağlantıyı kontrol et.');
  }
  function download(){
    if(!post||lock.current)return;
    perform('download',async()=>{
      const controller=new AbortController();
      active.current=controller;
      setPreview(null);
      try{
        const storage=getStorage();
        if(!storage)throw new MediaError('Dosya indirme bu ortamda kullanılamıyor. Bağlantıyı güncel Expo Go ile iPhone’da aç.');
        const data=await downloadPost(post.url,{...storage,request:fetch,
          signal:controller.signal,onProgress:setTransfer});
        const result=mergeMedia(files,data.assets);
        if(!result.added)throw new MediaError('Gönderide desteklenen dosya bulunamadı.');
        const uris=data.assets.map(f=>f.uri);
        for(const uri of uris)owned.current.add(uri);
        setFiles(result.files);setRemoved(null);setBatch({url:post.url,uris});
        if(!manual.trim()&&data.username)setManual(data.username);
        if(!caption.trim()&&data.caption)setCaption(data.caption);
        AccessibilityInfo.announceForAccessibility('İndirme tamamlandı. Kaydetme seçeneğini seç.');
      }catch(e){
        const cancelled=controller.signal.aborted;
        tell(cancelled?'İndirme iptal edildi.':e instanceof MediaError?e.message:'Medya alınamadı.',!cancelled);
      }finally{active.current=null;setTransfer(null)}
    },'İndirme başlatılamadı.');
  }
  function savePhotos(items){
    const pending=items.filter(f=>!saved.includes(f.uri));
    if(!pending.length)return;
    perform('save',async()=>{
      const photos=getPhotos();
      if(!photos){
        if(pending.length===1)return openShare(pending[0]);
        return tell('Fotoğraflar’a doğrudan erişilemiyor. Her dosyanın Paylaş düğmesinden kaydedebilirsin.',true);
      }
      const permission=await photos.requestAccess();
      if(!permission.granted)return tell('Fotoğraflar’a ekleme izni verilmedi. Paylaş menüsünden Dosyalar’a kaydedebilirsin.',true);
      let count=0;
      for(const f of pending){
        try{
          await photos.save(f.uri);
          count++;
          setSaved(old=>[...old,f.uri]);
        }catch{
          return tell((count?count+' dosya kaydedildi. ':'')+'Kalanları Paylaş menüsünden Dosyalar’a kaydedebilirsin.',true);
        }
      }
      tell(count+' dosya Fotoğraflar’a kaydedildi.');
    },'Fotoğraflar açılamadı. Dosyalar’a kaydetmeyi dene.');
  }
  function addMedia(assets){
    const result=mergeMedia(files,assets);
    if(result.added){setFiles(result.files);setRemoved(null)}
    const notes=[];
    if(result.added)notes.push(result.added+' dosya eklendi.');
    if(result.duplicates)notes.push(result.duplicates+' dosya zaten listede.');
    if(result.invalid)notes.push(result.invalid+' dosya boş veya desteklenmiyor.');
    tell(notes.join(' ')||'Dosya seçilmedi.',!result.added&&!!result.invalid);
  }
  function pick(library=false){
    perform(library?'photos':'pick',async()=>{
      const result=library
        ?await ImagePicker.launchImageLibraryAsync({
          mediaTypes:['images','videos'],allowsMultipleSelection:true,
          orderedSelection:true,selectionLimit:30,quality:1,allowsEditing:false
        })
        :await DocumentPicker.getDocumentAsync({type:['image/*','video/*'],multiple:true,copyToCacheDirectory:true});
      if(!result.canceled)addMedia(result.assets);
    },library?'Fotoğraflar açılamadı. Erişim iznini kontrol et veya Dosyalar’dan seç.':'Dosya açılamadı. Başka bir fotoğraf veya video seç.');
  }
  async function openShare(f){
    if(!await Sharing.isAvailableAsync())throw Error();
    await Sharing.shareAsync(f.uri,{mimeType:f.mimeType,dialogTitle:'Paylaş veya kaydet'});
  }
  function share(f,index){
    perform('share'+index,()=>openShare(f),'Paylaşım açılamadı. Dosyayı yeniden seç.');
  }
  function remove(index){
    if(index===null||files[index]?.uri===preview)setPreview(null);
    setRemoved(files);setFiles(index===null?[]:files.filter((_,i)=>i!==index));
    tell(index===null?'Liste temizlendi.':'Dosya listeden çıkarıldı.');
  }
  const disabled=!!busy;
  return <Theme.Provider value={c}><SafeAreaView style={[s.flex,{backgroundColor:c.bg}]}>
    <StatusBar barStyle={dark?'light-content':'dark-content'}/>
    <KeyboardAvoidingView style={s.flex} behavior={Platform.OS==='ios'?'padding':undefined}>
      <ScrollView ref={scroll} keyboardShouldPersistTaps="handled" keyboardDismissMode="interactive" automaticallyAdjustKeyboardInsets={false}>
      <View style={s.header}>
        <View style={s.brandRow}><View accessible={false} style={[s.mark,{backgroundColor:c.active}]}><View style={s.arrow}/><View style={s.tip}/><View style={s.tray}/></View><Text style={[s.brand,ink]}>AllSave</Text></View>
        <View style={[s.segment,{backgroundColor:c.track},stack&&s.column]}>
          {['Standart','İçerik üreticisi'].map((label,i)=>{
            const selected=creator===!!i;
            return <Pressable key={label} accessibilityRole="tab" accessibilityState={{selected,disabled}} disabled={disabled}
              onPress={()=>switchMode(!!i)} style={({pressed})=>[s.mode,!stack&&s.flex,selected&&{backgroundColor:c.card},pressed&&s.down]}>
              <Text style={[s.buttonText,{color:selected?c.accent:c.muted}]}>{label}</Text>
            </Pressable>
          })}
        </View>
      </View>
      <View style={s.content}>
        <View style={card}>
          <Text accessibilityRole="header" style={[s.heading,ink]}>Gönderi bağlantısı</Text>
          <Field accessibilityLabel="Gönderi bağlantısı" keyboardType="url" value={link} editable={!disabled}
            placeholder="https://…" onChangeText={changeLink} returnKeyType="done" onSubmitEditing={Keyboard.dismiss}/>
          <View style={row}>
            {Clipboard.isPasteButtonAvailable?
              <Clipboard.ClipboardPasteButton acceptedContentTypes={['plain-text','url']} displayMode="iconAndLabel"
                accessibilityLabel="Bağlantıyı yapıştır" cornerStyle="medium" backgroundColor={c.active} foregroundColor="#FFFFFF"
                style={{width:stack||!link?'100%':'54%',height:50}} onPress={event=>{
                  if(disabled)return;
                  const value=event.text||event.url;
                  if(typeof value!=='string'||!value.trim())return tell('Panoda bağlantı bulunamadı.',true);
                  Keyboard.dismiss();changeLink(pastedText(value));
                }}/>:
              !link&&<Text style={note}>Bağlantı alanına basılı tutup Yapıştır’ı seç.</Text>}
            {!!link&&<Action title="Temizle" label="Bağlantıyı ve gönderi bilgilerini temizle" disabled={disabled} style={!stack&&s.flex} onPress={()=>changeLink('')}/>}
          </View>
          {!post&&<Action primary title="↓ İndir" label="İndir" disabled/>}
          {!link.trim()?<Text style={note}>Instagram · TikTok · X · Facebook</Text>:!post?
            <Text accessibilityLiveRegion="polite" style={[s.note,{color:c.error}]}>Tek bir Instagram, TikTok, X veya Facebook gönderisinin bağlantısını gir.</Text>:
            <>
              <Text accessibilityLiveRegion="polite" style={[s.label,{color:c.ok}]}>{post.platform}{name?'  ·  @'+name:''}</Text>
              {busy==='download'?<>
                <View style={s.row}>
                  <ActivityIndicator color={c.accent}/>
                  <Text accessibilityLiveRegion="polite" style={[s.label,ink,s.flex]}>
                    {transfer?.stage||'Hazırlanıyor…'}{transfer?.bytes?' · '+(transfer.bytes/1048576).toFixed(1)+' MB':''}
                    {transfer?.percent!=null?' · %'+transfer.percent:''}
                  </Text>
                </View>
                {transfer?.percent!=null&&<View style={[s.track,{backgroundColor:c.track}]} accessibilityRole="progressbar"
                  accessibilityValue={{min:0,max:100,now:transfer.percent}}>
                  <View style={{height:6,width:transfer.percent+'%',backgroundColor:c.active}}/>
                </View>}
                <Action title="İptal et" onPress={()=>active.current?.abort()}/>
              </>:recent.length?<>
                <Text style={[s.label,ink]}>{recent.length===1?(recent[0].kind==='video'?'Video':'Fotoğraf')+' indirildi':recent.length+' dosya indirildi'} · {(recent.reduce((n,f)=>n+f.size,0)/1048576).toFixed(1)} MB</Text>
                <Action primary title={unsaved.length?(recent.length>1?'Tümünü Fotoğraflar’a kaydet':'Fotoğraflar’a kaydet'):'✓ Fotoğraflar’a kaydedildi'}
                  onPress={()=>savePhotos(recent)} disabled={disabled||!unsaved.length} working={busy==='save'}/>
                {recent.length===1?<Action title="Dosyalar’a kaydet veya paylaş" onPress={()=>share(recent[0],files.indexOf(recent[0]))} disabled={disabled}/>:
                  <Text style={note}>Tek tek kaydetmek için aşağıdaki dosyaların Paylaş düğmesini kullan.</Text>}
              </>:<Action primary title="↓ İndir" label="İndir" onPress={download} disabled={disabled}/>}
              <View style={row}>
                <Action style={!stack&&s.flex} title="Gönderiyi aç" onPress={openPost} disabled={disabled}/>
                <Action style={!stack&&s.flex} title="Linki paylaş" disabled={disabled} onPress={()=>perform('link',()=>Share.share(Platform.OS==='ios'?{url:post.url}:{message:post.url}),'Bağlantı paylaşılamadı.')}/>
              </View>
            </>}
        </View>
        {creator&&post&&<View style={card}>
          <Text accessibilityRole="header" style={[s.heading,ink]}>Gönderi bilgileri</Text>
            <Text style={[s.label,ink]}>Kullanıcı adı</Text>
            <Field accessibilityLabel="Kullanıcı adı" value={manual} placeholder={post.username?'@'+post.username:'@kullanıcı'} editable={!disabled} onChangeText={v=>{setManual(v);setStatus(null)}}/>
            {!!manual.trim()&&!cr&&<Text style={[s.note,{color:c.error}]}>Kullanıcı adında boşluk veya geçersiz karakter var.</Text>}
          {!!cr&&<><Text selectable style={[s.body,ink]}>{cr}</Text>
            <View style={row}><Action style={!stack&&s.flex} title="CR kopyala" disabled={disabled} onPress={()=>copy(cr,'CR')}/>
              <Action style={!stack&&s.flex} title="@Adı kopyala" disabled={disabled} onPress={()=>copy('@'+name,'Kullanıcı adı')}/></View></>}
          <Text style={[s.label,ink]}>Açıklama</Text>
          <Field multiline editable={!disabled} accessibilityLabel="Gönderi açıklaması" value={caption} placeholder="Açıklamayı yaz veya yapıştır" onChangeText={v=>{setCaption(v);setStatus(null)}}/>
          <Action primary title={cr?'Açıklama + CR kopyala':'Açıklamayı kopyala'} disabled={disabled||!description} onPress={()=>copy(withCredit(description,cr),cr?'Açıklama ve CR':'Açıklama')}/>
          {!!cr&&!!description&&<Action title="Sadece açıklamayı kopyala" disabled={disabled} onPress={()=>copy(description,'Açıklama')}/>}
        </View>}
        <View style={card}>
          <Text accessibilityRole="header" style={[s.heading,ink]}>Medya dosyaları</Text>
          {!files.length&&<Text style={note}>İndirdiğin medya burada görünür. İstersen cihazından da dosya ekleyebilirsin.</Text>}
          <View style={row}>
            <Action style={!stack&&s.flex} title="Fotoğraflar" label="Fotoğraflar’dan video veya görsel seç" working={busy==='photos'} disabled={disabled} primary onPress={()=>pick(true)}/>
            <Action style={!stack&&s.flex} title="Dosyalar" label="Dosyalar’dan video veya görsel seç" working={busy==='pick'} disabled={disabled} onPress={()=>pick(false)}/>
          </View>
          {removed&&<Action title="Listeden kaldırmayı geri al" disabled={disabled} onPress={()=>{setPreview(null);setFiles(removed);setRemoved(null);tell('Liste geri yüklendi.')}}/>}
          {files.map((f,i)=><View key={f.uri} style={[s.file,{borderTopColor:c.line}]}>
            <View style={s.row}>
              {f.kind==='image'?<Image source={{uri:f.uri}} style={s.thumb}/>:<View style={[s.thumb,{backgroundColor:c.soft}]}><Text style={{color:c.accent}}>▶</Text></View>}
              <View style={s.flex}><Text numberOfLines={2} style={[s.label,ink]}>{f.name}</Text>
                {typeof f.size==='number'&&<Text style={note}>{(f.size/1048576).toFixed(2)} MB</Text>}</View>
            </View>
            <Action title={preview===f.uri?'Ön izlemeyi kapat':'Ön izle'} disabled={disabled} onPress={()=>setPreview(preview===f.uri?null:f.uri)}/>
            {preview===f.uri&&(f.kind==='video'
              ?<LocalVideo item={f} creator={creator} perform={perform} disabled={disabled} tell={tell} addCover={asset=>addMedia([asset])}/>
              :<Image style={s.preview} source={{uri:f.uri}} resizeMode="contain" onError={()=>tell('Görsel açılamadı.',true)}/>)}
            <View style={row}><Action title="Paylaş" label={f.name+' dosyasını paylaş'} primary style={!stack&&s.flex} working={busy==='share'+i} disabled={disabled} onPress={()=>share(f,i)}/>
              <Action title="Kaldır" label={f.name+' dosyasını listeden kaldır'} disabled={disabled} onPress={()=>remove(i)}/></View>
          </View>)}
          {files.length>1&&<Action title="Listeyi temizle" disabled={disabled} onPress={()=>remove(null)}/>}
        </View>
        <Text style={note}>Yalnızca sana ait veya indirme iznin olan içerikleri indir. İndirilen dosyalar geçicidir. Saklamak için Fotoğraflar’a veya Dosyalar’a kaydet.</Text>
      </View>
      </ScrollView>
      {!!status&&<Pressable accessibilityRole="button" accessibilityHint="Bildirimi kapatır" onPress={()=>setStatus(null)} style={[s.status,{backgroundColor:c.card,borderColor:c.line}]}>
        <Text accessibilityLiveRegion="polite" style={[s.label,s.flex,{color:status.error?c.error:c.ok}]}>{status.text}</Text><Text style={note}>Kapat</Text>
      </Pressable>}
    </KeyboardAvoidingView>
  </SafeAreaView></Theme.Provider>;
}
export default function App(){return <SafeAreaProvider><Home/></SafeAreaProvider>}
const s=StyleSheet.create({
 flex:{flex:1,minWidth:0},row:{flexDirection:'row',alignItems:'center',gap:10},column:{flexDirection:'column',alignItems:'stretch'},
 header:{paddingHorizontal:18,paddingTop:8,paddingBottom:10,gap:16},
 brandRow:{flexDirection:'row',alignItems:'center',gap:10},
 brand:{fontWeight:'800',fontSize:25,letterSpacing:-1},
 mark:{width:36,height:36,borderRadius:12,alignItems:'center',justifyContent:'center'},
 arrow:{width:2.5,height:13,backgroundColor:'white',position:'absolute',top:7},
 tip:{width:10,height:10,borderBottomWidth:2.5,borderRightWidth:2.5,borderColor:'white',transform:[{rotate:'45deg'}],marginTop:1},
 tray:{width:18,height:5,borderWidth:2,borderTopWidth:0,borderColor:'white',borderRadius:1,marginTop:5},
 segment:{flexDirection:'row',borderRadius:16,padding:4,gap:4},
 mode:{borderRadius:12,minHeight:46,justifyContent:'center',padding:8},
 content:{paddingHorizontal:18,paddingTop:10,paddingBottom:38,gap:16},
 card:{borderRadius:22,borderWidth:1,padding:18,gap:13},
 heading:{fontSize:21,fontWeight:'700',letterSpacing:-.5},label:{fontSize:16,fontWeight:'600'},body:{fontSize:16,lineHeight:23},
 note:{fontSize:15,lineHeight:21},input:{borderWidth:1.5,borderRadius:13,paddingHorizontal:14,paddingVertical:12,fontSize:17,minHeight:52},
 multiline:{minHeight:104,maxHeight:172,textAlignVertical:'top'},
 action:{flexDirection:'row',alignItems:'center',justifyContent:'center',gap:6,paddingHorizontal:10,paddingVertical:12,minHeight:48,borderRadius:13},
 buttonText:{fontSize:15,fontWeight:'600',textAlign:'center',flexShrink:1},
 track:{height:6,borderRadius:3,overflow:'hidden'},
 preview:{width:'100%',height:264,borderRadius:12,backgroundColor:'#111119'},
 file:{borderTopWidth:1,paddingTop:16,gap:12},thumb:{width:52,height:52,borderRadius:12,alignItems:'center',justifyContent:'center'},
 status:{margin:12,padding:14,minHeight:50,borderRadius:14,borderWidth:1,flexDirection:'row',alignItems:'center',gap:10},
 dim:{opacity:.5},down:{opacity:.72}
});
