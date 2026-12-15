# AllSave iOS — 0.1.0 prototype

This is a React Native / Expo native app starter, not a web wrapper.
On Windows install Node.js LTS. From the repository root run:
```powershell
powershell -ExecutionPolicy Bypass -File .\start-ios.ps1
```
The script creates an SDK 58 blank Expo project in the ignored mobile-dev folder, installs SDK-compatible libraries and starts Metro on the local network. Install matching Expo Go on iPhone, use same Wi-Fi, sign into Expo account if required by current Expo Go, and scan QR. If SDK compatibility or local network access fails, follow official Expo device documentation. Source edits belong in mobile/App.js; relaunch script to copy changes. No Apple credentials are required in this repository.

Supported social platforms for the iOS project: Instagram, TikTok, X / Twitter and Facebook. YouTube links are not accepted. Any future mobile backend must enforce this same allowlist. The existing desktop web prototype is unchanged.

## Usage modes
On launch choose Standard or Creator. Both are currently free; switch modes using the header button. Creator includes the Standard tools and a clearly marked roadmap for subtitles, audio extraction, trimming, covers and editor handoff. These advanced tools are not implemented yet. No billing, subscription, paywall or entitlement checks have been added. Mode selection is session-only; no account is required. Username-based output naming is not planned.

Current functionality: native paste control (never polls clipboard), URL validation and platform detection, CR and caption copying (username from supported link or manually entered), local image/video import and system share/save sheet. Local imported files are temporary; no persistent download history. No backend network calls except opening the original URL by user action. No social media download, incoming share extension or App Store binary yet. TestFlight/EAS configuration is a starting point; bundle identifier is provisional and must be registered/changed if unavailable. Do not submit as a completed downloader. Implement authorized platform media sources, privacy policy, incoming share extension, signing and physical-device testing before submitting. Apple App Review 5.2.3 requires explicit authorization from third-party media sources. Do not expose the existing loopback-only web server publicly.

References:
- https://docs.expo.dev/tutorial/eas/ios-development-build-for-devices/
- https://docs.expo.dev/versions/latest/sdk/clipboard/
- https://developer.apple.com/app-store/review/guidelines/
