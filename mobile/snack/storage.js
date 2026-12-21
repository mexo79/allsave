// Expo Go / iOS SDK 58. Snack loads this file as storage.js. Keep its
// startup graph free of the optional storage packages used by Metro.
// The Expo modules registry is populated by the running Expo Go host.
let sequence=0;
function getStorage(){
  const fs=globalThis.expo?.modules?.FileSystem;
  if(!fs?.FileSystemFile||!fs.cacheDirectory||!fs.downloadFileAsync||
     !fs.cancelDownloadAsync||!fs.addListener)return null;

  function File(folder,name){
    const uri=name===undefined?folder:folder.replace(/\/+$/,'')+'/'+name;
    const file=new fs.FileSystemFile(uri);
    file.validatePath?.();
    return file;
  }

  File.downloadFileAsync=async(url,dest,{headers,signal,onProgress})=>{
    if(signal.aborted)throw Error('Cancelled');
    // The host uses the same string to route progress events and cancellation.
    const id='allsave-'+Date.now()+'-'+(++sequence);
    const cancel=()=>fs.cancelDownloadAsync(id);
    const subscription=fs.addListener('downloadProgress',event=>{
      if(event.uuid===id&&!signal.aborted)onProgress(event.data);
    });
    try{
      signal.addEventListener('abort',cancel);
      await fs.downloadFileAsync(url,dest,{headers},id);
      return dest;
    }finally{
      signal.removeEventListener('abort',cancel);
      subscription.remove();
    }
  };
  return {File,Paths:{cache:fs.cacheDirectory}};
}

function getPhotos(){
  const photos=globalThis.expo?.modules?.ExpoMediaLibrary;
  if(!photos?.requestPermissionsAsync||!photos.saveToLibraryAsync)return null;
  return {
    requestAccess:()=>photos.requestPermissionsAsync(true),
    save:uri=>photos.saveToLibraryAsync(uri),
  };
}

module.exports={getStorage,getPhotos};
