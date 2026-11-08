# Hivemapper Companion

Independent, local-only accounting companion for the owner's **original
Hivemapper Dashcam (HDC) and USB-connected iPhone**. Not affiliated with or
approved by Hivemapper. It does not connect to the phone, dashcam or wallet.
An optional localhost API adapter can inspect fleet response counts after
separate authorization and credential configuration. It is disabled by default.

## Run

Open [index.html](index.html) in a browser on the Mac. No installation, build,
server, API key or wallet is required.

1. Add a session with a source label, time, mileage and your allocated USD
   costs. Enter zero for known zero costs; missing costs are not estimated.
2. Add a pending reward from a statement you personally reviewed. Use the same
   reward ID to update its status after observing receipt. The form confirms
   replacement. This is editable personal accounting, not an immutable evidence
   archive or an independently verified blockchain ledger.
3. Record realized USD sale proceeds **after fees** only when actually observed.
   Do not put a token price estimate in that field. Do not duplicate proceeds
   across receipts. A weekly receipt covering several trips should be recorded
   once against a representative session; that association does not establish
   which trip earned it. Per-trip reward attribution is not implemented.
4. **Export JSON** to a private location outside the public repository, or choose
   **Save in this browser**. Without either action, closing the tab loses records.
   Browser saves are unencrypted, explicit snapshots, not automatic synchronization.
5. Load or import after confirmation. Imports replace, rather than merge, records.
   Delete browser saves separately from clearing the tab or deleting exported files.

Totals distinguish pending HONEY, received HONEY and realized proceeds.
Realized proceeds minus recorded costs is **not total profit**: unsold tokens,
taxes, omitted costs and the value of your time are excluded. No market prices,
expected yield, route recommendations or earnings guarantees are supplied.

All imported data is validated before replacing state, with duplicate IDs and
receipt references rejected. Version 1 supports USD only, 1,000 sessions and
1,000 rewards, 2 MiB imports, up to 1,000,000 HONEY per reward with six decimal
places, and costs/proceeds up to USD 1,000,000 per field with two decimal places.
Numeric strings are limited to 24 characters and the serialized ledger to
2 MiB so exports can be imported again. Those limits keep fixed-point arithmetic
within JavaScript's safe integer range.
Unknown fields are rejected; never enter secrets, identifying routes or addresses.
Malformed data and unavailable browser storage produce visible errors.

## Connection and integration boundary

On November 2, 2026, the Mac's `ioreg -p IOUSB -w 0` showed an iPhone attached.
Subsequent `idevicepair validate` succeeded. A filtered installed-app metadata
query found Hivemapper `8.2.23`, bundle `com.hivemapper.companion`.
No file-sharing flag was returned. A documents-service `VendDocuments`
eligibility query returned `InstallationLookupFailed`; no files were listed or
read. The protocol error does not prove a universal inability to access the app,
but this attempted documents route did not establish access.
HDC connectivity, account eligibility and actual rewards were not verified.
Apple documents [computer trust](https://support.apple.com/en-us/109054)
separately from simply attaching a USB device. No backup, app extraction,
pairing changes, firmware modifications or transactions were performed.
Owner-authorized Homebrew installations added libimobiledevice and
ideviceinstaller for read-only metadata checks; no phone apps were installed.
Device serials, account identifiers and private app data are not recorded here.

The original HDC's [Open Dashcam interface](https://github.com/Hivemapper/odc)
documents app-mediated data transfer and a local device-info interface.
An HDC adapter is a possible later phase; no live endpoint has been tested.
At upstream revision `f67e32f7656eb66c204618802597c7d6453f3933`,
`src/routes/index.ts` shows that `/info` updates a heartbeat and can create a
directory; `/ping` also changes connection/health state. Even GET requests must
not be represented as strictly side-effect-free.
The Mac remains on its existing network, not the HDC network. Bee fleet API access and
[Bee plugin tooling](https://github.com/Hivemapper/bee-plugins) must not be
assumed to work on the original HDC.

## Optional account adapter

Run with Node.js 22 or later:

```sh
node companions/hivemapper/server.cjs
```

Open `http://127.0.0.1:8787/account.html`. The server binds only to IPv4 loopback;
use that exact address, not `localhost`. It serves an explicit asset allowlist
and rejects foreign Host/Origin headers, cross-site requests, writes and
API requests without a per-server tab capability. No automatic external requests
are made. The capability is not a fleet credential and is not OS-user isolation:
other processes on this Mac may be able to access the local service.

The owner reported access to Fleet Integrations and its API-key option, **no
listed devices**, and **no displayed permission scopes**. Those are user reports,
not an authenticated API response or proof of original-HDC account eligibility.
Do not enroll devices, create keys or enable account reads based on them.

The inspected upstream
[fleet dashboard](https://github.com/Hivemapper/bee-fleet-reward-manager/tree/03c4e970a0f5b6fd4160c7dfd3b57f77fa245ce4)
uses GET `/v1/devices` and GET
`/v1/hivemapperRewards?rewardPeriod=YYYY-MM-DD` on `api.trybeekeeper.ai`.
Its UI consumes `devices` and `devicesWithRewards` arrays. Our adapter validates
those array shapes and exposes **counts only**, not raw device IDs, locations,
wallet data or reward amounts. Unknown response shapes fail explicitly.
No ledger changes or receipt verification occur.

Future authenticated reads require BOTH `HIVEMAPPER_ALLOW_ACCOUNT_READS=1`
and a Mac-side `BEE_FLEET_AUTHORIZATION` full authorization-header value.
The fleet header scheme and key permissions must be confirmed before supplying
that value; the separate developer API's authentication scheme is not assumed
to apply. No key was created, requested in chat or stored in source/browser
storage. The optional header is held in the server process environment, not
an encrypted credential vault; trusted local processes may inspect it.
Changing these settings requires an explicit owner decision and server restart.
Never put credentials in URLs, browser fields, committed files or shell history.

Upstream reads use fixed HTTPS endpoints, a 10-second timeout, no redirects and
a streamed 2 MiB response limit. Errors remain errors, not empty successful
histories. No account/location/map-consumption endpoints or generic proxy exist.
An empty fleet result does not establish that the HDC has no HONEY rewards.

Bee Maps' [developer API](https://beemaps.com/docs/api-reference) documents
potentially metered imagery access; it is not this contributor adapter.
Its [Bee rewards page](https://beemaps.com/docs/camera/get-started-with-the-bee/bee-app-settings/rewards)
describes eligible USDC rewards and Circle wallets. That must not be generalized
to the original HDC or silently mixed into the HONEY-only ledger.

The [fleet reward dashboard](https://github.com/Hivemapper/bee-fleet-reward-manager)
is relevant prior art, not imported code or proof of this account's API access.
No upstream code was copied; licenses would need review before any future import.

An optional Flipper status/display adapter is **not implemented**. It would
receive selected summaries from the Mac, not hold wallet secrets, replace the
dashcam or manufacture eligible contributions.

## Blockchain entry point

The intended sequence is useful eligible contributions -> observed rewards ->
local reconciliation. This is separate from a fiat on-ramp, a token sale, a
payment service or public evidence anchoring. HONEY uses Solana according to
[Hivemapper's token documentation](https://docs.hivemapper.com/honey-token/what-is-honey/).
No wallet, token identifier, signing, RPC lookup or settlement is implemented.
The broader [on-ramp plan](../../docs/blockchain-onramp-plan.md) remains separate.

Hivemapper's [May 5, 2026 terms](https://hivemapper.com/tos) describe eligible
authentic contributions and developer Work Orders, prohibit scraping Network
Displays and guarantee neither rewards nor earnings. They also say receiving
genuine Hivemapper rewards never requires signing a transaction.
Do not turn this companion into automated display scraping or reward manipulation.

## Validation

```sh
node --test companions/hivemapper/tests/*.test.js dashboard/tests/*.test.js
```

November 2, 2026 final local result: **41 companion tests and 19 dashboard tests
passed**. JavaScript syntax checks and scoped diff formatting passed. Before
the adapter-only changes, the full Python regression suite separately reported
**1,336 passed, 1 skipped**; it was not rerun for the JavaScript-only adapter.

Synthetic test records are not actual contributions or wallet receipts.
Browser integration tests exercise the actual scripts with a minimal DOM harness;
they do not substitute for a rendered-browser or live-device assessment.
Safari's rendered ledger page text was separately inspected: the initial zero totals,
forms, tables and save/import controls were present. Live app access and wallet
reconciliation remain untested.

During adapter development Aikido scanned 10 companion files and reported a
potential dynamic file-read issue. Static file reads were changed to explicit
literal paths. A rescan of the five adapter-related files returned zero issues,
with no skipped paths. This is scoped scanner output, not proof of overall safety.
The final rescan covered all 11 companion code/test files and returned zero
issues, with no skipped paths.

The started localhost server returned HTTP 200 for its account page and reported
`DISABLED`, no configured credential and no account-read authorization.
A device query returned HTTP 409 as required. Safari's rendered account page
showed the explicit status/device/reward controls and eligibility warning.
This verifies the disabled local adapter, not the upstream authenticated API.

## Search record

Checked November 2, 2026:

| Query / tool | Scope / results | Primary opened / status | Not checked |
| --- | --- | --- | --- |
| Canonical owner/repository / `gh repo view` | Exact repo; 1 result, no limit hit | Yes, `cvessell-create/VessellFramework_Local_Rebuild` / SOURCE-ESTABLISHED | Remote deployment |
| Contributor app, rewards, APIs / web search | Web; 2 listed results, upstream cap not reported | Yes, official device docs and terms / SOURCE-ESTABLISHED for provider statements | Actual account eligibility, yields |
| Companion interfaces / web search | Web; 2 listed results, upstream cap not reported | Yes, official docs and 3 READMEs through `gh api` / SOURCE-ESTABLISHED for documented interfaces | Live API behavior, source implementation, license compatibility |
| HONEY / official page fetch | 1 page, complete returned extract | Yes / SOURCE-ESTABLISHED for Solana description | Current prices, token economics changes, on-chain verification |
| USB iPhone / `ioreg` | Local IOUSB tree; 1 matching iPhone | Yes, direct metadata / observed enumeration only | Trust, app contents, HDC connection |
| Computer trust / Apple page fetch | 1 official page | Yes / SOURCE-ESTABLISHED for Apple instructions | This phone's trust state |
| Installed Hivemapper / native metadata tools | One locally filtered app match; one documents eligibility response | Direct device responses / pairing and metadata observed; documents access failed | App files, rewards, route history |
| Fleet API / upstream source and owner page review | One repository at revision above; integrations URL redirected to login; owner then reported API option and no devices | README/server/UI opened / documented contract; account report remains user-attributed | Authenticated responses, key scope, HDC eligibility |
| Bee developer API and rewards / official fetches | Two official pages; API extract truncated | Yes / provider statements only | Current pricing, HDC USDC eligibility, complete API specification |

The docs sitemap and guessed Map AI path returned 404. Some broader roadmap
and README reads were truncated; no claims here require their omitted sections.
The token page contains historical economics and broken links; those are not
treated as verified present-day reward rates. No phone-only earning route was
tested. Official device documentation was opened, not a complete hardware audit.
Apple's old HDC App Store URL returned 404, and US/GB public app lookups returned
zero results. These did not establish removal or discontinuation of the installed
app. A linked fleet documentation path returned 404; no universal API-absence
claim follows. Installed metadata is the source for the observed app identity.
