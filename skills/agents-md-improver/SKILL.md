---
name: agents-md-improver
description: Audit and improve AGENTS.md files in repositories. Use when user asks to check, audit, update, improve, or fix AGENTS.md files. Scans for all AGENTS.md files, evaluates quality against templates, outputs quality report, then makes targeted updates. Also use when the user mentions "AGENTS.md maintenance" or "project memory optimization".
tools: Read, Glob, Grep, Bash, Edit
metadata:
  version: 1.0.0
  created: "2026-12-14"
  updated: "2026-12-14"
  credits:
    skill: claude-md-improver
    author: anthropic
    url: "https://github.com/anthropics/claude-plugins-official/blob/main/plugins/claude-md-management/skills/claude-md-improver/SKILL.md"
    sha: "a86e34672c44fa1fb1ae2b2c4143abcf26612ace"
    synced: "2026-12-14"
    role: source
---

# AGENTS.md Improver

Audit, evaluate, and improve AGENTS.md files across a codebase to ensure agents
have optimal project context.

**This skill can write to AGENTS.md files.** After presenting a quality report
and getting user approval, it updates AGENTS.md files with targeted
improvements.

## Workflow

### Phase 1: Discovery

Find all AGENTS.md files in the repository:

```bash
find . -name "AGENTS.md" -o -name ".agents.md" -o -name "AGENTS.local.md" 2>/dev/null | head -50
```

**File Types & Locations:**

| Type | Location | Purpose |
|------|----------|---------|
| Project root | `./AGENTS.md` | Primary project context (checked into git, shared with team) |
| Local overrides | `./.agents.local.md` | Personal/local settings (gitignored, not shared) |
| Global defaults | `~/.config/agent/AGENTS.md` | User-wide defaults across all projects |
| Package-specific | `./packages/*/AGENTS.md` | Module-level context in monorepos |
| Subdirectory | Any nested location | Feature/domain-specific context |

**Note:** Agents auto-discover AGENTS.md files in parent directories, making
monorepo setups work automatically.

### Phase 2: Quality Assessment

For each AGENTS.md file, evaluate against quality criteria. See
[references/quality-criteria.md](references/quality-criteria.md) for detailed
rubrics.

**Quick Assessment Checklist:**

| Criterion | Weight | Check |
|-----------|--------|-------|
| Commands/workflows documented | High | Are build/test/deploy commands present? |
| Architecture clarity | High | Can an agent understand the codebase structure? |
| Non-obvious patterns | Medium | Are gotchas and quirks documented? |
| Conciseness | Medium | No verbose explanations or obvious info? |
| Currency | High | Does it reflect current codebase state? |
| Actionability | High | Are instructions executable, not vague? |

**Quality Scores:**
- **A (90-100)**: Comprehensive, current, actionable
- **B (70-89)**: Good coverage, minor gaps
- **C (50-69)**: Basic info, missing key sections
- **D (30-49)**: Sparse or outdated
- **F (0-29)**: Missing or severely outdated

### Phase 3: Quality Report Output

**ALWAYS output the quality report BEFORE making any updates.**

Format:

```
## AGENTS.md Quality Report

### Summary
- Files found: X
- Average score: X/100
- Files needing update: X

### File-by-File Assessment

#### 1. ./AGENTS.md (Project Root)
**Score: XX/100 (Grade: X)**

| Criterion | Score | Notes |
|-----------|-------|-------|
| Commands/workflows | X/20 | ... |
| Architecture clarity | X/20 | ... |
| Non-obvious patterns | X/15 | ... |
| Conciseness | X/15 | ... |
| Currency | X/15 | ... |
| Actionability | X/15 | ... |

**Issues:**
- [List specific problems]

**Recommended additions:**
- [List what should be added]

#### 2. ./packages/api/AGENTS.md (Package-specific)
...
```

### Phase 4: Targeted Updates

After outputting the quality report, ask user for confirmation before updating.

**Update Guidelines (Critical):**

1. **Propose targeted additions only** - Focus on genuinely useful info:
   - Commands or workflows discovered during analysis
   - Gotchas or non-obvious patterns found in code
   - Package relationships that weren't clear
   - Testing approaches that work
   - Configuration quirks

2. **Keep it minimal** - Avoid:
   - Restating what's obvious from the code
   - Generic best practices any agent already knows
   - One-off fixes that won't recur
   - Verbose explanations

3. **Preserve existing structure** - Don't reorganize sections the user has
   already shaped unless there's a concrete reason.

4. **Match the project's own voice** - Follow the style of the file being
   edited.

5. **Verify commands** - Only document commands that actually exist in
   `package.json`, `Makefile`, or the equivalent.

See [references/update-guidelines.md](references/update-guidelines.md) for the
full rubric and examples of what to add and what to leave out.

### Phase 5: Apply and Verify

1. Apply the approved edits with the Edit tool.
2. Re-read each edited file to confirm the changes landed cleanly.
3. Report what changed, file by file, in a short summary.

## Templates

Section templates live in
[references/templates.md](references/templates.md). Use only the sections
relevant to the project.

## Notes

- `CLAUDE.md` files can be handled by the same workflow if the user asks:
  treat them as a separate file type with their own report entry.
- If a project keeps both `AGENTS.md` and `CLAUDE.md`, check whether one
  should point at the other rather than duplicating content.
