# NotebookLM MCP public pages

These static pages are the public home of **NotebookLM MCP**, a Model Context
Protocol bridge for Google NotebookLM.

GitHub Pages publishes the whole `pages/` directory at the site root, so the
live URLs are:

| Page | URL |
|---|---|
| Catalogue | <https://tan-yong-sheng.github.io/skills/> |
| NotebookLM MCP home | <https://tan-yong-sheng.github.io/skills/notebooklm-mcp/> |
| Privacy Policy | <https://tan-yong-sheng.github.io/skills/privacy.html> |
| Terms of Service | <https://tan-yong-sheng.github.io/skills/terms.html> |

The home page of the OAuth app is the NotebookLM MCP page, not the site root.
The Google Cloud console records that home page for the OAuth consent screen,
so it has to name `.../skills/notebooklm-mcp/`.

## Why these pages exist

Google requires every OAuth app that publishes in production to have a public
home page that describes the app and links to a privacy policy and terms of
service, all on a domain the developer controls. These pages satisfy that
requirement for the NotebookLM MCP OAuth app.

## What is not here

The bridge itself runs locally on the user's own machine. The pages are
static HTML only. The layout decision is recorded in
`docs/adr/0003-catalogue-site.md`.
