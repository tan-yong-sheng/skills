# ADR 0003: The catalogue owns the site root

Status: accepted (2026-12-22)

Amends [ADR 0002](0002-repository-layout.md).

## Context

ADR 0002 fixed the repository layout and moved the NotebookLM MCP public
pages from `notebooklm-mcp/` to `pages/notebooklm-mcp/`, keeping the live
URLs the same. That decision assumed the site root belongs to one project:
the pages of the NotebookLM MCP OAuth app.

The site has outgrown that assumption. The repository ships six skills and
three MCP bridges, and the only place a reader can find them is the
repository index on GitHub, which lists directories rather than saying what
each thing does or how to install it. The NotebookLM pages answered "what is
this app and what happens to my data", and nothing else.

Putting a catalogue at the root moves one URL: the NotebookLM MCP home page
goes from `https://tan-yong-sheng.github.io/skills/` to
`https://tan-yong-sheng.github.io/skills/notebooklm-mcp/`. The privacy
policy and terms of service keep their URLs, because both now sit at the site
root beside the catalogue.

## Decision

The site root is the catalogue: `pages/index.html`, styled by
`pages/styles.css`. It lists the shipped skills and the MCP bridges, with
the install command and a link to each source file.

The NotebookLM MCP app keeps its own folder at `pages/notebooklm-mcp/`. Its
privacy policy and terms of service move to `pages/privacy.html` and
`pages/terms.html`, so a policy is never nested under the app it describes
and both stay one click from the root.

The Pages workflow publishes the whole `pages/` directory (`path: pages`), so
the directory is the unit that is published.

`skills-draft/` is not published. A draft is work in progress, and listing it
would promise more than the repository delivers.

## Consequences

- The catalogue is the first thing a reader sees at the site root.
- The Google Cloud OAuth consent screen for the NotebookLM MCP app has to
  name `https://tan-yong-sheng.github.io/skills/notebooklm-mcp/` as its home
  page. The old value stops resolving to the app page.
- `docs/notebooklm-mcp-pages.md` carries the URL map.
- The catalogue is hand-authored HTML. There is no build step and no
  generator, so a new skill or bridge has to be added to `pages/index.html`
  by hand.
- `AGENTS.md` carries the layout rule, so agents place new published pages
  without asking.

## Alternatives considered

### Leave the NotebookLM home at the site root and put the catalogue in a subfolder

Rejected: the root would still be one project's page, and the catalogue would
take a second click to reach. A reader who lands on the root should see what
the repository offers.

### Generate the catalogue from the skill frontmatter

Rejected for now: it adds a generator, a build step in CI, and a drift check
to keep in step with the repository. The frontmatter `description` is written
for an agent deciding whether to load a skill, not for a reader browsing a
list, and it carries no install command at all. Six skills and three bridges
are small enough to hand-author. Revisit when the list outgrows a page.
