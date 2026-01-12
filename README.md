# 🐋 Orca

**It hunts for APIs.**

Orca scans your GitHub repositories to find exposed API keys, AI integrations, and shadow AI usage.

## Quick Start

```bash
pip install -r requirements.txt
python run.py
```

Open http://localhost:5000

## What It Finds

- 🔴 **Critical**: Hardcoded API keys (OpenAI, Anthropic, Cohere, Google AI)
- 🟠 **High**: AI usage in public repositories
- 🟡 **Medium**: AI integrations (imports, API calls)
- 🟢 **Low**: AI dependencies in package files

## GitHub Token

Get one at [github.com/settings/tokens](https://github.com/settings/tokens/new?scopes=repo&description=Orca)

Needs `repo` scope to scan private repos.

---

## ⚠️ Security Notice

This tool requires a GitHub Personal Access Token.

**Your token is:**
- ✅ Sent directly to GitHub API only
- ✅ Never stored in a database
- ✅ Never sent to any third party
- ✅ Deleted from memory after scan completes

**Recommendations:**
1. **Run locally only** — do not deploy on public servers without HTTPS
2. **Use minimum permissions** — only `repo` (read) and `read:org`
3. **Delete token after use** — revoke it when done scanning
4. **Never use tokens with write access** for this tool

**Token Scope Checklist:**
| Scope | Required | Why |
|-------|----------|-----|
| `repo` | ✅ Yes | Read repository contents |
| `read:org` | Optional | List org repositories |
| `write:*` | ❌ No | Never needed |

---

## License

MIT
