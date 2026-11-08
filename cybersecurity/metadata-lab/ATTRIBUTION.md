# Third-party decoder attribution

The local Finder metadata reader depends on:

- `ds-store` 1.3.3, Copyright (c) 2014 Alastair Houghton, MIT License.
  Source: <https://github.com/dmgbuild/ds_store>
  License: <https://github.com/dmgbuild/ds_store/blob/main/LICENSE>
  PyPI release page: <https://pypi.org/project/ds-store/1.3.3/>
- `mac-alias` 2.2.3, Copyright (c) 2014 Alastair Houghton and (c) 2022
  Russell Keith-Magee, MIT License.
  Source: <https://github.com/dmgbuild/mac_alias>
  License: <https://github.com/dmgbuild/mac_alias/blob/main/LICENSE>
  PyPI release page: <https://pypi.org/project/mac-alias/2.2.3/>

Both are installed as pinned dependencies and are not vendored or modified.
The `ds-store` 1.3.3 wheel inspected for this implementation had SHA-256
`b92a371efbf1b4ccce2a04d1ed13fceacc4736c81ba09cf5aefb74c088160a35`;
PyPI displayed no build-provenance attestation for that release at inspection.
The decoder is used in read-only mode. The repository code that adapts its
records and interpretations is original project code.

The meaning assigned to `dscl` Boolean records is explicitly attributed to
reverse-engineered community documentation, not an Apple specification:
<https://github.com/forensiclunch/DSStoreParser#ds-store-record-types>.
Other record codes remain uninterpreted by this lab.

## Search records

- `query: ds-store Python package version 1.3.3 and license / tool: web search,
  PyPI metadata and GitHub source/license pages opened / scope: exact decoder
  release and upstream license / result count: 1 package / limit hit: no /
  primary source opened: yes / status: SOURCE-ESTABLISHED for package metadata
  and license / not checked: package security or build provenance; PyPI
  displayed no release attestation.`
- `query: mac-alias Python package version 2.2.3 and license / tool: web search,
  PyPI metadata and GitHub license page opened / scope: exact transitive
  dependency release and upstream license / result count: 1 package / limit
  hit: no / primary source opened: yes / status: SOURCE-ESTABLISHED for package
  metadata and license / not checked: package security or build provenance.`
- `query: DS_Store dscl bool record interpretation / tool: web search followed
  by GitHub project README opened / scope: one record code/type meaning /
  result count: 1 relevant reverse-engineered source / limit hit: no / primary
  source opened: yes / status: SOURCE-ESTABLISHED as the cited project's
  interpretation, not Apple's specification / not checked: an Apple-published
  definition or independent implementation agreement.`
