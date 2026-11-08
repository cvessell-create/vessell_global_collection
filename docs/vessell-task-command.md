# Vessell repository task workflow

The `vessell` command offers bounded repository discovery, static relationship
evidence, task-specific planning, registered acceptance checks, and reports. It
supplements the existing positional record validator; it does not replace
project-specific contracts, tests, human review, or authorization.

## Task definition

Save a JSON task file that follows
[`task-definition.schema.json`](../vessell/schemas/task-definition.schema.json):

```json
{
  "schemaVersion": 1,
  "taskId": "example-001",
  "project": "auto-discover",
  "objective": "Implement the requested behavior",
  "relationship": "A_B_BIDIRECTIONAL",
  "components": {
    "A": "requesting component",
    "B": "responding component"
  },
  "inputs": ["src/request.py"],
  "expectedOutputs": ["src/feature.py", "tests/test_feature.py"],
  "evidence": ["docs/feature-contract.md"],
  "acceptanceChecks": [
    {"id": "feature-tests", "commandId": "feature-tests", "required": true}
  ],
  "constraints": {
    "reuseExistingCode": true,
    "preserveExistingBehavior": true,
    "requireTests": true,
    "requireEvidence": true
  },
  "completion": {
    "implementationExists": true,
    "testsPass": true,
    "behaviorDemonstrated": true
  }
}
```

`components` and `evidence` are optional. Missing component identities are
reported as `NOT_SUPPLIED`, not inferred. Expected outputs, inputs, and evidence
are repository-relative paths; absolute paths, traversal, and symlinked paths
are rejected or marked unsafe. Completion fields describe requested gates and
are not evidence that the gates passed. Acceptance checks refer to command IDs
in the project-maintained
[`verification-commands.json`](../vessell/knowledge/verification-commands.json);
tasks cannot supply executable command strings.

## Operations

```sh
vessell scan . --graph --output scan.json
vessell plan task.json --root . --output plan.json
vessell verify task.json --root . \
  --changed-file src/feature.py \
  --output verification.json
vessell verify task.json --root . --run-acceptance --output verification.json
vessell report task.json --plan plan.json \
  --verification verification.json --output report.md
```

`scan` skips common generated/dependency directories, ignores symlinks, and
enforces file, directory, source-size, and graph limits. `--graph` parses
Python and JavaScript/TypeScript imports and selected call sites, and records
explicit Markdown references to source files with locations. These are static
source observations only: they do not prove runtime communication, contract
satisfaction, or equivalence. Markdown references are not automatically
authoritative.

`plan` selects related source files and tests from declared task paths and the
static graph. It includes a compact `copilotTaskPacket` with relevant files,
relationship evidence, references, acceptance criteria, and approved registry
commands. The packet is a human/Copilot handoff; the CLI does not control
Copilot. Use the workspace prompt at
[`.github/prompts/vessell-build.prompt.md`](../.github/prompts/vessell-build.prompt.md).

`verify` checks declared paths and records execution results. An arbitrary
`--test-command` runs with the caller's permissions and can establish only
observed command exit status, never task behavior. For behavior evidence, use
task-selected commands from the project registry with `--run-acceptance`;
execution is explicit opt-in. Registered commands use argument arrays (no
shell), bounded timeouts, and discarded stdout/stderr. Required acceptance
checks must pass and expected outputs must exist before
`behaviorDemonstrated` can pass. This remains scoped evidence, not proof of all
possible behavior. A missing command is recorded as `NOT_RUN`.

`--changed-file` adds a caller-reported file to the verification artifact.
Reports check path existence, but do not independently establish that a file
changed. Reports include test and acceptance statuses, recorded failures, and
unresolved checks; rendering supplied artifacts does not rerun or authenticate
them.

On POSIX systems, timed-out commands' process groups are terminated. On other
platforms, the direct process is terminated. JSON artifacts and reports are
written only to new output files; their parent directories must already exist.
The legacy form `vessell <record.json> [--schema schema.schema.json]` remains
available for record validation.
