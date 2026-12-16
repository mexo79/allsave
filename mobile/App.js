import React, { useState } from 'react';
import { View, Text, TextInput, Pressable, ScrollView, KeyboardAvoidingView, Platform, StyleSheet, Linking, Image, StatusBar, Keyboard, Share, AccessibilityInfo, useColorScheme, useWindowDimensions, ActivityIndicator } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import * as Clipboard from 'expo-clipboard';
import * as DocumentPicker from 'expo-document-picker';
import * as Sharing from 'expo-sharing';

const hosts={
  'instagram.com':'Instagram','www.instagram.com':'Instagram','m.instagram.com':'Instagram',
  'tiktok.com':'TikTok','www.tiktok.com':'TikTok','m.tiktok.com':'TikTok','vm.tiktok.com':'TikTok','vt.tiktok.com':'TikTok',
  'x.com':'X / Twitter','www.x.com':'X / Twitter','twitter.com':'X / Twitter','www.twitter.com':'X / Twitter','mobile.twitter.com':'X / Twitter',
  'facebook.com':'Facebook','www.facebook.com':'Facebook','m.facebook.com':'Facebook','fb.watch':'Facebook',
};
const credits={'Instagram':'instagram','TikTok':'tiktok','X / Twitter':'twitter','Facebook':'facebook'};
function detect(raw){
  const value=raw.trim();
  if(!value||value.length>2048||/[\s\\]/.test(value))return null;
  try{
    const u=new URL(value.includes('://')?value:'https://'+value);
    const platform=Object.prototype.hasOwnProperty.call(hosts,u.hostname.toLowerCase())?hosts[u.hostname.toLowerCase()]:null;
    if(!platform||u.protocol!=='https:'||u.username||u.password||u.port)return null;
    const path=u.pathname;
    let username=null;
    if(platform==='Instagram'){
      if(!/^\/(?:[A-Za-z0-9_.]+\/)?(?:p|reel|reels|tv)\/[\w-]+\/?$/.test(path)&&!/^\/share\/(?:(?:reel|p)\/)?[\w-]+\/?$/.test(path))return null;
    }else if(platform==='TikTok'){
      const m=path.match(/^\/@([\w.-]+)\/(?:video|photo)\/\d+\/?$/);
      if(m)username=m[1];
      else if(!(/^\/[\w-]+\/?$/.test(path)&&['vm.tiktok.com','vt.tiktok.com'].includes(u.hostname))&&!/^\/t\/[\w-]+\/?$/.test(path))return null;
    }else if(platform==='X / Twitter'){
      const m=path.match(/^\/([A-Za-z0-9_]+)\/status\/\d+(?:\/(?:photo|video)\/\d+)?\/?$/);
      if(m&&m[1]!=='i')username=m[1];else if(!/^\/i\/(?:web\/)?status\/\d+\/?$/.test(path))return null;
    }else if(platform==='Facebook'){
      if(!(u.hostname==='fb.watch'&&/^\/[\w-]+\/?$/.test(path))&&!/^\/(?:reels?\/\d+|share\/(?:(?:r|v|p)\/)?[\w-]+|(?:[\w.-]+\/)?(?:videos|posts)\/[\w-]+)\/?$/.test(path)&&!(path.replace(/\/$/,'')==='/watch'&&/^\d+$/.test(u.searchParams.get('v')||'')))return null;
    }
    return {platform,username,url:u.href};
  }catch{return null;}
}
function pastedText(raw){
  const text=raw.trim();
  if(detect(text))return text;
  const urls=text.match(/https?:\/\/[^\s<>"“”]+/gi)||[];
  if(urls.length!==1)return text;
  const url=urls[0].replace(/[.,;!?)\]}]+$/,'');
  return detect(url)?url:text;
}
function creditFor(post,manual){
  const name=post?.username||manual.trim().replace(/^@/,'');
  return post&&/^[A-Za-z0-9_.-]{1,100}$/.test(name)?'cr : @'+name+' ('+credits[post.platform]+' user)':'';
}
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
function Home(){
  const dark=useColorScheme()==='dark',c=dark?night:light;
  const {width,fontScale}=useWindowDimensions();
  const stack=width/fontScale<345;
  const [creator,setCreator]=useState(false);
  const [link,setLink]=useState(''),[manual,setManual]=useState(''),[caption,setCaption]=useState('');
  const [files,setFiles]=useState([]),[removed,setRemoved]=useState(null);
  const [busy,setBusy]=useState(''),[status,setStatus]=useState(null);
  const scroll=React.useRef(null),lock=React.useRef(false);
  const post=detect(link),name=post?.username||manual.trim().replace(/^@/,'');
  const cr=creditFor(post,manual),description=caption.trim();
  const ink={color:c.ink},note=[s.note,{color:c.muted}],card=[s.card,{backgroundColor:c.card,borderColor:c.line}];
  const row=[s.row,stack&&s.column];
  function tell(text,error=false){
    setStatus({text,error});
    if(Platform.OS==='ios')AccessibilityInfo.announceForAccessibility(text);
  }
  function changeLink(value){
    const next=value.length>link.length+1?pastedText(value):value;
    if(next.trim()!==link.trim()){setCaption('');setManual('')}
    setLink(next);setStatus(null);
  }
  function switchMode(next){
    if(next===creator)return;
    Keyboard.dismiss();setStatus(null);setCreator(next);scroll.current?.scrollTo({y:0,animated:false});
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
  function pick(){
    perform('pick',async()=>{
      const result=await DocumentPicker.getDocumentAsync({type:['image/*','video/*'],multiple:true,copyToCacheDirectory:true});
      if(result.canceled)return;
      const additions=(result.assets||[]).filter(f=>f.uri);
      if(!additions.length)throw Error();
      setFiles(old=>[...additions,...old]);setRemoved(null);
      tell(additions.length+' dosya eklendi.');
    },'Dosya açılamadı. Başka bir fotoğraf veya video seç.');
  }
  function share(f,index){
    perform('share'+index,async()=>{
      if(!await Sharing.isAvailableAsync())throw Error();
      await Sharing.shareAsync(f.uri,{mimeType:f.mimeType,dialogTitle:'Paylaş veya kaydet'});
    },'Paylaşım açılamadı. Dosyayı yeniden seç.');
  }
  function remove(index){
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
          {!link.trim()?<Text style={note}>Instagram · TikTok · X · Facebook</Text>:!post?
            <Text accessibilityLiveRegion="polite" style={[s.note,{color:c.error}]}>Tek bir Instagram, TikTok, X veya Facebook gönderisinin bağlantısını gir.</Text>:
            <>
              <Text accessibilityLiveRegion="polite" style={[s.label,{color:c.ok}]}>{post.platform}{post.username?'  ·  @'+post.username:''}</Text>
              <View style={row}>
                <Action style={!stack&&s.flex} title="Gönderiyi aç" onPress={openPost} disabled={disabled}/>
                <Action style={!stack&&s.flex} title="Linki paylaş" disabled={disabled} onPress={()=>perform('link',()=>Share.share(Platform.OS==='ios'?{url:post.url}:{message:post.url}),'Bağlantı paylaşılamadı.')}/>
              </View>
            </>}
        </View>
        {creator&&post&&<View style={card}>
          <Text accessibilityRole="header" style={[s.heading,ink]}>Gönderi bilgileri</Text>
          {!post.username&&<>
            <Text style={[s.label,ink]}>Kullanıcı adı</Text>
            <Field accessibilityLabel="Kullanıcı adı" value={manual} placeholder="@kullanıcı" onChangeText={v=>{setManual(v);setStatus(null)}}/>
            {!!manual.trim()&&!cr&&<Text style={[s.note,{color:c.error}]}>Kullanıcı adında boşluk veya geçersiz karakter var.</Text>}
          </>}
          {!!cr&&<><Text selectable style={[s.body,ink]}>{cr}</Text>
            <View style={row}><Action style={!stack&&s.flex} title="CR kopyala" onPress={()=>copy(cr,'CR')}/>
              <Action style={!stack&&s.flex} title="@Adı kopyala" onPress={()=>copy('@'+name,'Kullanıcı adı')}/></View></>}
          <Text style={[s.label,ink]}>Açıklama</Text>
          <Field multiline accessibilityLabel="Gönderi açıklaması" value={caption} placeholder="Açıklamayı yaz veya yapıştır" onChangeText={v=>{setCaption(v);setStatus(null)}}/>
          <Action primary title={cr?'Açıklama + CR kopyala':'Açıklamayı kopyala'} disabled={!description} onPress={()=>copy(description+(cr?'\n\n'+cr:''),cr?'Açıklama ve CR':'Açıklama')}/>
          {!!cr&&!!description&&<Action title="Sadece açıklamayı kopyala" onPress={()=>copy(description,'Açıklama')}/>}
        </View>}
        <View style={card}>
          <Text accessibilityRole="header" style={[s.heading,ink]}>Medya dosyaları</Text>
          {!files.length&&<Text style={note}>Fotoğraf veya video seçip paylaş ya da Dosyalar’a kaydet.</Text>}
          <Action title={busy==='pick'?'Dosyalar açılıyor':files.length?'Dosya ekle':'Fotoğraf veya video seç'} working={busy==='pick'} disabled={disabled} primary={!!post} onPress={pick}/>
          {removed&&<Action title="Listeden kaldırmayı geri al" disabled={disabled} onPress={()=>{setFiles(removed);setRemoved(null);tell('Liste geri yüklendi.')}}/>}
          {files.map((f,i)=><View key={f.uri+i} style={[s.file,{borderTopColor:c.line}]}>
            <View style={s.row}>
              {f.mimeType?.startsWith('image/')?<Image source={{uri:f.uri}} style={s.thumb}/>:<View style={[s.thumb,{backgroundColor:c.soft}]}><Text style={{color:c.accent}}>▶</Text></View>}
              <View style={s.flex}><Text numberOfLines={2} style={[s.label,ink]}>{f.name}</Text>
                {typeof f.size==='number'&&<Text style={note}>{(f.size/1048576).toFixed(2)} MB</Text>}</View>
            </View>
            <View style={row}><Action title="Paylaş" label={f.name+' dosyasını paylaş'} primary style={!stack&&s.flex} working={busy==='share'+i} disabled={disabled} onPress={()=>share(f,i)}/>
              <Action title="Kaldır" label={f.name+' dosyasını listeden kaldır'} disabled={disabled} onPress={()=>remove(i)}/></View>
          </View>)}
          {files.length>1&&<Action title="Listeyi temizle" disabled={disabled} onPress={()=>remove(null)}/>}
        </View>
        <Text style={note}>Bu ön sürümde sosyal medya bağlantılarından indirme henüz açık değil.</Text>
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
 file:{borderTopWidth:1,paddingTop:16,gap:12},thumb:{width:52,height:52,borderRadius:12,alignItems:'center',justifyContent:'center'},
 status:{margin:12,padding:14,minHeight:50,borderRadius:14,borderWidth:1,flexDirection:'row',alignItems:'center',gap:10},
 dim:{opacity:.5},down:{opacity:.72}
});
