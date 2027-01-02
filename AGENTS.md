# AGENTS.md

Instructions for coding agents working in `awesome-ai-tools`.

## Generated Files (Do Not Hand-Edit)

`README.md`, `README-CN.md`, and `INDEX.md` are generated outputs produced by `scripts/catalog.py`. Never edit those generated files directly—your changes will be overwritten on the next publish.

Maintain source data and rendering rules in:
- `catalog/selection.yaml`: Curated Registry IDs, section order, and research references
- `catalog/section-guides.yaml`: Bilingual section reading guides (`en` / `zh`, no cross-language fallback)
- `catalog/zh.yaml`: Localized group/section titles and reviewed Chinese descriptions (`status: approved` with valid provenance)
- `scripts/catalog.py`: Document validation and rendering (`render_documents`)

## Standard Workflow & Verification

Use `catalog/selection.yaml` as the sole inclusion list. Add reviewed Registry IDs there. `catalog.py bootstrap` creates an empty unpublished selection only when absent and checks an existing selection. `bootstrap_zh.py` initializes a missing locale and reports gaps by ID for manual review. Neither command imports generated READMEs or rewrites curated records. Run both checks before publishing.

On Mac and Windows, scripts/registry_path.py resolves the logical Registry using the managed workspace. For a standalone catalog check use --registry with an absolute Registry root. Missing sources stop validation. Rendering and publication resolve the Windows temporary workspace manager through the managed workspace, independent of shell environment overrides.

Run from the repository root (`scripts/` tests import from `scripts/`):

```bash
python -m unittest discover -s scripts -v
python scripts/catalog.py check
python scripts/catalog.py publish
```

- `catalog.py check` validates selection schema, purpose projection, section guides, and Chinese localization rules.
- `catalog.py render` writes a preview to `E:\temp\runs\`; `catalog.py publish` writes `README.md`, `README-CN.md`, and `INDEX.md` once `publish_ready: true` and `unresolved` is empty.

## Editorial & SSOT Boundaries

- **Registry is the product-fact SSOT** (`@PROJECTS_ROOT/Citatlas/database` default): Do not invent product facts, websites, or unverified claims inside `catalog/*.yaml` or rendered templates.
- **Keep reading guides scoped**: Only add `section-guides.yaml` entries keyed by existing section IDs with descriptive anchor text (no generic `"click here"` anchors; verify target Alignify routes first).
- **Never commit secrets or unreviewed candidates**: Keep API keys, workstation-only secrets, and unapproved machine translations out of published outputs.
