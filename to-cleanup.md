# Cleanup Candidates (`to-cleanup.md`)

Things found while doing the sync-render-tree migration that are worth
deleting or tidying, but were outside `todo.md`. Nothing here has been done
yet. Ordered by value within each section.

---

## 1. Security / deployment (do first)

- [ ] **`hstream/django_server/root/settings.py` hardcodes `DEBUG = True` and a
  committed `SECRET_KEY`.** Every `hstream deploy` container runs in debug mode
  (tracebacks and settings shown on any 500) with a publicly known key (session
  signing). Read both from env (`HS_DEBUG`, `HS_SECRET_KEY`), default `DEBUG`
  off outside `hstream run`, and generate a random key when none is set.
- [ ] **Session DB is written inside the installed package**
  (`BASE_DIR / "db.sqlite3"` = `site-packages/hstream/django_server/db.sqlite3`).
  Fails on read-only installs and is shared by every app on the machine. Options:
  put it in the working directory, or switch to
  `SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"`, which
  removes the database and the `migrate` step entirely (trade-off: ~4 KB cookie
  limit on stored widget values). The signed-cookie route fits "stateless,
  deploy anywhere" best.
- [ ] **`tmp/IMG_1041.jpg` (5.7 MB personal photo) is committed** and ships in
  every clone. Remove it and add `tmp/` to `.gitignore` (uploads land there).
  Uploads also go to a shared `./tmp` with no per-session separation: two users
  uploading `data.csv` overwrite each other.

## 2. Dead Django scaffolding

- [ ] `settings.py`: drop `django.contrib.admin`, `auth`, `messages`,
  `staticfiles`, the matching middleware/context processors,
  `AUTH_PASSWORD_VALIDATORS`, `STATIC_URL`, the startproject header comments.
  Only `sessions` (+ `contenttypes` if DB sessions stay) is used. Faster
  `migrate`, smaller attack surface.
- [ ] `root/urls.py`: remove the `admin/` route and the boilerplate docstring.
- [ ] `root/asgi.py`: unused (HStream is deliberately WSGI/sync).
- [ ] `hs/apps.py` / `hs` isn't in `INSTALLED_APPS`; either register it or
  delete `apps.py`.

## 3. Repo files to delete or fix

- [ ] `monpush.fish`: personal `git push` + `gh run watch` helper; not part of
  the project.
- [ ] `docs/contribution/htmx4_morphing_assessment.md`: describes the old
  polling flow (`run_hs`, `#run_hs_dummy`, hyperscript). Historical only; delete
  or move to an `docs/archive/` with a note.
- [ ] `demo/select.md` links `select_demo.gif`, `demo/theming.md` links
  `theming.png`: neither file exists. `theming.md` also documents a third-party
  CSS switcher script. Delete both or add the assets.
- [ ] `docs/features/example.md`: duplicate of the README "Ease of use" section.
- [ ] `demo/server_example.gif` (980 KB), `demo/card_example.png`, `demo/example_dataframe.png`: not referenced anywhere.
- [ ] Root `example.py`, `__pycache__/`, `dist/` (old 0.5.0 builds),
  `test-env/` (40 MB venv): local leftovers (ignored, so only disk space).
- [ ] `agents.md` (lowercase) only includes `motivation.md` and
  `architecture.md`; check it is the file your agents read (`AGENTS.md` is the
  usual name; the two collide on case-insensitive macOS filesystems).

## 4. Docs drift

- [ ] `README.md` backlog: "live server reload on file change (through
  univorn)" and "plotly plot support" are ticked but there's no uvicorn and no
  plotly component. Replace the backlog with a short feature list linking
  `docs/features/components.md`; mention `hs.placeholder()` / `hs.nav_bar`.
- [ ] `CONTRIBUTE.md`: drop "Old Manual Process (Deprecated)" and "Kill
  orphaned uvicorn processes"; add `uv run pytest -m "not e2e"` and
  `uv run playwright install chromium`.
- [ ] `docs/features/components.md` could be generated from the component
  docstrings to stop it drifting.

## 5. Tooling

- [ ] `pyproject.toml`: `[tool.uv] dev-dependencies` is deprecated (warning on
  every `uv run`); move to `[dependency-groups] dev`. Unused dev deps:
  `ipykernel`, `ipdb`, `isort` (its pre-commit hook is commented out),
  `python-dotenv`.
- [ ] `pyproject.toml`: `description = ""`; add one, plus `license` and
  project URLs for PyPI.
- [ ] `.pre-commit-config.yaml`: `pre-commit-hooks v2.3.0`, `ruff v0.4.4`,
  `black 22.10.0` are years old; pick one formatter (ruff-format can replace
  black) and bump.
- [ ] `.gitignore`: `hstream/__pycache__/hs.cpython-312.pyc` and `.*pyc` are
  redundant with `__pycache__/` / `*.py[cod]`.
- [ ] CI uses `actions/setup-python@v4` and installs uv with a curl script;
  `astral-sh/setup-uv` is simpler and caches.

## 6. Code tidy-ups (small, behaviour-preserving unless noted)

- [ ] `hstream/cli.py` `init` downloads `demo/example.py` from GitHub `main` at
  runtime; ship the example inside the package instead (works offline, matches
  the installed version).
- [ ] `hstream deploy` writes `CMD hstream run {filename}` unquoted: a filename
  with spaces breaks the container. Use the exec form
  `CMD ["hstream", "run", "<file>"]`.
- [ ] `multiselect` renders the submit `<button>` directly inside `<ul>`
  (invalid HTML); wrap it in an `<li>`. Consider submitting on checkbox change
  instead of needing the button.
- [ ] `file_upload`, `error_html.html`: replace remaining inline styles with
  Pico classes so theming applies.
- [ ] `format_html.html` has an empty `<title>`; use the script's filename (or
  an `hs.title(...)`).
- [ ] `button(full_width=True)` sets `type="submit"` rather than making the
  button full width; either rename the option or implement it with CSS.
- [ ] `hstream/__init__.py` exports the facade class as `hstream`
  (`from hstream import hstream`); only `hs` and `component` are documented.
  Consider removing the alias.
