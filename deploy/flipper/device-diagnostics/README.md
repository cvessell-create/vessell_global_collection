# Vessell Device Diag: standalone Flipper C application

This application executes on the Flipper itself, without Python, a Mac worker
or an API token. It displays its own model, firmware version/commit, firmware
API, BLE radio liveness, combined advertising/connection activity, GATT/GAP
support and BLE stack version. LEFT/RIGHT change pages, OK refreshes and BACK
exits. It does not scan, pair, initiate connections, change profiles, transmit,
read pairing keys or diagnose other devices.

The combined active flag does not distinguish advertising from a connection.
Displayed values are device-reported observations, not firmware attestation,
vulnerability findings or a guarantee of security. No report is auto-released.
Device UID, name, BLE MAC and raw device information are not displayed or saved.
Refresh/start/stop messages go to the firmware log with firmware/Boolean status,
not identifiers. No files are written by this application.

## Build and install

Use the isolated build environment with `requirements-build.txt` and official
uFBT. Select firmware SDK 1.5.1 before building:

```sh
export UFBT_HOME=/absolute/private/sdk-state
/absolute/build-env/bin/ufbt update --branch=1.5.1
/absolute/build-env/bin/ufbt
```

Run from this directory. The output is `dist/vessell_device_diag.fap`,
target 7 / API 88.2. Installation is a separately owner-requested SD-card copy
to `/ext/apps/Tools/vessell_device_diag.fap`, not firmware flashing.
Launch from Apps -> Tools -> Vessell Device Diag; it continues without the Mac.
USB upload/readback and loader state can verify installation/running status,
but visible pages and human button behavior also need on-device checking.

Portable field tests:

```sh
cc -std=c99 -Wall -Wextra -Werror -pedantic test_diag_fields.c -o /tmp/vf-diag-test
/tmp/vf-diag-test
```

## Separate licensing and source record

Original C app and field tests in this directory are GPL-3.0-or-later,
copyright Christopher R. Vessell, as marked in their file headers. This is a
standalone firmware-SDK-linked application, not part of the Apache Python
package. No upstream C implementation has been copied into the repository.
The remaining framework keeps its existing license. Preserve these notices
and the SDK's GPLv3 terms when distributing the app.

Primary Flipper sources opened at revision
`9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a`:

- [Device-info fields](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/targets/f7/furi_hal/furi_hal_info.c)
- [Own BLE state API](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/targets/furi_hal_include/furi_hal_bt.h)
- [Launcher command](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/applications/services/loader/loader_cli.c)
- [Firmware GPLv3 license](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/LICENSE)

SEARCH RECORD: own-device info/BLE/loader/license / GitHub contents API and
matching installed SDK headers / pinned revision and SDK 1.5.1 / four primary
sources / no limit hit / opened: yes / SOURCE-ESTABLISHED for API contracts /
not checked: firmware authenticity, remote-device access or Bluetooth pairing.
