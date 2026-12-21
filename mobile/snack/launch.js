// Build an unsaved, commit-pinned device preview. No device IDs or session keys.
const dependencies=[
  'react-native-safe-area-context','expo-clipboard','expo-document-picker','expo-sharing',
  'expo-image-picker','expo-video','expo-image-manipulator',
];
function previewUrl(commit){
  if(!/^[a-f0-9]{40}$/.test(commit))throw Error('Pass the full Git commit SHA.');
  const base='https://raw.githubusercontent.com/mexo79/allsave/'+commit+'/mobile/';
  const files={};
  for(const file of ['App.js','download.js','links.js','media.js','storage.js']){
    files[file]={type:'CODE',url:base+(file==='storage.js'?'snack/':'')+file};
  }
  const params={
    name:'AllSave '+require('../app.json').expo.version,platform:'mydevice',
    preview:'true',sdkVersion:'58.0.0',dependencies:dependencies.join(','),files:JSON.stringify(files),
  };
  return 'https://snack.expo.dev/?'+Object.entries(params)
    .map(([key,value])=>key+'='+encodeURIComponent(value)).join('&');
}
if(require.main===module)console.log(previewUrl(process.argv[2]));
module.exports={previewUrl};
