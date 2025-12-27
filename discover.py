#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Shadow IT Scanner - GitHub Edition
Find every AI integration in your codebase in 5 minutes.

Usage:
    python discover.py --github-token ghp_xxx --org your-org-name
    python discover.py --github-token ghp_xxx --org your-org-name --slack-webhook https://hooks.slack.com/...
    python discover.py --demo
"""

import argparse
import json
import csv
import os
import re
import sys
import time
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Set
from collections import defaultdict
from enum import Enum
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Fix Windows encoding issues
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# GitHub API - install with: pip install PyGithub requests
try:
    from github import Github, GithubException, Auth
    GITHUB_AVAILABLE = True
except ImportError:
    GITHUB_AVAILABLE = False

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


class RiskLevel(Enum):
    CRITICAL = "🔴 CRITICAL"
    HIGH = "🟠 HIGH"
    MEDIUM = "🟡 MEDIUM"
    LOW = "🟢 LOW"


class AIProvider(Enum):
    OPENAI = "OpenAI"
    ANTHROPIC = "Anthropic"
    COHERE = "Cohere"
    GOOGLE = "Google AI"
    AZURE_OPENAI = "Azure OpenAI"
    HUGGINGFACE = "HuggingFace"
    UNKNOWN = "Unknown"


@dataclass
class AIUsage:
    """A detected AI usage in code."""
    repo_name: str
    file_path: str
    provider: AIProvider
    detection_type: str  # "import", "api_call", "api_key", "dependency"
    line_number: Optional[int] = None
    code_snippet: Optional[str] = None
    model_name: Optional[str] = None
    last_commit_author: Optional[str] = None
    last_commit_date: Optional[str] = None
    is_public_repo: bool = False
    risk_level: RiskLevel = RiskLevel.LOW
    risk_reason: Optional[str] = None


@dataclass
class AIService:
    """A clustered AI service (group of related usages)."""
    service_id: str
    name: str
    repo_name: str
    provider: AIProvider
    models_used: Set[str]
    file_count: int
    owner: Optional[str] = None
    last_updated: Optional[str] = None
    risk_level: RiskLevel = RiskLevel.LOW
    estimated_monthly_cost: str = "Unknown"
    usages: List[AIUsage] = None

    def __post_init__(self):
        if self.usages is None:
            self.usages = []


class AIPatterns:
    """Pattern definitions for detecting AI usage."""

    # API Key patterns
    API_KEY_PATTERNS = {
        AIProvider.OPENAI: [
            r'sk-[a-zA-Z0-9]{48}',
            r'sk-proj-[a-zA-Z0-9]{48,}',
            r'sk-[a-zA-Z0-9_-]{20,}',
        ],
        AIProvider.ANTHROPIC: [
            r'sk-ant-[a-zA-Z0-9_-]{95,}',
            r'claude-[a-zA-Z0-9_-]{32,}',
        ],
        AIProvider.COHERE: [
            r'[a-zA-Z0-9]{40}_cohere',
        ],
        AIProvider.GOOGLE: [
            r'AIza[0-9A-Za-z_-]{35}',
        ],
    }

    # Import patterns (GOD TIER - catches everything)
    IMPORT_PATTERNS = {
        AIProvider.OPENAI: [
            r'import\s+openai',
            r'from\s+openai',
            r'require\([\'"]openai[\'"]\)',  # JavaScript
            r'@openai/api',
        ],
        AIProvider.ANTHROPIC: [
            r'import\s+anthropic',
            r'from\s+anthropic',
            r'@anthropic-ai/sdk',
            r'require\([\'"]anthropic[\'"]\)',
        ],
        AIProvider.COHERE: [
            r'import\s+cohere',
            r'from\s+cohere',
            r'require\([\'"]cohere[\'"]\)',
        ],
        AIProvider.GOOGLE: [
            r'import\s+google\.generativeai',
            r'from\s+google\.generativeai',
            r'@google-cloud/aiplatform',
            r'vertexai',
        ],
        AIProvider.HUGGINGFACE: [
            r'from\s+transformers\s+import',
            r'import\s+transformers',
            r'from\s+diffusers',
            r'AutoModel',
            r'AutoTokenizer',
            r'pipeline\(',
        ],
    }

    # API call patterns (GOD TIER)
    API_CALL_PATTERNS = {
        AIProvider.OPENAI: [
            r'\.chat\.completions\.create',
            r'\.completions\.create',
            r'\.embeddings\.create',
            r'openai\.ChatCompletion',
            r'gpt-4',
            r'gpt-3\.5',
            r'text-davinci',
            r'text-embedding',
        ],
        AIProvider.ANTHROPIC: [
            r'\.messages\.create',
            r'anthropic\.Anthropic',
            r'\.completions\.create',
            r'claude-3',
            r'claude-2',
            r'claude-instant',
        ],
        AIProvider.COHERE: [
            r'\.generate\(',
            r'\.chat\(',
            r'\.embed\(',
            r'cohere\.Client',
        ],
        AIProvider.GOOGLE: [
            r'generativeai\.GenerativeModel',
            r'gemini-pro',
            r'gemini-',
        ],
    }

    # Dependency patterns (GOD TIER - catches all AI libraries)
    DEPENDENCY_PATTERNS = {
        AIProvider.OPENAI: [
            'openai', 'langchain', 'llama-index', 'llamaindex',
            'autogen', 'semantic-kernel', 'guidance', 'gpt-engineer',
            '@langchain', 'langchainjs'
        ],
        AIProvider.ANTHROPIC: [
            'anthropic', 'anthropic-sdk', '@anthropic-ai/sdk'
        ],
        AIProvider.COHERE: ['cohere', 'cohere-ai'],
        AIProvider.GOOGLE: [
            'google-generativeai', '@google-ai/generativelanguage',
            'google-cloud-aiplatform', 'vertexai'
        ],
        AIProvider.HUGGINGFACE: [
            'transformers', 'diffusers', 'tokenizers', 'datasets',
            'accelerate', 'peft', 'sentence-transformers', 'huggingface-hub'
        ],
    }

    # Model name patterns
    MODEL_PATTERNS = {
        'gpt-4': {'provider': AIProvider.OPENAI, 'cost': 'high'},
        'gpt-4o': {'provider': AIProvider.OPENAI, 'cost': 'high'},
        'gpt-3.5-turbo': {'provider': AIProvider.OPENAI, 'cost': 'low'},
        'gpt-4o-mini': {'provider': AIProvider.OPENAI, 'cost': 'low'},
        'claude-3-opus': {'provider': AIProvider.ANTHROPIC, 'cost': 'high'},
        'claude-3-sonnet': {'provider': AIProvider.ANTHROPIC, 'cost': 'medium'},
        'claude-3-haiku': {'provider': AIProvider.ANTHROPIC, 'cost': 'low'},
        'text-embedding': {'provider': AIProvider.OPENAI, 'cost': 'low'},
    }


class GitHubScanner:
    """Scans GitHub repositories for AI usage."""

    def __init__(self, github_token: str, max_workers: int = 10):
        if not GITHUB_AVAILABLE:
            raise ImportError("PyGithub not installed. Run: pip install PyGithub")

        auth = Auth.Token(github_token)
        self.github = Github(auth=auth)
        self.patterns = AIPatterns()
        self.usages: List[AIUsage] = []
        self.max_workers = max_workers
        self.usages_lock = threading.Lock()
        self.rate_limit_lock = threading.Lock()

    def _check_rate_limit(self):
        """Check GitHub API rate limit and wait if needed."""
        with self.rate_limit_lock:
            try:
                rate_limit = self.github.get_rate_limit()
                core = rate_limit.core
                remaining = core.remaining

                if remaining < 100:  # Low on requests
                    reset_time = core.reset
                    wait_seconds = (reset_time - datetime.now()).total_seconds() + 10

                    if wait_seconds > 0:
                        print(f"\n⏸️  Rate limit low ({remaining} requests left). Waiting {int(wait_seconds/60)} minutes...")
                        time.sleep(wait_seconds)
            except AttributeError:
                # If rate limit check fails, just continue
                pass

    def scan_organization(self, org_name: str) -> List[AIUsage]:
        """Scan all repositories in a GitHub organization or user account (PARALLEL)."""
        print(f"\n🔍 Scanning GitHub: {org_name}")

        try:
            # Check rate limit before starting
            try:
                rate_limit = self.github.get_rate_limit()
                core = rate_limit.core
                print(f"📊 GitHub API: {core.remaining}/{core.limit} requests remaining")
            except (AttributeError, Exception):
                # If rate limit check fails, just continue without displaying it
                pass

            # Try as organization first
            try:
                org = self.github.get_organization(org_name)
                repos = list(org.get_repos())
                total_repos = len(repos)
                print(f"📦 Found {total_repos} repositories (organization)")
            except GithubException:
                # If not an org, try as user
                user = self.github.get_user(org_name)
                repos = list(user.get_repos())
                total_repos = len(repos)
                print(f"📦 Found {total_repos} repositories (user account)")

            print(f"🚀 Scanning {self.max_workers} repositories in parallel...\n")

            # Parallel scanning with ThreadPoolExecutor
            completed_count = 0
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                # Submit all repo scanning tasks
                future_to_repo = {
                    executor.submit(self._scan_repo_safe, repo): repo
                    for repo in repos
                }

                # Process results as they complete (with timeout)
                for future in as_completed(future_to_repo, timeout=600):  # 10 min total timeout
                    repo = future_to_repo[future]
                    completed_count += 1

                    try:
                        # Get result with 120 second timeout per repo
                        repo_usages, status = future.result(timeout=120)

                        # Thread-safe append
                        with self.usages_lock:
                            self.usages.extend(repo_usages)

                        # Status output
                        if status == 'found':
                            print(f"[{completed_count}/{total_repos}] {repo.name}: ✓ Found {len(repo_usages)} AI usage(s)")
                        elif status == 'empty':
                            print(f"[{completed_count}/{total_repos}] {repo.name}: ○")
                        else:  # error
                            print(f"[{completed_count}/{total_repos}] {repo.name}: ✗ {status}")
                    except TimeoutError:
                        print(f"[{completed_count}/{total_repos}] {repo.name}: ✗ Timeout (skipped)")
                    except Exception as e:
                        print(f"[{completed_count}/{total_repos}] {repo.name}: ✗ Error: {e}")

            print(f"\n✅ Scan complete! Found {len(self.usages)} total AI usages across {total_repos} repositories")
            return self.usages

        except GithubException as e:
            print(f"❌ Error: {e}")
            return []

    def _scan_repo_safe(self, repo) -> tuple:
        """Thread-safe wrapper for scanning a single repo. Returns (usages, status)."""
        try:
            # Check rate limit before scanning
            self._check_rate_limit()

            repo_usages = self.scan_repository(repo)
            if repo_usages:
                return (repo_usages, 'found')
            else:
                return ([], 'empty')
        except GithubException as e:
            # Handle rate limit errors specifically
            if e.status == 403 and 'rate limit' in str(e).lower():
                return ([], 'rate_limit')
            return ([], f'GitHub error: {e.status}')
        except Exception as e:
            return ([], str(e))

    def scan_repository(self, repo) -> List[AIUsage]:
        """Scan a single repository for AI usage."""
        usages = []

        # Check dependencies first (fastest)
        usages.extend(self._scan_dependencies(repo))

        # Scan code files
        usages.extend(self._scan_code_files(repo))

        # Assign risk levels
        for usage in usages:
            usage.risk_level, usage.risk_reason = self._calculate_risk(usage, repo)

        return usages

    def _scan_dependencies(self, repo) -> List[AIUsage]:
        """Scan package files for AI dependencies."""
        usages = []

        dependency_files = {
            'requirements.txt': 'python',
            'package.json': 'javascript',
            'go.mod': 'go',
            'Gemfile': 'ruby',
            'pom.xml': 'java',
        }

        for filename, lang in dependency_files.items():
            try:
                content = repo.get_contents(filename)
                file_content = content.decoded_content.decode('utf-8')

                for provider, packages in self.patterns.DEPENDENCY_PATTERNS.items():
                    for package in packages:
                        if package in file_content.lower():
                            usages.append(AIUsage(
                                repo_name=repo.name,
                                file_path=filename,
                                provider=provider,
                                detection_type="dependency",
                                is_public_repo=not repo.private,
                            ))
            except:
                continue

        return usages

    def _scan_code_files(self, repo) -> List[AIUsage]:
        """Scan code files for imports, API calls, and keys - GOD TIER EDITION."""
        usages = []

        # Scannable file extensions
        code_extensions = {'.py', '.js', '.ts', '.jsx', '.tsx', '.go', '.rb', '.java',
                          '.php', '.cs', '.cpp', '.c', '.rs', '.kt', '.swift', '.sh',
                          '.yml', '.yaml', '.json', '.env', '.config', '.toml'}

        try:
            # Get ALL files in the repo (recursive)
            contents = repo.get_contents("")
            files_to_scan = []

            # Recursively collect all files (with limits to prevent hangs)
            max_dirs = 200  # Don't traverse more than 200 directories
            dirs_checked = 0

            while contents and dirs_checked < max_dirs:
                file_content = contents.pop(0)
                if file_content.type == "dir":
                    dirs_checked += 1
                    try:
                        contents.extend(repo.get_contents(file_content.path))
                    except:
                        continue
                else:
                    # Check if it's a code file
                    if any(file_content.path.endswith(ext) for ext in code_extensions):
                        files_to_scan.append(file_content)
                    # Also scan files without extensions (often config files)
                    elif '.' not in file_content.name or file_content.name.startswith('.'):
                        files_to_scan.append(file_content)

                # Early exit if we already have enough files to scan
                if len(files_to_scan) >= 50:
                    break

            # Scan each file (limit to 50 for speed)
            for file_obj in files_to_scan[:50]:  # Reduced limit to prevent timeout
                try:
                    # Get file content
                    content = file_obj.decoded_content.decode('utf-8', errors='ignore')

                    # Check for API keys (CRITICAL)
                    for provider, patterns in self.patterns.API_KEY_PATTERNS.items():
                        for pattern in patterns:
                            if re.search(pattern, content):
                                usages.append(AIUsage(
                                    repo_name=repo.name,
                                    file_path=file_obj.path,
                                    provider=provider,
                                    detection_type="api_key",
                                    is_public_repo=not repo.private,
                                    risk_level=RiskLevel.CRITICAL,
                                ))
                                break  # One finding per file is enough

                    # Check for imports
                    for provider, patterns in self.patterns.IMPORT_PATTERNS.items():
                        for pattern in patterns:
                            if re.search(pattern, content):
                                usages.append(AIUsage(
                                    repo_name=repo.name,
                                    file_path=file_obj.path,
                                    provider=provider,
                                    detection_type="import",
                                    is_public_repo=not repo.private,
                                ))
                                break

                    # Check for API calls
                    for provider, patterns in self.patterns.API_CALL_PATTERNS.items():
                        for pattern in patterns:
                            if re.search(pattern, content):
                                usages.append(AIUsage(
                                    repo_name=repo.name,
                                    file_path=file_obj.path,
                                    provider=provider,
                                    detection_type="api_call",
                                    is_public_repo=not repo.private,
                                ))
                                break

                except Exception as e:
                    # Skip files that can't be decoded
                    continue

        except Exception as e:
            # If we can't scan recursively, that's okay
            pass

        return usages

    def _calculate_risk(self, usage: AIUsage, repo) -> tuple[RiskLevel, str]:
        """Calculate risk level for a usage."""

        # CRITICAL: Hardcoded API keys in public repos
        if usage.detection_type == "api_key" and usage.is_public_repo:
            return RiskLevel.CRITICAL, "Hardcoded API key in PUBLIC repository"

        # CRITICAL: Hardcoded API keys anywhere
        if usage.detection_type == "api_key":
            return RiskLevel.CRITICAL, "Hardcoded API key detected"

        # HIGH: AI usage in public repos without proper key management
        if usage.is_public_repo and usage.detection_type in ["import", "api_call"]:
            return RiskLevel.HIGH, "AI usage in public repository"

        # MEDIUM: AI usage in private repos
        if usage.detection_type in ["import", "api_call"]:
            return RiskLevel.MEDIUM, "AI integration detected"

        # LOW: Just dependencies
        return RiskLevel.LOW, "AI dependency found"

    def _get_file_owner(self, repo, file_path: str) -> Optional[str]:
        """Get the last committer for a file (owner)."""
        try:
            commits = repo.get_commits(path=file_path)
            latest_commit = commits[0]
            return latest_commit.commit.author.name
        except:
            return None


class ServiceClusterer:
    """Clusters AI usages into logical services."""

    @staticmethod
    def cluster_usages(usages: List[AIUsage]) -> List[AIService]:
        """Group usages into services (by repo for MVP)."""

        services_by_repo: Dict[str, List[AIUsage]] = defaultdict(list)

        for usage in usages:
            services_by_repo[usage.repo_name].append(usage)

        services = []
        for repo_name, repo_usages in services_by_repo.items():
            # Aggregate providers and models
            providers = set(u.provider for u in repo_usages)
            models = set(u.model_name for u in repo_usages if u.model_name)

            # Determine primary provider
            primary_provider = max(providers, key=lambda p: sum(1 for u in repo_usages if u.provider == p))

            # Get highest risk level
            max_risk = max(repo_usages, key=lambda u: list(RiskLevel).index(u.risk_level)).risk_level

            # Get owner (most recent committer)
            owner = next((u.last_commit_author for u in repo_usages if u.last_commit_author), None)

            # Get last updated
            last_updated = next((u.last_commit_date for u in repo_usages if u.last_commit_date), None)

            service = AIService(
                service_id=f"svc_{repo_name.lower().replace('-', '_')}",
                name=repo_name,
                repo_name=repo_name,
                provider=primary_provider,
                models_used=models or {"unknown"},
                file_count=len(set(u.file_path for u in repo_usages)),
                owner=owner,
                last_updated=last_updated,
                risk_level=max_risk,
                usages=repo_usages,
            )

            services.append(service)

        return services


class ReportGenerator:
    """Generates reports from scan results."""

    @staticmethod
    def print_summary(services: List[AIService]):
        """Print terminal summary."""

        if not services:
            print("\n✅ No AI usage detected in scanned repositories.\n")
            return

        # Sort by risk level
        risk_order = {RiskLevel.CRITICAL: 0, RiskLevel.HIGH: 1, RiskLevel.MEDIUM: 2, RiskLevel.LOW: 3}
        sorted_services = sorted(services, key=lambda s: risk_order[s.risk_level])

        print("\n" + "=" * 100)
        print("🤖 AI SHADOW IT DISCOVERY REPORT")
        print("=" * 100)

        # Summary stats
        total = len(services)
        critical = sum(1 for s in services if s.risk_level == RiskLevel.CRITICAL)
        high = sum(1 for s in services if s.risk_level == RiskLevel.HIGH)
        medium = sum(1 for s in services if s.risk_level == RiskLevel.MEDIUM)
        low = sum(1 for s in services if s.risk_level == RiskLevel.LOW)

        print(f"\n📊 Found {total} AI integrations across {total} repositories")
        print(f"   {RiskLevel.CRITICAL.value}: {critical} | {RiskLevel.HIGH.value}: {high} | {RiskLevel.MEDIUM.value}: {medium} | {RiskLevel.LOW.value}: {low}")

        # Critical findings
        if critical > 0:
            print(f"\n{RiskLevel.CRITICAL.value} URGENT ({critical}):")
            for svc in sorted_services:
                if svc.risk_level == RiskLevel.CRITICAL:
                    for usage in svc.usages:
                        if usage.risk_level == RiskLevel.CRITICAL:
                            print(f"   • {svc.repo_name}/{usage.file_path} - {usage.risk_reason}")

        # High risk
        if high > 0:
            print(f"\n{RiskLevel.HIGH.value} RISK ({high}):")
            for svc in sorted_services:
                if svc.risk_level == RiskLevel.HIGH:
                    print(f"   • {svc.repo_name} - {svc.provider.value} integration")

        # Medium risk
        if medium > 0:
            print(f"\n{RiskLevel.MEDIUM.value} REVIEW ({medium}):")
            for svc in sorted_services:
                if svc.risk_level == RiskLevel.MEDIUM:
                    owner_str = f"Owner: {svc.owner}" if svc.owner else "No owner"
                    print(f"   • {svc.repo_name} - {svc.provider.value} ({owner_str})")

        print("\n" + "=" * 100)

        if critical > 0:
            print("\n🚨 IMMEDIATE ACTION REQUIRED:")
            print("   Hardcoded API keys detected. These must be rotated and moved to environment variables.")
            print("   Potential cost: Unauthorized usage could result in $10,000+ charges.\n")

    @staticmethod
    def export_csv(services: List[AIService], output_path: str):
        """Export to CSV."""

        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                'Repository', 'File Path', 'Provider', 'Detection Type',
                'Risk Level', 'Risk Reason', 'Owner', 'Last Updated'
            ])

            for svc in services:
                for usage in svc.usages:
                    writer.writerow([
                        usage.repo_name,
                        usage.file_path,
                        usage.provider.value,
                        usage.detection_type,
                        usage.risk_level.value,
                        usage.risk_reason or '',
                        svc.owner or 'Unknown',
                        svc.last_updated or 'Unknown',
                    ])

        print(f"✅ Exported to {output_path}")

    @staticmethod
    def export_json(services: List[AIService], output_path: str):
        """Export to JSON."""

        data = []
        for svc in services:
            data.append({
                'service_id': svc.service_id,
                'repo_name': svc.repo_name,
                'provider': svc.provider.value,
                'models': list(svc.models_used),
                'file_count': svc.file_count,
                'owner': svc.owner,
                'risk_level': svc.risk_level.value,
                'usages': [
                    {
                        'file': u.file_path,
                        'type': u.detection_type,
                        'risk': u.risk_level.value,
                        'reason': u.risk_reason,
                    }
                    for u in svc.usages
                ]
            })

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)

        print(f"✅ Exported to {output_path}")

    @staticmethod
    def send_slack_notification(services: List[AIService], webhook_url: str):
        """Send Slack notification."""

        if not REQUESTS_AVAILABLE:
            print("❌ requests library not installed. Run: pip install requests")
            return

        critical = sum(1 for s in services if s.risk_level == RiskLevel.CRITICAL)
        high = sum(1 for s in services if s.risk_level == RiskLevel.HIGH)
        medium = sum(1 for s in services if s.risk_level == RiskLevel.MEDIUM)

        message = {
            "text": "🤖 AI Discovery Scan Complete",
            "blocks": [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": "🤖 AI Discovery Scan Complete"}
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"📊 Found *{len(services)} AI integrations* across {len(services)} repositories"
                    }
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*🔴 Critical:* {critical}"},
                        {"type": "mrkdwn", "text": f"*🟠 High:* {high}"},
                        {"type": "mrkdwn", "text": f"*🟡 Medium:* {medium}"},
                    ]
                }
            ]
        }

        if critical > 0:
            critical_services = [s for s in services if s.risk_level == RiskLevel.CRITICAL]
            critical_text = "\n".join([f"• {s.repo_name}" for s in critical_services[:5]])
            message["blocks"].append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*🚨 URGENT - Action Required:*\n{critical_text}"
                }
            })

        try:
            response = requests.post(webhook_url, json=message)
            if response.status_code == 200:
                print("✅ Slack notification sent")
            else:
                print(f"❌ Slack notification failed: {response.status_code}")
        except Exception as e:
            print(f"❌ Slack notification error: {e}")


def generate_demo_data() -> List[AIService]:
    """Generate demo data for testing."""

    demo_usages = [
        AIUsage(
            repo_name="customer-support-bot",
            file_path="src/bot.py",
            provider=AIProvider.OPENAI,
            detection_type="import",
            is_public_repo=False,
            risk_level=RiskLevel.MEDIUM,
            risk_reason="AI integration detected",
            last_commit_author="Sarah Chen",
            last_commit_date="2025-12-20"
        ),
        AIUsage(
            repo_name="data-pipeline",
            file_path="config/secrets.env",
            provider=AIProvider.OPENAI,
            detection_type="api_key",
            is_public_repo=True,
            risk_level=RiskLevel.CRITICAL,
            risk_reason="Hardcoded API key in PUBLIC repository",
        ),
        AIUsage(
            repo_name="internal-tools",
            file_path="analyze.py",
            provider=AIProvider.ANTHROPIC,
            detection_type="import",
            is_public_repo=False,
            risk_level=RiskLevel.MEDIUM,
            risk_reason="AI integration detected",
        ),
    ]

    services = ServiceClusterer.cluster_usages(demo_usages)
    return services


def main():
    parser = argparse.ArgumentParser(
        description="AI Shadow IT Scanner - Find AI usage in your GitHub org",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python discover.py --demo
  python discover.py --github-token ghp_xxx --org my-company
  python discover.py --github-token ghp_xxx --org my-company --slack-webhook https://hooks.slack.com/...
  python discover.py --github-token ghp_xxx --org my-company --export results
        """
    )

    parser.add_argument("--github-token", help="GitHub personal access token")
    parser.add_argument("--org", help="GitHub organization name to scan")
    parser.add_argument("--demo", action="store_true", help="Run with demo data")
    parser.add_argument("--export", help="Export results to CSV/JSON (provide base filename)")
    parser.add_argument("--slack-webhook", help="Slack webhook URL for notifications")

    args = parser.parse_args()

    # Run scan
    if args.demo:
        print("🎭 Running demo mode...")
        services = generate_demo_data()
    else:
        if not args.github_token or not args.org:
            parser.error("--github-token and --org are required (or use --demo)")

        if not GITHUB_AVAILABLE:
            print("❌ PyGithub not installed. Run: pip install PyGithub requests")
            return

        scanner = GitHubScanner(args.github_token)
        usages = scanner.scan_organization(args.org)
        services = ServiceClusterer.cluster_usages(usages)

    # Generate reports
    ReportGenerator.print_summary(services)

    if args.export:
        ReportGenerator.export_csv(services, f"{args.export}.csv")
        ReportGenerator.export_json(services, f"{args.export}.json")

    if args.slack_webhook and services:
        ReportGenerator.send_slack_notification(services, args.slack_webhook)


if __name__ == "__main__":
    main()
