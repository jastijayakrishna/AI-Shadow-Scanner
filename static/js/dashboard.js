// AI Shadow IT Scanner - Dashboard JavaScript
// Simple, clean, functional

let currentResults = null;

// Initialize
document.addEventListener('DOMContentLoaded', function() {
    // Demo button
    document.getElementById('demoBtn').addEventListener('click', runDemoScan);

    // Scan form
    document.getElementById('scanForm').addEventListener('submit', runScan);

    // Export buttons
    document.getElementById('exportCsvBtn').addEventListener('click', () => exportResults('csv'));
    document.getElementById('exportJsonBtn').addEventListener('click', () => exportResults('json'));

    // Risk filter
    document.getElementById('riskFilter').addEventListener('change', filterServices);
});

// Run demo scan
async function runDemoScan() {
    showLoading();
    hideError();

    try {
        const response = await fetch('/scan', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ demo: true })
        });

        if (!response.ok) {
            throw new Error('Scan failed');
        }

        const results = await response.json();
        currentResults = results;
        displayResults(results);
    } catch (error) {
        showError('Demo scan failed: ' + error.message);
    } finally {
        hideLoading();
    }
}

// Run actual scan
async function runScan(e) {
    e.preventDefault();

    const githubToken = document.getElementById('githubToken').value;
    const orgName = document.getElementById('orgName').value;

    if (!githubToken) {
        showError('Please enter your GitHub token');
        return;
    }

    showLoading();
    hideError();

    try {
        const response = await fetch('/scan', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({
                demo: false,
                github_token: githubToken,
                org_name: orgName || ''  // Send empty string if blank
            })
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || 'Scan failed');
        }

        const results = await response.json();
        currentResults = results;
        displayResults(results);
    } catch (error) {
        showError('Scan failed: ' + error.message);
    } finally {
        hideLoading();
    }
}

// Display results
function displayResults(results) {
    const summary = results.summary;

    // Update summary cards
    document.getElementById('criticalCount').textContent = summary.risk_counts.critical;
    document.getElementById('highCount').textContent = summary.risk_counts.high;
    document.getElementById('mediumCount').textContent = summary.risk_counts.medium;
    document.getElementById('totalCount').textContent = summary.total_services;

    // Generate insights
    generateInsights(results);

    // Display services
    displayServices(results.services);

    // Show results section
    document.getElementById('resultsSection').style.display = 'block';

    // Scroll to results
    document.getElementById('resultsSection').scrollIntoView({ behavior: 'smooth' });
}

// Generate insights
function generateInsights(results) {
    const summary = results.summary;
    const insights = [];

    // Critical findings
    if (summary.risk_counts.critical > 0) {
        insights.push({
            type: 'warning',
            text: `<strong>🚨 Immediate Action Required:</strong> ${summary.risk_counts.critical} critical security issue${summary.risk_counts.critical > 1 ? 's' : ''} found. Hardcoded API keys must be rotated immediately.`
        });
    }

    // High risk
    if (summary.risk_counts.high > 0) {
        insights.push({
            type: 'warning',
            text: `<strong>⚠️ High Risk:</strong> ${summary.risk_counts.high} service${summary.risk_counts.high > 1 ? 's' : ''} detected in public repositories. Review for potential data exposure.`
        });
    }

    // Ownership
    if (summary.unowned > 0) {
        const percentage = Math.round((summary.unowned / summary.total_services) * 100);
        insights.push({
            type: 'info',
            text: `<strong>📋 Governance Gap:</strong> ${summary.unowned} service${summary.unowned > 1 ? 's' : ''} (${percentage}%) have no assigned owner. This creates accountability and compliance risks.`
        });
    }

    // Provider breakdown
    const providerList = Object.entries(summary.providers)
        .map(([name, count]) => `${name} (${count})`)
        .join(', ');
    insights.push({
        type: 'info',
        text: `<strong>🔧 AI Providers:</strong> ${providerList}`
    });

    // Good news
    if (summary.risk_counts.critical === 0) {
        insights.push({
            type: 'info',
            text: `<strong>✅ Good News:</strong> No critical security issues detected. Continue monitoring for new AI integrations.`
        });
    }

    // Render insights
    const insightsHtml = insights.map(insight => `
        <div class="insight-item ${insight.type === 'warning' ? 'warning' : ''}">
            ${insight.text}
        </div>
    `).join('');

    document.getElementById('insightsContent').innerHTML = insightsHtml;
}

// Display services
function displayServices(services) {
    const servicesHtml = services.map(service => createServiceCard(service)).join('');
    document.getElementById('servicesList').innerHTML = servicesHtml;

    // Add event listeners for detail toggles
    document.querySelectorAll('.details-toggle').forEach(toggle => {
        toggle.addEventListener('click', function() {
            const usageList = this.nextElementSibling;
            usageList.classList.toggle('active');
            this.textContent = usageList.classList.contains('active') ? '▼ Hide Details' : '▶ Show Details';
        });
    });
}

// Create service card HTML
function createServiceCard(service) {
    const riskClass = getRiskClass(service.risk_level);
    const badgeClass = getBadgeClass(service.risk_level);

    return `
        <div class="service-card ${riskClass}" data-risk="${riskClass}">
            <div class="service-header">
                <div class="service-title">
                    <h3>${service.repo_name}</h3>
                    <span class="service-badge ${badgeClass}">${service.risk_level}</span>
                </div>
            </div>

            <div class="service-meta">
                <div class="meta-item">
                    <span class="meta-label">Provider</span>
                    <span class="meta-value">${service.provider}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">Files</span>
                    <span class="meta-value">${service.file_count} file${service.file_count > 1 ? 's' : ''}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">Owner</span>
                    <span class="meta-value">${service.owner || '❌ Unowned'}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">Models</span>
                    <span class="meta-value">${service.models_used.join(', ')}</span>
                </div>
            </div>

            ${service.usages && service.usages.length > 0 ? `
                <div class="service-details">
                    <button class="details-toggle">▶ Show Details</button>
                    <div class="usage-list">
                        ${service.usages.map(usage => `
                            <div class="usage-item">
                                <div><strong>File:</strong> <code>${usage.file_path}</code></div>
                                <div><strong>Type:</strong> ${usage.detection_type}</div>
                                ${usage.risk_reason ? `<div><strong>Risk:</strong> ${usage.risk_reason}</div>` : ''}
                            </div>
                        `).join('')}
                    </div>
                </div>
            ` : ''}
        </div>
    `;
}

// Filter services
function filterServices() {
    const filterValue = document.getElementById('riskFilter').value;
    const serviceCards = document.querySelectorAll('.service-card');

    serviceCards.forEach(card => {
        if (filterValue === 'all') {
            card.style.display = 'block';
        } else {
            const shouldShow = card.dataset.risk.includes(filterValue);
            card.style.display = shouldShow ? 'block' : 'none';
        }
    });
}

// Export results
function exportResults(format) {
    if (!currentResults) {
        showError('No results to export');
        return;
    }

    window.location.href = `/export/${format}`;
}

// Helper: Get risk class
function getRiskClass(riskLevel) {
    if (riskLevel.includes('🔴')) return 'risk-critical';
    if (riskLevel.includes('🟠')) return 'risk-high';
    if (riskLevel.includes('🟡')) return 'risk-medium';
    if (riskLevel.includes('🟢')) return 'risk-low';
    return '';
}

// Helper: Get badge class
function getBadgeClass(riskLevel) {
    if (riskLevel.includes('🔴')) return 'badge-critical';
    if (riskLevel.includes('🟠')) return 'badge-high';
    if (riskLevel.includes('🟡')) return 'badge-medium';
    if (riskLevel.includes('🟢')) return 'badge-low';
    return '';
}

// UI helpers
function showLoading() {
    document.getElementById('loadingState').style.display = 'block';
    document.getElementById('resultsSection').style.display = 'none';
}

function hideLoading() {
    document.getElementById('loadingState').style.display = 'none';
}

function showError(message) {
    const errorEl = document.getElementById('errorMessage');
    errorEl.textContent = message;
    errorEl.style.display = 'block';
    errorEl.scrollIntoView({ behavior: 'smooth' });
}

function hideError() {
    document.getElementById('errorMessage').style.display = 'none';
}
