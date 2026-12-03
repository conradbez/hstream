## Running installing and running locally in `.test-venv`

```bash
uv venv test-env && source test-env/bin/activate  # Create new uv environment and activate
pip install -e .  # Install local library in editable mode (simulates PyPI install)
hstream run your_test_script.py  # Test the library manually with a script
```




## Deploy

The version is set by hand in `pyproject.toml` (`version = "0.6.0"`).
`.github/workflows/publish.yml` runs on every push to `main` (or by hand from
the Actions tab): it runs the fast tests, `uv build`s, and `uv publish`es with
`--check-url`, so a version already on PyPI is skipped. Only a version bump
publishes.

To release:

1. Bump `version` in `pyproject.toml`, e.g. `0.6.0` → `0.6.1`.
2. Merge to `main`.
3. Check https://pypi.org/project/hstream/ a few minutes later.

The workflow needs the `PYPI_TOKEN` repository secret. It does not create git
tags or GitHub releases.

## Tests

```bash
uv run playwright install chromium   # once, for the browser tests
uv run pytest -m "not e2e"           # unit + in-process HTTP, ~2s
uv run pytest                        # everything, ~35s
```

See [test-overview.md](./test-overview.md) for the layers.

# Precommit

`uv run pre-commit run --all-files`
