# uv Environments + Jupyter Kernels — Setup Guide

A checklist for creating an isolated Python environment per project/week and
wiring it to a Jupyter kernel you can pick in VS Code. Written after the
`week_2` mix-up so it doesn't happen again.

---

## The mistake to avoid (read this first)

`/Users/inigo_ocariz/src/pyproject.toml` defines a **uv workspace**:

```toml
[tool.uv.workspace]
members = [
    "llm-zoomcamp-2026/week1",
    "llm-zoomcamp-2026/week_2",
    ...
]
```

**In a uv workspace there is ONE shared `.venv` at the workspace root.** Every
member shares `/Users/inigo_ocariz/src/.venv`. So:

- Running `uv sync` inside a *member* folder does **not** create a local
  `.venv` — it syncs the shared root venv.
- A kernel that "should" point to `week_2` ends up pointing at
  `/Users/inigo_ocariz/src/.venv` (two levels up), silently sharing deps with
  every other project in the workspace.

**Rule of thumb:** before creating a per-week venv, decide — do you want it in
the shared workspace, or standalone? If standalone, it must **not** be listed
in the workspace `members`.

### How to tell which mode you're in

```bash
# From the project folder, ask uv where its python is:
uv python find
# Also check: is there a workspace root above me?
cat /Users/inigo_ocariz/src/pyproject.toml   # look for [tool.uv.workspace]
```

If your folder is listed under `members`, you're in shared mode.

---

## Option A — Standalone environment per week (recommended for isolation)

This is what we did for `week_2`. Each week gets its own `.venv`.

### 1. Remove the folder from the workspace (if it's a member)

Edit `/Users/inigo_ocariz/src/pyproject.toml` and delete the folder's line from
`members`. Otherwise `uv sync` keeps targeting the shared root venv.

### 2. Create the venv with a uv-managed standalone CPython

```bash
cd /Users/inigo_ocariz/src/llm-zoomcamp-2026/week_N
uv venv --python 3.12 --managed-python
```

- `--managed-python` forces uv's own CPython (lives under
  `~/.local/share/uv/python/...`), **not** system/anaconda Python. This avoids
  surprise dependencies on `/opt/anaconda3`.
- Verify: `ls -la .venv/bin/python` should symlink into
  `~/.local/share/uv/python/cpython-3.12.x-...`.

### 3. Declare deps and sync

Make sure `pyproject.toml` lists what you need — **include `ipykernel`** so the
env can back a Jupyter kernel:

```toml
[project]
requires-python = ">=3.12"
dependencies = [
    "ipykernel>=7.2.0",
    "jupyter>=1.1.1",
    # ... your libs (minsearch, openai, requests, python-dotenv, ...)
]
```

```bash
uv sync           # installs everything into ./.venv
```

### 4. Sanity-check the env

```bash
.venv/bin/python --version
.venv/bin/python -c "import ipykernel, openai; print('imports OK')"
```

---

## Option B — Just use the shared workspace env

If you *want* week_N to share deps with the rest of `src/`:

```bash
# keep the folder listed under [tool.uv.workspace] members
cd /Users/inigo_ocariz/src/llm-zoomcamp-2026/week_N
uv sync    # updates the shared /Users/inigo_ocariz/src/.venv
```

The kernel should then point at `/Users/inigo_ocariz/src/.venv/bin/python`.

---

## Registering the Jupyter kernel

Two ways. Both create a folder under
`~/Library/Jupyter/kernels/<name>/kernel.json`.

### Easiest — let ipykernel write it for you

```bash
# run with the TARGET env's python so it points at the right interpreter
/path/to/project/.venv/bin/python -m ipykernel install --user \
  --name "llm-zoomcamp-2026-week_N" \
  --display-name "LLM Zoomcamp 2026 (week_N)"
```

### Manual — edit kernel.json directly

`~/Library/Jupyter/kernels/<name>/kernel.json`:

```json
{
 "argv": [
  "/Users/inigo_ocariz/src/llm-zoomcamp-2026/week_N/.venv/bin/python",
  "-Xfrozen_modules=off",
  "-m", "ipykernel_launcher",
  "-f", "{connection_file}"
 ],
 "display_name": "LLM Zoomcamp 2026 (week_N)",
 "language": "python"
}
```

**The one line that matters:** `argv[0]` must be the `.venv/bin/python` of the
env you actually want. This is exactly what was wrong before — it pointed at
`/Users/inigo_ocariz/src/.venv` instead of the week folder.

---

## Verify & use

```bash
jupyter kernelspec list          # confirm your kernel is registered
```

- Path shown is the kernelspec folder, not the python. To check the python,
  look at `argv[0]` in its `kernel.json`.
- In VS Code: reload the window (or restart the kernel) after editing
  `kernel.json`, then pick the kernel by its **display name** in the notebook's
  kernel selector.

### Quick "which python is this notebook using?" check

Run this in a notebook cell — it should match your intended `.venv`:

```python
import sys; print(sys.executable)
```

---

## Cleanup / redo

```bash
rm -rf .venv                                    # nuke the env
jupyter kernelspec uninstall <name>             # remove a stale kernel
```

Then redo Option A from step 2.

---

## TL;DR checklist for a new week

1. `[ ]` Decide standalone vs shared. Standalone → remove from workspace
   `members`.
2. `[ ]` `uv venv --python 3.12 --managed-python`
3. `[ ]` Add `ipykernel` + libs to `pyproject.toml`, run `uv sync`
4. `[ ]` `.venv/bin/python -m ipykernel install --user --name ... --display-name ...`
5. `[ ]` Confirm `argv[0]` in `kernel.json` points at *this* `.venv`
6. `[ ]` Reload VS Code, select the kernel, run `print(sys.executable)`
