# Publish To GitHub

This repository is prepared as a local GitHub-ready project. Publishing still requires an owner decision about license and visibility.

## 1. Choose visibility and license

Decide whether the repository is private or public. Add a `LICENSE` file before public release.

## 2. Final local validation

From the repository root:

```bash
pytest -q tests
python scripts/check_release_safety.py
```

The check must not report credentials, private workstation paths, hidden labels, or local auth files.

## 3. First commit

```bash
git add .
git commit -m "Initial EGAB skill project"
```

## 4. Add remote and push

```bash
git remote add origin git@github.com:<owner>/<repo>.git
git push -u origin main
```

If using HTTPS:

```bash
git remote add origin https://github.com/<owner>/<repo>.git
git push -u origin main
```
