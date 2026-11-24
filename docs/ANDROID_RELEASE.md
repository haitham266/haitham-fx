# Android release and updates

Version 1.1.1 uses account sign-in, encrypted device sessions and three main pages: recommendations, statistics and account. The production HTTPS server is built in; an advanced login fallback can change it. No shared server administration key is bundled.

Build Android with Java 17 and Android SDK 35. Minimum supported device is Android 8.0 (API 26).

## Signing

The long-lived signing keystore is backed up privately in the owner's Drive folder, not in this repository. Its alias and password are stored in the vault entry "Trader Intelligence Android signing key 2026". The store and key share that password. Preserve this key for all future upgrades.

To sign a debug build, set TI_DEBUG_KEYSTORE_FILE, TI_KEYSTORE_FILE, TI_KEYSTORE_PASSWORD, TI_KEY_PASSWORD and TI_KEY_ALIAS in the build environment, then run ./gradlew assembleDebug. Do not store passwords in source or shell history.

The previous 1.0.0 APK used a lost debug key. Uninstall that APK once before installing 1.1.1. Subsequent versions signed with the backed-up key can update in place.

## In-app updates

The app checks the public GET /api/app/version endpoint on resume, including before login when a server URL is saved. Version code 0 skips update prompts. An administrator publishes release metadata with PUT /api/app/version. Set version_code, version_name, apk_url, sha256 and min_supported_code from the actual release asset.

APK delivery needs a public HTTPS binary URL, not a private GitHub login page. Before offering Android's installer, the app checks SHA-256, package ID, version code and the current signing certificate. Android always requires user confirmation and may require one-time approval to install from this app. This is not a silent update. The installer flow still needs device acceptance testing; native component rendering is tested with Robolectric.

## Deployment

Deploy the backend from the same branch. Configure its administrator bootstrap securely before opening registration. Production accounts require HTTPS. The built-in server is https://trader-intelligence.onrender.com/ . No market-data credentials or sample recommendations are bundled.
