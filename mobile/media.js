// Preserve selection order. Only collapse identical URIs or matching library IDs,
// never assume two different files with the same name and size are duplicates.
function mergeMedia(current,assets) {
  const files=[], seen=new Set(current.map(item=>item.uri));
  const ids=new Set(current.map(item=>item.assetId).filter(Boolean));
  let duplicates=0,invalid=0;
  for(const f of assets||[]){
    const uri=f?.uri;
    const size=f?.fileSize??f?.size;
    const name=f?.fileName||f?.name||uri?.split('/').pop()||'Medya';
    const kind=f?.type==='image'||f?.type==='video'?f.type:
      f?.mimeType?.startsWith('video/')?'video':f?.mimeType?.startsWith('image/')?'image':
      /\.(mp4|mov|m4v|mkv|webm|avi)$/i.test(name)?'video':
      /\.(jpe?g|png|heic|heif|webp|gif|avif|bmp|tiff?)$/i.test(name)?'image':null;
    if(!uri||!kind||size===0){invalid++;continue}
    if(seen.has(uri)||(f.assetId&&ids.has(f.assetId))){duplicates++;continue}
    seen.add(uri);
    if(f.assetId)ids.add(f.assetId);
    files.push({uri,kind,name,size,mimeType:f.mimeType||undefined,assetId:f.assetId||null});
  }
  return {files:files.concat(current),added:files.length,duplicates,invalid};
}
module.exports={mergeMedia};
