/**
 * PX4 Validation Dashboard - Real-time PINN vs PX4 comparison
 */

// State management
let state = {
    px4Connected: false,
    pinnAvailable: false,
    recording: false,
    usePinn: true,
    lastUpdate: null,
    experimentRunning: false,
};

// Chart instances
let windChart = null;
let errorChart = null;

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    console.log('🚀 Initializing PX4 Validation Dashboard...');
    
    initializeCharts();
    initializeControls();
    loadExperiments();
    startPolling();
    
    console.log('✓ Dashboard ready');
});

/**
 * Initialize Chart.js charts with professional styling
 */
function initializeCharts() {
    // Common chart options for professional look
    const commonOptions = {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: {
            intersect: false,
            mode: 'index',
        },
        plugins: {
            legend: {
                display: true,
                position: 'top',
                labels: {
                    color: '#e8f1fa',
                    font: {
                        family: 'Inter',
                        size: 11,
                        weight: 500,
                    },
                    padding: 15,
                    usePointStyle: true,
                    pointStyle: 'line',
                },
            },
            tooltip: {
                enabled: true,
                backgroundColor: '#111d2e',
                titleColor: '#e8f1fa',
                bodyColor: '#c5d4e3',
                borderColor: '#1e2f42',
                borderWidth: 1,
                padding: 12,
                displayColors: true,
                callbacks: {
                    label: function(context) {
                        return context.dataset.label + ': ' + context.parsed.y.toFixed(3) + ' m/s';
                    }
                }
            },
        },
        scales: {
            x: {
                type: 'linear',
                title: {
                    display: true,
                    text: 'Time (s)',
                    color: '#7a90a8',
                    font: {
                        family: 'Inter',
                        size: 11,
                        weight: 500,
                    },
                },
                ticks: {
                    color: '#7a90a8',
                    maxTicksLimit: 8,
                    font: {
                        family: 'JetBrains Mono',
                        size: 10,
                    },
                },
                grid: {
                    color: '#1e2f42',
                    lineWidth: 1,
                },
            },
            y: {
                title: {
                    display: true,
                    text: 'Wind Speed (m/s)',
                    color: '#7a90a8',
                    font: {
                        family: 'Inter',
                        size: 11,
                        weight: 500,
                    },
                },
                ticks: {
                    color: '#7a90a8',
                    font: {
                        family: 'JetBrains Mono',
                        size: 10,
                    },
                },
                grid: {
                    color: '#1e2f42',
                    lineWidth: 1,
                },
            },
        },
    };

    // Wind Components Chart
    const windCtx = document.getElementById('wind-chart').getContext('2d');
    windChart = new Chart(windCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'PX4 Ground Truth',
                    data: [],
                    borderColor: '#3dd6b0',
                    backgroundColor: 'rgba(61, 214, 176, 0.1)',
                    borderWidth: 2.5,
                    tension: 0.3,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    fill: false,
                },
                {
                    label: 'PINN Estimate',
                    data: [],
                    borderColor: '#4da6ff',
                    backgroundColor: 'rgba(77, 166, 255, 0.1)',
                    borderWidth: 2.5,
                    tension: 0.3,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    borderDash: [8, 4],
                    fill: false,
                },
                {
                    label: 'Classical Observer',
                    data: [],
                    borderColor: '#f5a623',
                    backgroundColor: 'rgba(245, 166, 35, 0.1)',
                    borderWidth: 2,
                    tension: 0.3,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    borderDash: [4, 4],
                    fill: false,
                },
            ]
        },
        options: commonOptions,
    });

    // Error Chart
    const errorCtx = document.getElementById('error-chart').getContext('2d');
    errorChart = new Chart(errorCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'RMSE',
                    data: [],
                    borderColor: '#a78bfa',
                    backgroundColor: 'rgba(167, 139, 250, 0.15)',
                    borderWidth: 2.5,
                    tension: 0.3,
                    pointRadius: 0,
                    pointHoverRadius: 4,
                    fill: true,
                },
            ]
        },
        options: {
            ...commonOptions,
            scales: {
                ...commonOptions.scales,
                y: {
                    ...commonOptions.scales.y,
                    title: {
                        display: true,
                        text: 'Error (m/s)',
                        color: '#7a90a8',
                        font: {
                            family: 'Inter',
                            size: 11,
                            weight: 500,
                        },
                    },
                    beginAtZero: true,
                },
            },
        },
    });
}

/**
 * Initialize control elements
 */
function initializeControls() {
    // PINN toggle
    const pinnToggle = document.getElementById('use-pinn-toggle');
    pinnToggle.addEventListener('change', (e) => {
        state.usePinn = e.target.checked;
        updateControl({ use_pinn: state.usePinn });
        console.log(`PINN ${state.usePinn ? 'enabled' : 'disabled'}`);
    });

    // Recording toggle
    const recordingToggle = document.getElementById('recording-toggle');
    recordingToggle.addEventListener('change', (e) => {
        state.recording = e.target.checked;
        updateControl({ recording: state.recording });
        console.log(`Recording ${state.recording ? 'started' : 'stopped'}`);
        
        // Update badge
        updateRecordingBadge();
    });

    // Reset button
    document.getElementById('reset-btn').addEventListener('click', () => {
        if (confirm('Reset all validation data? This cannot be undone.')) {
            updateControl({ reset: true });
            console.log('🔄 Session reset');
            showAlert('Session reset successfully', 'info');
        }
    });

    // Export button
    document.getElementById('export-btn').addEventListener('click', () => {
        exportData();
    });
    
    // Show detailed stats button
    document.getElementById('show-detailed-stats-btn').addEventListener('click', () => {
        showDetailedStats();
    });
    
    // Close detailed stats button
    document.getElementById('close-detailed-stats-btn').addEventListener('click', () => {
        document.getElementById('detailed-stats-panel').style.display = 'none';
    });
    
    // Stop experiment button
    document.getElementById('stop-experiment-btn').addEventListener('click', () => {
        if (confirm('Stop the current experiment?')) {
            stopExperiment();
        }
    });
}

/**
 * Update control via API
 */
async function updateControl(params) {
    try {
        const response = await fetch('/px4-validation/api/validation/control', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(params),
        });
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        
        const data = await response.json();
        updateUI(data);
    } catch (error) {
        console.error('Control update failed:', error);
        showAlert('Failed to update settings', 'error');
    }
}

/**
 * Export validation data as CSV
 */
async function exportData() {
    try {
        const response = await fetch('/px4-validation/api/validation/export');
        
        if (!response.ok) {
            if (response.status === 400) {
                showAlert('No data to export yet', 'warning');
                return;
            }
            throw new Error(`HTTP ${response.status}`);
        }
        
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `px4_validation_${Date.now()}.csv`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        
        console.log('✓ Data exported');
        showAlert('Data exported successfully', 'success');
    } catch (error) {
        console.error('Export failed:', error);
        showAlert('Failed to export data', 'error');
    }
}

/**
 * Poll validation state from API
 */
async function pollState() {
    try {
        const response = await fetch('/px4-validation/api/validation/state');
        
        if (!response.ok) {
            console.warn('API returned error:', response.status);
            return;
        }
        
        const data = await response.json();
        updateUI(data);
        
    } catch (error) {
        console.warn('Polling failed (will retry):', error.message);
        // Don't show alert on every poll failure, just log
    }
}

/**
 * Update UI with new validation data
 */
function updateUI(data) {
    state.lastUpdate = Date.now();
    state.pinnAvailable = data.pinn_available;
    state.usePinn = data.use_pinn;
    state.recording = data.recording;
    
    // Check PX4 connection by looking at PX4 telemetry
    checkPX4Connection();
    
    // Update status badges
    updateStatusBadges(data);
    
    // Update latest values
    updateLatestValues(data.latest);
    
    // Update statistics
    updateStatistics(data.statistics, data.total_samples, data.elapsed_time);
    
    // Update inference time
    if (data.pinn_inference_ms) {
        document.getElementById('inference-time').textContent = data.pinn_inference_ms.toFixed(2);
    }
    
    // Update charts
    updateCharts(data.history);
}

/**
 * Check PX4 connection status
 */
async function checkPX4Connection() {
    try {
        const response = await fetch('/api/px4/state');
        if (response.ok) {
            const px4Data = await response.json();
            state.px4Connected = px4Data.connected || false;

            // Update header dot
            const dot = document.getElementById('connection-dot');
            const status = document.getElementById('connection-status');
            if (dot && status) {
                if (state.px4Connected) {
                    dot.classList.add('ok');
                    status.textContent = 'Connected · PX4';
                } else if (px4Data.listening) {
                    dot.classList.remove('ok');
                    status.textContent = 'Listening; waiting for PX4 heartbeat';
                } else {
                    dot.classList.remove('ok');
                    status.textContent = 'Waiting for PX4';
                }
            }
        }
    } catch (error) {
        state.px4Connected = false;
        const status = document.getElementById('connection-status');
        if (status) status.textContent = 'Waiting for PX4';
    }
}

/**
 * Update status badges
 */
function updateStatusBadges(data) {
    // PX4 Connection Badge
    const px4Badge = document.getElementById('px4-status-badge');
    if (state.px4Connected) {
        px4Badge.classList.add('connected');
        px4Badge.classList.remove('disconnected');
        px4Badge.querySelector('.status-text').textContent = 'PX4: Connected';
    } else {
        px4Badge.classList.add('disconnected');
        px4Badge.classList.remove('connected');
        px4Badge.querySelector('.status-text').textContent = 'PX4: Disconnected';
    }
    
    // PINN Status Badge
    const pinnBadge = document.getElementById('pinn-status-badge');
    if (data.pinn_available && data.use_pinn) {
        pinnBadge.classList.add('active');
        pinnBadge.querySelector('.status-text').textContent = 'PINN: Active';
    } else if (data.pinn_available && !data.use_pinn) {
        pinnBadge.classList.remove('active');
        pinnBadge.querySelector('.status-text').textContent = 'PINN: Standby';
    } else {
        pinnBadge.classList.remove('active');
        pinnBadge.querySelector('.status-text').textContent = 'PINN: Unavailable';
    }
    
    // Update PINN active badge in metric card
    const pinnActiveBadge = document.getElementById('pinn-active-badge');
    if (data.use_pinn && data.pinn_available) {
        pinnActiveBadge.textContent = 'Active';
        pinnActiveBadge.classList.add('active');
    } else {
        pinnActiveBadge.textContent = 'Inactive';
        pinnActiveBadge.classList.remove('active');
    }
    
    // Recording Badge
    updateRecordingBadge();
}

/**
 * Update recording badge
 */
function updateRecordingBadge() {
    const recordingBadge = document.getElementById('recording-badge');
    if (state.recording) {
        recordingBadge.classList.add('recording');
        recordingBadge.querySelector('.status-text').textContent = 'Recording: On';
    } else {
        recordingBadge.classList.remove('recording');
        recordingBadge.querySelector('.status-text').textContent = 'Recording: Off';
    }
}

/**
 * Update latest wind values
 */
function updateLatestValues(latest) {
    if (!latest) return;
    
    // PX4 Ground Truth
    if (latest.px4_wind) {
        document.getElementById('px4-wx').textContent = latest.px4_wind[0].toFixed(2);
        document.getElementById('px4-wy').textContent = latest.px4_wind[1].toFixed(2);
        document.getElementById('px4-wz').textContent = latest.px4_wind[2].toFixed(2);
    }
    
    // PINN Estimate
    if (latest.pinn_wind) {
        document.getElementById('pinn-wx').textContent = latest.pinn_wind[0].toFixed(2);
        document.getElementById('pinn-wy').textContent = latest.pinn_wind[1].toFixed(2);
        document.getElementById('pinn-wz').textContent = latest.pinn_wind[2].toFixed(2);
    } else {
        document.getElementById('pinn-wx').textContent = '--';
        document.getElementById('pinn-wy').textContent = '--';
        document.getElementById('pinn-wz').textContent = '--';
    }
    
    // Classical Observer
    if (latest.classical_wind) {
        document.getElementById('classical-wx').textContent = latest.classical_wind[0].toFixed(2);
        document.getElementById('classical-wy').textContent = latest.classical_wind[1].toFixed(2);
        document.getElementById('classical-wz').textContent = latest.classical_wind[2].toFixed(2);
    }
}

/**
 * Update statistics display
 */
function updateStatistics(stats, totalSamples, elapsedTime) {
    // Update samples badge
    document.getElementById('samples-badge').textContent = `${totalSamples} samples`;
    
    // Update elapsed time
    const minutes = Math.floor(elapsedTime / 60);
    const seconds = Math.floor(elapsedTime % 60);
    document.getElementById('elapsed-time').textContent = `${minutes}m ${seconds}s`;
    
    if (!stats || stats.rmse === null) {
        document.getElementById('stat-rmse').textContent = '--';
        document.getElementById('stat-mae').textContent = '--';
        document.getElementById('stat-max').textContent = '--';
        document.getElementById('stat-r2').textContent = '--';
        return;
    }
    
    // Update statistics
    document.getElementById('stat-rmse').textContent = stats.rmse.toFixed(4);
    document.getElementById('stat-mae').textContent = stats.mae.toFixed(4);
    document.getElementById('stat-max').textContent = stats.max_error.toFixed(4);
    
    // R² score (average across components)
    if (stats.r_squared && stats.r_squared.length === 3) {
        const avgR2 = stats.r_squared.reduce((a, b) => a + b, 0) / 3;
        document.getElementById('stat-r2').textContent = avgR2.toFixed(4);
    }
}

/**
 * Update charts with new data
 */
let lastChartUpdate = 0;
function updateCharts(history) {
    if (!history || !history.timestamps || history.timestamps.length === 0) {
        return;
    }
    
    // Throttle chart updates to max once per second
    const now = Date.now();
    if (now - lastChartUpdate < 1000) {
        return;
    }
    lastChartUpdate = now;
    
    const timestamps = history.timestamps;
    const px4Wind = history.px4_wind;
    const pinnWind = history.pinn_wind;
    const classicalWind = history.classical_wind;
    const errors = history.errors;
    
    // Update wind chart (only X component for clarity)
    windChart.data.labels = timestamps;
    windChart.data.datasets[0].data = px4Wind.map(w => w[0]);
    windChart.data.datasets[1].data = pinnWind.map(w => w[0]);
    windChart.data.datasets[2].data = classicalWind.map(w => w[0]);
    windChart.update('none');
    
    // Update error chart
    errorChart.data.labels = timestamps;
    errorChart.data.datasets[0].data = errors;
    errorChart.update('none');
}

/**
 * Show alert message
 */
function showAlert(message, type = 'info') {
    const alertBox = document.getElementById('alert-box');
    const alertMessage = document.getElementById('alert-message');
    const alertIcon = alertBox.querySelector('.alert-icon');
    
    alertMessage.textContent = message;
    
    // Update icon based on type
    if (type === 'success') {
        alertIcon.textContent = '✓';
    } else if (type === 'error') {
        alertIcon.textContent = '✗';
    } else if (type === 'warning') {
        alertIcon.textContent = '⚠️';
    } else {
        alertIcon.textContent = 'ℹ️';
    }
    
    alertBox.style.display = 'flex';
    
    // Auto-hide after 5 seconds
    setTimeout(() => {
        alertBox.style.display = 'none';
    }, 5000);
}

/**
 * Show detailed statistics panel
 */
async function showDetailedStats() {
    try {
        const response = await fetch('/px4-validation/api/validation/detailed_stats');
        
        if (!response.ok) {
            if (response.status === 400) {
                showAlert('Not enough data for statistical analysis yet', 'warning');
                return;
            }
            throw new Error(`HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        // Update per-component table
        updatePerComponentTable(data.per_component);
        
        // Update percentiles
        updatePercentiles(data.percentiles);
        
        // Update statistical tests
        updateStatisticalTests(data.statistical_tests);
        
        // Show panel
        document.getElementById('detailed-stats-panel').style.display = 'block';
        
        // Scroll to panel
        document.getElementById('detailed-stats-panel').scrollIntoView({ 
            behavior: 'smooth', 
            block: 'nearest' 
        });
        
    } catch (error) {
        console.error('Failed to load detailed stats:', error);
        showAlert('Failed to load detailed statistics', 'error');
    }
}

/**
 * Update per-component table
 */
function updatePerComponentTable(components) {
    const tbody = document.querySelector('#per-component-table tbody');
    
    if (!components || components.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7">No data available</td></tr>';
        return;
    }
    
    tbody.innerHTML = components.map(comp => `
        <tr>
            <td><strong>W<sub>${comp.component}</sub></strong></td>
            <td>${comp.rmse.toFixed(4)}</td>
            <td>${comp.mae.toFixed(4)}</td>
            <td>${comp.max_error.toFixed(4)}</td>
            <td>${comp.bias >= 0 ? '+' : ''}${comp.bias.toFixed(4)}</td>
            <td>${comp.std.toFixed(4)}</td>
            <td>${comp.r_squared.toFixed(4)}</td>
        </tr>
    `).join('');
}

/**
 * Update percentiles display
 */
function updatePercentiles(percentiles) {
    if (!percentiles) {
        return;
    }
    
    const percentileItems = document.querySelectorAll('.percentile-item');
    const values = [
        percentiles.p50,
        percentiles.p75,
        percentiles.p90,
        percentiles.p95,
        percentiles.p99,
    ];
    
    percentileItems.forEach((item, index) => {
        const valueSpan = item.querySelector('.percentile-value');
        valueSpan.textContent = values[index].toFixed(4);
    });
}

/**
 * Update statistical tests section
 */
function updateStatisticalTests(tests) {
    const container = document.getElementById('statistical-tests-content');
    
    if (!tests) {
        container.innerHTML = '<p class="text-muted">Need at least 30 samples for statistical tests</p>';
        return;
    }
    
    if (tests.note) {
        container.innerHTML = `
            <div class="test-result">
                <div class="test-metric">
                    <span class="test-metric-label">PINN Mean Error:</span>
                    <span class="test-metric-value">${tests.pinn_mean_error.toFixed(4)} m/s</span>
                </div>
                <div class="test-metric">
                    <span class="test-metric-label">Classical Mean Error:</span>
                    <span class="test-metric-value">${tests.classical_mean_error.toFixed(4)} m/s</span>
                </div>
                <div class="test-conclusion">
                    ${tests.pinn_better ? 
                        '✓ PINN performs better than classical observer' : 
                        '⚠️ Classical observer performs better than PINN'}
                </div>
                <p class="text-muted" style="margin-top: 1rem;">${tests.note}</p>
            </div>
        `;
        return;
    }
    
    const significant = tests.significant ? 'significant' : 'not-significant';
    const pValueStr = tests.p_value < 0.0001 ? '< 0.0001' : tests.p_value.toFixed(4);
    
    // Interpret Cohen's d
    let effectSize = 'negligible';
    const absD = Math.abs(tests.cohens_d);
    if (absD >= 0.8) effectSize = 'large';
    else if (absD >= 0.5) effectSize = 'medium';
    else if (absD >= 0.2) effectSize = 'small';
    
    container.innerHTML = `
        <div class="test-result ${significant}">
            <h5 style="margin: 0 0 1rem 0; color: #374151;">Paired t-Test Results</h5>
            
            <div class="test-metric">
                <span class="test-metric-label">PINN Mean Error:</span>
                <span class="test-metric-value">${tests.pinn_mean_error.toFixed(4)} m/s</span>
            </div>
            
            <div class="test-metric">
                <span class="test-metric-label">Classical Mean Error:</span>
                <span class="test-metric-value">${tests.classical_mean_error.toFixed(4)} m/s</span>
            </div>
            
            <div class="test-metric">
                <span class="test-metric-label">Improvement:</span>
                <span class="test-metric-value">${((tests.classical_mean_error - tests.pinn_mean_error) / tests.classical_mean_error * 100).toFixed(1)}%</span>
            </div>
            
            <div style="height: 1px; background: #e5e7eb; margin: 1rem 0;"></div>
            
            <div class="test-metric">
                <span class="test-metric-label">t-statistic:</span>
                <span class="test-metric-value">${tests.t_statistic.toFixed(4)}</span>
            </div>
            
            <div class="test-metric">
                <span class="test-metric-label">p-value:</span>
                <span class="test-metric-value">${pValueStr}</span>
            </div>
            
            <div class="test-metric">
                <span class="test-metric-label">Cohen's d:</span>
                <span class="test-metric-value">${tests.cohens_d.toFixed(4)} (${effectSize})</span>
            </div>
            
            <div class="test-conclusion">
                ${tests.significant ? 
                    (tests.pinn_better ? 
                        '✓ PINN is <strong>statistically significantly better</strong> than classical observer (p < 0.05)' : 
                        '⚠️ Classical observer is <strong>statistically significantly better</strong> than PINN (p < 0.05)') :
                    'ℹ️ No statistically significant difference between PINN and classical observer (p ≥ 0.05)'}
            </div>
        </div>
    `;
}

/**
 * Start polling loop
 */
function startPolling() {
    // Initial poll
    pollState();
    pollExperimentStatus();
    
    // Poll validation state every 500ms (2 Hz) instead of 100ms
    setInterval(pollState, 500);
    
    // Poll experiment status every 1000ms (1 Hz)
    setInterval(pollExperimentStatus, 1000);
    
    console.log('✓ Polling started (optimized)');
}

/**
 * Load available experiments
 */
async function loadExperiments() {
    try {
        const response = await fetch('/px4-validation/api/experiments/list');
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        
        const data = await response.json();
        displayExperiments(data.experiments);
        
    } catch (error) {
        console.error('Failed to load experiments:', error);
        document.getElementById('experiments-grid').innerHTML = 
            '<div class="experiment-card-loading">Failed to load experiments</div>';
    }
}

/**
 * Display experiments grid
 */
function displayExperiments(experiments) {
    const grid = document.getElementById('experiments-grid');
    
    grid.innerHTML = experiments.map(exp => `
        <div class="experiment-card" data-experiment-id="${exp.id}">
            <h4>
                <span>${getExperimentIcon(exp.id)}</span>
                ${exp.name}
            </h4>
            <p>${exp.description}</p>
            <div class="experiment-meta">
                <span>Duration: ${exp.duration}s</span>
                <span class="btn-link" style="cursor: pointer; padding: 0.25rem 0.5rem;">▶ Start</span>
            </div>
        </div>
    `).join('');
    
    // Add click handlers
    document.querySelectorAll('.experiment-card').forEach(card => {
        card.addEventListener('click', () => {
            const experimentId = card.dataset.experimentId;
            startExperiment(experimentId);
        });
    });
}

/**
 * Get icon for experiment type
 */
function getExperimentIcon(experimentId) {
    return ''; // No icons, professional style
}

/**
 * Start an experiment
 */
async function startExperiment(experimentId) {
    if (state.experimentRunning) {
        showAlert('An experiment is already running', 'warning');
        return;
    }
    
    if (!state.px4Connected) {
        showAlert('Please connect to PX4 before starting an experiment', 'warning');
        return;
    }
    
    try {
        const response = await fetch('/px4-validation/api/experiments/start', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ experiment: experimentId }),
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || `HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        state.experimentRunning = true;
        
        // Show experiment runner
        document.getElementById('experiments-grid').style.display = 'none';
        document.getElementById('experiment-runner').style.display = 'block';
        document.getElementById('running-experiment-name').textContent = data.name;
        document.getElementById('experiment-duration').textContent = `${data.duration}s`;
        
        console.log(`✓ Started experiment: ${data.name}`);
        showAlert(`Experiment started: ${data.name}`, 'info');
        
    } catch (error) {
        console.error('Failed to start experiment:', error);
        showAlert(error.message || 'Failed to start experiment', 'error');
    }
}

/**
 * Stop current experiment
 */
async function stopExperiment() {
    try {
        const response = await fetch('/px4-validation/api/experiments/stop', {
            method: 'POST',
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.error || `HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        state.experimentRunning = false;
        
        // Hide experiment runner
        document.getElementById('experiment-runner').style.display = 'none';
        document.getElementById('experiments-grid').style.display = 'grid';
        
        console.log(`✓ Stopped experiment: ${data.experiment}`);
        showAlert(`Experiment completed! RMSE: ${data.rmse?.toFixed(4) || 'N/A'} m/s`, 'success');
        
    } catch (error) {
        console.error('Failed to stop experiment:', error);
        showAlert(error.message || 'Failed to stop experiment', 'error');
    }
}

/**
 * Poll experiment status
 */
async function pollExperimentStatus() {
    if (!state.experimentRunning) {
        return;
    }
    
    try {
        const response = await fetch('/px4-validation/api/experiments/status');
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }
        
        const data = await response.json();
        
        if (!data.running) {
            state.experimentRunning = false;
            document.getElementById('experiment-runner').style.display = 'none';
            document.getElementById('experiments-grid').style.display = 'grid';
            return;
        }
        
        // Update progress
        document.getElementById('experiment-elapsed').textContent = `${data.elapsed}s`;
        document.getElementById('experiment-progress-percent').textContent = `${data.progress}%`;
        document.getElementById('experiment-progress').style.width = `${data.progress}%`;
        
        // Update current command
        if (data.current_command) {
            document.getElementById('current-command').textContent = data.current_command;
        }
        
        // Update log
        const logContainer = document.getElementById('experiment-log');
        logContainer.innerHTML = data.log.map(entry => 
            `<div class="log-entry">${entry}</div>`
        ).join('');
        
        // Auto-scroll to bottom
        logContainer.scrollTop = logContainer.scrollHeight;
        
    } catch (error) {
        console.error('Failed to poll experiment status:', error);
    }
}


