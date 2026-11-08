# Read-only Flipper bridge

For code that runs directly on the Flipper, use the separate
[standalone C device diagnostic app](../deploy/flipper/device-diagnostics/README.md).
It inspects the Flipper's own firmware/BLE state without a Mac-side bridge.
For the separate upstream tool installations, see the
[catalog build/install record](flipper-catalog-apps.md).

For separately reviewed human game controls, see the
[native test-slice sandbox](flipper-sandbox.md). It is independent of this
read-only device-information command and does not control the live campaign.

The original Python bridge uses Flipper Zero's USB CLI on macOS and Linux.
It sends only a blank line and `device_info`; it does not expose arbitrary
commands, read saved credentials/files, transmit radio signals, flash firmware
or upload evidence to GitHub. Linux discovery uses `/dev/serial/by-id/*Flipper*`;
macOS uses `/dev/cu.usbmodemflip_*`. Multiple devices require `--port`.
Close qFlipper/serial terminals first; device ownership remains an operator
assumption, not cryptographic identity verification.

Install the existing `ambient` extra for the specialist task/client:

```sh
python -m pip install ".[ambient]"
python -m vessell.flipper_bridge --output outputs/flipper/observation-001.json
```

To submit to your already-running local [specialist API](specialist-agent.md),
set its existing `VESSELL_AMBIENT_INGEST_TOKEN` privately in your shell, then:

```sh
python -m vessell.flipper_bridge \
  --output outputs/flipper/observation-002.json \
  --submit --api-url http://127.0.0.1:8000
```

`vessell-flipper` is the equivalent installed entry point. The bridge does not
start a server or create credentials. Only loopback API origins are accepted;
the client rejects redirects. Tokens never enter the evidence file.
Selected output paths must be new regular-file destinations without traversal
or symlink components. Writes use the shared atomic output helper, whose
temporary files have owner-only permissions on POSIX.

The bounded CLI response contains identifiers in memory, but saved/submitted
evidence retains only model, firmware version/commit/dirty flag/build date/target
and firmware API version. Device name, UID, USB path, radio identities and raw
transcript are omitted. Review even these fields before sharing; `outputs/` is
git-ignored. `fields_sha256` hashes canonical filtered fields, not the original
transcript, and proves neither device authenticity nor firmware integrity.

The JSON contains the observation and a valid `SpecialistTask`. Submission
saves this evidence before attempting HTTP and records the accepted job ID
after a successful response. If submission fails, the saved `pending` state
means unconfirmed, not accepted; an HTTP timeout may have occurred after server
acceptance. Do not recapture to retry an uncertain submission: reuse the exact
saved `task` with `SpecialistClient.submit` to preserve its replay identity.
If receipt persistence fails after acceptance, the command also exits nonzero.
This CLI does not poll, approve or release reports. The existing human
source/preview-bound inquiry and separate release decision still apply.
Device-reported values enter as working hypotheses, not attestation or a
vulnerability finding.

## Protocol sources and license boundary

Sources consulted at Flipper revision
`9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a`:

- [CLI command registration and key/value formatting](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/applications/services/cli/cli_main_commands.c)
- [Device-info fields](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/targets/f7/furi_hal/furi_hal_info.c)
- [USB CLI prompt and serial settings](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/scripts/flipper/storage.py)
- [Upstream GPLv3 license](https://github.com/flipperdevices/flipperzero-firmware/blob/9981d9d4aa5ec7b14bb46cf15763dd293a7dec6a/LICENSE)

No Flipper source was copied, vendored or linked into this Apache-licensed
package. The bridge is an independently written protocol client; importing or
modifying upstream firmware is a separate license-reviewed task.

SEARCH RECORD: exact CLI/device-info/storage/license paths / GitHub CLI contents
API / pinned revision above / 4 primary files / no limit hit / primary sources
opened: yes / SOURCE-ESTABLISHED for the described protocol and license text /
not checked: firmware authenticity, all firmware forks, Windows compatibility,
radio behavior, legal permission for any downstream hardware action.
