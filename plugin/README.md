# Claude Code plugin

Bundles the `find-tournaments` skill and the MCP server (`ctf-mcp`). Install instructions are
in the main README, section "Use with AI agents".

- `.claude-plugin/plugin.json`: plugin manifest
- `.mcp.json`: starts the MCP server with `uvx`; its data and page cache live in
  `${CLAUDE_PLUGIN_DATA}` (passed as `CTF_DATA_DIR`)
- `skills/find-tournaments/SKILL.md`: how the agent should use the tools

## TODO(PyPI): switch `.mcp.json` to the PyPI package

Until the package is on PyPI, `.mcp.json` installs the server from this GitHub repository
(`uvx --from git+https://github.com/joelynli0110/chess-tournament-finder ctf-mcp`). Once it is
published, change `args` to `["--from", "chess-tournament-finder", "ctf-mcp"]` (or pin a
version, `chess-tournament-finder==X.Y.Z`). JSON has no comments, so this note stands in for one. The full release steps are in
`docs/releasing.md`.
