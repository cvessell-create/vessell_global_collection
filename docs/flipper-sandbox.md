# Human-controlled Flipper learning sandbox

The [device-info bridge](flipper-bridge.md) remains read-only. This separate
development adapter connects the two owner-selected repositories through local
USB and a subprocess protocol:

```text
Human short button presses -> reviewed Flipper CLI companion
  -> Mac sandbox adapter -> existing Hail native test-slice worker
  -> bounded state + fixed lesson codes -> Flipper display
  -> private action history + replay + specialist task export
```

This uses Hail's actual `homebrew/slice.c` and `homebrew/worker.c`: cardinal
movement, walls, two collectibles and extraction. It is not the seven-mission
browser campaign, combat, flight or the proposed native replacement engine.
The campaign remains human-controlled and unmodified. No automation module
is loaded into it.

"Learning" here means recording human choices and teaching from observed
game outcomes. There are no trained weights, autonomous play, background
repository access, code edits, publishing, tokens or automatic API submission.
The Flipper is a controller/display; the Mac executes the native slice.
The exported specialist task is fictional game telemetry, not independent
corroboration, human report review or permission to execute other actions.

## Prepare the Mac sandbox

The selected game checkout is an explicitly trusted, owner-controlled local
path. Preparation compiles only its two native C sources with `cc`; it does not
execute a repository build script, modify game files or run the browser server.
Review those sources before preparing. The build record hashes the source/header
and executable; this detects later changes, not malicious operator replacement.

```sh
.venv/bin/python -m vessell.flipper_sandbox prepare \
  --game-dir /Users/christophervessell/hail-to-the-analyst \
  --output outputs/flipper/hail-sandbox
```

The output directory must be new. Use another name for subsequent builds.
`build.json` retains original source hashes/path; `hail-worker` is compiled
inside the separate sandbox. Game source stays in the game repository, not in
the Apache package. Source or executable drift blocks subsequent execution.

## Companion build, review and human play

The original GPL-3.0-or-later CLI companion is in the game repository at
`homebrew/flipper/`. Follow its README to build against firmware 1.5.1 without
flashing. The artifact is a `.fal` CLI plugin, not a menu app.
Review the exact source and compiled artifact before separately approving its
installation at `/ext/apps_data/cli/plugins/cli_hail_sandbox.fal`.
This adapter does not install anything. It will fail explicitly if the companion
is absent. Close qFlipper/other serial clients first.

After approved installation and command discovery:

```sh
.venv/bin/python -m vessell.flipper_sandbox play \
  --sandbox outputs/flipper/hail-sandbox
```

Multiple Flippers require `--port` with an enumerated USB path. Arrows move;
OK waits or restarts a completed round; BACK exits. Collect items at (6,1)
and (1,6), then reach (6,6). Feedback is displayed on the device and Mac.
No keyboard injection, radio transmission, credential reads, generic shell
commands or live-campaign save access is exposed.

Each run persists a new `session-<id>.json` after every accepted key. It contains
source/build identity, state, action sequence, fixed feedback, status, action/
wall-hit counts and a bounded `SpecialistTask` for optional later local analysis.
Transport failures persist `failed`, never successful completion. Duration,
action and inactivity limits are explicit end states; they do not mean the
mission was completed. Task submission is not automatic and remains subject to
the existing private ingest token and source/preview-bound human release.

## Offline replay

```sh
.venv/bin/python -m vessell.flipper_sandbox replay \
  --sandbox outputs/flipper/hail-sandbox \
  --session outputs/flipper/hail-sandbox/session-REPLACE.json
```

Replay reruns the recorded actions against the same source-hashed native worker
and compares every state/lesson. It never controls the Flipper or campaign.
Logs, compiled worker and session data remain local under ignored `outputs/`.
The worker is bounded by action count, response size and timeouts and is
stopped on exit. USB settings/exclusive access are restored.

## Source record and limits

Game identity was opened through the canonical GitHub API:
`cvessell-create/hail-to-the-analyst`, remote revision
`987fb6742fc9fbb0bd372e16dfee3b103abc2362`; actual local source inspected at
`f41e7061f556cec3dcccfc473400802ac6a06dde`. These are different snapshots.
Each prepared sandbox records the exact local source hashes, not an assertion
that local HEAD matches GitHub.

Primary local game files inspected: `README.md`, `.github/copilot-instructions.md`,
`engine/README.md`, `homebrew/slice.c`, `slice.h`, `worker.c`, `Makefile`,
`package.json` and their license notices. The local top-level LICENSE still says
GPL-2.0-or-later, while package/README/individual slice notices declare GPL-3.0-
or-later; the sandbox relies on those specific GPL-3.0-or-later slice files and
does not change or generalize the mixed repository licensing.

Flipper primary API/build/license sources and the independent companion's
GPL boundary are documented in its game-side README. There is no copied
Flipper or game source in the framework; only local process/USB communication.

SEARCH RECORD: named repositories, native slice, Flipper CLI plugin APIs /
GitHub CLI and direct local source reads / revisions above and build-record
hashes / two canonical repositories plus listed files / no search limit hit /
primary sources opened: yes / SOURCE-ESTABLISHED for inspected interfaces /
not checked: uninstalled companion on-device gameplay, browser campaign controls,
autonomous learning, all other repositories, firmware authenticity.
