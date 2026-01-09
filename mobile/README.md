# Mobile (Android) BMS Dashboard

This folder contains a lightweight native Android app (Kotlin + Compose) that mirrors the desktop BMS dashboard.

## What it does
- Scan BLE devices (name filter optional)
- Track multiple BMS devices concurrently (up to the max connections setting)
- Poll basic, cell, and model frames
- Show pack voltage/current/SOC/power/ETA/temps and cell voltages
- History charts for voltage/current/SOC/temp
- Alert thresholds (per battery or apply to all)
- Settings for scan duration, poll interval, and max connections

## Build APK
1. Install Android Studio (or Android SDK + Gradle).
2. Open `mobile` as a project and let Gradle sync.
3. Connect an Android device with USB debugging enabled.
4. Press Run, or build an APK:
   - In Android Studio: Build > Build Bundle(s) / APK(s) > Build APK(s)
   - CLI (if Gradle is installed): `gradle assembleDebug`
5. The APK will be at `mobile/app/build/outputs/apk/debug/app-debug.apk`.

## Permissions
The app needs Bluetooth permissions. On Android 12+, grant "Nearby devices". On Android 11 and below, grant Location.

## Customizing
If your BMS uses different characteristic UUIDs or polling frames, edit:
- `mobile/app/src/main/java/com/bms/mobile/ble/BmsProtocol.kt`
