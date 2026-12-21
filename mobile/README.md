# AllSave iOS — 0.3.2 prototype

This is a React Native / Expo native app starter, not a web wrapper.
On Windows install Node.js LTS. From the repository root run:
```powershell
powershell -ExecutionPolicy Bypass -File .\start-ios.ps1
```
The script creates an SDK 58 blank Expo project in the ignored mobile-dev folder, installs SDK-compatible libraries and starts Metro on the local network. Install matching Expo Go on iPhone, use same Wi-Fi, sign into Expo account if required by current Expo Go, and scan QR. If SDK compatibility or local network access fails, follow official Expo device documentation. Edit the JavaScript files in mobile/ and relaunch the script to copy changes. No Apple credentials are required in this repository.

Supported social platforms for the iOS project: Instagram, TikTok, X / Twitter and Facebook. YouTube links are not accepted. Any future mobile backend must enforce this same allowlist. The existing desktop web prototype is unchanged.

## Expo Go preview on iPhone

For a revision already on GitHub, run `node mobile/snack/launch.js <full-commit-sha>` and open the printed URL. Keep the My Device tab open and scan its QR code with the iPhone camera. Use a new tab and code for each revision.

The SDK 58 Snack preview maps `storage.js` to `mobile/snack/storage.js`. Snack failed to resolve the file system package at launch on iPhone, even with the dependency listed. The preview now uses the Expo Go host's native file and photo modules on demand. Check this adapter again when updating the Expo SDK. The regular Metro project uses the installed SDK packages in `mobile/storage.js`. Neither path requests photo access on startup.

## Device downloads

Tap **İndir** to fetch a permitted post. The phone reads the original platform page, then downloads supported photo or video files from the platform's media hosts. No PC address or third-party downloader is needed. For TikTok the parser looks for an explicit download address, or the images of a photo post. Instagram requires data for the exact post. X and Facebook require a matching public page with a direct media URL. Private posts, unavailable files, sign-in pages, JavaScript-only pages and some short links will not work. The app does not sign in to social networks.

For a TikTok video, a failed native transfer can retry a second explicit download URL from the same post or request small byte ranges from the original media URL. HTTP access denials and rate limits stop the transfer. Partial downloads are removed. Errors distinguish page access, transfer, verification and local storage. Neither media URLs nor raw native errors are displayed.

Each request is limited to 30 files and 200 MiB in total. The app checks the downloaded file header before adding it to the temporary list. To keep a file, tap **Fotoğraflar’a kaydet** to grant add-only access, or use **Dosyalar’a kaydet veya paylaş**. The Photos permission is requested only after choosing to save. Existing files can still be imported separately.

## Usage modes
The app opens in Standard mode. Switch directly to Creator to copy CR, username and caption. The current draft survives mode changes within the same session and resets when the link changes. File selection adds items to the temporary list. Removing an item or clearing the list can be undone until the next list change. Choose Fotoğraflar for the system library picker or Dosyalar for the document picker. Only one preview is active at a time. In Creator, pause a video, add a JPEG cover to the list and use Paylaş to share or save it. The player can select the nearest decodable frame. Matching asset IDs or URIs are skipped. Different files with identical names are retained. OS photo access can be required for original videos. If access is declined you can use the file picker.

Physical-device acceptance checks before release

- With a post you own, check a supported short link, download progress, cancellation, the actual video or image, add-only Photos permission, denied access and the save sheet. Check the platform's own save menu if no downloadable attachment is returned.
- Check native paste from each supported platform. Confirm there is no clipboard read on launch, foreground or mode switch.
- Try a long caption and a corrected handle. Copy the caption with credit twice and check that the last line is not duplicated.
- Import an image and a vertical video. Verify preview, JPEG cover, share, remove, undo, and light and dark themes. Try denied photo access.
- Test on a physical iPhone with an SDK-compatible Expo environment and again in a signed build. Node tests cover parsing, browser scripts and simulated native transfers. Verify real device module availability, cancellation and saving on an iPhone. Username-based output naming is not planned.

Current functionality: native paste control (never polls clipboard), URL validation and platform detection, CR and caption copying (editable username from supported link or manually entered), local image/video import and system share/save sheet. Local imported files are temporary; no persistent download history. The storage list is local and temporary. No video trimming, audio export, incoming share extension or App Store binary yet. TestFlight/EAS configuration is a starting point; bundle identifier is provisional and must be registered/changed if unavailable. Do not submit as a completed downloader. Confirm source permissions and complete the privacy policy, incoming share extension, signing and physical-device testing before submitting. Apple App Review 5.2.3 requires explicit authorization from third-party media sources. Do not expose the existing loopback-only web server publicly.

References:
- https://docs.expo.dev/tutorial/eas/ios-development-build-for-devices/
- https://docs.expo.dev/versions/latest/sdk/clipboard/
- https://developer.apple.com/app-store/review/guidelines/
