# AI Shadow IT Scanner

Discover AI usage across your GitHub organization in minutes.

## Install

```bash
pip install -r requirements.txt
```

## Quick Start

### Web Dashboard
```bash
python app.py
```
Open http://localhost:5000 → Click "Try Demo" or enter your GitHub token

### Command Line
```bash
python discover.py --demo
python discover.py --github-token YOUR_TOKEN --org YOUR_ORG
```

## What It Finds

- 🔴 Hardcoded API keys (OpenAI, Anthropic, Cohere)
- 🟡 AI libraries (LangChain, LlamaIndex, Transformers)
- 🟠 Direct API calls to LLM services
- 🟢 AI dependencies in package files

## GitHub Token

Get one at https://github.com/settings/tokens with `repo` scope

## Performance

- 24 repos: ~2-3 minutes (was 30 min)
- 100 repos: ~10 minutes (was 2+ hours)
- **10x faster** with parallel scanning

## Rate Limits?

Check your quota:
```bash
python scripts/check_rate_limit.py YOUR_TOKEN
```

Hit limits? Use conservative mode:
```bash
python scripts/scan_conservative.py YOUR_TOKEN YOUR_ORG
```

## Export

```bash
python discover.py --github-token TOKEN --org ORG --export results
# Creates results.csv and results.json
```

## Issues?

- **403 errors**: Hit rate limit, wait 1 hour
- **Slow scan**: Large repos timeout after 2 min (normal)
- **No module**: Run `pip install PyGithub requests Flask`

## License

MIT
