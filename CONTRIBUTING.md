# Contributing

## Add a tool

1. Copy the layout in `docs/tool-convention.md`
2. Implement **both** `python/` and `matlab/` with matching I/O semantics
3. Add `examples/` that run without external proprietary data
4. Add a minimal `tests/` check for the Python path
5. Append a row to the tool index in `README.md` and a line in `CHANGELOG.md`
6. Mark the theme `done` in `themes.md`

## Style

- Python: 3.10+, type hints where helpful, `ruff`-friendly plain code
- MATLAB: R2021b+-friendly, avoid unavailable toolboxes unless declared in the tool README
- Prefer clear names over cleverness; Chinese OK in README, English preferred for function identifiers

## Reproducible examples

Use an explicit file path for generators. For example, `runpy.run_path(str(TOOL / "examples" / "make_data.py"))` returns a namespace local to the tool. A bare `import make_data` can accidentally reuse another tool's generator when pytest collects the entire repository. Run `python -m pytest -q` from the root before submitting changes.

When changing the linked labs, check the original CSVs and bundled snapshots, regenerate the figures with `python labs/run_labs.py --out docs/results`, and rerun the notebooks. The notebooks embed their input arrays and plotting functions so they also work offline. Check their saved results against the runners and update the source links together with any data changes.

## Safety

Do not commit student names, IDs, grades, or non-public utility data.
