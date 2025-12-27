#!/usr/bin/env python3
"""Quick script to check your GitHub API rate limit."""

import sys
from github import Github, Auth

if len(sys.argv) < 2:
    print("Usage: python check_rate_limit.py YOUR_GITHUB_TOKEN")
    sys.exit(1)

token = sys.argv[1]

try:
    auth = Auth.Token(token)
    g = Github(auth=auth)
    rate_limit = g.get_rate_limit()

    core = rate_limit.core

    print("\n" + "="*60)
    print("GitHub API Rate Limit Status")
    print("="*60)
    print(f"Limit:     {core.limit} requests/hour")
    print(f"Used:      {core.limit - core.remaining} requests")
    print(f"Remaining: {core.remaining} requests")
    print(f"Resets at: {core.reset}")
    print("="*60)

    if core.remaining < 100:
        from datetime import datetime
        wait_minutes = (core.reset - datetime.now()).total_seconds() / 60
        print(f"\n⚠️  WARNING: Only {core.remaining} requests left!")
        print(f"⏰  Rate limit resets in {int(wait_minutes)} minutes")
        print(f"\n💡 Recommendation: Wait {int(wait_minutes)} minutes before scanning again")
    elif core.remaining < 500:
        print(f"\n⚠️  CAUTION: Running low on requests ({core.remaining} left)")
        print("💡 Consider reducing max_workers or waiting for reset")
    else:
        print(f"\n✅ Good to go! {core.remaining} requests available")

except Exception as e:
    print(f"❌ Error: {e}")
