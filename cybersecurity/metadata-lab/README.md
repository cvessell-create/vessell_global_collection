# Metadata Processing Module

The reader decodes local `.DS_Store` files into bounded, provenance-aware JSON.
It is a metadata-analysis tool, not an authentication factor or security
finding generator.

## Use

From `cybersecurity/`, install the pinned decoder dependencies and run:

```sh
python3 -m pip install -r metadata-lab/requirements.txt
python3 metadata-lab/decode_ds_store.py /path/to/.DS_Store
python3 metadata-lab/decode_ds_store.py /path/to/.DS_Store \
  --include-entry-names --out /path/to/new-report.json
node metadata-lab/analyze-report.mjs /path/to/new-report.json '{"case":{"1":1}}'
python3 -m unittest discover -s metadata-lab/test -p 'test_*.py'
```

Entry names are redacted by default. `--interpret-dscl` optionally attaches the
cited community interpretation to `dscl` Boolean records; it is not an Apple
specification. Raw values remain available without interpretation. Attribution
and dependency notices are in [ATTRIBUTION.md](./ATTRIBUTION.md).

The reader is read-only, limits input to 4 MiB and 20,000 records, refuses
symlinks and output overwrite, and checks file identity and SHA-256 before and
after decoding. Metadata summaries and display-only policy comparisons do not
influence authentication decisions.
