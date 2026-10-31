/**
 * Smart Daily Task Management System (SmartDay)
 * Client-Side JavaScript
 * Includes: Modal popups, Kanban Drag & Drop, Pomodoro Focus Mode, Natural Language Quick Add
 */

document.addEventListener('DOMContentLoaded', function () {
    // -------------------------------------------------------------
    // 1. AUTO-DISMISS FLASH ALERTS
    // -------------------------------------------------------------
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            const bsAlert = new bootstrap.Alert(alert);
            bsAlert.close();
        }, 4500);
    });

    // -------------------------------------------------------------
    // 2. POPULATE EDIT TASK MODAL
    // -------------------------------------------------------------
    const editModal = document.getElementById('editTaskModal');
    if (editModal) {
        editModal.addEventListener('show.bs.modal', function (event) {
            const button = event.relatedTarget;
            if (!button) return;

            const taskId = button.getAttribute('data-id');
            const title = button.getAttribute('data-title');
            const description = button.getAttribute('data-description');
            const priority = button.getAttribute('data-priority');
            const dueDate = button.getAttribute('data-due-date');
            const estHours = button.getAttribute('data-estimated-hours');
            const status = button.getAttribute('data-status');
            const categoryId = button.getAttribute('data-category-id');

            const editForm = document.getElementById('editTaskForm');
            editForm.action = `/tasks/edit/${taskId}`;

            document.getElementById('edit_title').value = title || '';
            document.getElementById('edit_description').value = description || '';
            document.getElementById('edit_priority').value = priority || 'Medium';
            document.getElementById('edit_due_date').value = dueDate || '';
            document.getElementById('edit_estimated_hours').value = estHours || '1.0';
            document.getElementById('edit_status').value = status || 'Pending';

            const categorySelect = document.getElementById('edit_category_id');
            if (categorySelect) {
                categorySelect.value = categoryId || '';
            }
        });
    }

    // -------------------------------------------------------------
    // 3. CONFIRM DELETE SAFEGUARDS
    // -------------------------------------------------------------
    const deleteForms = document.querySelectorAll('.form-delete-confirm');
    deleteForms.forEach(function (form) {
        form.addEventListener('submit', function (e) {
            if (!confirm('Are you sure you want to permanently delete this task?')) {
                e.preventDefault();
            }
        });
    });

    // -------------------------------------------------------------
    // 4. VIEW MODE SWITCHER (LIST vs KANBAN BOARD)
    // -------------------------------------------------------------
    const btnListView = document.getElementById('btnListView');
    const btnBoardView = document.getElementById('btnBoardView');
    const taskListView = document.getElementById('taskListView');
    const taskBoardView = document.getElementById('taskBoardView');

    function applyViewMode(mode) {
        if (!taskListView || !taskBoardView) return;

        if (mode === 'board') {
            taskListView.style.display = 'none';
            taskBoardView.style.display = 'block';
            btnBoardView.classList.add('active');
            btnBoardView.classList.remove('text-muted');
            btnListView.classList.remove('active');
            btnListView.classList.add('text-muted');
        } else {
            taskListView.style.display = 'block';
            taskBoardView.style.display = 'none';
            btnListView.classList.add('active');
            btnListView.classList.remove('text-muted');
            btnBoardView.classList.remove('active');
            btnBoardView.classList.add('text-muted');
        }
        localStorage.setItem('smartday_view_mode', mode);
    }

    if (btnListView && btnBoardView) {
        btnListView.addEventListener('click', () => applyViewMode('list'));
        btnBoardView.addEventListener('click', () => applyViewMode('board'));

        const savedMode = localStorage.getItem('smartday_view_mode') || 'list';
        applyViewMode(savedMode);
    }

    // -------------------------------------------------------------
    // 5. SORTABLE.JS KANBAN DRAG & DROP
    // -------------------------------------------------------------
    const colPending = document.getElementById('kanbanPending');
    const colInProgress = document.getElementById('kanbanInProgress');
    const colCompleted = document.getElementById('kanbanCompleted');

    if (window.Sortable && colPending && colInProgress && colCompleted) {
        const columns = [colPending, colInProgress, colCompleted];

        columns.forEach(col => {
            new Sortable(col, {
                group: 'kanban-tasks',
                animation: 200,
                ghostClass: 'sortable-ghost',
                chosenClass: 'sortable-chosen',
                onEnd: function (evt) {
                    const itemEl = evt.item;
                    const taskId = itemEl.getAttribute('data-task-id');
                    const newContainer = evt.to;
                    const newStatus = newContainer.getAttribute('data-status');

                    if (!taskId || !newStatus) return;

                    // Update UI attribute
                    itemEl.setAttribute('data-status', newStatus);

                    // If dropped in Completed, trigger confetti!
                    if (newStatus === 'Completed' && window.confetti) {
                        confetti({
                            particleCount: 80,
                            spread: 70,
                            origin: { y: 0.7 }
                        });
                    }

                    // Send asynchronous status update to backend
                    fetch(`/api/tasks/${taskId}/update-status`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-Requested-With': 'XMLHttpRequest'
                        },
                        body: JSON.stringify({ status: newStatus })
                    })
                    .then(res => res.json())
                    .then(data => {
                        if (data.success) {
                            updateKanbanCounters();
                        } else {
                            console.error("Failed to update task status:", data.error);
                        }
                    })
                    .catch(err => console.error("Network error updating task status:", err));
                }
            });
        });

        function updateKanbanCounters() {
            const countP = document.getElementById('countPending');
            const countI = document.getElementById('countInProgress');
            const countC = document.getElementById('countCompleted');

            if (countP && colPending) countP.textContent = colPending.querySelectorAll('.kanban-card').length;
            if (countI && colInProgress) countI.textContent = colInProgress.querySelectorAll('.kanban-card').length;
            if (countC && colCompleted) countC.textContent = colCompleted.querySelectorAll('.kanban-card').length;
        }
    }

    // -------------------------------------------------------------
    // 6. POMODORO FOCUS MODE (FLOW STATE ENGINE)
    // -------------------------------------------------------------
    const focusModalEl = document.getElementById('focusModeModal');
    let focusModalInstance = null;
    if (focusModalEl) {
        focusModalInstance = bootstrap.Modal.getOrCreateInstance(focusModalEl);
    }

    let activeFocusTaskId = null;
    let timerDuration = 25 * 60; // 25 minutes default
    let timeRemaining = timerDuration;
    let timerInterval = null;
    let isTimerRunning = false;
    let totalSecondsFocused = 0;
    let soundEnabled = true;

    const timerDigitsEl = document.getElementById('pomodoroTimerDigits');
    const timerStatusLabel = document.getElementById('timerStatusLabel');
    const iconTimerPlay = document.getElementById('iconTimerPlay');
    const minutesFocusedCount = document.getElementById('minutesFocusedCount');
    const focusTaskTitle = document.getElementById('focusTaskTitle');
    const focusTaskCategory = document.getElementById('focusTaskCategory');
    const focusTaskPriority = document.getElementById('focusTaskPriority');
    const focusTaskEstimated = document.getElementById('focusTaskEstimated');

    function formatTime(seconds) {
        const mins = Math.floor(seconds / 60);
        const secs = seconds % 60;
        return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    }

    function updateTimerUI() {
        if (timerDigitsEl) {
            timerDigitsEl.textContent = formatTime(timeRemaining);
        }
        if (isTimerRunning) {
            document.title = `(${formatTime(timeRemaining)}) ${focusTaskTitle ? focusTaskTitle.textContent : 'Focus'} - SmartDay`;
        } else {
            document.title = 'Dashboard - Smart Daily Task Manager';
        }
    }

    function playChime() {
        if (!soundEnabled) return;
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (!AudioContext) return;
            const ctx = new AudioContext();
            const now = ctx.currentTime;

            // Note 1: E5
            const osc1 = ctx.createOscillator();
            const gain1 = ctx.createGain();
            osc1.type = 'sine';
            osc1.frequency.setValueAtTime(659.25, now);
            gain1.gain.setValueAtTime(0.15, now);
            gain1.gain.exponentialRampToValueAtTime(0.001, now + 0.8);
            osc1.connect(gain1);
            gain1.connect(ctx.destination);
            osc1.start(now);
            osc1.stop(now + 0.8);

            // Note 2: B5
            const osc2 = ctx.createOscillator();
            const gain2 = ctx.createGain();
            osc2.type = 'sine';
            osc2.frequency.setValueAtTime(987.77, now + 0.2);
            gain2.gain.setValueAtTime(0.2, now + 0.2);
            gain2.gain.exponentialRampToValueAtTime(0.001, now + 1.2);
            osc2.connect(gain2);
            gain2.connect(ctx.destination);
            osc2.start(now + 0.2);
            osc2.stop(now + 1.2);
        } catch (e) {
            console.warn("Audio notification chime prevented:", e);
        }
    }

    function startTimer() {
        if (isTimerRunning) return;
        isTimerRunning = true;
        if (iconTimerPlay) {
            iconTimerPlay.className = 'bi bi-pause-fill fs-2 text-dark';
        }
        if (timerStatusLabel) timerStatusLabel.textContent = '🔥 Deep focus in progress...';

        timerInterval = setInterval(function () {
            if (timeRemaining > 0) {
                timeRemaining--;
                totalSecondsFocused++;
                if (minutesFocusedCount) {
                    minutesFocusedCount.textContent = Math.floor(totalSecondsFocused / 60);
                }
                updateTimerUI();
            } else {
                pauseTimer();
                playChime();
                if (timerStatusLabel) timerStatusLabel.textContent = '🎉 Time is up! Take a breather or complete task.';
                if (window.confetti) {
                    confetti({ particleCount: 100, spread: 80 });
                }
            }
        }, 1000);
    }

    function pauseTimer() {
        isTimerRunning = false;
        clearInterval(timerInterval);
        if (iconTimerPlay) {
            iconTimerPlay.className = 'bi bi-play-fill fs-2 text-dark';
        }
        if (timerStatusLabel) timerStatusLabel.textContent = 'Timer paused';
        updateTimerUI();
    }

    function resetTimer() {
        pauseTimer();
        timeRemaining = timerDuration;
        if (timerStatusLabel) timerStatusLabel.textContent = 'Ready to begin';
        updateTimerUI();
    }

    // Hook focus buttons (on Hero card and individual task rows/cards)
    document.querySelectorAll('.btn-start-focus').forEach(function (btn) {
        btn.addEventListener('click', function () {
            activeFocusTaskId = this.getAttribute('data-id');
            const title = this.getAttribute('data-title') || 'Active Task';
            const cat = this.getAttribute('data-category') || 'General';
            const prio = this.getAttribute('data-priority') || 'Medium';
            const hrs = this.getAttribute('data-hours') || '1.0';

            if (focusTaskTitle) focusTaskTitle.textContent = title;
            if (focusTaskCategory) focusTaskCategory.textContent = cat;
            if (focusTaskPriority) {
                focusTaskPriority.textContent = prio + ' Priority';
                focusTaskPriority.className = `badge badge-priority-${prio}`;
            }
            if (focusTaskEstimated) focusTaskEstimated.textContent = `Estimated: ~${hrs}h`;

            resetTimer();
            if (focusModalInstance) focusModalInstance.show();
        });
    });

    // Toggle Play/Pause Button
    const btnToggleTimer = document.getElementById('btnToggleTimer');
    if (btnToggleTimer) {
        btnToggleTimer.addEventListener('click', function () {
            if (isTimerRunning) {
                pauseTimer();
            } else {
                startTimer();
            }
        });
    }

    // Reset Button
    const btnResetTimer = document.getElementById('btnResetTimer');
    if (btnResetTimer) {
        btnResetTimer.addEventListener('click', resetTimer);
    }

    // Preset duration buttons (25m, 50m, 5m)
    document.querySelectorAll('.btn-timer-preset').forEach(function (btn) {
        btn.addEventListener('click', function () {
            document.querySelectorAll('.btn-timer-preset').forEach(b => b.classList.remove('active'));
            this.classList.add('active');
            const mins = parseInt(this.getAttribute('data-minutes'), 10) || 25;
            timerDuration = mins * 60;
            resetTimer();
        });
    });

    // Sound toggle
    const btnToggleSound = document.getElementById('btnToggleSound');
    const iconSoundToggle = document.getElementById('iconSoundToggle');
    if (btnToggleSound && iconSoundToggle) {
        btnToggleSound.addEventListener('click', function () {
            soundEnabled = !soundEnabled;
            iconSoundToggle.className = soundEnabled ? 'bi bi-volume-up fs-5 text-white' : 'bi bi-volume-mute fs-5 text-danger';
        });
    }

    // Complete Task from Focus Modal
    const btnFocusCompleteTask = document.getElementById('btnFocusCompleteTask');
    if (btnFocusCompleteTask) {
        btnFocusCompleteTask.addEventListener('click', function () {
            if (!activeFocusTaskId) return;

            pauseTimer();
            if (window.confetti) {
                confetti({
                    particleCount: 150,
                    spread: 100,
                    origin: { y: 0.6 }
                });
            }

            fetch(`/api/tasks/${activeFocusTaskId}/update-status`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({ status: 'Completed' })
            })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    setTimeout(function () {
                        if (focusModalInstance) focusModalInstance.hide();
                        window.location.reload();
                    }, 800);
                }
            })
            .catch(err => {
                console.error("Error completing task from timer:", err);
                window.location.reload();
            });
        });
    }

    // Reset document title when modal closes
    if (focusModalEl) {
        focusModalEl.addEventListener('hidden.bs.modal', function () {
            pauseTimer();
            document.title = 'Dashboard - Smart Daily Task Manager';
        });
    }
});
