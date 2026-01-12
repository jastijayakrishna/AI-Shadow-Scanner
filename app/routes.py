"""
Orca - Route Controllers
"""

import uuid
import threading
import logging
from datetime import datetime, timedelta
from flask import render_template, request, jsonify, send_file
import io
import csv

from app.models import AIService, RiskLevel
from app.scanner import GitHubScanner, ServiceClusterer

logger = logging.getLogger(__name__)

# Session storage (use Redis in production)
active_scans = {}
active_scans_lock = threading.Lock()


def register_routes(app):
    """Register all routes with the Flask app."""

    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/scan', methods=['POST'])
    def scan():
        """Start a GitHub scan (async)."""
        cleanup_old_sessions()

        try:
            data = request.json
            if not data:
                return jsonify({'error': 'No data provided'}), 400

            session_id = str(uuid.uuid4())

            with active_scans_lock:
                active_scans[session_id] = {
                    'timestamp': datetime.now(),
                    'status': 'running',
                    'results': None,
                    'error': None
                }

            use_demo = data.get('demo', False)
            github_token = data.get('github_token', '').strip() if data.get('github_token') else None
            org_name = data.get('org_name', '').strip() if data.get('org_name') else None

            if not use_demo:
                is_valid, error = validate_github_token(github_token)
                if not is_valid:
                    return jsonify({'error': error}), 400
                is_valid, error = validate_org_name(org_name)
                if not is_valid:
                    return jsonify({'error': error}), 400

            thread = threading.Thread(
                target=run_scan_async,
                args=(session_id, use_demo, github_token, org_name)
            )
            thread.start()

            return jsonify({'session_id': session_id, 'status': 'running'})

        except Exception as e:
            logger.exception(f"Scan error: {e}")
            return jsonify({'error': 'An unexpected error occurred'}), 500

    @app.route('/scan/status/<session_id>')
    def scan_status(session_id):
        """Check scan status."""
        with active_scans_lock:
            if session_id not in active_scans:
                return jsonify({'error': 'Session not found'}), 404

            session = active_scans[session_id]
            return jsonify({
                'status': session['status'],
                'results': session['results'],
                'error': session.get('error')
            })

    @app.route('/export/<format>')
    def export(format):
        """Export scan results."""
        session_id = request.args.get('session_id')
        if not session_id:
            return jsonify({'error': 'Missing session_id'}), 400

        results = None
        with active_scans_lock:
            if session_id in active_scans:
                results = active_scans[session_id]['results']

        if not results:
            return jsonify({'error': 'Session not found'}), 404

        if format == 'json':
            return jsonify(results)

        elif format == 'csv':
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['Repository', 'Provider', 'Risk Level', 'File Count', 'Owner', 'Models'])

            for svc in results['services']:
                writer.writerow([
                    svc['repo_name'], svc['provider'], svc['risk_level'],
                    svc['file_count'], svc['owner'] or 'Unknown',
                    ', '.join(svc['models_used'])
                ])

            output.seek(0)
            return send_file(
                io.BytesIO(output.getvalue().encode('utf-8')),
                mimetype='text/csv',
                as_attachment=True,
                download_name=f'orca-scan-{datetime.now().strftime("%Y%m%d")}.csv'
            )

        return jsonify({'error': 'Invalid format'}), 400


def run_scan_async(session_id, use_demo, github_token, org_name):
    """Background scan worker."""
    try:
        scan_stats = None
        
        if use_demo:
            import time
            time.sleep(1)
            services = generate_demo_data()
            org_name = 'Demo Organization'
            scan_stats = {
                'total_repos': 15,
                'repos_scanned': 15,
                'repos_with_ai': 2,
                'files_scanned': 127,
                'scan_duration_seconds': 1.2,
                'findings_count': 3,
            }
        else:
            if not org_name:
                from github import Github, Auth
                auth = Auth.Token(github_token)
                g = Github(auth=auth)
                org_name = g.get_user().login

            logger.info(f"[{session_id}] Scanning: {org_name}")
            scanner = GitHubScanner(github_token)
            scan_result = scanner.scan_organization(org_name)
            usages = scan_result['usages']
            scan_stats = scan_result['stats']
            services = ServiceClusterer.cluster_usages(usages)

        results = {
            'scan_date': datetime.now().isoformat(),
            'org_name': org_name,
            'is_demo': use_demo,
            'scan_stats': scan_stats,
            'services': [serialize_service(s) for s in services],
            'summary': calculate_summary(services, scan_stats)
        }

        with active_scans_lock:
            if session_id in active_scans:
                active_scans[session_id]['status'] = 'completed'
                active_scans[session_id]['results'] = results

    except Exception as e:
        logger.exception(f"[{session_id}] Scan failed: {e}")
        with active_scans_lock:
            if session_id in active_scans:
                active_scans[session_id]['status'] = 'failed'
                active_scans[session_id]['error'] = str(e)


def cleanup_old_sessions():
    """Remove sessions older than 1 hour."""
    with active_scans_lock:
        now = datetime.now()
        expired = [s for s, d in active_scans.items() if now - d['timestamp'] > timedelta(hours=1)]
        for s in expired:
            del active_scans[s]


def validate_github_token(token):
    if not token:
        return False, "GitHub token required"
    valid_prefixes = ['ghp_', 'gho_', 'ghu_', 'ghs_', 'ghr_', 'github_pat_']
    if not any(token.startswith(p) for p in valid_prefixes):
        return False, "Invalid token format"
    if len(token) < 20 or len(token) > 255:
        return False, "Invalid token length"
    return True, ""


def validate_org_name(org_name):
    import re
    if not org_name:
        return True, ""
    if len(org_name) > 39:
        return False, "Org name too long"
    if not re.match(r'^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$', org_name):
        return False, "Invalid org name format"
    return True, ""


def serialize_service(service: AIService) -> dict:
    return {
        'service_id': service.service_id,
        'name': service.name,
        'repo_name': service.repo_name,
        'provider': service.provider.value,
        'models_used': list(service.models_used),
        'file_count': service.file_count,
        'owner': service.owner,
        'last_updated': service.last_updated,
        'risk_level': service.risk_level.value,
        'usages': [
            {'file_path': u.file_path, 'detection_type': u.detection_type,
             'risk_level': u.risk_level.value, 'risk_reason': u.risk_reason}
            for u in (service.usages or [])
        ]
    }


def calculate_summary(services, scan_stats=None):
    total = len(services)
    risk_counts = {
        'critical': sum(1 for s in services if '🔴' in s.risk_level.value),
        'high': sum(1 for s in services if '🟠' in s.risk_level.value),
        'medium': sum(1 for s in services if '🟡' in s.risk_level.value),
        'low': sum(1 for s in services if '🟢' in s.risk_level.value),
    }
    providers = {}
    models = {}
    for s in services:
        p = s.provider.value
        providers[p] = providers.get(p, 0) + 1
        for m in s.models_used:
            if m and m != 'unknown':
                models[m] = models.get(m, 0) + 1

    unowned = sum(1 for s in services if not s.owner)
    owned = total - unowned
    
    summary = {
        'total_services': total,
        'risk_counts': risk_counts,
        'providers': providers,
        'models': models,
        'owned': owned,
        'unowned': unowned,
    }
    
    # Merge scan stats if available
    if scan_stats:
        summary.update({
            'total_repos': scan_stats.get('total_repos', 0),
            'repos_scanned': scan_stats.get('repos_scanned', 0),
            'repos_with_ai': scan_stats.get('repos_with_ai', 0),
            'files_scanned': scan_stats.get('files_scanned', 0),
            'scan_duration_seconds': scan_stats.get('scan_duration_seconds', 0),
        })
    
    return summary


def generate_demo_data():
    """Generate demo data."""
    from app.models import AIUsage, AIProvider
    
    demo_usages = [
        AIUsage(
            repo_name="customer-support-bot",
            file_path="src/bot.py",
            provider=AIProvider.OPENAI,
            detection_type="import",
            is_public_repo=False,
            risk_level=RiskLevel.MEDIUM,
            risk_reason="AI integration detected",
            model_name="gpt-4"
        ),
        AIUsage(
            repo_name="data-pipeline",
            file_path="config/secrets.env",
            provider=AIProvider.ANTHROPIC,
            detection_type="api_key",
            is_public_repo=False,
            risk_level=RiskLevel.CRITICAL,
            risk_reason="Hardcoded API key detected",
        )
    ]
    return ServiceClusterer.cluster_usages(demo_usages)
