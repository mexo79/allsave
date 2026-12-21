$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'Install Node.js LTS from https://nodejs.org/en/download then reopen the terminal.'
}
$target = Join-Path $PSScriptRoot 'mobile-dev'
if (-not (Test-Path (Join-Path $target 'package.json'))) {
    & npx.cmd --yes create-expo-app@latest mobile-dev --template blank@58 --yes
    if ($LASTEXITCODE -ne 0) { throw 'Expo project creation failed.' }
}
Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'mobile') -Filter '*.js' -File | Copy-Item -Destination $target -Force
Copy-Item (Join-Path $PSScriptRoot 'mobile\app.json') (Join-Path $target 'app.json') -Force
Copy-Item (Join-Path $PSScriptRoot 'mobile\eas.json') (Join-Path $target 'eas.json') -Force
Set-Location $target
& npx.cmd expo install expo-clipboard expo-file-system expo-media-library expo-document-picker expo-sharing expo-image-picker expo-video expo-image-manipulator expo-system-ui react-native-safe-area-context
if ($LASTEXITCODE -ne 0) { throw 'Expo dependency installation failed.' }
& npx.cmd expo start --lan
