"""
AI Shadow IT Scanner - High-Performance GitHub Scanner
Uses Git Trees API for 10-50x faster scanning.
"""

import re
import time
import logging
import threading
import requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

from app.models import AIUsage, AIService, RiskLevel, AIProvider
from app.patterns import AIPatterns

logger = logging.getLogger(__name__)

# Optional PyGithub for repo listing
try:
    from github import Github, GithubException, Auth
    GITHUB_AVAILABLE = True
except ImportError:
    GITHUB_AVAILABLE = False


class GitHubScanner:
    """High-performance GitHub scanner using Git Trees API."""

    DEFAULT_MAX_WORKERS = 10
    MAX_FILE_SIZE_BYTES = 500_000  # 500KB max file size
    SCAN_EXTENSIONS = {'.py', '.js', '.ts', '.jsx', '.tsx', '.go', '.rb', '.java',
                       '.php', '.cs', '.rs', '.kt', '.swift', '.env', '.yaml', '.yml',
                       '.json', '.toml', '.config'}

    def __init__(self, github_token: str, max_workers: int = DEFAULT_MAX_WORKERS):
        if not GITHUB_AVAILABLE:
            raise ImportError("PyGithub not installed. Run: pip install PyGithub")

        self.token = github_token
        self.headers = {
            'Authorization': f'token {github_token}',
            'Accept': 'application/vnd.github.v3+json'
        }
        self.raw_headers = {'Authorization': f'token {github_token}'}
        
        auth = Auth.Token(github_token)
        self.github = Github(auth=auth)
        self.patterns = AIPatterns()
        self.max_workers = max_workers
        self.usages_lock = threading.Lock()
        self.usages: List[AIUsage] = []
        self.files_scanned = 0
        self.repos_scanned = 0

    def scan_organization(self, org_name: str) -> dict:
        """Scan all repositories and return rich scan results."""
        logger.info(f"🚀 Starting scan for: {org_name}")
        start_time = time.time()

        try:
            # Get repos
            try:
                org = self.github.get_organization(org_name)
                repos = list(org.get_repos())
            except GithubException:
                user = self.github.get_user(org_name)
                repos = list(user.get_repos())

            total_repos = len(repos)
            logger.info(f"📦 Found {total_repos} repositories")

            # Parallel scan
            completed = 0
            repos_with_ai = 0
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {executor.submit(self._scan_repo_fast, repo): repo for repo in repos}

                for future in as_completed(futures):
                    repo = futures[future]
                    completed += 1
                    try:
                        repo_usages, files_count = future.result(timeout=60)
                        self.files_scanned += files_count
                        self.repos_scanned += 1
                        if repo_usages:
                            repos_with_ai += 1
                            with self.usages_lock:
                                self.usages.extend(repo_usages)
                            logger.info(f"[{completed}/{total_repos}] {repo.name}: {len(repo_usages)} findings")
                    except Exception as e:
                        logger.warning(f"[{completed}/{total_repos}] {repo.name}: {str(e)[:40]}")

            elapsed = time.time() - start_time

            # Return rich scan result
            return {
                'usages': self.usages,
                'stats': {
                    'total_repos': total_repos,
                    'repos_scanned': self.repos_scanned,
                    'repos_with_ai': repos_with_ai,
                    'files_scanned': self.files_scanned,
                    'scan_duration_seconds': round(elapsed, 1),
                    'findings_count': len(self.usages),
                }
            }

        except GithubException as e:
            logger.error(f"GitHub API Error: {e}")
            return []

    def _scan_repo_fast(self, repo) -> Tuple[List[AIUsage], int]:
        """Scan a single repo using Git Trees API. Returns (usages, files_scanned)."""
        usages = []
        files_scanned = 0
        
        try:
            if repo.name in ['AI-Shadow-Scanner', 'Orca']:
                return ([], 0)

            default_branch = repo.default_branch or 'main'
            owner = repo.owner.login
            repo_name = repo.name
            
            # Get last committer from repo
            last_committer = None
            last_commit_date = None
            try:
                commits = list(repo.get_commits()[:1])
                if commits:
                    last_committer = commits[0].commit.author.name
                    last_commit_date = commits[0].commit.author.date.strftime('%Y-%m-%d')
            except:
                pass

            # Use Git Trees API
            tree_url = f"https://api.github.com/repos/{owner}/{repo_name}/git/trees/{default_branch}?recursive=1"
            response = requests.get(tree_url, headers=self.headers, timeout=30)
            
            if response.status_code != 200:
                return ([], 0)

            tree_data = response.json()
            files = tree_data.get('tree', [])

            files_to_scan = [
                f for f in files 
                if f['type'] == 'blob' 
                and any(f['path'].endswith(ext) for ext in self.SCAN_EXTENSIONS)
                and f.get('size', 0) < self.MAX_FILE_SIZE_BYTES
            ][:50]

            files_scanned = len(files_to_scan)

            for file_info in files_to_scan:
                file_path = file_info['path']
                try:
                    content = self._get_raw_content(owner, repo_name, default_branch, file_path)
                    if content:
                        file_usages = self._scan_content(content, repo_name, file_path, not repo.private, last_committer, last_commit_date)
                        usages.extend(file_usages)
                except:
                    continue

            # Scan dependency files
            dep_usages = self._scan_dependencies_fast(owner, repo_name, default_branch, not repo.private)
            for u in dep_usages:
                u.last_commit_author = last_committer
                u.last_commit_date = last_commit_date
            usages.extend(dep_usages)

            # Calculate risk
            for usage in usages:
                usage.risk_level, usage.risk_reason = self._calculate_risk(usage)

        except Exception as e:
            logger.debug(f"Error scanning {repo.name}: {e}")

        return (usages, files_scanned)

    def _get_raw_content(self, owner: str, repo: str, branch: str, path: str) -> Optional[str]:
        """Fetch file content from raw.githubusercontent.com (no rate limits)."""
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        try:
            response = requests.get(url, headers=self.raw_headers, timeout=10)
            if response.status_code == 200:
                return response.text
        except Exception:
            pass
        return None

    def _scan_dependencies_fast(self, owner: str, repo: str, branch: str, is_public: bool) -> List[AIUsage]:
        """Scan dependency files for AI packages."""
        usages = []
        dep_files = ['requirements.txt', 'package.json', 'go.mod', 'Gemfile', 'pom.xml']

        for filename in dep_files:
            content = self._get_raw_content(owner, repo, branch, filename)
            if content:
                content_lower = content.lower()
                for provider, packages in self.patterns.DEPENDENCY_PATTERNS.items():
                    for package in packages:
                        if package.lower() in content_lower:
                            usages.append(AIUsage(
                                repo_name=repo,
                                file_path=filename,
                                provider=provider,
                                detection_type="dependency",
                                is_public_repo=is_public,
                            ))
                            break

        return usages

    def _scan_content(self, content: str, repo_name: str, file_path: str, is_public: bool, committer: str = None, commit_date: str = None) -> List[AIUsage]:
        """Scan file content for AI patterns and extract model names."""
        usages = []
        
        # Model name patterns to detect actual model names
        MODEL_PATTERNS = {
            r'gpt-4[o\-turbo\-preview]*': 'GPT-4',
            r'gpt-3\.5-turbo': 'GPT-3.5',
            r'claude-3[-\w]*': 'Claude 3',
            r'claude-2': 'Claude 2',
            r'gemini-pro': 'Gemini Pro',
            r'gemini-ultra': 'Gemini Ultra',
            r'command-r': 'Command-R',
            r'llama-2': 'Llama 2',
            r'llama-3': 'Llama 3',
            r'mistral': 'Mistral',
            r'text-embedding-ada': 'Ada Embeddings',
            r'dall-e-3': 'DALL-E 3',
            r'whisper': 'Whisper',
        }
        
        # Detect model names
        detected_models = set()
        for pattern, model_name in MODEL_PATTERNS.items():
            if re.search(pattern, content, re.IGNORECASE):
                detected_models.add(model_name)

        # API Keys (Critical)
        for provider, patterns in self.patterns.API_KEY_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, content):
                    usages.append(AIUsage(
                        repo_name=repo_name,
                        file_path=file_path,
                        provider=provider,
                        detection_type="api_key",
                        is_public_repo=is_public,
                        risk_level=RiskLevel.CRITICAL,
                        model_name=', '.join(detected_models) if detected_models else None,
                        last_commit_author=committer,
                        last_commit_date=commit_date,
                    ))
                    break

        # Imports
        for provider, patterns in self.patterns.IMPORT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, content):
                    usages.append(AIUsage(
                        repo_name=repo_name,
                        file_path=file_path,
                        provider=provider,
                        detection_type="import",
                        is_public_repo=is_public,
                        model_name=', '.join(detected_models) if detected_models else None,
                        last_commit_author=committer,
                        last_commit_date=commit_date,
                    ))
                    break

        # API Calls
        for provider, patterns in self.patterns.API_CALL_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, content):
                    usages.append(AIUsage(
                        repo_name=repo_name,
                        file_path=file_path,
                        provider=provider,
                        detection_type="api_call",
                        is_public_repo=is_public,
                        model_name=', '.join(detected_models) if detected_models else None,
                        last_commit_author=committer,
                        last_commit_date=commit_date,
                    ))
                    break

        return usages

        return usages

    def _calculate_risk(self, usage: AIUsage) -> Tuple[RiskLevel, str]:
        """Calculate risk level based on detection type and visibility."""
        if usage.detection_type == "api_key":
            if usage.is_public_repo:
                return RiskLevel.CRITICAL, "Hardcoded API key in PUBLIC repository"
            return RiskLevel.CRITICAL, "Hardcoded API key detected"

        if usage.is_public_repo and usage.detection_type in ["import", "api_call"]:
            return RiskLevel.HIGH, "AI usage in public repository"

        if usage.detection_type in ["import", "api_call"]:
            return RiskLevel.MEDIUM, "AI integration detected"

        return RiskLevel.LOW, "AI dependency found"


class ServiceClusterer:
    """Clusters AI usages into logical services."""

    @staticmethod
    def cluster_usages(usages: List[AIUsage]) -> List[AIService]:
        """Group usages into services (by repo)."""
        services_by_repo: Dict[str, List[AIUsage]] = defaultdict(list)

        for usage in usages:
            services_by_repo[usage.repo_name].append(usage)

        services = []
        for repo_name, repo_usages in services_by_repo.items():
            providers = set(u.provider for u in repo_usages)
            models = set(u.model_name for u in repo_usages if u.model_name)

            primary_provider = max(providers, key=lambda p: sum(1 for u in repo_usages if u.provider == p))

            risk_order = {RiskLevel.CRITICAL: 3, RiskLevel.HIGH: 2, RiskLevel.MEDIUM: 1, RiskLevel.LOW: 0}
            max_risk = max(repo_usages, key=lambda u: risk_order[u.risk_level]).risk_level

            owner = next((u.last_commit_author for u in repo_usages if u.last_commit_author), None)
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
