# Security

The bridge runs on your PC with access to sensitive local data:

- **Claude credentials.** It reads `~/.claude/.credentials.json` and only writes to it when `GOTCHI_OAUTH_REFRESH=1` is set. The token is sent only to `api.anthropic.com` and `platform.claude.com`.
- **Transcripts.** It reads `~/.claude/projects/**/*.jsonl` for token counts. Their content never leaves the PC; the board receives only counters and short ASCII status lines such as the current tool name.
- **Hooks.** The HTTP server listens on `127.0.0.1` only and always answers `{}`, so it never approves, blocks or changes anything Claude Code does.
- **Mail (optional).** IMAP passwords come from your `.env`. Messages are read without being marked as read.
- **USB link.** The serial link carries no secrets, except a login code or link that you tap to copy.

If you find a vulnerability, please report it privately through GitHub's "Report a vulnerability" (Security → Advisories) rather than in a public issue.
