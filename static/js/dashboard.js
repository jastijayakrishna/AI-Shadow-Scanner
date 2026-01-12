// AI Shadow IT Scanner - Modern Executive Dashboard
// Complete, working implementation

let currentResults = null;
let allServices = [];

// Initialize
document.addEventListener('DOMContentLoaded', function () {
    document.getElementById('demoBtn').addEventListener('click', runDemoScan);
    document.getElementById('scanForm').addEventListener('submit', runScan);
    document.getElementById('exportCsvBtn').addEventListener('click', () => exportResults('csv'));
    document.getElementById('exportJsonBtn').addEventListener('click', () => exportResults('json'));
    document.getElementById('riskFilter').addEventListener('change', filterServices);
});

// Polling helper
async function pollForResults(sessionId) {
    const pollInterval = 2000;
    const maxAttempts = 300;
    let attempts = 0;

    while (attempts < maxAttempts) {
        attempts++;
        try {
            const response = await fetch(`/scan/status/${sessionId}`);
            if (!response.ok) {
                throw new Error('Status check failed');
            }

            const data = await response.json();

            if (data.status === 'completed') {
                return data.results;
            } else if (data.status === 'failed') {
                throw new Error(data.error || 'Scan failed on server');
            }

            await new Promise(resolve => setTimeout(resolve, pollInterval));

        } catch (error) {
            throw error;
        }
    }
    throw new Error('Scan timed out');
}

// Run demo scan
async function runDemoScan() {
    showLoading();
    hideError();

    try {
        const startResponse = await fetch('/scan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ demo: true })
        });

        if (!startResponse.ok) {
            throw new Error('Failed to start scan');
        }

        const startData = await startResponse.json();
        const sessionId = startData.session_id;
        window.currentSessionId = sessionId;

        const results = await pollForResults(sessionId);

        currentResults = results;
        displayResults(currentResults);
    } catch (error) {
        showError('Scan failed: ' + error.message);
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
        const startResponse = await fetch('/scan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                demo: false,
                github_token: githubToken,
                org_name: orgName || ''
            })
        });

        if (!startResponse.ok) {
            const error = await startResponse.json();
            throw new Error(error.error || 'Failed to start scan');
        }

        const startData = await startResponse.json();
        const sessionId = startData.session_id;
        window.currentSessionId = sessionId;

        const results = await pollForResults(sessionId);

        currentResults = results;
        displayResults(currentResults);
    } catch (error) {
        showError('Scan failed: ' + error.message);
    } finally {
        hideLoading();
    }
}

// Display results - THE CRITICAL FUNCTION
function displayResults(results) {
    const summary = results.summary;
    const services = results.services;
    allServices = services;

    // Update scan stats banner
    const reposScanned = document.getElementById('reposScanned');
    const filesAnalyzed = document.getElementById('filesAnalyzed');
    const scanDuration = document.getElementById('scanDuration');

    if (reposScanned) reposScanned.textContent = summary.repos_scanned || summary.total_repos || 0;
    if (filesAnalyzed) filesAnalyzed.textContent = summary.files_scanned || 0;
    if (scanDuration) scanDuration.textContent = `${summary.scan_duration_seconds || 0}s`;

    // Update metrics
    const reposWithAI = document.getElementById('reposWithAI');
    const totalFindings = document.getElementById('totalFindings');
    const criticalCount = document.getElementById('criticalCount');
    const highCount = document.getElementById('highCount');

    if (reposWithAI) reposWithAI.textContent = summary.repos_with_ai || services.length;
    if (totalFindings) totalFindings.textContent = services.reduce((sum, s) => sum + (s.usages?.length || 0), 0);
    if (criticalCount) criticalCount.textContent = summary.risk_counts?.critical || 0;
    if (highCount) highCount.textContent = summary.risk_counts?.high || 0;

    // Provider breakdown
    const providerBreakdown = document.getElementById('providerBreakdown');
    if (providerBreakdown && summary.providers) {
        const providers = Object.entries(summary.providers).sort((a, b) => b[1] - a[1]);
        if (providers.length > 0) {
            providerBreakdown.innerHTML = providers.map(([name, count]) => `
                <div class="breakdown-item">
                    <span class="breakdown-item-name">${name}</span>
                    <span class="breakdown-item-count">${count}</span>
                </div>
            `).join('');
        } else {
            providerBreakdown.innerHTML = '<span class="breakdown-empty">None detected</span>';
        }
    }

    // Model breakdown
    const modelBreakdown = document.getElementById('modelBreakdown');
    if (modelBreakdown) {
        // Collect models from services
        const modelCounts = {};
        services.forEach(s => {
            (s.models_used || []).forEach(m => {
                if (m && m !== 'unknown') {
                    modelCounts[m] = (modelCounts[m] || 0) + 1;
                }
            });
        });

        const models = Object.entries(summary.models || modelCounts).sort((a, b) => b[1] - a[1]);
        if (models.length > 0) {
            modelBreakdown.innerHTML = models.map(([name, count]) => `
                <div class="breakdown-item">
                    <span class="breakdown-item-name">${name}</span>
                    <span class="breakdown-item-count">${count}</span>
                </div>
            `).join('');
        } else {
            modelBreakdown.innerHTML = '<span class="breakdown-empty">No specific models detected</span>';
        }
    }

    // Priority section for critical issues
    const criticalServices = services.filter(s => s.risk_level.includes('🔴'));
    const prioritySection = document.getElementById('prioritySection');
    if (criticalServices.length > 0 && prioritySection) {
        displayPriorityActions(criticalServices, results.org_name);
        prioritySection.style.display = 'block';
    } else if (prioritySection) {
        prioritySection.style.display = 'none';
    }

    // Display services table
    displayServicesTable(services);

    // Show results section
    document.getElementById('resultsSection').style.display = 'block';
    document.getElementById('resultsSection').scrollIntoView({ behavior: 'smooth' });
}

// Display priority actions (critical issues only)
function displayPriorityActions(criticalServices, orgName) {
    const priorityList = document.getElementById('priorityList');
    const priorityBadge = document.getElementById('priorityBadge');

    if (priorityBadge) {
        priorityBadge.textContent = `${criticalServices.length} Critical ${criticalServices.length === 1 ? 'Issue' : 'Issues'}`;
    }

    const priorityHtml = criticalServices.map(service => {
        const criticalUsage = service.usages?.find(u => u.risk_level.includes('🔴'));

        return `
            <div class="priority-item">
                <div class="priority-item-header">
                    <div>
                        <div class="priority-item-title">${service.repo_name}</div>
                        <div class="priority-item-file">${criticalUsage?.file_path || 'Multiple files'}</div>
                    </div>
                    <div class="priority-item-actions">
                        <button class="priority-action-btn" onclick="alert('GitHub link: https://github.com/${orgName || 'your-org'}/${service.repo_name}')">
                            🔗 View Code
                        </button>
                        <button class="priority-action-btn" onclick="alert('Revoke ${service.provider} API key and generate new one')">
                            ⚡ Revoke Key
                        </button>
                    </div>
                </div>
                <div class="priority-item-meta">
                    <span>👤 Owner: ${service.owner || 'Unowned'}</span>
                    <span>🔑 Provider: ${service.provider}</span>
                    <span>⚠️ ${criticalUsage?.risk_reason || 'Exposed credentials'}</span>
                </div>
            </div>
        `;
    }).join('');

    if (priorityList) priorityList.innerHTML = priorityHtml;
}

// Display services table
function displayServicesTable(services) {
    const tbody = document.getElementById('servicesTableBody');
    const noServicesMsg = document.getElementById('noServicesMessage');

    if (!tbody) return;

    if (services.length === 0) {
        tbody.innerHTML = '';
        if (noServicesMsg) noServicesMsg.style.display = 'block';
        return;
    }

    if (noServicesMsg) noServicesMsg.style.display = 'none';

    // Sort by risk level (critical first)
    const sortedServices = [...services].sort((a, b) => {
        const aRisk = a.risk_level.includes('🔴') ? 0 :
            a.risk_level.includes('🟠') ? 1 :
                a.risk_level.includes('🟡') ? 2 : 3;
        const bRisk = b.risk_level.includes('🔴') ? 0 :
            b.risk_level.includes('🟠') ? 1 :
                b.risk_level.includes('🟡') ? 2 : 3;
        return aRisk - bRisk;
    });

    const tableHtml = sortedServices.map((service, index) => {
        const riskClass = getRiskClass(service.risk_level);
        const actionBtn = getActionButton(service);
        const hasDetails = service.usages && service.usages.length > 0;

        return `
            <tr class="service-row" data-risk="${riskClass}" data-index="${index}">
                <td>
                    <div class="service-name">
                        ${hasDetails ? `<span class="expand-arrow" style="cursor: pointer; user-select: none;" onclick="toggleDetails(${index})">▶</span>` : '<span style="width: 16px; display: inline-block;"></span>'}
                        <div>
                            <div>${service.repo_name}</div>
                            <div class="service-provider">${service.provider}</div>
                        </div>
                    </div>
                </td>
                <td>1</td>
                <td>
                    <span class="risk-badge ${riskClass}">
                        ${service.risk_level}
                    </span>
                </td>
                <td>
                    <span class="owner-cell ${service.owner ? '' : 'owner-unowned'}">
                        ${service.owner || '— Unowned'}
                    </span>
                </td>
                <td>
                    <span class="models-list">
                        ${service.models_used.length > 0 ? service.models_used.join(', ') : '—'}
                    </span>
                </td>
                <td>
                    ${actionBtn}
                </td>
            </tr>
            ${hasDetails ? `
                <tr class="details-row" id="details-${index}" style="display: none;">
                    <td colspan="6" class="details-cell">
                        <div class="details-content">
                            <div class="detail-section">
                                <h4>Detected Files (${service.usages.length})</h4>
                                <div class="file-list">
                                    ${service.usages.map(usage => `
                                        <div class="file-item">
                                            📄 ${usage.file_path}
                                            ${usage.risk_level.includes('🔴') ? '<span class="file-risk">⚠️ Exposed Key</span>' : ''}
                                            <span class="text-muted"> • ${usage.detection_type}</span>
                                        </div>
                                    `).join('')}
                                </div>
                            </div>
                        </div>
                    </td>
                </tr>
            ` : ''}
        `;
    }).join('');

    tbody.innerHTML = tableHtml;
}

// Toggle row details
function toggleDetails(index) {
    const detailsRow = document.getElementById(`details-${index}`);
    const serviceRow = document.querySelector(`tr[data-index="${index}"]`);
    const arrow = serviceRow?.querySelector('.expand-arrow');

    if (!detailsRow) return;

    if (detailsRow.style.display === 'none') {
        detailsRow.style.display = 'table-row';
        if (arrow) arrow.textContent = '▼';
        if (serviceRow) serviceRow.classList.add('expanded');
    } else {
        detailsRow.style.display = 'none';
        if (arrow) arrow.textContent = '▶';
        if (serviceRow) serviceRow.classList.remove('expanded');
    }
}

// Get action button HTML
function getActionButton(service) {
    const isCritical = service.risk_level.includes('🔴');
    const isHigh = service.risk_level.includes('🟠');
    const isUnowned = !service.owner;
    const isLow = service.risk_level.includes('🟢');

    if (isCritical) {
        return '<button class="action-btn fix" onclick="alert(\'Fix: Revoke exposed API keys immediately\')">🔴 Fix Keys</button>';
    } else if (isHigh || isUnowned) {
        return '<button class="action-btn review" onclick="alert(\'Review: Assign owner and review security\')">🟡 Review</button>';
    } else if (isLow) {
        return '<button class="action-btn ok">✓ OK</button>';
    } else {
        return '<button class="action-btn assign" onclick="alert(\'Assign an owner to this service\')">Assign</button>';
    }
}

// Filter services by risk level
function filterServices() {
    const filterValue = document.getElementById('riskFilter').value;
    const rows = document.querySelectorAll('.service-row');

    rows.forEach(row => {
        const riskClass = row.dataset.risk;
        const index = row.dataset.index;
        const detailsRow = document.getElementById(`details-${index}`);

        if (filterValue === 'all') {
            row.style.display = 'table-row';
        } else {
            const shouldShow = riskClass === `risk-${filterValue}`;
            row.style.display = shouldShow ? 'table-row' : 'none';

            // Hide details row if parent is hidden
            if (detailsRow && !shouldShow) {
                detailsRow.style.display = 'none';
            }
        }
    });
}

// Export results
function exportResults(format) {
    if (!window.currentSessionId) {
        showError('No active scan session. Please run a scan first.');
        return;
    }

    window.location.href = `/export/${format}?session_id=${window.currentSessionId}`;
}

// Helper: Get risk class
function getRiskClass(riskLevel) {
    if (riskLevel.includes('🔴')) return 'risk-critical';
    if (riskLevel.includes('🟠')) return 'risk-high';
    if (riskLevel.includes('🟡')) return 'risk-medium';
    if (riskLevel.includes('🟢')) return 'risk-low';
    return '';
}

// Helper: Format time ago
function formatTimeAgo(date) {
    const seconds = Math.floor((new Date() - date) / 1000);

    if (seconds < 60) return 'just now';
    if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
    if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
    return `${Math.floor(seconds / 86400)}d ago`;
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
    if (errorEl) {
        errorEl.textContent = message;
        errorEl.style.display = 'block';
        errorEl.scrollIntoView({ behavior: 'smooth' });
    }
}

function hideError() {
    const errorEl = document.getElementById('errorMessage');
    if (errorEl) errorEl.style.display = 'none';
}

// Make functions globally accessible for onclick handlers
window.toggleDetails = toggleDetails;
window.filterServices = filterServices;
window.exportResults = exportResults;
