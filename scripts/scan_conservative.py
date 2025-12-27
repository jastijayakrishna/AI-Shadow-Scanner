#!/usr/bin/env python3
"""
Conservative scanner - Uses minimal API calls
Use this if you keep hitting rate limits
"""

import sys
from discover import GitHubScanner

if len(sys.argv) < 3:
    print("Usage: python scan_conservative.py GITHUB_TOKEN ORG_NAME")
    sys.exit(1)

token = sys.argv[1]
org_name = sys.argv[2]

print("\n🐌 CONSERVATIVE MODE")
print("="*60)
print("Settings:")
print("  • Max workers: 3 (instead of 10)")
print("  • Files per repo: 20 (instead of 50)")
print("  • This is SLOW but won't hit rate limits")
print("="*60 + "\n")

# Ultra-conservative settings
scanner = GitHubScanner(token, max_workers=3)
usages = scanner.scan_organization(org_name)

print(f"\n✅ Found {len(usages)} AI usages")
print("💡 Use the web dashboard to view results")
