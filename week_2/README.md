# week_2

LLM Zoomcamp 2026 — Week 2 (vector search).

## Environment (uv workspace)

This project is a **member of the uv workspace** rooted at `~/src`
(see `~/src/pyproject.toml` → `[tool.uv.workspace]`). Workspace members
**share a single virtual environment** at the workspace root:

```text
~/src/.venv        # shared by ALL workspace members — there is NO week_2/.venv
```

### Installing / syncing dependencies

⚠️ Always sync from the **workspace root** with `--all-packages`:

```bash
cd ~/src
uv sync --all-packages
```

Running plain `uv sync` from inside this folder syncs only week_2's
dependencies and **prunes the other members' packages** out of the shared
`.venv`, which breaks the sibling projects. Use `--all-packages` from the root.

To add a dependency to week_2 specifically:

```bash
cd ~/src/llm-zoomcamp-2026/week_2
uv add <package>          # updates this member's pyproject.toml
cd ~/src && uv sync --all-packages   # then re-sync the shared env
```

## Jupyter kernel

The registered kernel is **`llm-zoomcamp-w2`**, pointing at the shared
interpreter `~/src/.venv/bin/python3`.

```bash
jupyter kernelspec list        # confirm llm-zoomcamp-w2 is registered
```

### Kernel not showing in VS Code?

The kernel is fine — VS Code just caches its kernel list at startup:

1. Notebook → kernel picker (top-right) → **Select Another Kernel…** →
   **Jupyter Kernel…** → click the 🔄 **refresh** icon.
2. Still missing? `Cmd+Shift+P` → **Developer: Reload Window**.

Registered kernelspecs appear under the **Jupyter Kernel** submenu, not the
**Python Environments** list.
