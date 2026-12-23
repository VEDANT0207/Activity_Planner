/**
 * SmartDay 2.0 — Modern SPA Client
 * Connects cleanly to FastAPI /api/v1/... endpoints
 */

const app = {
    user: null,
    categories: [],
    tasks: [],
    currentRoute: 'overview',
    taskFilter: 'active',
    taskViewMode: localStorage.getItem('smartday_view_mode') || 'list',
    charts: {},
    focus: {
        sessionId: null,
        totalSeconds: 25 * 60,
        remainingSeconds: 25 * 60,
        elapsedSeconds: 0,
        running: false,
        interval: null
    },
    activeSubtaskTaskId: null,
    brainDumpDrafts: [],
    breakdownDrafts: [],
    routines: [],
    activityPeriod: '30d',
    activityKey: 'all_fixed',
    activityOptions: [],

    // ---------------------------------------------------------
    // INIT & THEME
    // ---------------------------------------------------------
    async init() {
        const savedMood = localStorage.getItem('smartday_mood') || 'auto';
        const moodSel = document.getElementById('circadianMoodSelect');
        if (moodSel) moodSel.value = savedMood;
        this.applyCircadianTheme(savedMood);
        if (!this._circadianTimer) {
            this._circadianTimer = setInterval(() => {
                if ((localStorage.getItem('smartday_mood') || 'auto') === 'auto') {
                    this.applyCircadianTheme('auto');
                    if (this.user) this.updateGreetingText();
                }
            }, 60000);
        }
        this.bindGlobalEvents();
        lucide.createIcons();

        try {
            const res = await this.api('/api/v1/auth/me');
            this.user = res.user;
            if (savedMood !== 'auto') {
                this.applyCircadianTheme(savedMood);
            }
            const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone;
            if (browserTz && browserTz !== this.user.timezone) {
                this.api('/api/v1/auth/preferences', {
                    method: 'PATCH',
                    body: JSON.stringify({ timezone: browserTz })
                }).catch(() => {});
            }
            this.showAppShell();
            await this.loadCategories();
            this.navigate('overview');
        } catch {
            this.showAuthView();
        }
    },

    async api(url, options = {}) {
        const opts = {
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
            ...options
        };
        const res = await fetch(url, opts);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.detail || data.message || 'Request failed');
        }
        return data;
    },

    toast(msg, type = 'info') {
        const container = document.getElementById('toastContainer');
        const colors = {
            success: 'bg-emerald-600 text-white',
            error: 'bg-rose-600 text-white',
            info: 'bg-slate-900 dark:bg-indigo-600 text-white'
        };
        const el = document.createElement('div');
        el.className = `px-4 py-3 rounded-2xl shadow-xl text-xs font-semibold flex items-center gap-2 ${colors[type] || colors.info}`;
        el.textContent = msg;
        container.appendChild(el);
        setTimeout(() => el.remove(), 3800);
    },

    applyCircadianTheme(mode = 'auto') {
        localStorage.setItem('smartday_mood', mode);
        let phase = mode;
        if (mode === 'auto') {
            const hr = new Date().getHours();
            const min = new Date().getMinutes();
            const hm = hr * 60 + min;
            if (hm >= 300 && hm < 720) phase = 'morning';        // 05:00 - 11:59
            else if (hm >= 720 && hm < 1020) phase = 'afternoon'; // 12:00 - 16:59
            else if (hm >= 1020 && hm < 1230) phase = 'evening';  // 17:00 - 20:29
            else phase = 'night';                                 // 20:30 - 04:59
        }

        const palettes = {
            morning: {
                dark: false,
                skyTop: '#bae6fd', skyMid: '#e0f2fe', skyBot: '#f0fdf4',
                sidebar: '#132a2e',
                sun: '#fde047', glow: '#fef08a', sunY: '185', stars: '0',
                hillB: '#6ee7b7', hillM: '#34d399', hillF: '#10b981', leaf: '#059669'
            },
            afternoon: {
                dark: false,
                skyTop: '#dbeafe', skyMid: '#eff6ff', skyBot: '#f8fafc',
                sidebar: '#1e293b',
                sun: '#fcd34d', glow: '#fde68a', sunY: '130', stars: '0',
                hillB: '#93c5fd', hillM: '#6ee7b7', hillF: '#0d9488', leaf: '#0f766e'
            },
            evening: {
                dark: false,
                skyTop: '#fda4af', skyMid: '#fed7aa', skyBot: '#fff1f2',
                sidebar: '#2e1627',
                sun: '#fef08a', glow: '#fdba74', sunY: '255', stars: '0.15',
                hillB: '#fb7185', hillM: '#c084fc', hillF: '#7c2d12', leaf: '#9f1239'
            },
            night: {
                dark: true,
                skyTop: '#090d16', skyMid: '#131b2e', skyBot: '#1e1b4b',
                sidebar: '#0b101d',
                sun: '#e2e8f0', glow: '#818cf8', sunY: '165', stars: '0.85',
                hillB: '#312e81', hillM: '#1e293b', hillF: '#0f172a', leaf: '#334155'
            }
        };

        const p = palettes[phase] || palettes.morning;
        document.documentElement.setAttribute('data-circadian', phase);
        const root = document.documentElement.style;
        root.setProperty('--sky-top', p.skyTop);
        root.setProperty('--sky-mid', p.skyMid);
        root.setProperty('--sky-bot', p.skyBot);
        root.setProperty('--sidebar-bg', p.sidebar);

        const setAttr = (id, attr, val) => {
            const el = document.getElementById(id);
            if (el) el.setAttribute(attr, val);
        };
        setAttr('horizonStars', 'opacity', p.stars);
        setAttr('horizonCelestial', 'fill', p.sun);
        setAttr('horizonCelestial', 'cy', p.sunY);
        setAttr('horizonCelestialGlow', 'fill', p.glow);
        setAttr('horizonCelestialGlow', 'cy', p.sunY);
        setAttr('hillBack', 'fill', p.hillB);
        setAttr('hillMid', 'fill', p.hillM);
        setAttr('hillFront', 'fill', p.hillF);
        setAttr('leafAccent', 'fill', p.leaf);

        this.applyTheme(p.dark ? 'dark' : 'light');
        if (this.user) this.updateGreetingText(phase);
    },

    updateGreetingText(phaseOverride = null) {
        if (!this.user) return;
        const mood = localStorage.getItem('smartday_mood') || 'auto';
        let greet = 'Good evening';
        if (mood !== 'auto' && phaseOverride) {
            greet = phaseOverride === 'morning' ? 'Good morning'
                : phaseOverride === 'afternoon' ? 'Good afternoon'
                : phaseOverride === 'evening' ? 'Good evening'
                : 'Good night';
        } else {
            const hr = new Date().getHours();
            greet = hr < 12 ? 'Good morning' : hr < 17 ? 'Good afternoon' : 'Good evening';
        }
        const el = document.getElementById('pageGreeting');
        if (el) el.textContent = `${greet}, ${this.user.username}`;
    },

    applyTheme(theme) {
        const root = document.documentElement;
        if (theme === 'dark') {
            root.classList.add('dark');
            root.classList.remove('light');
        } else {
            root.classList.remove('dark');
            root.classList.add('light');
        }
        localStorage.setItem('smartday_theme', theme);
        const label = document.getElementById('themeLabel');
        const icon = document.getElementById('themeIcon');
        if (label) label.textContent = theme === 'dark' ? 'Light' : 'Dark';
        if (icon) icon.setAttribute('data-lucide', theme === 'dark' ? 'sun' : 'moon');
        lucide.createIcons();
    },

    async toggleTheme() {
        const next = document.documentElement.classList.contains('dark') ? 'light' : 'dark';
        this.applyTheme(next);
        if (this.user) {
            this.api('/api/v1/auth/preferences', {
                method: 'PATCH',
                body: JSON.stringify({ theme_preference: next })
            }).catch(() => {});
        }
        if (this.currentRoute === 'overview') this.loadOverview();
        if (this.currentRoute === 'insights') this.loadInsights();
    },

    showAuthView() {
        document.getElementById('authView').classList.remove('hidden');
        document.getElementById('appShell').classList.add('hidden');
    },

    showAppShell() {
        document.getElementById('authView').classList.add('hidden');
        document.getElementById('appShell').classList.remove('hidden');
        const phase = document.documentElement.getAttribute('data-circadian');
        this.updateGreetingText(phase);
        this.refreshTelegramSidebarStatus();
    },

    // ---------------------------------------------------------
    // NAVIGATION
    // ---------------------------------------------------------
    navigate(route) {
        this.currentRoute = route;
        document.querySelectorAll('main > section').forEach(sec => sec.classList.add('hidden'));
        const target = document.getElementById(`view-${route}`);
        if (target) target.classList.remove('hidden');

        // Active sidebar styling (rich dark surface)
        document.querySelectorAll('#sidebarNav .nav-item').forEach(btn => {
            const active = btn.getAttribute('data-route') === route;
            btn.className = active
                ? 'nav-item w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-semibold bg-white/15 text-white shadow-sm transition'
                : 'nav-item w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-white/70 hover:bg-white/10 hover:text-white transition';
        });

        const mobileSel = document.getElementById('mobileNavSelect');
        if (mobileSel) mobileSel.value = route;

        const subtitles = {
            overview: 'Here is your day at a glance.',
            tasks: 'Manage your tasks, Kanban board, and daily time-blocked plan.',
            focus: 'A calmer space to do meaningful deep work.',
            insights: 'Patterns, focus trends, and ML observations.',
            ai: 'Turn messy thoughts into clear, actionable steps.'
        };
        document.getElementById('pageSubtitle').textContent = subtitles[route] || '';

        if (route === 'overview') this.loadOverview();
        if (route === 'tasks') this.loadTasks();
        if (route === 'focus') this.loadFocusWorkspace();
        if (route === 'insights') this.loadInsights();
        if (route === 'ai') this.loadAIStudio();
        lucide.createIcons();
    },

    // ---------------------------------------------------------
    // GLOBAL EVENTS
    // ---------------------------------------------------------
    bindGlobalEvents() {
        // Auth tabs
        const tabLogin = document.getElementById('tabLoginBtn');
        const tabReg = document.getElementById('tabRegisterBtn');
        const loginForm = document.getElementById('loginForm');
        const regForm = document.getElementById('registerForm');

        tabLogin.addEventListener('click', () => {
            loginForm.classList.remove('hidden');
            regForm.classList.add('hidden');
            tabLogin.classList.add('bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-slate-900', 'dark:text-white');
            tabReg.classList.remove('bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-slate-900', 'dark:text-white');
        });
        tabReg.addEventListener('click', () => {
            regForm.classList.remove('hidden');
            loginForm.classList.add('hidden');
            tabReg.classList.add('bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-slate-900', 'dark:text-white');
            tabLogin.classList.remove('bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-slate-900', 'dark:text-white');
        });

        loginForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                const res = await this.api('/api/v1/auth/login', {
                    method: 'POST',
                    body: JSON.stringify({
                        username_or_email: document.getElementById('loginIdent').value,
                        password: document.getElementById('loginPassword').value
                    })
                });
                this.user = res.user;
                this.showAppShell();
                await this.loadCategories();
                this.navigate('overview');
                this.toast(`Welcome back, ${this.user.username}!`, 'success');
            } catch (err) {
                this.toast(err.message, 'error');
            }
        });

        regForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            try {
                const res = await this.api('/api/v1/auth/register', {
                    method: 'POST',
                    body: JSON.stringify({
                        username: document.getElementById('regUsername').value,
                        email: document.getElementById('regEmail').value,
                        password: document.getElementById('regPassword').value
                    })
                });
                this.user = res.user;
                this.showAppShell();
                await this.loadCategories();
                this.navigate('overview');
                this.toast('Account created! Welcome to SmartDay 2.0.', 'success');
            } catch (err) {
                this.toast(err.message, 'error');
            }
        });

        document.getElementById('logoutBtn').addEventListener('click', async () => {
            await this.api('/api/v1/auth/logout', { method: 'POST' });
            this.user = null;
            this.showAuthView();
        });

        // Theme & Circadian Mood buttons
        ['themeToggleBtn', 'authThemeBtn', 'mobileThemeBtn'].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.addEventListener('click', () => this.toggleTheme());
        });
        const moodSel = document.getElementById('circadianMoodSelect');
        if (moodSel) {
            moodSel.addEventListener('change', (e) => this.applyCircadianTheme(e.target.value));
        }

        // Sidebar nav
        document.querySelectorAll('#sidebarNav .nav-item').forEach(btn => {
            btn.addEventListener('click', () => this.navigate(btn.getAttribute('data-route')));
        });
        document.getElementById('mobileNavSelect').addEventListener('change', (e) => {
            this.navigate(e.target.value);
        });

        // Quick Add Omnibar
        document.getElementById('quickAddForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const input = document.getElementById('quickAddInput');
            const text = input.value.trim();
            if (!text) return;
            try {
                const res = await this.api('/api/v1/tasks/quick-add', {
                    method: 'POST',
                    body: JSON.stringify({ quick_text: text })
                });
                input.value = '';
                this.toast(`Added "${res.task.title}" (${res.task.priority})`, 'success');
                await this.loadCategories();
                this.navigate(this.currentRoute);
            } catch (err) {
                this.toast(err.message, 'error');
            }
        });

        // Task Modal Events
        document.getElementById('openNewTaskBtn').addEventListener('click', () => this.openTaskModal());
        document.getElementById('closeTaskModalBtn').addEventListener('click', () => this.closeTaskModal());
        document.getElementById('cancelTaskModalBtn').addEventListener('click', () => this.closeTaskModal());
        document.getElementById('taskModalForm').addEventListener('submit', (e) => this.saveTaskModal(e));

        ['modalTaskMins', 'modalTaskPriority', 'modalTaskCategory'].forEach(id => {
            document.getElementById(id).addEventListener('change', () => this.updateMLPredictionHint());
        });

        // Tasks View Filters & Mode
        document.querySelectorAll('#taskFilterPills .filter-pill').forEach(btn => {
            btn.addEventListener('click', () => {
                this.taskFilter = btn.getAttribute('data-filter');
                document.querySelectorAll('#taskFilterPills .filter-pill').forEach(b => {
                    b.className = b === btn
                        ? 'filter-pill px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-indigo-600 text-white'
                        : 'filter-pill px-3.5 py-1.5 rounded-xl text-xs font-semibold text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800';
                });
                this.loadTasks();
            });
        });

        document.getElementById('taskSearchInput').addEventListener('input', () => this.loadTasks());
        document.getElementById('taskCategoryFilter').addEventListener('change', () => this.loadTasks());
        document.getElementById('btnViewList').addEventListener('click', () => this.setTaskViewMode('list'));
        document.getElementById('btnViewBoard').addEventListener('click', () => this.setTaskViewMode('board'));
        document.getElementById('btnViewPlan').addEventListener('click', () => this.setTaskViewMode('plan'));

        // Modal Instruction Analyzer & Future-Date Capacity Check
        document.getElementById('analyzeInstructionsBtn').addEventListener('click', () => this.analyzeModalInstructions());
        document.getElementById('applyAnalysisBtn').addEventListener('click', () => this.applyModalAnalysis());
        ['modalTaskDue', 'modalTaskMins', 'modalTaskDomain'].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.addEventListener('change', () => this.updateDateCapacityAlert());
        });

        // Timetable & Life Schedule Modal Events
        const openSchedBtn = document.getElementById('openScheduleModalBtn');
        if (openSchedBtn) openSchedBtn.addEventListener('click', () => this.openScheduleModal());
        const profForm = document.getElementById('scheduleProfileForm');
        if (profForm) profForm.addEventListener('submit', (e) => this.saveScheduleProfile(e));
        const parseFileBtn = document.getElementById('parseTimetableFileBtn');
        if (parseFileBtn) parseFileBtn.addEventListener('click', () => this.parseTimetableFile());
        const parseTextBtn = document.getElementById('parseTimetableTextBtn');
        if (parseTextBtn) parseTextBtn.addEventListener('click', () => this.parseTimetableText());
        const addExForm = document.getElementById('addExceptionForm');
        if (addExForm) addExForm.addEventListener('submit', (e) => this.saveDayException(e));

        // Subtasks add
        document.getElementById('addSubtaskForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const inp = document.getElementById('newSubtaskInput');
            if (!this.activeSubtaskTaskId || !inp.value.trim()) return;
            await this.api(`/api/v1/tasks/${this.activeSubtaskTaskId}/subtasks`, {
                method: 'POST',
                body: JSON.stringify({ title: inp.value.trim(), estimated_minutes: 15 })
            });
            inp.value = '';
            this.openSubtasksModal(this.activeSubtaskTaskId);
        });

        // Planner
        const pDate = document.getElementById('plannerDateInput');
        pDate.value = new Date().toISOString().split('T')[0];
        pDate.addEventListener('change', () => this.loadPlanner());
        document.getElementById('generatePlanBtn').addEventListener('click', async () => {
            try {
                const res = await this.api('/api/v1/planner/generate', {
                    method: 'POST',
                    body: JSON.stringify({ plan_date: pDate.value, start_hour: 9 })
                });
                if (res.availability) this.renderFreeWindowsStrip(res.availability);
                this.renderPlannerTimeline(res.blocks, res.overflow_tasks || []);
                this.toast('Daily schedule generated!', 'success');
            } catch (err) {
                this.toast(err.message, 'error');
            }
        });

        // Fixed Daily Routine Form
        const addRoutineForm = document.getElementById('addRoutineForm');
        if (addRoutineForm) {
            addRoutineForm.addEventListener('submit', async (e) => {
                e.preventDefault();
                const title = document.getElementById('newRoutineTitle').value.trim();
                const mins = parseInt(document.getElementById('newRoutineMins').value, 10) || 30;
                const folTimeEl = document.getElementById('newRoutineFollowupTime');
                const folTime = folTimeEl ? folTimeEl.value : '';
                if (!title) return;
                await this.api('/api/v1/routines', {
                    method: 'POST',
                    body: JSON.stringify({
                        title,
                        default_minutes: mins,
                        followup_time: folTime || null
                    })
                });
                document.getElementById('newRoutineTitle').value = '';
                if (folTimeEl) folTimeEl.value = '';
                this.toast('Fixed daily task added!', 'success');
                this.loadTasks();
            });
        }

        // Telegram Linking & Notification Preferences Events (Phase 1)
        const tgBtn = document.getElementById('openTelegramModalBtn');
        if (tgBtn) tgBtn.addEventListener('click', () => this.openTelegramModal());
        const tgGen = document.getElementById('tgGenerateTokenBtn');
        if (tgGen) tgGen.addEventListener('click', () => this.generateTelegramToken());
        const tgUnlink = document.getElementById('tgUnlinkBtn');
        if (tgUnlink) tgUnlink.addEventListener('click', () => this.unlinkTelegram());
        const tgCopy = document.getElementById('tgCopyTokenBtn');
        if (tgCopy) tgCopy.addEventListener('click', () => {
            const txt = document.getElementById('tgTokenCommand').textContent;
            navigator.clipboard?.writeText(txt).then(() => this.toast('Link command copied!', 'success'));
        });
        const notifForm = document.getElementById('notifPrefsForm');
        if (notifForm) notifForm.addEventListener('submit', (e) => this.saveNotifPreferences(e));

        // Insights Activity Explorer (7D / 30D / 1Y + Searchable Dropdown)
        document.querySelectorAll('#periodSwitcher .period-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                this.activityPeriod = btn.getAttribute('data-period');
                document.querySelectorAll('#periodSwitcher .period-btn').forEach(b => {
                    b.className = b === btn
                        ? 'period-btn px-3 py-1 rounded-lg text-xs font-semibold bg-white dark:bg-slate-700 shadow-sm'
                        : 'period-btn px-3 py-1 rounded-lg text-xs font-semibold text-slate-500';
                });
                this.loadActivityExplorer();
            });
        });
        const actSelect = document.getElementById('activitySelect');
        if (actSelect) {
            actSelect.addEventListener('change', (e) => {
                this.activityKey = e.target.value;
                this.loadActivityExplorer();
            });
        }
        const actSearch = document.getElementById('activitySearchInput');
        if (actSearch) {
            actSearch.addEventListener('input', () => this.filterActivityDropdown());
        }

        // Focus Controls
        document.getElementById('focusToggleBtn').addEventListener('click', () => this.toggleFocusTimer());
        document.getElementById('focusFinishBtn').addEventListener('click', () => this.finishFocusSession());
        document.getElementById('focusResetBtn').addEventListener('click', () => this.resetFocusTimer());
        document.querySelectorAll('.focus-preset').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('.focus-preset').forEach(b => {
                    b.className = 'focus-preset px-3.5 py-1.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-300 hover:bg-slate-700';
                });
                btn.className = 'focus-preset px-3.5 py-1.5 rounded-full text-xs font-semibold bg-indigo-600 text-white';
                const mins = parseInt(btn.getAttribute('data-mins'), 10);
                this.focus.totalSeconds = mins * 60;
                this.resetFocusTimer();
            });
        });

        // AI Studio
        document.getElementById('aiBrainDumpBtn').addEventListener('click', () => this.runBrainDump());
        document.getElementById('aiBreakdownBtn').addEventListener('click', () => this.runBreakdown());
    },

    // ---------------------------------------------------------
    // CATEGORIES
    // ---------------------------------------------------------
    async loadCategories() {
        const res = await this.api('/api/v1/categories');
        this.categories = res.categories || [];
        const optionsHtml = '<option value="">General</option>' +
            this.categories.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
        document.getElementById('modalTaskCategory').innerHTML = optionsHtml;
        document.getElementById('taskCategoryFilter').innerHTML = '<option value="">All Categories</option>' +
            this.categories.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
    },

    // ---------------------------------------------------------
    // OVERVIEW
    // ---------------------------------------------------------
    async loadOverview() {
        const [data, planRes, analytics] = await Promise.all([
            this.api('/api/v1/overview'),
            this.api('/api/v1/planner/day'),
            this.api('/api/v1/analytics/overview')
        ]);
        this.overviewRecommendedId = data.recommended_task ? data.recommended_task.id : null;

        document.getElementById('kpiActive').textContent = data.kpis.active_tasks;
        document.getElementById('kpiDueToday').textContent = data.kpis.due_today;
        document.getElementById('kpiOverdue').textContent = data.kpis.overdue;
        document.getElementById('kpiStreak').textContent = data.kpis.streak_count;

        // Sidebar & Column 2 Capacity
        const wl = data.workload;
        document.getElementById('sidebarCapacityText').textContent = `${wl.planned_hours} / ${wl.capacity_hours} hrs`;
        const bar = document.getElementById('sidebarCapacityBar');
        bar.style.width = `${wl.percentage}%`;
        bar.className = `h-full rounded-full transition-all duration-500 ${
            wl.status_level === 'overload' ? 'bg-rose-400' : wl.status_level === 'heavy' ? 'bg-amber-400' : 'bg-emerald-400'
        }`;

        const ovBar = document.getElementById('overviewCapBar');
        if (ovBar) {
            ovBar.style.width = `${wl.percentage}%`;
            ovBar.className = `h-full rounded-full transition-all duration-500 ${
                wl.status_level === 'overload' ? 'bg-rose-500' : wl.status_level === 'heavy' ? 'bg-amber-500' : 'bg-emerald-500'
            }`;
        }
        const ovPct = document.getElementById('overviewCapPct');
        if (ovPct) ovPct.textContent = `${wl.percentage}%`;

        const pHours = document.getElementById('pulseHoursText');
        if (pHours) pHours.textContent = `${wl.planned_hours}h`;
        const pSub = document.getElementById('pulseCapSub');
        if (pSub) pSub.textContent = `of ${wl.capacity_hours}h`;
        const pMsg = document.getElementById('pulseMessage');
        if (pMsg) pMsg.textContent = wl.message;
        const tmrEl = document.getElementById('tomorrowPreviewPill');
        if (tmrEl && wl.tomorrow) {
            const tmr = wl.tomorrow;
            tmrEl.textContent = tmr.is_overloaded
                ? `⚠ Tomorrow: ${tmr.planned_hours}h planned vs ${tmr.study_free_hours}h study free`
                : `Tomorrow: ${tmr.open_hours}h open (${tmr.study_free_hours}h study free)`;
            tmrEl.className = tmr.is_overloaded
                ? 'mt-2 text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-rose-50 dark:bg-rose-950/60 text-rose-600 dark:text-rose-300'
                : 'mt-2 text-[11px] font-medium opacity-75';
        }
        const pBadge = document.getElementById('pulseStatusBadge');
        if (pBadge) {
            pBadge.textContent = wl.status_level === 'overload' ? 'Overloaded' : wl.status_level === 'heavy' ? 'Full Day' : 'Balanced';
            pBadge.className = `text-[10px] font-bold px-2 py-0.5 rounded-full ${
                wl.status_level === 'overload'
                    ? 'bg-rose-100 dark:bg-rose-950 text-rose-600'
                    : wl.status_level === 'heavy'
                        ? 'bg-amber-100 dark:bg-amber-950 text-amber-600'
                        : 'bg-emerald-100 dark:bg-emerald-950 text-emerald-700'
            }`;
        }

        // Column 1: Top Pick Card
        const rec = data.recommended_task;
        const recEl = document.getElementById('recommendedCard');
        const miniLabel = document.getElementById('miniFocusTaskLabel');
        if (rec) {
            if (miniLabel) miniLabel.textContent = rec.title;
            const riskBadge = rec.risk_level === 'High'
                ? `<span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-100 dark:bg-rose-950 text-rose-600 dark:text-rose-300">Slip Risk: ${rec.risk_score}%</span>`
                : `<span class="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-100 dark:bg-emerald-950 text-emerald-700 dark:text-emerald-300">Top Pick</span>`;
            recEl.innerHTML = `
                <div class="flex items-center justify-between gap-2 mb-1">
                    <span class="text-[10px] font-bold uppercase tracking-wider circadian-accent-text">North Star</span>
                    ${riskBadge}
                </div>
                <div class="font-bold text-sm leading-snug">${this.esc(rec.title)}</div>
                <div class="text-[11px] circadian-muted mt-1">${rec.priority} · ${rec.deadline_state} · ${rec.estimated_minutes}m</div>
                <div class="flex items-center gap-2 mt-2.5">
                    <button onclick="app.startFocusOnTask(${rec.id})" class="px-3 py-1 rounded-lg circadian-accent-btn text-[11px] font-semibold">Focus</button>
                    <button onclick="app.completeTask(${rec.id})" class="px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold">Done</button>
                    <button onclick="app.quickBreakdown(${rec.id})" class="px-2.5 py-1 rounded-lg circadian-pill text-[11px] font-semibold">⚡ Steps</button>
                </div>
            `;
        } else {
            if (miniLabel) miniLabel.textContent = 'No active tasks pending';
            recEl.innerHTML = `<div class="text-xs text-center py-2 opacity-75">✨ All caught up! Add a task above.</div>`;
        }

        // Column 2: Today's Schedule Blocks
        const schedEl = document.getElementById('overviewScheduleList');
        const blocks = planRes.blocks || [];
        if (!blocks.length) {
            schedEl.innerHTML = `<div class="py-8 text-center text-xs opacity-60">No blocks generated yet.<br>Click <strong>Auto-Plan Today</strong> below.</div>`;
        } else {
            schedEl.innerHTML = blocks.map(b => {
                const cls = b.block_type === 'break'
                    ? 'bg-amber-50/90 dark:bg-amber-950/40 text-amber-800 dark:text-amber-200 border-amber-200/60'
                    : b.block_type === 'routine'
                        ? 'bg-emerald-600 text-white border-emerald-500'
                        : 'bg-gradient-to-r from-indigo-600 to-violet-600 text-white border-indigo-500';
                return `
                <div class="flex items-center gap-2.5">
                    <span class="text-[11px] font-mono opacity-60 w-10 shrink-0">${b.start_time}</span>
                    <div class="flex-1 px-3 py-2 rounded-xl border text-xs font-semibold flex items-center justify-between ${cls}">
                        <span class="truncate pr-2">${this.esc(b.title)}</span>
                        <span class="text-[10px] opacity-80 shrink-0">${b.end_time}</span>
                    </div>
                </div>`;
            }).join('');
        }

        // Column 3: Productivity Insights & Weekly Chart
        document.getElementById('ovCompletionRate').textContent = `${analytics.completion_rate}%`;
        document.getElementById('ovCompletedCount').textContent = `${analytics.completed_count} done`;
        document.getElementById('ovFocusTodayMins').textContent = `${analytics.today_focus_minutes}m`;
        document.getElementById('ovAccuracyBias').textContent = analytics.accuracy_bias_pct !== 0
            ? `${analytics.accuracy_bias_pct > 0 ? '+' : ''}${analytics.accuracy_bias_pct}% est bias`
            : 'Calibrating';
        this.renderBarChart('overviewWeeklyChart', data.weekly_trend.labels, data.weekly_trend.counts);

        // Today's Tasks (3-3-3 Focus: top 3 quick tasks + overflow link)
        const listEl = document.getElementById('overviewTodayList');
        const t333 = data.three_three_three || { quick_tasks: data.today_tasks.slice(0, 3), extra_today_count: 0 };
        const quickList = t333.quick_tasks || [];
        if (!quickList.length) {
            listEl.innerHTML = `<div class="py-6 text-center text-xs circadian-muted">No extra tasks due today. Enjoy the breathing room!</div>`;
        } else {
            listEl.innerHTML = quickList.map(t => `
                <div class="py-2.5 flex items-center justify-between gap-3">
                    <div class="flex items-center gap-3 min-w-0">
                        <button onclick="app.completeTask(${t.id})" class="w-5 h-5 rounded-full border-2 border-slate-400/60 hover:border-emerald-500 hover:bg-emerald-500/10 shrink-0 transition" title="Complete"></button>
                        <span class="w-2.5 h-2.5 rounded-full shrink-0" style="background:${t.category_color || '#6366f1'}"></span>
                        <span class="text-sm font-semibold truncate">${this.esc(t.title)}</span>
                    </div>
                    <div class="flex items-center gap-3 shrink-0 text-xs circadian-muted">
                        <span class="hidden sm:inline">${t.category_name || 'General'}</span>
                        <span class="${t.deadline_state === 'Overdue' ? 'text-rose-500 font-semibold' : ''}">${t.estimated_minutes}m</span>
                    </div>
                </div>
            `).join('') + (t333.extra_today_count > 0 ? `
                <div class="pt-3 text-center">
                    <button onclick="app.navigate('tasks')" class="text-xs font-semibold circadian-accent-text hover:underline">
                        + ${t333.extra_today_count} more task(s) scheduled today →
                    </button>
                </div>` : '');
        }

        // Fixed Daily Checklist (check/cross + adjustable minutes + auto-timer)
        const routines = data.routines_today || [];
        const fixedEl = document.getElementById('overviewFixedList');
        const doneCount = routines.filter(r => r.is_completed_today).length;
        const progBadge = document.getElementById('overviewFixedProgress');
        if (progBadge) progBadge.textContent = `${doneCount}/${routines.length}`;

        if (!routines.length) {
            fixedEl.innerHTML = `
                <div class="py-6 text-center text-xs circadian-muted">
                    No fixed daily tasks yet.
                    <button onclick="app.openFixedDailyManager()" class="circadian-accent-text font-semibold hover:underline ml-1">Add one →</button>
                </div>`;
        } else {
            fixedEl.innerHTML = routines.map(r => `
                <div class="p-2.5 rounded-2xl circadian-subcard space-y-1.5">
                    <div class="flex items-center justify-between gap-2">
                        <div class="flex items-center gap-2.5 min-w-0">
                            <button onclick="app.toggleRoutineToday(${r.id}, ${!r.is_completed_today})"
                                    class="w-5 h-5 rounded-lg border-2 flex items-center justify-center shrink-0 transition ${r.is_completed_today ? 'bg-emerald-500 border-emerald-500 text-white' : 'border-slate-400/60 hover:border-emerald-500'}">
                                ${r.is_completed_today ? '<i data-lucide="check" class="w-3 h-3"></i>' : ''}
                            </button>
                            <span class="text-xs font-semibold truncate ${r.is_completed_today ? 'line-through circadian-muted' : ''}">${this.esc(r.title)}</span>
                        </div>
                        <div class="flex items-center gap-1 shrink-0">
                            <input type="number" min="1" max="600" value="${r.actual_minutes_today}"
                                   onchange="app.adjustRoutineMinutes(${r.id}, this.value, ${r.is_completed_today})"
                                   title="Adjust minutes logged today"
                                   class="w-12 px-1.5 py-0.5 rounded-lg text-[11px] text-center circadian-input">
                            <span class="text-[10px] circadian-muted">m</span>
                            <button onclick="app.editRoutineRemark(${r.id}, '${this.esc(r.remarks_today || '')}', ${r.actual_minutes_today})" class="p-1 rounded-lg hover:bg-emerald-500/15 circadian-muted" title="Add/Edit Remark">
                                <i data-lucide="message-square-plus" class="w-3.5 h-3.5"></i>
                            </button>
                            <button onclick="app.startFocusOnRoutine(${r.id}, ${r.default_minutes})" class="p-1 rounded-lg hover:bg-indigo-500/15 circadian-accent-text" title="Start Auto-Timer">
                                <i data-lucide="timer" class="w-3.5 h-3.5"></i>
                            </button>
                        </div>
                    </div>
                    ${r.remarks_today ? `<div class="pl-7 text-[11px] circadian-secondary italic">💬 ${this.esc(r.remarks_today)}</div>` : ''}
                </div>
            `).join('');
            lucide.createIcons();
        }
    },

    async generateTodayFromOverview() {
        const todayStr = new Date().toISOString().split('T')[0];
        await this.api('/api/v1/planner/generate', {
            method: 'POST',
            body: JSON.stringify({ plan_date: todayStr, start_hour: 9 })
        });
        this.toast('Today’s schedule generated!', 'success');
        this.loadOverview();
    },

    startRecommendedFocus() {
        if (this.overviewRecommendedId) {
            this.startFocusOnTask(this.overviewRecommendedId);
        } else {
            this.navigate('focus');
        }
    },

    openFixedDailyManager() {
        this.taskFilter = 'fixed';
        this.navigate('tasks');
        document.querySelectorAll('#taskFilterPills .filter-pill').forEach(b => {
            const isFixed = b.getAttribute('data-filter') === 'fixed';
            b.className = isFixed
                ? 'filter-pill px-3.5 py-1.5 rounded-xl text-xs font-semibold bg-emerald-600 text-white'
                : 'filter-pill px-3.5 py-1.5 rounded-xl text-xs font-semibold text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800';
        });
    },

    async toggleRoutineToday(routineId, completed) {
        const res = await this.api(`/api/v1/routines/${routineId}/log`, {
            method: 'POST',
            body: JSON.stringify({ is_completed: completed })
        });
        if (completed && window.confetti) confetti({ particleCount: 55, spread: 60, origin: { y: 0.7 } });
        this.toast(completed ? `Logged ${res.actual_minutes}m! Streak updated.` : 'Unchecked for today.', completed ? 'success' : 'info');
        this.loadOverview();
    },

    async adjustRoutineMinutes(routineId, minutesVal, currentlyCompleted) {
        const mins = Math.max(1, parseInt(minutesVal, 10) || 15);
        await this.api(`/api/v1/routines/${routineId}/log`, {
            method: 'POST',
            body: JSON.stringify({ is_completed: true, actual_minutes: mins })
        });
        this.toast(`Updated today's log to ${mins} mins`, 'success');
        if (!currentlyCompleted) this.loadOverview();
    },

    async editRoutineRemark(routineId, currentRemark, mins) {
        const next = prompt('Remark / comment for today (e.g., "4 km completed", "Arrays 4 ques"):', currentRemark || '');
        if (next === null) return;
        await this.api(`/api/v1/routines/${routineId}/log`, {
            method: 'POST',
            body: JSON.stringify({ is_completed: true, actual_minutes: mins, remarks: next.trim() })
        });
        this.toast('Remark saved!', 'success');
        this.navigate(this.currentRoute);
    },

    async refreshTelegramSidebarStatus() {
        try {
            const st = await this.api('/api/v1/telegram/status');
            const dot = document.getElementById('sidebarTgStatusDot');
            if (dot) {
                dot.className = st.linked
                    ? 'w-2 h-2 rounded-full bg-emerald-400 shadow-sm'
                    : 'w-2 h-2 rounded-full bg-amber-400/70';
            }
            return st;
        } catch {
            return null;
        }
    },

    async openTelegramModal() {
        document.getElementById('telegramModal').classList.remove('hidden');
        document.getElementById('tgTokenBox').classList.add('hidden');
        lucide.createIcons();
        const st = await this.refreshTelegramSidebarStatus();
        if (!st) return;

        const statusEl = document.getElementById('tgLinkStatusText');
        const badgeEl = document.getElementById('tgLinkBadge');
        const unlinkBtn = document.getElementById('tgUnlinkBtn');
        const botHint = document.getElementById('tgBotConfigHint');
        if (botHint) {
            if (st.bot_configured && st.bot_username) {
                botHint.innerHTML = `Bot: <a href="https://t.me/${this.esc(st.bot_username)}" target="_blank" class="circadian-accent-text font-semibold hover:underline">@${this.esc(st.bot_username)}</a> (${this.esc(st.bot_mode)} mode)`;
                botHint.classList.remove('hidden');
            } else if (!st.bot_configured) {
                botHint.textContent = 'Add TELEGRAM_BOT_TOKEN from @BotFather in backend/.env to start the bot.';
                botHint.classList.remove('hidden');
            } else {
                botHint.classList.add('hidden');
            }
        }
        if (st.linked) {
            const handle = st.telegram_username ? `@${st.telegram_username}` : (st.telegram_first_name || `ID ${st.telegram_user_id}`);
            statusEl.textContent = `Linked cleanly to ${handle}`;
            badgeEl.textContent = 'Linked';
            badgeEl.className = 'px-2.5 py-1 rounded-full text-[11px] font-bold bg-emerald-500/20 text-emerald-500';
            unlinkBtn.classList.remove('hidden');
        } else {
            statusEl.textContent = 'Not linked yet — generate a 10-min token below.';
            badgeEl.textContent = 'Not Linked';
            badgeEl.className = 'px-2.5 py-1 rounded-full text-[11px] font-bold bg-slate-500/20 circadian-muted';
            unlinkBtn.classList.add('hidden');
        }

        const np = st.notifications || {};
        document.getElementById('notifDigestEnabled').checked = np.daily_digest_enabled !== false;
        document.getElementById('notifDigestTime').value = np.daily_digest_time || '07:00';
        document.getElementById('notifQuietStart').value = np.quiet_hours_start || '23:00';
        document.getElementById('notifQuietEnd').value = np.quiet_hours_end || '06:30';
    },

    async generateTelegramToken() {
        try {
            const res = await this.api('/api/v1/telegram/link-token', { method: 'POST' });
            document.getElementById('tgTokenCommand').textContent = `/link ${res.token}`;
            document.getElementById('tgTokenExpiryNote').textContent = `Expires in ${res.ttl_minutes} minutes · Single-use SHA-256 protected token`;
            document.getElementById('tgTokenBox').classList.remove('hidden');
        } catch (err) {
            this.toast(err.message, 'error');
        }
    },

    async unlinkTelegram() {
        if (!confirm('Unlink your Telegram account from SmartDay?')) return;
        await this.api('/api/v1/telegram/unlink', { method: 'DELETE' });
        this.toast('Telegram account unlinked.', 'info');
        this.openTelegramModal();
    },

    async saveNotifPreferences(e) {
        e.preventDefault();
        await this.api('/api/v1/notifications/preferences', {
            method: 'PATCH',
            body: JSON.stringify({
                daily_digest_enabled: document.getElementById('notifDigestEnabled').checked,
                daily_digest_time: document.getElementById('notifDigestTime').value,
                quiet_hours_start: document.getElementById('notifQuietStart').value,
                quiet_hours_end: document.getElementById('notifQuietEnd').value,
            })
        });
        this.toast('Notification schedule saved!', 'success');
    },

    // ---------------------------------------------------------
    // TASKS & PLANNER (LIST + KANBAN + DAY PLAN)
    // ---------------------------------------------------------
    setTaskViewMode(mode) {
        this.taskViewMode = mode;
        localStorage.setItem('smartday_view_mode', mode);
        const listC = document.getElementById('tasksListContainer');
        const boardC = document.getElementById('tasksBoardContainer');
        const planC = document.getElementById('tasksPlanContainer');
        const routinesC = document.getElementById('routinesManagerContainer');
        const btnL = document.getElementById('btnViewList');
        const btnB = document.getElementById('btnViewBoard');
        const btnP = document.getElementById('btnViewPlan');

        if (this.taskFilter === 'fixed') return;
        routinesC.classList.add('hidden');
        listC.classList.add('hidden');
        boardC.classList.add('hidden');
        planC.classList.add('hidden');

        [btnL, btnB, btnP].forEach(b => {
            b.className = 'px-3 py-1 rounded-lg text-xs font-semibold text-slate-500';
        });

        if (mode === 'board') {
            boardC.classList.remove('hidden');
            btnB.className = 'px-3 py-1 rounded-lg text-xs font-semibold bg-white dark:bg-slate-700 shadow-sm';
        } else if (mode === 'plan') {
            planC.classList.remove('hidden');
            btnP.className = 'px-3 py-1 rounded-lg text-xs font-semibold bg-white dark:bg-slate-700 shadow-sm';
            this.loadPlanner();
        } else {
            listC.classList.remove('hidden');
            btnL.className = 'px-3 py-1 rounded-lg text-xs font-semibold bg-white dark:bg-slate-700 shadow-sm';
        }
    },

    async loadTasks() {
        const listC = document.getElementById('tasksListContainer');
        const boardC = document.getElementById('tasksBoardContainer');
        const planC = document.getElementById('tasksPlanContainer');
        const routinesC = document.getElementById('routinesManagerContainer');

        if (this.taskFilter === 'fixed') {
            listC.classList.add('hidden');
            boardC.classList.add('hidden');
            planC.classList.add('hidden');
            routinesC.classList.remove('hidden');
            const res = await this.api('/api/v1/routines');
            this.routines = res.routines || [];
            this.renderRoutinesManager();
            lucide.createIcons();
            return;
        }

        routinesC.classList.add('hidden');
        const search = document.getElementById('taskSearchInput').value.trim();
        const catId = document.getElementById('taskCategoryFilter').value;
        const params = new URLSearchParams({ filter_type: this.taskFilter });
        if (search) params.set('search', search);
        if (catId) params.set('category_id', catId);

        const res = await this.api(`/api/v1/tasks?${params.toString()}`);
        this.tasks = res.tasks || [];
        this.setTaskViewMode(this.taskViewMode);
        this.renderTasksList();
        this.renderKanbanBoard();
        lucide.createIcons();
    },

    renderRoutinesManager() {
        const el = document.getElementById('routinesManagerList');
        if (!this.routines.length) {
            el.innerHTML = `<div class="bg-white/80 dark:bg-slate-900/80 rounded-3xl p-8 text-center text-xs text-slate-400">No fixed daily tasks yet. Add one above!</div>`;
            return;
        }
        el.innerHTML = this.routines.map(r => `
            <div class="bg-white/90 dark:bg-slate-900/90 glass-surface rounded-2xl p-4 border border-slate-200/80 dark:border-slate-800 flex items-center justify-between gap-3">
                <div class="flex items-center gap-3">
                    <span class="w-2.5 h-2.5 rounded-full ${r.is_active ? 'bg-emerald-500' : 'bg-slate-300'}"></span>
                    <div>
                        <div class="text-sm font-semibold ${!r.is_active ? 'text-slate-400' : ''}">${this.esc(r.title)}</div>
                        <div class="text-[11px] text-slate-400">
                            Default: ${r.default_minutes} mins · ${r.is_active ? 'Active daily' : 'Paused'}
                            ${r.followup_time ? ` · ⏰ Follow-up ${r.followup_time}` : ''}
                            ${r.remarks_today ? ` · 💬 ${this.esc(r.remarks_today)}` : ''}
                        </div>
                    </div>
                </div>
                <div class="flex items-center gap-2">
                    <button onclick="app.startFocusOnRoutine(${r.id}, ${r.default_minutes})" class="px-2.5 py-1.5 rounded-xl text-xs bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-300 font-semibold">Timer</button>
                    <button onclick="app.toggleRoutineActive(${r.id}, ${!r.is_active})" class="px-2.5 py-1.5 rounded-xl text-xs bg-slate-100 dark:bg-slate-800">${r.is_active ? 'Pause' : 'Resume'}</button>
                    <button onclick="app.deleteRoutine(${r.id})" class="p-2 rounded-xl bg-slate-100 dark:bg-slate-800 hover:text-rose-500"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
                </div>
            </div>
        `).join('');
    },

    async toggleRoutineActive(id, active) {
        await this.api(`/api/v1/routines/${id}`, { method: 'PATCH', body: JSON.stringify({ is_active: active }) });
        this.loadTasks();
    },

    async deleteRoutine(id) {
        if (!confirm('Delete this fixed daily task and its history?')) return;
        await this.api(`/api/v1/routines/${id}`, { method: 'DELETE' });
        this.toast('Fixed task deleted.', 'info');
        this.loadTasks();
    },

    renderTasksList() {
        const container = document.getElementById('tasksListContainer');
        if (!this.tasks.length) {
            container.innerHTML = `
                <div class="bg-white/80 dark:bg-slate-900/80 rounded-3xl p-10 text-center border border-slate-200/80 dark:border-slate-800">
                    <p class="text-sm font-semibold">No tasks match this filter</p>
                    <p class="text-xs text-slate-400 mt-1">Try creating a new task or switching filters.</p>
                </div>`;
            return;
        }

        container.innerHTML = this.tasks.map(t => {
            const isDone = t.workflow_status === 'Completed';
            const prioColor = t.priority === 'High' ? 'text-rose-600 bg-rose-50 dark:bg-rose-950/60' :
                t.priority === 'Medium' ? 'text-amber-600 bg-amber-50 dark:bg-amber-950/60' : 'text-sky-600 bg-sky-50 dark:bg-sky-950/60';
            return `
                <div class="bg-white/90 dark:bg-slate-900/90 glass-surface rounded-2xl p-4 border border-slate-200/80 dark:border-slate-800 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:shadow-md transition">
                    <div class="flex items-start gap-3 min-w-0">
                        <button onclick="app.${isDone ? 'reopenTask' : 'completeTask'}(${t.id})"
                                class="mt-0.5 w-5 h-5 rounded-full border-2 flex items-center justify-center shrink-0 transition ${isDone ? 'bg-emerald-500 border-emerald-500 text-white' : 'border-slate-300 dark:border-slate-600 hover:border-emerald-500'}">
                            ${isDone ? '<i data-lucide="check" class="w-3 h-3"></i>' : ''}
                        </button>
                        <div class="min-w-0">
                            <div class="font-semibold text-sm ${isDone ? 'line-through text-slate-400' : ''}">${this.esc(t.title)}</div>
                            <div class="flex flex-wrap items-center gap-2 mt-1.5 text-[11px]">
                                <span class="px-2 py-0.5 rounded-full font-semibold ${prioColor}">${t.priority}</span>
                                ${t.category_name ? `<span class="px-2 py-0.5 rounded-full text-white font-medium" style="background:${t.category_color}">${this.esc(t.category_name)}</span>` : ''}
                                <span class="${t.deadline_state === 'Overdue' ? 'text-rose-500 font-bold' : 'text-slate-400'}">${t.due_date} (${t.deadline_state})</span>
                                <span class="text-slate-400">${t.estimated_minutes}m</span>
                                ${t.risk_level === 'High' && !isDone ? `<span class="text-rose-500 font-semibold">⚠ ${t.risk_score}% slip risk</span>` : ''}
                                ${t.subtasks_total > 0 ? `<span class="text-indigo-500 font-semibold">${t.subtasks_done}/${t.subtasks_total} steps</span>` : ''}
                            </div>
                            ${t.remarks ? `<div class="mt-1.5 text-[11px] italic circadian-secondary">💬 ${this.esc(t.remarks)}</div>` : ''}
                        </div>
                    </div>
                    <div class="flex items-center gap-1.5 shrink-0">
                        <button onclick="app.openSubtasksModal(${t.id})" class="px-2.5 py-1.5 rounded-xl text-xs bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700" title="Subtasks">Steps</button>
                        ${!isDone ? `<button onclick="app.startFocusOnTask(${t.id})" class="p-2 rounded-xl bg-slate-100 dark:bg-slate-800 hover:text-indigo-600" title="Focus"><i data-lucide="timer" class="w-3.5 h-3.5"></i></button>` : ''}
                        <button onclick="app.openTaskModal(${t.id})" class="p-2 rounded-xl bg-slate-100 dark:bg-slate-800 hover:text-indigo-600" title="Edit"><i data-lucide="pencil" class="w-3.5 h-3.5"></i></button>
                        <button onclick="app.deleteTask(${t.id})" class="p-2 rounded-xl bg-slate-100 dark:bg-slate-800 hover:text-rose-600" title="Delete"><i data-lucide="trash-2" class="w-3.5 h-3.5"></i></button>
                    </div>
                </div>
            `;
        }).join('');
    },

    renderKanbanBoard() {
        const colP = document.getElementById('kbColPending');
        const colI = document.getElementById('kbColProgress');
        const colD = document.getElementById('kbColDone');

        const pending = this.tasks.filter(t => t.workflow_status === 'Pending');
        const progress = this.tasks.filter(t => t.workflow_status === 'In Progress');
        const done = this.tasks.filter(t => t.workflow_status === 'Completed');

        document.getElementById('kbCountPending').textContent = pending.length;
        document.getElementById('kbCountProgress').textContent = progress.length;
        document.getElementById('kbCountDone').textContent = done.length;

        const cardHtml = (t) => `
            <div class="bg-white dark:bg-slate-800 p-3.5 rounded-2xl border border-slate-200/80 dark:border-slate-700 shadow-sm cursor-grab active:cursor-grabbing" data-task-id="${t.id}">
                <div class="flex items-center justify-between text-[11px] mb-1.5">
                    <span class="font-semibold ${t.priority === 'High' ? 'text-rose-500' : 'text-slate-400'}">${t.priority}</span>
                    <span class="text-slate-400">${t.estimated_minutes}m</span>
                </div>
                <div class="text-sm font-semibold ${t.workflow_status === 'Completed' ? 'line-through text-slate-400' : ''}">${this.esc(t.title)}</div>
                <div class="flex items-center justify-between mt-3 text-[11px] text-slate-400">
                    <span>${t.due_date}</span>
                    ${t.category_name ? `<span class="px-2 py-0.5 rounded-full text-white" style="background:${t.category_color}">${this.esc(t.category_name)}</span>` : ''}
                </div>
            </div>
        `;

        colP.innerHTML = pending.map(cardHtml).join('');
        colI.innerHTML = progress.map(cardHtml).join('');
        colD.innerHTML = done.map(cardHtml).join('');

        [colP, colI, colD].forEach(col => {
            if (col._sortable) col._sortable.destroy();
            col._sortable = new Sortable(col, {
                group: 'smartday-kb',
                animation: 180,
                ghostClass: 'sortable-ghost',
                onEnd: async (evt) => {
                    const id = evt.item.getAttribute('data-task-id');
                    const status = evt.to.getAttribute('data-status');
                    await this.api(`/api/v1/tasks/${id}`, {
                        method: 'PATCH',
                        body: JSON.stringify({ workflow_status: status })
                    });
                    if (status === 'Completed' && window.confetti) {
                        confetti({ particleCount: 70, spread: 65, origin: { y: 0.7 } });
                    }
                    this.loadTasks();
                }
            });
        });
    },

    // ---------------------------------------------------------
    // TASK ACTIONS & MODAL
    // ---------------------------------------------------------
    async completeTask(id) {
        await this.api(`/api/v1/tasks/${id}`, {
            method: 'PATCH',
            body: JSON.stringify({ workflow_status: 'Completed' })
        });
        if (window.confetti) confetti({ particleCount: 80, spread: 70, origin: { y: 0.7 } });
        this.toast('Task completed! Streak updated.', 'success');
        this.navigate(this.currentRoute);
    },

    async reopenTask(id) {
        await this.api(`/api/v1/tasks/${id}`, {
            method: 'PATCH',
            body: JSON.stringify({ workflow_status: 'Pending' })
        });
        this.toast('Task restored to active.', 'info');
        this.loadTasks();
    },

    async deleteTask(id) {
        if (!confirm('Delete this task permanently?')) return;
        await this.api(`/api/v1/tasks/${id}`, { method: 'DELETE' });
        this.toast('Task deleted.', 'info');
        this.navigate(this.currentRoute);
    },

    openTaskModal(taskId = null) {
        const modal = document.getElementById('taskModal');
        const t = taskId ? this.tasks.find(x => x.id === taskId) : null;
        this.modalAnalysisData = null;
        document.getElementById('instructionAnalysisBox').classList.add('hidden');
        document.getElementById('taskModalTitle').textContent = t ? 'Edit Task' : 'New Task';
        document.getElementById('modalTaskId').value = t ? t.id : '';
        document.getElementById('modalTaskTitle').value = t ? t.title : '';
        document.getElementById('modalTaskDesc').value = t ? (t.description || '') : '';
        document.getElementById('modalTaskPriority').value = t ? t.priority : 'Medium';
        document.getElementById('modalTaskCategory').value = t && t.category_id ? t.category_id : '';
        document.getElementById('modalTaskDomain').value = t && t.task_domain ? t.task_domain : '';
        document.getElementById('modalTaskDue').value = t ? t.due_date : new Date().toISOString().split('T')[0];
        document.getElementById('modalTaskTime').value = t && t.scheduled_time ? t.scheduled_time : '';
        document.getElementById('modalTaskMins').value = t ? t.estimated_minutes : 60;
        document.getElementById('modalTaskTypeWrap').style.display = t ? 'none' : 'block';
        document.getElementById('modalTaskType').value = 'task';
        modal.classList.remove('hidden');
        this.updateMLPredictionHint();
        this.updateDateCapacityAlert();
    },

    async updateDateCapacityAlert() {
        const d = document.getElementById('modalTaskDue').value;
        const mins = parseInt(document.getElementById('modalTaskMins').value, 10) || 0;
        const domain = document.getElementById('modalTaskDomain').value;
        const alertEl = document.getElementById('dateCapacityAlert');
        if (!d || !alertEl) return;

        try {
            const av = await this.api(`/api/v1/schedule/availability?target_date=${d}`);
            if (domain === 'personal') {
                alertEl.textContent = `🏠 Personal / Life task: won't reduce your ${av.study_free_hours}h study budget (if timed, reserves that time slot).`;
                alertEl.className = 'text-xs px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300';
                return;
            }
            const willOverload = !document.getElementById('modalTaskId').value && mins > av.open_study_minutes;
            if (willOverload) {
                alertEl.textContent = `⚠ ${d} only has ${av.open_study_hours}h open for study (${av.fixed_study_hours}h fixed + ${av.dynamic_study_hours}h tasks of ${av.study_free_hours}h free). Adding ${mins}m will overload this day.`;
                alertEl.className = 'text-xs px-3 py-2 rounded-xl bg-rose-50 dark:bg-rose-950/60 text-rose-600 dark:text-rose-300 font-semibold';
            } else {
                alertEl.textContent = `✅ ${d}: ${av.open_study_hours}h open for study (${av.fixed_study_hours}h fixed reserved out of ${av.study_free_hours}h free).`;
                alertEl.className = 'text-xs px-3 py-2 rounded-xl bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-300';
            }
        } catch {
            alertEl.classList.add('hidden');
        }
    },

    closeTaskModal() {
        document.getElementById('taskModal').classList.add('hidden');
    },

    async analyzeModalInstructions() {
        const title = document.getElementById('modalTaskTitle').value.trim();
        const instructions = document.getElementById('modalTaskDesc').value.trim();
        if (!instructions || instructions.length < 3) {
            return this.toast('Write some instructions or notes first to analyze.', 'error');
        }
        const res = await this.api('/api/v1/ai/analyze-instructions', {
            method: 'POST',
            body: JSON.stringify({ title, instructions })
        });
        this.modalAnalysisData = res;
        document.getElementById('analysisSummaryText').textContent = res.summary;
        document.getElementById('analysisStepsPreview').innerHTML = (res.action_steps || []).map(
            s => `<div>• ${this.esc(s.title)} <span class="text-slate-400">(${s.estimated_minutes}m)</span></div>`
        ).join('');
        document.getElementById('instructionAnalysisBox').classList.remove('hidden');
    },

    applyModalAnalysis() {
        if (!this.modalAnalysisData) return;
        document.getElementById('modalTaskPriority').value = this.modalAnalysisData.suggested_priority;
        document.getElementById('modalTaskMins').value = this.modalAnalysisData.suggested_minutes;
        this.toast('Applied suggested priority and duration!', 'success');
        this.updateMLPredictionHint();
    },

    async updateMLPredictionHint() {
        const mins = document.getElementById('modalTaskMins').value || 60;
        const prio = document.getElementById('modalTaskPriority').value;
        const cat = document.getElementById('modalTaskCategory').value;
        const hintEl = document.getElementById('mlPredictionHint');
        try {
            const params = new URLSearchParams({ estimated_minutes: mins, priority: prio });
            if (cat) params.set('category_id', cat);
            const res = await this.api(`/api/v1/ml/predict-duration?${params.toString()}`, { method: 'POST' });
            if (res.model_source !== 'baseline' && Math.abs(res.bias_pct) >= 10) {
                hintEl.textContent = `🤖 ML Estimate: Based on your history (${res.sample_size} tasks), this may take ~${res.predicted_minutes} mins (${res.bias_pct > 0 ? '+' : ''}${res.bias_pct}%).`;
                hintEl.classList.remove('hidden');
            } else {
                hintEl.classList.add('hidden');
            }
        } catch {
            hintEl.classList.add('hidden');
        }
    },

    async saveTaskModal(e) {
        e.preventDefault();
        const id = document.getElementById('modalTaskId').value;
        const taskType = document.getElementById('modalTaskType').value;
        const catVal = document.getElementById('modalTaskCategory').value;
        const title = document.getElementById('modalTaskTitle').value;
        const mins = parseInt(document.getElementById('modalTaskMins').value, 10);

        // If user selected Fixed Daily Repeat on create
        if (!id && taskType === 'routine') {
            await this.api('/api/v1/routines', {
                method: 'POST',
                body: JSON.stringify({
                    title,
                    default_minutes: mins,
                    category_id: catVal ? parseInt(catVal, 10) : null
                })
            });
            this.toast('Fixed daily task created!', 'success');
            this.closeTaskModal();
            this.navigate(this.currentRoute);
            return;
        }

        const schedTime = document.getElementById('modalTaskTime').value;
        const domainVal = document.getElementById('modalTaskDomain').value;
        const body = {
            title,
            description: document.getElementById('modalTaskDesc').value,
            priority: document.getElementById('modalTaskPriority').value,
            task_domain: domainVal || null,
            category_id: catVal ? parseInt(catVal, 10) : null,
            due_date: document.getElementById('modalTaskDue').value,
            scheduled_time: schedTime || (id ? '' : null),
            estimated_minutes: mins
        };

        let savedTaskId = id;
        if (id) {
            await this.api(`/api/v1/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(body) });
            this.toast('Task updated!', 'success');
        } else {
            const res = await this.api('/api/v1/tasks', { method: 'POST', body: JSON.stringify(body) });
            savedTaskId = res.task.id;
            this.toast('Task created!', 'success');
        }

        // Save analyzed action steps as subtasks if checked
        const saveSteps = document.getElementById('saveExtractedStepsCheck').checked;
        if (savedTaskId && saveSteps && this.modalAnalysisData && (this.modalAnalysisData.action_steps || []).length) {
            for (const step of this.modalAnalysisData.action_steps) {
                await this.api(`/api/v1/tasks/${savedTaskId}/subtasks`, {
                    method: 'POST',
                    body: JSON.stringify({ title: step.title, estimated_minutes: step.estimated_minutes })
                });
            }
            this.toast(`Saved ${this.modalAnalysisData.action_steps.length} analyzed subtasks!`, 'success');
        }

        this.closeTaskModal();
        this.navigate(this.currentRoute);
    },

    // ---------------------------------------------------------
    // SUBTASKS MODAL
    // ---------------------------------------------------------
    async openSubtasksModal(taskId) {
        this.activeSubtaskTaskId = taskId;
        const task = this.tasks.find(t => t.id === taskId);
        document.getElementById('subtasksModalTitle').textContent = task ? task.title : 'Subtasks';
        const res = await this.api(`/api/v1/tasks/${taskId}/subtasks`);
        const list = document.getElementById('subtasksList');
        if (!res.subtasks.length) {
            list.innerHTML = `<p class="text-xs text-slate-400 py-3 text-center">No subtasks yet. Add one below or use AI Breakdown!</p>`;
        } else {
            list.innerHTML = res.subtasks.map(s => `
                <label class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/70 cursor-pointer">
                    <div class="flex items-center gap-2.5">
                        <input type="checkbox" ${s.is_completed ? 'checked' : ''} onchange="app.toggleSubtask(${s.id}, this.checked)" class="rounded text-indigo-600">
                        <span class="text-xs font-medium ${s.is_completed ? 'line-through text-slate-400' : ''}">${this.esc(s.title)}</span>
                    </div>
                    <span class="text-[11px] text-slate-400">${s.estimated_minutes}m</span>
                </label>
            `).join('');
        }
        document.getElementById('subtasksModal').classList.remove('hidden');
    },

    async toggleSubtask(subId, checked) {
        await this.api(`/api/v1/subtasks/${subId}`, {
            method: 'PATCH',
            body: JSON.stringify({ is_completed: checked })
        });
        if (this.currentRoute === 'tasks') this.loadTasks();
    },

    // ---------------------------------------------------------
    // PLANNER
    // ---------------------------------------------------------
    async loadPlanner() {
        const d = document.getElementById('plannerDateInput').value;
        const [res, av] = await Promise.all([
            this.api(`/api/v1/planner/day?plan_date=${d}`),
            this.api(`/api/v1/schedule/availability?target_date=${d}`)
        ]);
        this.renderFreeWindowsStrip(av);
        this.renderPlannerTimeline(res.blocks, []);
    },

    renderFreeWindowsStrip(av) {
        const strip = document.getElementById('plannerFreeWindowsStrip');
        if (!strip || !av) return;
        strip.classList.remove('hidden');
        const wins = (av.free_windows || []).map(w => `<span class="px-2 py-0.5 rounded-lg bg-white/80 dark:bg-slate-900/70 font-semibold">${w.start}–${w.end} (${w.minutes}m)</span>`).join('');
        strip.innerHTML = `<span class="font-bold">True Study Windows (${av.study_free_hours}h):</span> ${wins || '<span>None</span>'} <span class="ml-auto font-semibold">${av.open_study_hours}h open (${av.fixed_study_hours}h fixed reserved)</span>`;
    },

    // ---------------------------------------------------------
    // TIMETABLE & LIFE SCHEDULE MODAL
    // ---------------------------------------------------------
    async openScheduleModal() {
        document.getElementById('scheduleModal').classList.remove('hidden');
        document.getElementById('exDate').value = document.getElementById('plannerDateInput').value || new Date().toISOString().split('T')[0];
        const [prof, comm, ex] = await Promise.all([
            this.api('/api/v1/schedule/profile'),
            this.api('/api/v1/schedule/commitments'),
            this.api('/api/v1/schedule/exceptions')
        ]);
        document.getElementById('profWake').value = prof.sleep_end || '07:00';
        document.getElementById('profSleep').value = prof.sleep_start || '23:00';
        document.getElementById('profCommBefore').value = prof.commute_before_mins ?? 60;
        document.getElementById('profCommAfter').value = prof.commute_after_mins ?? 60;
        document.getElementById('profBlockGaps').checked = prof.block_campus_gaps !== false;

        const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
        document.getElementById('savedCommitmentsList').innerHTML = (comm.commitments || []).length
            ? comm.commitments.map(c => `
                <div class="flex items-center justify-between text-xs p-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/60 dark:border-slate-700">
                    <span><strong>${days[c.day_of_week]}</strong> ${c.start_time}–${c.end_time} · ${this.esc(c.title)} <span class="text-slate-400">(${c.commitment_type})</span></span>
                    <button onclick="app.deleteCommitment(${c.id})" class="text-rose-500 hover:underline">Remove</button>
                </div>`).join('')
            : '<div class="text-xs text-slate-400">No weekly classes or commitments added yet.</div>';

        document.getElementById('savedExceptionsList').innerHTML = (ex.exceptions || []).length
            ? ex.exceptions.map(e => `
                <div class="flex items-center justify-between text-xs p-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/60 dark:border-slate-700">
                    <span><strong>${e.event_date}</strong> · ${this.esc(e.title)} ${e.is_day_off ? '(Holiday)' : e.start_time ? `${e.start_time}–${e.end_time}` : ''}</span>
                    <button onclick="app.deleteException(${e.id})" class="text-rose-500 hover:underline">Remove</button>
                </div>`).join('')
            : '';
    },

    async saveScheduleProfile(e) {
        e.preventDefault();
        await this.api('/api/v1/schedule/profile', {
            method: 'PATCH',
            body: JSON.stringify({
                sleep_end: document.getElementById('profWake').value,
                sleep_start: document.getElementById('profSleep').value,
                commute_before_mins: parseInt(document.getElementById('profCommBefore').value, 10) || 0,
                commute_after_mins: parseInt(document.getElementById('profCommAfter').value, 10) || 0,
                block_campus_gaps: document.getElementById('profBlockGaps').checked
            })
        });
        this.toast('Sleep & commute baseline saved!', 'success');
        if (this.currentRoute === 'overview') this.loadOverview();
        if (this.currentRoute === 'tasks') this.loadPlanner();
    },

    async parseTimetableText() {
        const text = document.getElementById('timetableTextInput').value.trim();
        if (!text) return this.toast('Paste your timetable text first.', 'error');
        const res = await this.api('/api/v1/schedule/import-text', {
            method: 'POST',
            body: JSON.stringify({ text })
        });
        this.renderTimetableDrafts(res);
    },

    async parseTimetableFile() {
        const fileInp = document.getElementById('timetableFileInput');
        if (!fileInp.files || !fileInp.files[0]) return this.toast('Choose a PDF, Photo, or CSV file first.', 'error');
        const file = fileInp.files[0];
        const reader = new FileReader();
        reader.onload = async () => {
            const res = await this.api('/api/v1/schedule/import-file', {
                method: 'POST',
                body: JSON.stringify({
                    filename: file.name,
                    mime_type: file.type || 'text/plain',
                    content_base64: reader.result
                })
            });
            if (res.message) this.toast(res.message, 'error');
            this.renderTimetableDrafts(res);
        };
        reader.readAsDataURL(file);
    },

    renderTimetableDrafts(res) {
        this.timetableDrafts = res.commitments || [];
        const box = document.getElementById('timetableDraftBox');
        if (!this.timetableDrafts.length) {
            box.classList.remove('hidden');
            box.innerHTML = `<div class="text-xs text-amber-600">${res.message || 'No time blocks detected. Try format like "Mon: 10:00-11:00 ML".'}</div>`;
            return;
        }
        const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
        box.classList.remove('hidden');
        box.innerHTML = `
            <div class="text-xs font-semibold text-indigo-600">Extracted ${this.timetableDrafts.length} block(s) (${res.source}):</div>
            <div class="max-h-32 overflow-y-auto space-y-1">
                ${this.timetableDrafts.map(c => `<div class="text-xs">• <strong>${days[c.day_of_week]}</strong> ${c.start_time}–${c.end_time}: ${this.esc(c.title)} (${c.commitment_type})</div>`).join('')}
            </div>
            <button type="button" onclick="app.saveTimetableDrafts()" class="px-4 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold">Save All to Timetable</button>
        `;
    },

    async saveTimetableDrafts() {
        if (!this.timetableDrafts || !this.timetableDrafts.length) return;
        await this.api('/api/v1/schedule/commitments', {
            method: 'POST',
            body: JSON.stringify({ commitments: this.timetableDrafts })
        });
        this.toast(`Saved ${this.timetableDrafts.length} timetable blocks!`, 'success');
        document.getElementById('timetableDraftBox').classList.add('hidden');
        document.getElementById('timetableTextInput').value = '';
        this.openScheduleModal();
        if (this.currentRoute === 'overview') this.loadOverview();
        if (this.currentRoute === 'tasks') this.loadPlanner();
    },

    async deleteCommitment(id) {
        await this.api(`/api/v1/schedule/commitments/${id}`, { method: 'DELETE' });
        this.openScheduleModal();
    },

    async saveDayException(e) {
        e.preventDefault();
        await this.api('/api/v1/schedule/exceptions', {
            method: 'POST',
            body: JSON.stringify({
                event_date: document.getElementById('exDate').value,
                title: document.getElementById('exTitle').value,
                start_time: document.getElementById('exStart').value || null,
                end_time: document.getElementById('exEnd').value || null,
                is_day_off: document.getElementById('exDayOff').checked
            })
        });
        this.toast('Day event saved!', 'success');
        document.getElementById('exTitle').value = '';
        this.openScheduleModal();
        if (this.currentRoute === 'tasks') this.loadPlanner();
    },

    async deleteException(id) {
        await this.api(`/api/v1/schedule/exceptions/${id}`, { method: 'DELETE' });
        this.openScheduleModal();
    },

    renderPlannerTimeline(blocks, overflowTasks = []) {
        const el = document.getElementById('plannerTimeline');
        const ovEl = document.getElementById('plannerOverflowContainer');

        if (!blocks.length) {
            el.innerHTML = `
                <div class="bg-white/80 dark:bg-slate-900/80 rounded-3xl p-10 text-center border border-slate-200/80 dark:border-slate-800">
                    <p class="text-sm font-semibold">No schedule generated for this date yet</p>
                    <p class="text-xs text-slate-400 mt-1">Click "Generate Plan" to slot your fixed daily routines and top tasks into realistic time blocks.</p>
                </div>`;
        } else {
            el.innerHTML = blocks.map(b => {
                const style = b.block_type === 'break'
                    ? 'bg-amber-50/90 dark:bg-amber-950/40 border-amber-200/70 dark:border-amber-800/50 text-amber-800 dark:text-amber-200'
                    : b.block_type === 'routine'
                        ? 'bg-emerald-600 text-white border-emerald-500'
                        : 'bg-indigo-600 text-white border-indigo-500';
                return `
                <div class="flex items-stretch gap-4">
                    <div class="w-16 text-right text-xs font-semibold text-slate-400 pt-3 shrink-0">${b.start_time}</div>
                    <div class="flex-1 rounded-2xl p-4 shadow-sm border ${style}">
                        <div class="flex items-center justify-between">
                            <span class="font-semibold text-sm">${this.esc(b.title)}</span>
                            <span class="text-xs opacity-80">${b.start_time} – ${b.end_time}</span>
                        </div>
                    </div>
                </div>`;
            }).join('');
        }

        if (overflowTasks && overflowTasks.length > 0) {
            ovEl.classList.remove('hidden');
            ovEl.innerHTML = `
                <div class="flex items-center justify-between">
                    <div class="text-xs font-bold uppercase tracking-wider text-amber-700 dark:text-amber-300">
                        ⚠ Overflow (${overflowTasks.length} task(s) exceed today's capacity)
                    </div>
                </div>
                <div class="space-y-2">
                    ${overflowTasks.map(t => `
                        <div class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-white/80 dark:bg-slate-900/80 text-xs">
                            <span class="font-semibold truncate">${this.esc(t.title)} (${t.estimated_minutes}m)</span>
                            <button onclick="app.deferTaskToTomorrow(${t.id})" class="px-3 py-1 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-semibold shrink-0">
                                Move to Tomorrow
                            </button>
                        </div>
                    `).join('')}
                </div>
            `;
        } else {
            ovEl.classList.add('hidden');
        }
    },

    async deferTaskToTomorrow(taskId) {
        const tmr = new Date();
        tmr.setDate(tmr.getDate() + 1);
        const tmrStr = tmr.toISOString().split('T')[0];
        await this.api(`/api/v1/tasks/${taskId}`, {
            method: 'PATCH',
            body: JSON.stringify({ due_date: tmrStr })
        });
        this.toast('Moved task to tomorrow!', 'success');
        document.getElementById('generatePlanBtn').click();
    },

    // ---------------------------------------------------------
    // FOCUS WORKSPACE
    // ---------------------------------------------------------
    async loadFocusWorkspace() {
        const [tasksRes, routinesRes, sumRes] = await Promise.all([
            this.api('/api/v1/tasks?filter_type=active'),
            this.api('/api/v1/routines'),
            this.api('/api/v1/focus/summary')
        ]);
        const sel = document.getElementById('focusTaskSelect');
        const currentVal = sel.value;
        const taskOpts = tasksRes.tasks.map(t => `<option value="task:${t.id}">${this.esc(t.title)} (${t.estimated_minutes}m)</option>`).join('');
        const routineOpts = (routinesRes.routines || []).filter(r => r.is_active).map(r => `<option value="routine:${r.id}">[Fixed] ${this.esc(r.title)} (${r.default_minutes}m)</option>`).join('');
        sel.innerHTML = '<option value="">Free Focus (No linked task)</option>' + routineOpts + taskOpts;
        if (currentVal) sel.value = currentVal;

        document.getElementById('focusTodayMinutes').textContent = `${sumRes.today_focus_minutes}m`;
        document.getElementById('focusTodaySessions').textContent = sumRes.today_sessions_completed;

        const recList = document.getElementById('focusRecentList');
        recList.innerHTML = sumRes.recent_sessions.length
            ? sumRes.recent_sessions.map(s => `
                <div class="flex items-center justify-between py-1.5 border-b border-slate-100 dark:border-slate-800 last:border-0">
                    <span class="truncate font-medium">${this.esc(s.task_title)}</span>
                    <span class="text-xs text-slate-400 shrink-0">${s.duration_minutes}m · ${s.status}</span>
                </div>`).join('')
            : '<p class="text-xs text-slate-400">No focus sessions logged yet.</p>';

        this.updateFocusRing();
    },

    startFocusOnTask(taskId) {
        this.navigate('focus');
        setTimeout(() => {
            document.getElementById('focusTaskSelect').value = `task:${taskId}`;
        }, 250);
    },

    startFocusOnRoutine(routineId, defaultMinutes = 30) {
        this.focus.totalSeconds = (defaultMinutes || 30) * 60;
        this.resetFocusTimer();
        this.navigate('focus');
        setTimeout(() => {
            document.getElementById('focusTaskSelect').value = `routine:${routineId}`;
        }, 250);
    },

    async toggleFocusTimer() {
        const btn = document.getElementById('focusToggleBtn');
        const statusEl = document.getElementById('focusTimerStatus');

        if (this.focus.running) {
            clearInterval(this.focus.interval);
            this.focus.running = false;
            btn.textContent = 'Resume Focus';
            statusEl.textContent = 'Paused';
            return;
        }

        if (!this.focus.sessionId) {
            const rawVal = document.getElementById('focusTaskSelect').value;
            const payload = {};
            if (rawVal.startsWith('task:')) payload.task_id = parseInt(rawVal.split(':')[1], 10);
            if (rawVal.startsWith('routine:')) payload.routine_id = parseInt(rawVal.split(':')[1], 10);
            const res = await this.api('/api/v1/focus/start', {
                method: 'POST',
                body: JSON.stringify(payload)
            });
            this.focus.sessionId = res.session_id;
        }

        this.focus.running = true;
        btn.textContent = 'Pause';
        statusEl.textContent = 'Deep focus in progress...';

        this.focus.interval = setInterval(() => {
            if (this.focus.remainingSeconds > 0) {
                this.focus.remainingSeconds--;
                this.focus.elapsedSeconds++;
                this.updateFocusRing();
            } else {
                this.playChime();
                this.finishFocusSession();
            }
        }, 1000);
    },

    async finishFocusSession() {
        clearInterval(this.focus.interval);
        this.focus.running = false;
        const mins = Math.max(1, Math.round(this.focus.elapsedSeconds / 60));
        const taskVal = document.getElementById('focusTaskSelect').value;

        if (this.focus.sessionId) {
            const markDone = taskVal ? confirm('Log this focus session and mark the linked task as Completed?') : false;
            await this.api(`/api/v1/focus/${this.focus.sessionId}/stop`, {
                method: 'POST',
                body: JSON.stringify({ duration_minutes: mins, status: 'completed', mark_task_done: markDone })
            });
            if (markDone && window.confetti) confetti({ particleCount: 100, spread: 80 });
            this.toast(`Logged ${mins} minutes of focus!`, 'success');
        }
        this.resetFocusTimer();
        this.loadFocusWorkspace();
    },

    resetFocusTimer() {
        clearInterval(this.focus.interval);
        this.focus.running = false;
        this.focus.sessionId = null;
        this.focus.remainingSeconds = this.focus.totalSeconds;
        this.focus.elapsedSeconds = 0;
        document.getElementById('focusToggleBtn').textContent = 'Start Focus';
        document.getElementById('focusTimerStatus').textContent = 'Ready for deep work';
        this.updateFocusRing();
    },

    updateFocusRing() {
        const m = Math.floor(this.focus.remainingSeconds / 60);
        const s = this.focus.remainingSeconds % 60;
        document.getElementById('focusTimerDigits').textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
        const circle = document.getElementById('focusRingCircle');
        if (circle) {
            const circumference = 603.19;
            const ratio = this.focus.remainingSeconds / Math.max(1, this.focus.totalSeconds);
            circle.style.strokeDashoffset = circumference * (1 - ratio);
        }
    },

    playChime() {
        try {
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.frequency.setValueAtTime(659.25, ctx.currentTime);
            gain.gain.setValueAtTime(0.15, ctx.currentTime);
            gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.9);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.9);
        } catch {}
    },

    // ---------------------------------------------------------
    // INSIGHTS & CHARTS
    // ---------------------------------------------------------
    async loadInsights() {
        const [data] = await Promise.all([
            this.api('/api/v1/analytics/overview'),
            this.loadActivityExplorer()
        ]);
        this.renderLineChart('insightsTrendChart', data.weekly_trend.labels, data.weekly_trend.counts);
        this.renderBarChart(
            'insightsPriorityChart',
            ['High', 'Medium', 'Low'],
            [data.priority_counts.High, data.priority_counts.Medium, data.priority_counts.Low],
            ['#f43f5e', '#f59e0b', '#38bdf8']
        );

        const obsEl = document.getElementById('insightsObservationsList');
        obsEl.innerHTML = data.observations.map(o => `<li class="flex items-start gap-2"><span class="text-indigo-500">•</span><span>${this.esc(o)}</span></li>`).join('');
    },

    async loadActivityExplorer() {
        const params = new URLSearchParams({ period: this.activityPeriod, activity_key: this.activityKey });
        const res = await this.api(`/api/v1/analytics/activity?${params.toString()}`);

        this.activityOptions = res.activities || [];
        this.filterActivityDropdown();

        const m = res.metrics;
        document.getElementById('actTotalHours').textContent = `${m.total_hours}h`;
        document.getElementById('actAvgWeek').textContent = `${m.avg_hours_per_week}h / week avg`;
        document.getElementById('actConsistency').textContent = `${m.consistency_pct}%`;
        document.getElementById('actActiveDays').textContent = `${m.active_days} / ${m.total_days} days`;
        document.getElementById('actFixedPct').textContent = `${m.fixed_pct}% fixed`;
        document.getElementById('actFixedSplit').textContent = `${m.fixed_hours}h fixed · ${m.dynamic_hours}h tasks`;
        document.getElementById('actBestDays').textContent = m.best_weekdays;

        this.renderBarChart('insightsActivityChart', res.series.labels, res.series.hours, '#6366f1');
    },

    filterActivityDropdown() {
        const sel = document.getElementById('activitySelect');
        const q = (document.getElementById('activitySearchInput')?.value || '').trim().toLowerCase();
        if (!sel) return;
        const filtered = this.activityOptions.filter(opt => !q || opt.label.toLowerCase().includes(q));
        sel.innerHTML = filtered.map(o => `<option value="${o.key}">${this.esc(o.label)}</option>`).join('');
        if (filtered.some(o => o.key === this.activityKey)) {
            sel.value = this.activityKey;
        }
    },

    renderBarChart(canvasId, labels, values, colors = '#6366f1') {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();
        this.charts[canvasId] = new Chart(ctx, {
            type: 'bar',
            data: { labels, datasets: [{ data: values, backgroundColor: colors, borderRadius: 8 }] },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } }, x: { grid: { display: false } } }
            }
        });
    },

    renderLineChart(canvasId, labels, values) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;
        if (this.charts[canvasId]) this.charts[canvasId].destroy();
        this.charts[canvasId] = new Chart(ctx, {
            type: 'line',
            data: {
                labels,
                datasets: [{
                    data: values,
                    borderColor: '#6366f1',
                    backgroundColor: 'rgba(99, 102, 241, 0.12)',
                    fill: true,
                    tension: 0.35
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { y: { beginAtZero: true, ticks: { stepSize: 1 } }, x: { grid: { display: false } } }
            }
        });
    },

    // ---------------------------------------------------------
    // AI STUDIO
    // ---------------------------------------------------------
    async loadAIStudio() {
        const res = await this.api('/api/v1/tasks?filter_type=active');
        const sel = document.getElementById('aiBreakdownSelect');
        sel.innerHTML = '<option value="">Select an active task...</option>' +
            res.tasks.map(t => `<option value="${t.id}">${this.esc(t.title)} (${t.estimated_minutes}m)</option>`).join('');
    },

    async quickBreakdown(taskId) {
        this.navigate('ai');
        setTimeout(() => {
            document.getElementById('aiBreakdownSelect').value = String(taskId);
            this.runBreakdown();
        }, 250);
    },

    async runBrainDump() {
        const text = document.getElementById('aiBrainDumpInput').value.trim();
        if (!text) return;
        const res = await this.api('/api/v1/ai/brain-dump', {
            method: 'POST',
            body: JSON.stringify({ text })
        });
        this.brainDumpDrafts = res.tasks || [];
        const box = document.getElementById('aiBrainDumpResults');
        box.classList.remove('hidden');
        box.innerHTML = `
            <div class="text-xs font-semibold text-slate-400">Proposed tasks (${res.source}):</div>
            ${this.brainDumpDrafts.map((t, i) => `
                <label class="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800 text-xs">
                    <div class="flex items-center gap-2">
                        <input type="checkbox" checked data-bd-idx="${i}" class="bd-check rounded text-indigo-600">
                        <span class="font-semibold">${this.esc(t.title)}</span>
                    </div>
                    <span class="text-slate-400">${t.priority} · ${t.estimated_minutes}m</span>
                </label>
            `).join('')}
            <button onclick="app.approveBrainDump()" class="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold">
                Approve & Add Selected
            </button>
        `;
    },

    async approveBrainDump() {
        const checks = document.querySelectorAll('.bd-check:checked');
        const selected = Array.from(checks).map(c => this.brainDumpDrafts[parseInt(c.getAttribute('data-bd-idx'), 10)]);
        if (!selected.length) return;
        await this.api('/api/v1/ai/approve-tasks', {
            method: 'POST',
            body: JSON.stringify({ tasks: selected })
        });
        this.toast(`Added ${selected.length} tasks from AI Studio!`, 'success');
        document.getElementById('aiBrainDumpInput').value = '';
        document.getElementById('aiBrainDumpResults').classList.add('hidden');
    },

    async runBreakdown() {
        const taskId = document.getElementById('aiBreakdownSelect').value;
        if (!taskId) return this.toast('Select a task first', 'error');
        const res = await this.api('/api/v1/ai/breakdown', {
            method: 'POST',
            body: JSON.stringify({ task_id: parseInt(taskId, 10) })
        });
        this.breakdownDrafts = res.subtasks || [];
        const box = document.getElementById('aiBreakdownResults');
        box.classList.remove('hidden');
        box.innerHTML = `
            <div class="text-xs font-semibold text-slate-400">Suggested steps (${res.source}):</div>
            ${this.breakdownDrafts.map(s => `
                <div class="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800 text-xs">
                    <span class="font-medium">${this.esc(s.title)}</span>
                    <span class="text-slate-400">${s.estimated_minutes}m</span>
                </div>
            `).join('')}
            <button onclick="app.saveBreakdown(${taskId})" class="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold">
                Save Subtasks to Task
            </button>
        `;
    },

    async saveBreakdown(taskId) {
        for (const s of this.breakdownDrafts) {
            await this.api(`/api/v1/tasks/${taskId}/subtasks`, {
                method: 'POST',
                body: JSON.stringify({ title: s.title, estimated_minutes: s.estimated_minutes })
            });
        }
        this.toast('Subtasks saved!', 'success');
        document.getElementById('aiBreakdownResults').classList.add('hidden');
    },

    esc(str) {
        return String(str || '').replace(/[&<>"']/g, m => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
        }[m]));
    }
};

document.addEventListener('DOMContentLoaded', () => app.init());
