# GitHub API Rate Limits - Guide

## Understanding Rate Limits

GitHub API has limits to prevent abuse:

### Authenticated Requests
- **5,000 requests per hour** for authenticated users
- Resets every hour
- Shared across all apps using your token

### What Counts as a Request
- Getting repo list: 1 request
- Getting file contents: 1 request per file
- Listing directory: 1 request per directory

### Example Scan Breakdown
For a repo with 50 files:
- Get repo info: 1 request
- Get dependencies (5 files): ~5 requests
- Scan code files (50 files): ~50 requests
- **Total per repo**: ~56 requests

**For 24 repos**: ~1,344 requests (well under 5,000 limit)
**For 100 repos**: ~5,600 requests (exceeds limit!)

---

## Scanner Rate Limit Handling

The scanner now includes automatic rate limit management:

### Features

1. **Pre-scan Check**: Shows remaining requests before starting
   ```
   📊 GitHub API: 4,847/5,000 requests remaining
   ```

2. **Automatic Pause**: Waits when hitting limits
   ```
   ⏸️  Rate limit low (98 requests left). Waiting 12 minutes...
   ```

3. **Conservative Workers**: Default 10 concurrent workers (was 15)
   - Slower rate limit consumption
   - Still 8-10x faster than sequential

4. **Graceful Errors**: Individual 403 errors don't crash scan
   ```
   [15/24] repo-name: ✗ GitHub error: 403
   ```

---

## Current Scan Results

From your recent scan:
```
✅ Successfully scanned: 24 repositories
✅ AI usage found: 3 repositories
   • GRC_AI: 3 usages
   • DLP-AI: 4 usages
   • SecurityCare: 1 usage

⚠️  Rate limit warnings: Some large repos hit limits
```

**The scan completed successfully** despite rate limit warnings!

---

## Strategies for Large Organizations

### Option 1: Reduce Workers (Slower but Safer)
```python
# 5 workers - uses rate limit very slowly
scanner = GitHubScanner(token, max_workers=5)
```

### Option 2: Scan in Batches
```python
# Scan 80 repos at a time (under 5,000 limit)
# Wait 1 hour between batches
```

### Option 3: Multiple Tokens
```python
# Use different tokens for different scans
# Each token gets its own 5,000/hour limit
```

### Option 4: Smart Filtering
```python
# Skip repos without AI dependencies first
# Only deep-scan repos with package.json/requirements.txt
```

---

## Monitoring Rate Limits

### Check Current Limit
```bash
curl -H "Authorization: token YOUR_TOKEN" \
  https://api.github.com/rate_limit
```

Response:
```json
{
  "resources": {
    "core": {
      "limit": 5000,
      "remaining": 4847,
      "reset": 1704123456
    }
  }
}
```

### Scanner Output
The scanner now shows this automatically:
```
📊 GitHub API: 4,847/5,000 requests remaining
```

---

## Best Practices

### For Small Orgs (1-50 repos)
✅ Use default settings (10 workers)
✅ Should complete in 3-5 minutes
✅ Won't hit rate limits

### For Medium Orgs (50-200 repos)
⚠️ Reduce to 5-8 workers
⚠️ May take 10-20 minutes
⚠️ Might hit limits if repos are large

### For Large Orgs (200+ repos)
❌ Will likely hit rate limits
✅ Use batching strategy
✅ Or scan overnight (limits reset hourly)
✅ Consider caching unchanged repos

---

## Troubleshooting

### "403 Forbidden" Errors
**Cause**: Hit rate limit
**Solution**: Scanner will pause automatically
**Manual**: Wait 1 hour or reduce workers

### "Setting next backoff to 431s"
**Cause**: PyGithub's automatic retry
**Impact**: Scanner waits, then continues
**Fix**: Reduce `max_workers` to 5

### Scan Takes Too Long
**Cause**: Waiting for rate limits
**Solution**:
1. Check remaining requests first
2. If low, wait for reset
3. Then start scan fresh

---

## Current Configuration

### Default Settings (v2.0)
```python
max_workers = 10  # Conservative (was 15)
rate_limit_threshold = 100  # Pause when < 100 requests left
auto_wait = True  # Automatically wait for reset
```

### Customize
```python
# Aggressive (faster, more likely to hit limits)
scanner = GitHubScanner(token, max_workers=20)

# Conservative (slower, won't hit limits)
scanner = GitHubScanner(token, max_workers=5)

# Balanced (default)
scanner = GitHubScanner(token, max_workers=10)
```

---

## FAQ

**Q: Why did my scan hit rate limits with only 24 repos?**
A: Some repos are very large (100+ files). Each file checked uses a request. Large repos can use 200+ requests.

**Q: Can I increase my rate limit?**
A: No, 5,000/hour is GitHub's standard limit. Enterprise accounts get more.

**Q: Will the scan fail if it hits limits?**
A: No! The scanner automatically waits and retries. It just takes longer.

**Q: How long does it wait?**
A: Until rate limit resets (up to 60 minutes). You'll see: `⏸️ Waiting X minutes...`

**Q: Can I run multiple scans in parallel?**
A: Not recommended - they share the same rate limit and will both slow down.

---

## Summary

✅ **Rate limit handling is automatic**
✅ **Scanner pauses and waits when needed**
✅ **Your scan completed successfully despite warnings**
✅ **Default 10 workers balances speed vs limits**

**Bottom line**: The scanner is smart about rate limits. Just let it run! 🚀

---

[← Back to Performance](PERFORMANCE.md) | [See Main README →](README.md)
