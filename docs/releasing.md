# Releasing

A release is one pushed tag. `.github/workflows/release.yml` then runs the tests, builds the
package, publishes it to [PyPI](https://pypi.org/p/chess-tournament-finder) and lists the MCP
server in the [MCP Registry](https://registry.modelcontextprotocol.io).

## One-time setup (before the first release)

1. **Make the repository public.** The MCP Registry and the Claude Code plugin both need it.
2. **PyPI trusted publisher.** Sign in to pypi.org (two-factor authentication is required), open
   *Your account → Publishing → Add a new pending publisher* and enter:
   - PyPI project name: `chess-tournament-finder`
   - Owner: `joelynli0110`
   - Repository name: `chess-tournament-finder`
   - Workflow name: `release.yml`
   - Environment name: `pypi`

   No API token is stored anywhere; PyPI trusts this workflow instead.
3. **GitHub environment.** In the repository settings, *Environments → New environment*, name it
   `pypi`. Optionally add yourself as a required reviewer, so every PyPI upload waits for a
   click.
4. **MCP Registry.** Nothing to set up: the workflow signs in with GitHub OIDC, which grants the
   `io.github.joelynli0110/*` namespace. The registry checks that the PyPI README contains the
   line `<!-- mcp-name: io.github.joelynli0110/chess-tournament-finder -->` (top of
   `README.md`); keep it there.

## Every release

1. Set the same version in all three places:
   - `pyproject.toml` → `version`
   - `server.json` → `version` and `packages[0].version`
   - `plugin/.claude-plugin/plugin.json` → `version`

   Run `uv lock` so `uv.lock` picks up the new version. The workflow stops if a file disagrees
   with the tag.
2. Move the `CHANGELOG.md` entry from "unreleased" to today's date.
3. Commit, then tag and push:

       git tag v0.1.0
       git push origin v0.1.0

4. Watch the *Release* run in the Actions tab. Then create a GitHub Release from the tag with
   the changelog entry as its notes.

A tag cannot be published to PyPI twice. If a run fails after the PyPI upload, fix the cause
and re-run only the failed job; if the package itself is wrong, release a new patch version.

## After the first PyPI release

Switch the agent setup from the GitHub source to the PyPI package:

- `plugin/.mcp.json`: `args` → `["--from", "chess-tournament-finder", "ctf-mcp"]`
- `README.md`, "Other MCP clients": the same `args`
- Remove the `TODO(PyPI)` section from `plugin/README.md`
- Optionally add a PyPI quick start to the README, for example
  `uvx --from chess-tournament-finder uvicorn chess_tournament_finder.web.app:app`
