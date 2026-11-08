# Test Results

## Refactor validation

- `npm test`: 107 passed, 0 failed.
- `../.venv/bin/python -m unittest discover -s metadata-lab/test -p 'test_*.py'`:
  4 passed.
- `get_errors` for the previously open `node-addon-api/napi-inl.deprecated.h`:
  no errors after configuring Node header include paths in `.vscode`.

## Existing validation blocker

`npm run validate:course` could not complete because this checkout does not
contain
`lecture-tools-and-coursework/runs/week-01-offline-replay/search-results.json`.
The saved replay input was not recreated or changed as part of this refactor.
