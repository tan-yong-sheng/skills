# ADR 0002: Repository layout

Status: accepted (2026-12-22)

Amended 2026-12-22 by [ADR 0003](0003-catalogue-site.md): the site root now
serves the catalogue, so the NotebookLM MCP home page moved to
`https://tan-yong-sheng.github.io/skills/notebooklm-mcp/`. The URL reasoning
below held when this record was accepted.

## Context

The repository holds several kinds of content:

- skills that ship to users (`skills/`)
- skills still being written (`skills-draft/`)
- Model Context Protocol servers (`mcp/`)
- a published static site (the NotebookLM MCP OAuth pages)
- decision records and documentation (`docs/`)
- repository tooling (`scripts/`)

The skills and MCP directories already sat one per kind. The public pages did
not. They were added on 2026-12-21 in commit `0850134` ("Add public pages for
the NotebookLM MCP OAuth app") as a top-level `notebooklm-mcp/` directory.

Two problems followed. The directory name read like a project but held
something else - a site - and it sat one directory away from
`mcp/notebooklm-mcp-bridge/`, the server that gives the site its meaning.
Scanning the top level could not tell which of the two was the code.

The move was not forced by a tool. `actions/upload-pages-artifact` publishes
the *contents* of its `path:` input at the site root, so the live URLs depend
on the workflow setting, not on where the folder sits in the tree. The layout
could be fixed without touching a single URL.

## Decision

The top level is a fixed set of content directories, one per kind of content:

| Directory | Holds |
|---|---|
| `skills/` | skills that ship |
| `skills-draft/` | skills being written |
| `mcp/` | MCP servers, one bun package each |
| `pages/` | the published site: the catalogue at the root, one folder per app |
| `docs/` | decision records and documentation |
| `scripts/` | repository tooling |

`.github/` also sits at the top level. It holds the workflows rather than
content, and it is where GitHub expects CI configuration to live, so it is
outside the set above.

`AGENTS.md` also names `skills-reference/` as a reserved working area, but no
directory by that name has ever existed in this repository, so it is not part
of the fixed set until one does.

A new MCP project goes under `mcp/<project>/`. A new skill goes under
`skills/<skill>/`. A published site goes under `pages/<project>/`. The
catalogue is the exception: it is `pages/index.html`, at the root, because it
is the home page of the site. The privacy and terms pages are a second
exception: they sit at `pages/` root (`pages/privacy.html`,
`pages/terms.html`) so a policy is never nested under the app it describes;
see [ADR 0003](0003-catalogue-site.md).

The NotebookLM MCP public pages move from `notebooklm-mcp/` to
`pages/notebooklm-mcp/`, and the Pages workflow's `path:` moves with them.
The `path:` moved again, to `pages/`, when the catalogue took the site root;
see ADR 0003.

## Why the pages live in `pages/` and not beside the bridge

The pages are a published artifact with their own audience: Google's OAuth
consent screen reads them from a domain the developer controls. They are not
part of the bridge's runtime, and the bridge does not read them.

Every directory under `mcp/` is a bun package holding one server's source. A
published site nested inside that source tree would sit inside the thing it
documents, and any archive of the package directory would carry it along.

## Why the live URLs did not change

`actions/upload-pages-artifact` with `path: X` publishes the contents of `X`
as the site root. Moving the folder changes where the files live in git; the
workflow's `path:` still points at the leaf folder that holds `index.html`,
so `https://tan-yong-sheng.github.io/skills/` and the `privacy.html` and
`terms.html` paths stay the same. No link on the OAuth consent screen needs
to be edited.

Amended by ADR 0003: the site root now serves the catalogue, so the NotebookLM
MCP home page is `https://tan-yong-sheng.github.io/skills/notebooklm-mcp/`.
The privacy policy and terms of service paths are unchanged.

## Consequences

- The published URLs are unchanged, with one exception: the NotebookLM MCP home
  page moved to `.../skills/notebooklm-mcp/` (ADR 0003).
- `AGENTS.md` carries the rule, so agents place new projects without asking.
- A future MCP project that needs an OAuth app gets `pages/<project>/` beside
  `mcp/<project>/`.
- The `github-pages` environment's allow-list must include `main` before the
  deploy-from-main change takes effect, or the Pages run is rejected. It held
  only `feat/notebooklm-public-pages` until 2026-12-22, when `main` was added.

## Alternatives considered

### Keep `notebooklm-mcp/` at the repository root

Rejected: it was the only top-level directory whose name read like a project
but held something else, and that ambiguity is what prompted this record.

### Move the pages into `mcp/notebooklm-mcp-bridge/`

Rejected: that directory is a bun package holding one server's source. The
pages are a separate published artifact, and any archive of the package
directory would carry them along with the code.

### Move the pages into `mcp/notebooklm-mcp/`

Rejected: it would split one project across two sibling directories under
`mcp/` - the server and the site that documents it - which is the same
ambiguity this decision removes, one level down.

### Put the pages in their own repository

Rejected: one repository, one Pages site, one authorised OAuth domain.

### Serve the whole repository root from Pages

Rejected: the root is the skills library. The site is the public face of one
MCP project, not of the repo.

Amended by ADR 0003: the site root is now the public face of the repo, as a
catalogue of what it ships. The library itself still does not live under
`pages/`.
