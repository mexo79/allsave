# AllSave iOS — 0.2.0 prototype

This is a React Native / Expo native app starter, not a web wrapper.
On Windows install Node.js LTS. From the repository root run:
```powershell
powershell -ExecutionPolicy Bypass -File .\start-ios.ps1
```
The script creates an SDK 58 blank Expo project in the ignored mobile-dev folder, installs SDK-compatible libraries and starts Metro on the local network. Install matching Expo Go on iPhone, use same Wi-Fi, sign into Expo account if required by current Expo Go, and scan QR. If SDK compatibility or local network access fails, follow official Expo device documentation. Edit the JavaScript files in mobile/ and relaunch the script to copy changes. No Apple credentials are required in this repository.

Supported social platforms for the iOS project: Instagram, TikTok, X / Twitter and Facebook. YouTube links are not accepted. Any future mobile backend must enforce this same allowlist. The existing desktop web prototype is unchanged.

## Usage modes
The app opens in Standard mode. Switch directly to Creator to copy CR, username and caption. The current draft survives mode changes within the same session and resets when the link changes. File selection adds items to the temporary list. Removing an item or clearing the list can be undone until the next list change. Choose Fotoğraflar for the system library picker or Dosyalar for the document picker. Only one preview is active at a time. In Creator, pause a video, add a JPEG cover to the list and use Paylaş to share or save it. The player can select the nearest decodable frame. Matching asset IDs or URIs are skipped. Different files with identical names are retained. OS photo access can be required for original videos. If access is declined you can use the file picker.

Physical-device acceptance checks before release

- Check native paste from each supported platform. Confirm there is no clipboard read on launch, foreground or mode switch.
- Try a long caption and a corrected handle. Copy the caption with credit twice and check that the last line is not duplicated.
- Import an image and a vertical video. Verify preview, JPEG cover, share, remove, undo, and light and dark themes. Try denied photo access.
- Test on a physical iPhone with an SDK-compatible Expo environment and again in a signed build. Node tests only validate pure helpers and browser scripts. Username-based output naming is not planned.

Current functionality: native paste control (never polls clipboard), URL validation and platform detection, CR and caption copying (editable username from supported link or manually entered), local image/video import and system share/save sheet. Local imported files are temporary; no persistent download history. No backend network calls except opening or sharing the original URL by user action. No video trimming, audio export, social media download, incoming share extension or App Store binary yet. TestFlight/EAS configuration is a starting point; bundle identifier is provisional and must be registered/changed if unavailable. Do not submit as a completed downloader. Implement authorized platform media sources, privacy policy, incoming share extension, signing and physical-device testing before submitting. Apple App Review 5.2.3 requires explicit authorization from third-party media sources. Do not expose the existing loopback-only web server publicly.

References:
- https://docs.expo.dev/tutorial/eas/ios-development-build-for-devices/
- https://docs.expo.dev/versions/latest/sdk/clipboard/
- https://developer.apple.com/app-store/review/guidelines/
