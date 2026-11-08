# Flipper catalog app builds and installation

Owner requested pinned-source builds and installation of ten apps described in
a supplied video transcript. The transcript's download rankings were not
verified. Catalog records were checked at
`flipperdevices/flipper-application-catalog` revision
`5f41ab901e3d300a9925829e4cf5fc3b9b820cb7`.

## Measured installation

Nine apps compiled with the official firmware 1.5.1 SDK (target 7, API 88.2)
and were uploaded to the connected Flipper SD card. Every installed file was
read back and compared byte-for-byte with its local build. No app was launched,
no firmware was flashed and no existing differing app was overwritten.

| App | Flipper menu folder | Result |
| --- | --- | --- |
| Barcode App | Tools | Installed, byte-verified |
| Weather Station | Sub-GHz | Installed, byte-verified |
| Radio Scanner | Sub-GHz | Installed, byte-verified |
| IR Scope | Infrared | Installed, byte-verified |
| Key Copier | Tools | Installed, byte-verified |
| Spectrum Analyzer | Sub-GHz | Installed, byte-verified |
| BT Trigger | Bluetooth | Installed, byte-verified |
| ESP32 Wi-Fi Marauder | GPIO | Installed, byte-verified; required dev board not supplied |
| RFID Detector | Tools | Installed, byte-verified |
| Cross Remote (`xremote`) | Infrared | Held: license grant not found in pinned snapshot |

Installation/build success does not verify each app's interactive behavior,
radio performance, safety or security. No pairing, key measurement, transmission,
Wi-Fi capture, deauthentication or password cracking was performed. Running those
operations requires separate target/action scope. The Marauder companion requires
a connected board already running Marauder firmware; installation alone does not
provide Wi-Fi hardware or flash a board.

## Preserved local sources and receipts

Sources, original license files, build logs, binaries and JSON receipts remain
under ignored `outputs/flipper/catalog-build/`, not vendored into the Apache
Python package. `build-results.json` identifies builds and SHA-256 hashes;
`install-results.json` adds destinations, readback hashes and launch status.
Each source checkout retains its exact detached upstream revision:

- `xMasterX/all-the-plugins`: `1066d17ad1e8fbf75cea5c6612d79ba539ec8a33`
  (barcode, IR scope, spectrum analyzer, BT Trigger); root GPLv3 text,
  barcode subdirectory MIT notice retained.
- `flipperdevices/flipperzero-good-faps`: weather at
  `e1311a6da20491b20c32bfc7c00c6b6da5c7a9a7`, detector at
  `b791dea234f855155027bb46215dc60f3ddeb243`; GPLv3 text retained.
- `RocketGod-git/Flipper-Zero-Radio-Scanner`:
  `238513c477789caf43e361424fbf1b8768986637`; GPLv3 text retained.
- `zinongli/KeyCopier`: `ec2c7b46b8be8e1e667055421c543f1380b32d9a`;
  MIT notice retained.
- `0xchocolate/flipperzero-wifi-marauder`:
  `5dc2fd6828a0ceede3145ca434e1d6c36747a723`; GPLv3 text retained.
- `leedave/flipper-zero-cross-remote`:
  `23891c88482d6fd7225d6d3b8d927d418401a302`; retained for inspection only,
  no LICENSE/COPYING grant or licensing text found in the searched snapshot.

Do not distribute these sources or SDK-linked binaries under the framework's
Apache license. Preserve applicable upstream terms and corresponding sources.
Generated-code Aikido full-scan permission was denied earlier in this session;
no security-scan clearance is claimed for these builds.

SEARCH RECORD: ten exact app names/manifests / GitHub contents and complete
catalog tree APIs, pinned local source/license reads / catalog revision above /
ten matched app manifests and seven source checkouts / catalog tree not
truncated; bounded reads / primary sources opened: yes /
SOURCE-ESTABLISHED for catalog mapping and inspected build inputs /
not checked: popularity rankings, all dependencies' file-specific licenses,
on-device app operation, Cross Remote license outside the pinned snapshot.
