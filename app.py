#!/usr/bin/env python3
"""
AI Shadow IT Scanner - Web Dashboard
Simple, clean interface for CTOs and security teams.
"""

from flask import Flask, render_template, request, jsonify, send_file
import sys
import os
import json
from datetime import datetime
import io
import csv

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from discover import (
    GitHubScanner, ServiceClusterer, RiskLevel,
    generate_demo_data, AIService, AIUsage, AIProvider
)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-key-change-in-production'

# Store last scan results in memory (use Redis/DB in production)
last_scan_results = None


@app.route('/')
def index():
    """Main dashboard page."""
    return render_template('index.html')


@app.route('/scan', methods=['POST'])
def scan():
    """Run a GitHub scan."""
    global last_scan_results

    data = request.json
    use_demo = data.get('demo', False)
    github_token = data.get('github_token')
    org_name = data.get('org_name')

    try:
        if use_demo:
            # Use demo data
            services = generate_demo_data()
            org_name = 'Demo Organization'
        else:
            # Validate token
            if not github_token:
                return jsonify({'error': 'GitHub token required'}), 400

            # If no org name provided, get authenticated user's username
            if not org_name or org_name.strip() == '':
                try:
                    from github import Github, Auth
                    auth = Auth.Token(github_token)
                    g = Github(auth=auth)
                    user = g.get_user()
                    org_name = user.login
                except Exception as e:
                    return jsonify({'error': f'Invalid GitHub token: {str(e)}'}), 400

            # Run actual scan
            scanner = GitHubScanner(github_token)
            usages = scanner.scan_organization(org_name)
            services = ServiceClusterer.cluster_usages(usages)

        # Convert to JSON-serializable format
        results = {
            'scan_date': datetime.now().isoformat(),
            'org_name': org_name if not use_demo else 'Demo Organization',
            'is_demo': use_demo,
            'services': [serialize_service(svc) for svc in services],
            'summary': calculate_summary(services)
        }

        last_scan_results = results

        return jsonify(results)

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/export/<format>')
def export(format):
    """Export last scan results."""
    global last_scan_results

    if not last_scan_results:
        return jsonify({'error': 'No scan results available'}), 404

    if format == 'json':
        return jsonify(last_scan_results)

    elif format == 'csv':
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)

        # Header
        writer.writerow([
            'Repository', 'Provider', 'Risk Level', 'File Count',
            'Owner', 'Models Used', 'Last Updated'
        ])

        # Rows
        for svc in last_scan_results['services']:
            writer.writerow([
                svc['repo_name'],
                svc['provider'],
                svc['risk_level'],
                svc['file_count'],
                svc['owner'] or 'Unknown',
                ', '.join(svc['models_used']),
                svc['last_updated'] or 'Unknown'
            ])

        # Convert to bytes for download
        output.seek(0)
        return send_file(
            io.BytesIO(output.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'ai-scan-{datetime.now().strftime("%Y%m%d")}.csv'
        )

    else:
        return jsonify({'error': 'Invalid format'}), 400


def serialize_service(service: AIService) -> dict:
    """Convert AIService to JSON-serializable dict."""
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
        'estimated_monthly_cost': service.estimated_monthly_cost,
        'usages': [
            {
                'file_path': u.file_path,
                'detection_type': u.detection_type,
                'risk_level': u.risk_level.value,
                'risk_reason': u.risk_reason,
            }
            for u in (service.usages or [])
        ]
    }


def calculate_summary(services: list) -> dict:
    """Calculate summary statistics."""
    total = len(services)

    risk_counts = {
        'critical': sum(1 for s in services if '🔴' in s.risk_level.value),
        'high': sum(1 for s in services if '🟠' in s.risk_level.value),
        'medium': sum(1 for s in services if '🟡' in s.risk_level.value),
        'low': sum(1 for s in services if '🟢' in s.risk_level.value),
    }

    # Provider breakdown
    providers = {}
    for s in services:
        provider = s.provider.value
        providers[provider] = providers.get(provider, 0) + 1

    # Ownership stats
    unowned = sum(1 for s in services if not s.owner)
    owned = total - unowned

    return {
        'total_services': total,
        'risk_counts': risk_counts,
        'providers': providers,
        'owned': owned,
        'unowned': unowned,
        'ownership_percentage': round((owned / total * 100) if total > 0 else 0, 1)
    }


if __name__ == '__main__':
    print("\n" + "="*60)
    print("🚀 AI Shadow IT Scanner - Web Dashboard")
    print("="*60)
    print("\n📊 Dashboard running at: http://localhost:5000")
    print("\n💡 Quick Start:")
    print("   1. Open http://localhost:5000 in your browser")
    print("   2. Click 'Try Demo' to see sample data")
    print("   3. Enter GitHub token + org name for real scan")
    print("\n" + "="*60 + "\n")

    app.run(debug=True, host='0.0.0.0', port=5000)
