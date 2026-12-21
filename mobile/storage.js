// Metro resolves the SDK packages installed by start-ios.ps1 on first use.
function getStorage(){
  const {File,Paths}=require('expo-file-system');
  return {File,Paths};
}

function getPhotos(){
  const library=require('expo-media-library');
  return {
    requestAccess:()=>library.requestPermissionsAsync(true),
    save:uri=>library.Asset.create(uri),
  };
}

module.exports={getStorage,getPhotos};
