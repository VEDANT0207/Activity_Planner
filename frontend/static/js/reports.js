/**
 * Reports & Analytics Engine with Chart.js
 */

document.addEventListener('DOMContentLoaded', function () {
    const statusChartCanvas = document.getElementById('statusChart');
    const priorityChartCanvas = document.getElementById('priorityChart');
    const categoryChartCanvas = document.getElementById('categoryChart');

    if (!statusChartCanvas || !priorityChartCanvas) return;

    fetch('/api/reports-data')
        .then(response => response.json())
        .then(data => {
            renderStatusChart(statusChartCanvas, data.status_counts);
            renderPriorityChart(priorityChartCanvas, data.priority_counts);
            if (categoryChartCanvas && data.category_breakdown) {
                renderCategoryChart(categoryChartCanvas, data.category_breakdown);
            }
        })
        .catch(err => console.error("Error loading reports data:", err));
});

function renderStatusChart(canvas, statusCounts) {
    new Chart(canvas, {
        type: 'doughnut',
        data: {
            labels: ['Completed', 'In Progress', 'Pending', 'Overdue'],
            datasets: [{
                data: [
                    statusCounts['Completed'] || 0,
                    statusCounts['In Progress'] || 0,
                    statusCounts['Pending'] || 0,
                    statusCounts['Overdue'] || 0
                ],
                backgroundColor: [
                    '#10b981', // green
                    '#6366f1', // indigo
                    '#94a3b8', // slate gray
                    '#ef4444'  // red
                ],
                borderWidth: 2,
                borderColor: '#ffffff'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { boxWidth: 12, padding: 15, font: { family: 'Inter', size: 12 } }
                }
            },
            cutout: '68%'
        }
    });
}

function renderPriorityChart(canvas, priorityCounts) {
    new Chart(canvas, {
        type: 'bar',
        data: {
            labels: ['High Priority', 'Medium Priority', 'Low Priority'],
            datasets: [{
                label: 'Tasks',
                data: [
                    priorityCounts['High'] || 0,
                    priorityCounts['Medium'] || 0,
                    priorityCounts['Low'] || 0
                ],
                backgroundColor: [
                    '#ef4444',
                    '#f59e0b',
                    '#3b82f6'
                ],
                borderRadius: 8
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: { stepSize: 1, precision: 0 },
                    grid: { color: '#f1f5f9' }
                },
                x: {
                    grid: { display: false }
                }
            }
        }
    });
}

function renderCategoryChart(canvas, categoryData) {
    const labels = categoryData.map(c => c.category_name);
    const counts = categoryData.map(c => c.task_count);
    const colors = categoryData.map(c => c.color_code || '#64748b');

    new Chart(canvas, {
        type: 'polarArea',
        data: {
            labels: labels,
            datasets: [{
                data: counts,
                backgroundColor: colors.map(col => col + 'CC'),
                borderColor: '#ffffff',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { boxWidth: 12, padding: 15 }
                }
            }
        }
    });
}
