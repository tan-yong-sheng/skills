# tan-yong-sheng

## Ship finished skills into `skills/` {#publish-skills}
files: [skills/**]
needs: [upstream-pins]
links: [agent-docs]
tech: skills/<name>/SKILL.md + references/, scripts/, tests/
- [x] Write one skill per job, front-loaded with a name and a description {#publish-skills-layout}
  tech: skills/agent-run-forensics/SKILL.md, skills/github-issue-create/SKILL.md
- [x] Give every shipped skill a version and a creation date {#publish-skills-metadata}
  tech: metadata.version, metadata.created in skills/statechart/SKILL.md
- [x] Keep the skill's own code next to the skill {#publish-skills-code}
  tech: skills/agent-run-forensics/scripts/trace_finder.py, skills/statechart/scripts/statechart.ts
- [ ] Promote the four drafts when they are finished {#publish-skills-promote}
  tech: skills-draft/x11-window-triage/, skills-draft/linux-browser-keyboard-diagnosis/, skills-draft/x11-orphan-input-device-cleanup/, skills-draft/simlock-setup/
  from: agent

## Keep upstream pins honest {#upstream-pins}
files: [scripts/check-upstream.ts, scripts/upstream-parse.ts, scripts/upstream-parse.test.ts, docs/adr/**]
links: [publish-skills]
tech: scripts/check-upstream.ts, scripts/upstream-parse.ts, docs/adr/0001-skill-upstream-sync-metadata.md
- [x] Pin every GitHub upstream source to the commit it was synced from {#upstream-pins-sha}
  tech: metadata.credits.sha, metadata.sources[].sha in skills/github-issue-templates/SKILL.md (a source that is not a github.com URL, such as simlock-setup's doc site, cannot carry a commit pin and is skipped by the check)
- [x] Fail the check only when a `role: source` skill drifted {#upstream-pins-roles}
  tech: scripts/check-upstream.ts role: source -> exit 1, role: reference -> reported
- [x] Cover the pin parser with tests {#upstream-pins-tests}
  tech: scripts/upstream-parse.test.ts
- [x] Record why the metadata lives in frontmatter, not a gitignored state file {#upstream-pins-adr}
  tech: docs/adr/0001-skill-upstream-sync-metadata.md

## Run deep research workflows end to end {#research-workflows}
files: [skills-draft/feynman-research/**]
links: [agent-docs]
tech: skills-draft/feynman-research/scripts/feynman-run, scripts/feynman-w, scripts/contract.ts
- [x] Drive the Feynman CLI with a pinned workspace and runtime {#research-workflows-driver}
  tech: skills-draft/feynman-research/scripts/feynman-run (node 22.18+ / bun 1.1.5+ / deno 2.0+)
- [x] Check the artifacts each workflow must leave behind {#research-workflows-contract}
  tech: skills-draft/feynman-research/scripts/contract.ts, scripts/contract.test.ts
- [x] Write cited output under outputs/ and papers/ with a provenance sidecar {#research-workflows-artifacts}
  tech: skills-draft/feynman-research/SKILL.md (workflows.md, agents-and-tools.md)
- [ ] Promote the Feynman skill when the CLI it drives is stable {#research-workflows-promote}
  tech: skills-draft/feynman-research/
  from: agent

## Audit what an agent run really did {#run-forensics}
files: [skills/agent-run-forensics/**]
links: [agent-docs]
tech: skills/agent-run-forensics/scripts/*.py, references/
- [x] Find a past run's recorded transcript by id, question or path {#run-forensics-find}
  tech: skills/agent-run-forensics/scripts/trace_finder.py, scripts/trace_sources.py
- [x] Replay a run as a timeline {#run-forensics-timeline}
  tech: skills/agent-run-forensics/scripts/trace_timeline.py
- [x] Check a claimed result against the recorded evidence {#run-forensics-claims}
  tech: skills/agent-run-forensics/scripts/claim_checker.py, references/recorded_vs_inferred.md

## Prove state machines and proofs {#statecharts}
files: [skills/statechart/**]
links: [agent-docs]
tech: skills/statechart/scripts/statechart.ts, scripts/lean/, scripts/backends, scripts/frontends, scripts/passes
- [x] Check a TLA+ model with everystate and draw it {#statecharts-tla}
  tech: skills/statechart/scripts/statechart.ts, scripts/run.ts
- [x] Check a Lean 4 proof and draw the proof tree {#statecharts-lean}
  tech: skills/statechart/scripts/lean/pipeline.ts, scripts/lean/Extract.lean
- [x] Render to Mermaid, plain text and DOT {#statecharts-render}
  tech: skills/statechart/scripts/backends/mermaid.ts, scripts/backends/plain-text.ts, scripts/frontends/dot.ts

## Handle GitHub issues and pull requests {#github-work}
files: [skills/github-issue-create/**, skills/github-issue-templates/**, skills/review-pr-feedback/**, skills/write-pr/**]
links: [agent-docs]
tech: skills/github-issue-create/, skills/github-issue-templates/, skills/review-pr-feedback/, skills/write-pr/
- [x] File an issue against a repo's own YAML issue form {#github-work-issue-create}
  tech: skills/github-issue-create/scripts/issue_create.py, skills/github-issue-templates/scripts/issue_form.py
- [x] Design and scaffold issue forms {#github-work-issue-templates}
  tech: skills/github-issue-templates/scripts/issue_form.py, scripts/issue_templates.py
- [x] List, answer and resolve PR review threads {#github-work-review-threads}
  tech: skills/review-pr-feedback/scripts/pr-threads, tests/test_pr_threads.py
- [x] Write a PR body that states the problem first {#github-work-write-pr}
  tech: skills/write-pr/SKILL.md

## Sharpen the agent-facing docs {#agent-docs}
files: [AGENTS.md, docs/**]
needs: [publish-skills]
links: [upstream-pins]
tech: AGENTS.md, docs/adr/
- [ ] Audit an AGENTS.md against a quality bar {#agent-docs-audit}
  tech: no installed component covers AGENTS.md: claude-md-management:claude-md-improver discovers CLAUDE.md, .claude.md and .claude.local.md only (skills/agents-md-improver/ retired here)
- [ ] Apply targeted updates instead of a rewrite {#agent-docs-update}
  tech: no installed component covers AGENTS.md: claude-md-management:claude-md-improver edits only the CLAUDE.md files it discovers (skills/agents-md-improver/references/ retired here)
- [x] Keep the skill-library rules in this repo's AGENTS.md {#agent-docs-library-rules}
  tech: AGENTS.md (skills/ ships, skills-draft/ is the working area, skills-reference/ is reserved and absent)

## Bridge Google's MCP services to a local client {#mcp-bridges}
files: [mcp/**]
links: [agent-docs]
tech: mcp/<name>-mcp-bridge/src/index.ts, src/token.ts
- [x] Proxy an upstream HTTP MCP server over stdio {#mcp-bridges-proxy}
  tech: mcp/colab-mcp-bridge/src/index.ts (StreamableHTTPClientTransport -> StdioServerTransport)
- [x] Get the upstream OAuth token from the machine's secret store {#mcp-bridges-token}
  tech: mcp/colab-mcp-bridge/src/token.ts (Secret Service, service=google-colab-cli)
- [x] Keep one quota variable across the three bridges {#mcp-bridges-quota}
  tech: GOOGLE_CLOUD_PROJECT in mcp/*/src/token.ts
- [x] Give the bridges a README each and one shared doc {#mcp-bridges-docs}
  tech: mcp/README.md, mcp/colab-mcp-bridge/README.md, mcp/stitch-mcp-bridge/README.md (notebooklm bridge has none)

## Show a real browser inside the terminal {#terminal-browser}
files: []
links: [agent-docs]
tech: terminal-browser (the library ships the replacement; skills/terminal-browser/ retired here)
- [x] Open a browser in a split terminal pane {#terminal-browser-open}
  tech: terminal-browser (the library ships the replacement)
- [x] Snapshot, click, fill and eval the open tab {#terminal-browser-actions}
  tech: terminal-browser (the library ships the replacement)

## Publish the catalogue for readers {#catalogue}
files: [pages/**, .github/workflows/pages.yml]
links: [publish-skills, mcp-bridges]
tech: pages/index.html, pages/styles.css, pages/notebooklm-mcp/index.html
- [x] List the shipped skills and the bridges on the public page {#catalogue-index}
  tech: pages/index.html (skills-draft/ stays out)
- [x] Move the NotebookLM app page under the catalogue and record the URLs that moved {#catalogue-app-pages}
  tech: pages/notebooklm-mcp/index.html, pages/privacy.html, pages/terms.html, docs/notebooklm-mcp-pages.md
- [x] Point the Pages workflow at the whole pages directory {#catalogue-workflow}
  tech: .github/workflows/pages.yml (upload path: pages/)

## decisions
- Backfilled this map from the code and git history, not from prose. The repo's docs are the skills themselves; there is no README or roadmap, so every status was checked against a file on disk.
- Six content directories: skills/ ships, skills-draft/ is the working area, mcp/ holds the bridges, pages/ is the published site, scripts/ holds the upstream check, docs/ holds the ADRs. skills-reference/ is a reserved name with no directory on disk yet.
- The four drafts under skills-draft/ (x11-window-triage, linux-browser-keyboard-diagnosis, x11-orphan-input-device-cleanup, simlock-setup) are tracked but unpromoted, so they stay unchecked and carry a `from: agent` line.
- `skills-draft/feynman-research/` moved out of skills/ in this branch. The skill is written and its 26 tests pass, but the CLI it drives is still moving, so it is a draft until the CLI settles.
- `bun run check:upstream` currently exits 0 with 21 sources: 17 ok, 3 reference moved, 1 skipped. The moved ones are `review-pr-feedback` against `t3dotgg/tstack/skills/babysit-pr/SKILL.md` and `feynman-research` against two Companion-Inc/feynman docs; the skipped one is `simlock-setup`, whose source is a doc site URL and not a github.com blob or tree URL. All three are role: reference, so they are reported, not failures.
- `skills/agents-md-improver/` and `skills/terminal-browser/` were retired here. The library ships `claude-md-management:claude-md-improver` and `terminal-browser`, so the replacements are already installed where they are used. This follows the precedent of commit cafba70.
- `skills-reference/` is a reserved working-area name: no such directory exists on disk, nothing depends on it yet.
- The `web-advisors` skill and the `pr-triage` / `setup-pr-gates` drafts were retired in commit cafba70; their replacements live in the pi-extensions repo. The branches `feat/web-advisors-skill` and `feat/repo-context` still carry them, so no component here covers them.
- The open review findings on the drafts are recorded on the pull request, not fixed here. The owner asked for the drafts to stay in skills-draft/ in this branch, so the findings are answered and tracked against the two open promote items (#publish-skills-promote, #research-workflows-promote) and land when a draft is finished.
- The site root is now the catalogue (`pages/index.html`), so the NotebookLM MCP home page moved to `https://tan-yong-sheng.github.io/skills/notebooklm-mcp/`. The privacy policy and terms of service kept their URLs. See `docs/adr/0003-catalogue-site.md`.
