import React, { useState } from 'react';
import { View, Text, TextInput, Pressable, ScrollView, KeyboardAvoidingView, Platform, StyleSheet, Linking, Alert, Image, StatusBar } from 'react-native';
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
    const platform=hosts[u.hostname.toLowerCase()];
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
function Button({label,onPress,secondary=false,disabled=false}){
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={({pressed})=>[s.button,secondary&&s.secondary,disabled&&s.disabled,pressed&&s.pressed]}><Text style={s.buttonText}>{label}</Text></Pressable>;
}
function Home(){
  const [mode,setMode]=useState(null);
  const [link,setLink]=useState('');
  const [caption,setCaption]=useState('');
  const [manual,setManual]=useState('');
  const [files,setFiles]=useState([]);
  const [notice,setNotice]=useState('');
  const [busy,setBusy]=useState(false);
  const post=detect(link);
  const name=post?.username||manual.trim().replace(/^@/,'');
  const cr=mode==='creator'&&post&&/^[A-Za-z0-9_.-]{1,100}$/.test(name||'')?'cr : @'+name+' ('+credits[post.platform]+' user)':null;
  const changeLink=value=>{setLink(value);setManual('');setCaption('');setNotice('');};
  const copy=async value=>{if(mode!=='creator'||!value)return;try{await Clipboard.setStringAsync(value);setNotice('Kopyalandı.');}catch{setNotice('Kopyalanamadı.');}};
  const pick=async()=>{
    if(busy)return;
    setBusy(true);setNotice('');
    try{
      const result=await DocumentPicker.getDocumentAsync({type:['image/*','video/*'],multiple:true,copyToCacheDirectory:true});
      if(!result.canceled)setFiles(result.assets||[]);
    }catch{setNotice('Dosya açılamadı.');}finally{setBusy(false);}
  };
  const share=async file=>{
    if(busy)return;
    setBusy(true);
    try{
      if(!await Sharing.isAvailableAsync())throw Error('unavailable');
      await Sharing.shareAsync(file.uri,{mimeType:file.mimeType,dialogTitle:'Dosyayı paylaş veya kaydet'});
    }catch{setNotice('Paylaşım açılamadı.');}finally{setBusy(false);}
  };
  if(!mode)return <SafeAreaView style={s.safe}><StatusBar barStyle="light-content"/><ScrollView contentContainerStyle={[s.content,s.welcome]}>
    <Text style={s.brand}>◈ AllSave</Text>
    <Text style={s.heading}>Nasıl kullanacaksın?</Text>
    <Text style={s.sub}>İhtiyacına uygun modu seç. İstediğin zaman değiştirebilirsin.</Text>
    <Pressable accessibilityRole="button" accessibilityLabel="Standart kullanıcı" onPress={()=>setMode('standard')} style={({pressed})=>[s.modeCard,pressed&&s.pressed]}>
      <Text style={s.modeIcon}>↓</Text><Text style={s.modeTitle}>Standart kullanıcı</Text>
      <Text style={s.body}>Gönderi bağlantıları, medya dosyaları ve kolay paylaşım.</Text>
      <Text style={s.modeAction}>Standart moda geç  →</Text>
    </Pressable>
    <Pressable accessibilityRole="button" accessibilityLabel="İçerik üretici" onPress={()=>setMode('creator')} style={({pressed})=>[s.modeCard,s.creatorCard,pressed&&s.pressed]}>
      <Text style={s.modeIcon}>✦</Text><Text style={s.modeTitle}>İçerik üretici</Text>
      <Text style={s.body}>Standart araçlar, CR ve açıklama kopyalama, gelişmiş video ve ses araçları.</Text>
      <Text style={s.muted}>Geliştirme süresince ücretsiz erişim</Text>
      <Text style={s.modeAction}>İçerik üretici moduna geç  →</Text>
    </Pressable>
    <Text style={s.footer}>Instagram · TikTok · X · Facebook</Text>
  </ScrollView></SafeAreaView>;
  return <SafeAreaView style={s.safe}><StatusBar barStyle="light-content"/><KeyboardAvoidingView style={s.flex} behavior={Platform.OS==='ios'?'padding':undefined}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.content}>
    <View style={s.top}><Text style={s.brand}>◈ AllSave</Text><Button secondary disabled={busy} label="Mod değiştir" onPress={()=>{setMode(null);setCaption('');setManual('');setNotice('');}}/></View>
    <Text style={s.heading}>{mode==='creator'?'İçerik üretici':'Standart'}</Text>
    <Text style={s.sub}>{mode==='creator'?'Medya ve üretim araçların tek yerde.':'Bağlantılarını ve medya dosyalarını yönet.'}</Text>
    {mode==='creator'&&<View style={s.panel}>
      <Text style={s.section}>Üretici araçları</Text>
      <Text style={s.muted}>Geliştirme planı · Henüz kullanıma açık değil</Text>
      {[
        ['CC','Otomatik altyazı','Dil seçimi, metin düzenleme, akıllı konum ve altyazılı MP4.'],
        ['♫','Sadece ses','MP3, M4A ve WAV olarak dışa aktarma.'],
        ['✂','Video ve ses kırpma','İhtiyacın olan bölümü seç ve dışa aktar.'],
        ['▧','Kapak fotoğrafı','Gönderinin kapak görselini kaydet.'],
        ['↗','Edit programına aktar','Medya dosyasını düzenleme uygulamalarına paylaş.']
      ].map(([symbol,title,description])=><View key={title} style={s.toolRow}>
        <View style={s.toolIcon}><Text style={s.body}>{symbol}</Text></View>
        <View style={s.flex}><Text style={s.toolTitle}>{title}</Text><Text style={s.muted}>{description}</Text></View>
        <Text style={s.pending}>Planlandı</Text>
      </View>)}
    </View>}
    <View style={s.panel}>
      <View style={s.linkRow}>
        <TextInput accessibilityLabel="Gönderi linki" style={[s.input,s.flex]} placeholder="Gönderi linki" placeholderTextColor="#8e929d" value={link} onChangeText={changeLink} autoCapitalize="none" autoCorrect={false} keyboardType="url" clearButtonMode="while-editing"/>
        {Clipboard.isPasteButtonAvailable&&<Clipboard.ClipboardPasteButton acceptedContentTypes={['plain-text','url']} onPress={e=>{if(e.type==='text')changeLink(e.text);}} displayMode="iconOnly" cornerStyle="medium" backgroundColor="#343640" foregroundColor="#ffffff" style={{width:52,height:48}}/>}
      </View>
      {!!link.trim()&&<Text style={post?s.success:s.muted}>{post?'✓ '+post.platform:'Desteklenen tekil gönderi bağlantısını gir.'}</Text>}
      {post&&<>
        {mode==='creator'&&<>
          {!post.username&&<TextInput style={s.input} accessibilityLabel="Kullanıcı adı" placeholder="@kullanıcı adı (isteğe bağlı)" placeholderTextColor="#8e929d" value={manual} onChangeText={setManual} autoCapitalize="none" autoCorrect={false}/>}
          <TextInput style={[s.input,s.caption]} multiline placeholder="Açıklama (isteğe bağlı)" placeholderTextColor="#8e929d" value={caption} onChangeText={setCaption} accessibilityLabel="Açıklama"/>
          {!!cr&&<Text selectable style={s.body}>{cr}</Text>}
          <View style={s.row}><Button secondary label="CR kopyala" disabled={!cr} onPress={()=>copy(cr)}/><Button secondary label="@user kopyala" disabled={!cr} onPress={()=>copy('@'+name)}/></View>
          <View style={s.row}><Button secondary label="Açıklamayı kopyala" disabled={!caption.trim()} onPress={()=>copy(caption)}/><Button secondary label="Açıklama + CR" disabled={!caption.trim()||!cr} onPress={()=>copy(caption+'\n\n'+cr)}/></View>
        </>}
        <Button label="Orijinal gönderiyi aç" onPress={()=>Linking.openURL(post.url).catch(()=>Alert.alert('Bağlantı açılamadı'))}/>
        <Text style={s.muted}>Platformdan medya indirme bu ön sürümde bağlı değil.</Text>
      </>}
    </View>
    <View style={s.panel}>
      <Text style={s.section}>Medya dosyaları</Text>
      <Button label={busy?'İşleniyor…':'Dosyaları içe aktar'} disabled={busy} onPress={pick}/>
      {files.map((file,i)=><View key={file.uri+i} style={s.fileRow}>
        {file.mimeType?.startsWith('image/')?<Image source={{uri:file.uri}} style={s.thumb}/>:<View style={s.thumb}><Text style={s.body}>▶</Text></View>}
        <View style={s.flex}><Text numberOfLines={1} style={s.body}>{file.name}</Text>{typeof file.size==='number'&&<Text style={s.muted}>{(file.size/1048576).toFixed(2)} MB</Text>}</View>
        <Button secondary label="Paylaş" disabled={busy} onPress={()=>share(file)}/>
      </View>)}
      {files.length>0&&<Button secondary label="Listeyi temizle" disabled={busy} onPress={()=>setFiles([])}/>}
      {!!notice&&<Text accessibilityLiveRegion="polite" style={s.muted}>{notice}</Text>}
    </View>
    <Text style={s.footer}>Pano yalnızca sen yapıştırdığında kullanılır. Yalnızca kullanım hakkına sahip olduğun medyaları işle.</Text>
  </ScrollView></KeyboardAvoidingView></SafeAreaView>;
}
export default function App(){return <SafeAreaProvider><Home/></SafeAreaProvider>;}
const s=StyleSheet.create({
  welcome:{flexGrow:1,justifyContent:'center',gap:20},modeCard:{padding:20,borderRadius:20,backgroundColor:'#191b21',borderWidth:1,borderColor:'#30333c',gap:10},creatorCard:{borderColor:'#7864e4',backgroundColor:'#211e31'},modeIcon:{color:'#b6a7ff',fontSize:30,fontWeight:'800'},modeTitle:{color:'#fff',fontSize:23,fontWeight:'800'},modeAction:{color:'#c4b8ff',fontSize:14,fontWeight:'700',marginTop:5},toolRow:{flexDirection:'row',alignItems:'center',gap:10,paddingVertical:10,borderTopWidth:1,borderColor:'#30333c'},toolIcon:{width:36,height:36,borderRadius:8,backgroundColor:'#30333c',alignItems:'center',justifyContent:'center'},toolTitle:{color:'#fff',fontSize:14,fontWeight:'700'},pending:{color:'#a1a6b1',fontSize:10},
  safe:{flex:1,backgroundColor:'#111216'},flex:{flex:1},content:{padding:18,gap:16,paddingBottom:36},top:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',marginBottom:14},brand:{color:'#fff',fontWeight:'800',fontSize:22},heading:{fontSize:34,letterSpacing:-1.2,color:'#fff',fontWeight:'800'},sub:{fontSize:15,color:'#a1a6b1',marginTop:-10},panel:{borderRadius:16,backgroundColor:'#191b21',borderWidth:1,borderColor:'#30333c',padding:14,gap:10},linkRow:{flexDirection:'row',gap:8,alignItems:'center'},input:{backgroundColor:'#111216',borderWidth:1,borderColor:'#30333c',color:'#fff',borderRadius:10,minHeight:48,padding:12,fontSize:15},caption:{minHeight:76,textAlignVertical:'top'},button:{minHeight:44,backgroundColor:'#7864e4',borderRadius:10,justifyContent:'center',alignItems:'center',paddingHorizontal:12,paddingVertical:10},secondary:{backgroundColor:'#30333c'},disabled:{opacity:.4},pressed:{opacity:.75},buttonText:{color:'#fff',fontWeight:'700',fontSize:13,textAlign:'center'},row:{flexDirection:'row',flexWrap:'wrap',gap:8},body:{color:'#f3f4f7',fontSize:14},muted:{color:'#a1a6b1',fontSize:12},success:{color:'#85d7af',fontSize:13},section:{color:'#fff',fontWeight:'700',fontSize:17},fileRow:{flexDirection:'row',gap:10,alignItems:'center'},thumb:{width:48,height:48,borderRadius:8,backgroundColor:'#111216',justifyContent:'center',alignItems:'center'},footer:{color:'#a1a6b1',fontSize:11,textAlign:'center'}
});
