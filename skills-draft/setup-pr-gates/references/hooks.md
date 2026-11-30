# Hook tool recipes

Detailed, copyable hook configurations for the tools recognized in Step 4 of the
parent skill. First detect which tool the repository already uses; never migrate or
overwrite existing hook configuration as a side effect.

### lefthook

```bash
lefthook install
lefthook dump    # proves the config parses — see lesson 4 below
```

Merge into the existing `lefthook.yml`; do not replace it.

```yaml
pre-commit:
  parallel: true
  commands:
    format:
      glob: "*.{ts,tsx,js,jsx,json,md,yml,yaml}"
      run: npx prettier --write {staged_files}
    lint:
      glob: "*.{ts,tsx,js,jsx}"
      run: npx eslint {staged_files}
    file-size:
      run: bash scripts/check-file-size.sh {staged_files}

pre-push:
  commands:
    verify:
      run: env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE npm run verify
```

### husky + lint-staged

```bash
# .husky/pre-commit
npx lint-staged
bash scripts/check-file-size.sh $(git diff --cached --name-only --diff-filter=ACM)

# .husky/pre-push
env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE npm run verify
```

`lint-staged` config lives in `package.json`:

```json
{ "lint-staged": { "*.{ts,tsx,js,jsx}": ["eslint --fix"], "*.{json,md,yml,yaml}": ["prettier --write"] } }
```

### raw git hooks — only if you must

```bash
#!/usr/bin/env sh
# .git/hooks/pre-push — NOT tracked; every clone is missing this
env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE npm run verify
```

### pre-commit framework

Add a `repo: local` entry to `.pre-commit-config.yaml` for the file-size guard and one for
the verify script. Leave the framework's own hooks (trailing whitespace, end of file) as
they are.

