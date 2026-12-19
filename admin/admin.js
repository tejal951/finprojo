/**
 * FinProp Management Pvt. Ltd. - Executive Admin Console Engine
 * Manages 4-page controls (Finance, Real Estate, Architecture, Interior Design)
 * and real-time form submission tracking.
 */

(function () {
  'use strict';

  // ── Authentication Check ──
  function readAdminSession() {
    if (window.FinPropAdminSession) {
      const loaded = window.FinPropAdminSession.load();
      if (loaded && loaded.email && loaded.role) return loaded;
    }
    return null;
  }

  const session = readAdminSession();
  if (!session) {
    window.location.replace('/admin-portal/');
    return;
  }
  const api = window.FinPropAdminSession;

  function adminFetch(url, options) {
    const opts = Object.assign({ credentials: 'include' }, options || {});
    const base = (window.FinPropAdminSession && window.FinPropAdminSession.authHeaders)
      ? window.FinPropAdminSession.authHeaders()
      : { 'Content-Type': 'application/json' };
    opts.headers = Object.assign({}, base, opts.headers || {});
    return fetch(url, opts);
  }

  // ── State Store ──
  const state = {
    currentTab: 'overview',
    currentSubTab: {
      finance: 'items',
      realEstate: 'items',
      architecture: 'items',
      interior: 'items',
      home: 'items'
    },
    submissions: [],
    items: [],
    clients: [],
    staff: [],
    staffError: '',
    reports: {},
    reportsError: '',
    selectedClientId: '',
    selectedClientForms: [],
    clientSearch: '',
    admin: session,
    searchQuery: '',
    statusFilter: 'all',
    pageFilter: 'all',
    formTypeFilter: 'all',
    sectionSearch: {
      finance: '',
      'real-estate': '',
      architecture: '',
      'interior-design': '',
      home: '',
      all: ''
    }
  };
  let inventoryPropertyId = '';
  let inventoryBuildings = [];
  let inventoryHistory = [];
  let inventoryRequestVersion = 0;

  // ── Initialize Console ──
  const TAB_TO_PAGE = {
    finance: 'finance',
    'real-estate': 'realEstate',
    architecture: 'architecture',
    'interior-design': 'interior',
    home: 'home'
  };

  const ALLOWED_TABS = ['overview', 'finance', 'real-estate', 'architecture', 'interior-design', 'home', 'all', 'clients', 'employees', 'reports'];
  const ROLE_TABS = {
    super_admin: ALLOWED_TABS,
    support: ['overview', 'all', 'clients', 'reports']
  };
  const DEPARTMENT_TABS = {
    finance: 'finance',
    real_estate: 'real-estate',
    architecture: 'architecture',
    interior: 'interior-design'
  };
  const DEPARTMENT_LABELS = {
    finance: 'Finance',
    real_estate: 'Real Estate',
    architecture: 'Architecture',
    interior: 'Interior'
  };
  let selectedStaffDepartments = [];
  let supportStaffAccess = false;

  function adminDepartments() {
    if (Array.isArray(state.admin.departments)) return state.admin.departments;
    return DEPARTMENT_TABS[state.admin.role] ? [state.admin.role] : [];
  }

  function allowedAdminTabs() {
    if (ROLE_TABS[state.admin.role]) return ROLE_TABS[state.admin.role];
    const departmentTabs = adminDepartments()
      .map((department) => DEPARTMENT_TABS[department])
      .filter(Boolean);
    return departmentTabs.length
      ? ['overview', 'clients', 'reports'].concat(departmentTabs)
      : [];
  }

  function readSavedView() {
    const hash = (window.location.hash || '').replace(/^#/, '').trim();
    if (hash) {
      const parts = hash.split('/');
      const tab = parts[0];
      const sub = parts[1];
      if (ALLOWED_TABS.indexOf(tab) !== -1) {
        const page = TAB_TO_PAGE[tab];
        if (page) {
          state.currentSubTab[page] = 'items';
        }
        return tab;
      }
    }
    try {
      const saved = JSON.parse(sessionStorage.getItem('fp_admin_view') || 'null');
      if (saved && ALLOWED_TABS.indexOf(saved.tab) !== -1) {
        if (saved.subTab && typeof saved.subTab === 'object') {
          Object.keys(state.currentSubTab).forEach((key) => {
            state.currentSubTab[key] = 'items';
          });
        }
        return saved.tab;
      }
    } catch (e) {}
    return 'overview';
  }

  function writeAdminLocation() {
    const tab = state.currentTab || 'overview';
    const page = TAB_TO_PAGE[tab];
    let search = window.location.search || '';
    if (!/(?:^|[?&])stay=1(?:&|$)/.test(search)) {
      search = search ? (search + '&stay=1') : '?stay=1';
    }
    let hash = '#' + tab;
    if (page) hash += '/items';
    const next = window.location.pathname + search + hash;
    if (window.location.pathname + window.location.search + window.location.hash !== next) {
      history.replaceState(null, '', next);
    }
    try {
      sessionStorage.setItem('fp_admin_view', JSON.stringify({
        tab: tab,
        subTab: state.currentSubTab
      }));
    } catch (e) {}
  }

  async function init() {
    const hasDashboardAccess = setupUserInfo();
    setupThemeToggle();
    setupNavigation();
    setupSearchAndFilters();
    setupAdminChat();
    setupInventoryManager();
    const addDepartmentButton = document.getElementById('addEmployeeDepartmentBtn');
    if (addDepartmentButton) addDepartmentButton.addEventListener('click', addStaffDepartment);
    renderSelectedStaffDepartments();
    const submissionPageSelect = document.getElementById('editSubPage');
    if (submissionPageSelect) {
      submissionPageSelect.addEventListener('change', () => {
        populateAssigneeSelect('', submissionPageSelect.value);
      });
    }
    if (!hasDashboardAccess) return;
    const savedTab = readSavedView();
    Object.keys(state.currentSubTab).forEach((page) => applySubTab(page));
    switchTab(savedTab);
    await reloadData();
    setInterval(reloadData, 15000); // Poll live updates every 15s
  }

  function setupUserInfo() {
    const nameEl = document.getElementById('adminDisplayEmail');
    if (nameEl) nameEl.textContent = state.admin.email || '';
    const roleEl = document.querySelector('.admin-role');
    if (roleEl) roleEl.textContent = state.admin.role_label || state.admin.role || '';
    const avatarEl = document.getElementById('adminAvatarInitial');
    if (avatarEl) {
      const email = state.admin.email || '';
      avatarEl.textContent = email.charAt(0).toUpperCase();
    }
    const allowed = allowedAdminTabs();
    if (!allowed.length) {
      const notice = document.getElementById('noDepartmentAccessNotice');
      if (notice) notice.hidden = false;
      document.querySelectorAll('.view-section').forEach((section) => { section.hidden = true; });
      const sidebar = document.querySelector('.admin-sidebar');
      if (sidebar) sidebar.hidden = true;
      return false;
    }
    document.querySelectorAll('.sidebar-nav-item button[data-tab]').forEach((button) => {
      const tab = button.getAttribute('data-tab');
      if (allowed.indexOf(tab) === -1) button.closest('.sidebar-nav-item').hidden = true;
    });
    document.querySelectorAll('.view-section').forEach((section) => {
      const tab = section.id.replace(/^view-/, '');
      if (allowed.indexOf(tab) === -1) section.hidden = true;
    });
    const departmentTabs = adminDepartments().map((department) => DEPARTMENT_TABS[department]).filter(Boolean);
    if (state.admin.role === 'support' || (departmentTabs.length && !departmentTabs.includes('finance'))) {
      document.querySelectorAll('#view-overview .btn-primary').forEach((button) => {
        button.hidden = true;
      });
    }
    if (departmentTabs.length) {
      document.querySelectorAll('#view-overview .btn-secondary').forEach((button) => {
        button.hidden = true;
      });
    }
    if (state.admin.role !== 'support' && state.admin.role !== 'super_admin') {
      document.querySelectorAll('.admin-chat-fab, #adminChatPanel').forEach((element) => {
        element.hidden = true;
      });
    }
    return true;
  }

  function renderStaffTable() {
    const body = document.getElementById('staffTableBody');
    if (!body) return;
    if (state.staffError) {
      body.innerHTML = `<tr><td colspan="5" class="empty-state">${escapeHtml(state.staffError)}</td></tr>`;
      return;
    }
    if (!state.staff.length) {
      body.innerHTML = '<tr><td colspan="5" class="empty-state">No employee accounts have been created.</td></tr>';
      return;
    }
    body.innerHTML = state.staff.map((employee) => {
      const id = escapeHtml(String(employee.id));
      const active = employee.is_active === true;
      return `
        <tr>
          <td>${escapeHtml(employee.name || '—')}</td>
          <td>${escapeHtml(employee.email)}</td>
          <td>${escapeHtml(employee.role_label || employee.role)}</td>
          <td><span class="service-tag ${active ? 'visibility-live' : 'visibility-hidden'}">${active ? 'Active' : 'Deactivated'}</span></td>
          <td>
            <div class="action-btns">
              <button class="btn-action edit" type="button" onclick="window.FinPropAdmin.editStaff('${id}')">Edit</button>
              <button class="btn-action ${active ? 'delete' : 'edit'}" type="button" onclick="window.FinPropAdmin.setStaffActive('${id}', ${!active})">${active ? 'Deactivate' : 'Activate'}</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  }

  function renderReports() {
    const reports = state.reports || {};
    const monthlyBody = document.getElementById('monthlyReportsBody');
    const departmentBody = document.getElementById('departmentReportsBody');
    if (state.reportsError) {
      setText('reportTotal', 0);
      setText('reportCompleted', 0);
      setText('reportConversion', '0%');
      setText('reportNew', 0);
      const error = `<tr><td colspan="3" class="empty-state">${escapeHtml(state.reportsError)}</td></tr>`;
      if (monthlyBody) monthlyBody.innerHTML = error;
      if (departmentBody) departmentBody.innerHTML = error;
      return;
    }
    setText('reportTotal', reports.total || 0);
    setText('reportCompleted', reports.completed || 0);
    setText('reportConversion', `${reports.conversion_rate || 0}%`);
    setText('reportNew', (reports.statuses && reports.statuses.New) || 0);
    if (monthlyBody) {
      const months = reports.monthly || [];
      monthlyBody.innerHTML = months.length
        ? months.map((row) => `<tr><td>${escapeHtml(row.month)}</td><td>${escapeHtml(String(row.enquiries))}</td><td>${escapeHtml(String(row.completed))}</td></tr>`).join('')
        : '<tr><td colspan="3" class="empty-state">No enquiry activity to report yet.</td></tr>';
    }
    if (departmentBody) {
      const pages = reports.pages || {};
      const rows = Object.keys(pages).sort().map((page) => (
        `<tr><td>${escapeHtml(formatPageName(page))}</td><td>${escapeHtml(String(pages[page]))}</td></tr>`
      ));
      departmentBody.innerHTML = rows.length
        ? rows.join('')
        : '<tr><td colspan="2" class="empty-state">No enquiry activity to report yet.</td></tr>';
    }
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
  }

  function resetStaffForm() {
    const form = document.getElementById('employeeForm');
    if (form) form.reset();
    document.getElementById('employeeEditId').value = '';
    document.getElementById('employeeEmail').disabled = false;
    document.getElementById('employeePassword').required = true;
    document.getElementById('employeeSaveBtn').textContent = 'Create Employee Account';
    selectedStaffDepartments = [];
    supportStaffAccess = false;
    document.getElementById('employeeDepartmentChoice').value = 'finance';
    renderSelectedStaffDepartments();
  }

  function renderSelectedStaffDepartments() {
    const container = document.getElementById('employeeSelectedDepartments');
    if (!container) return;
    const selected = supportStaffAccess ? ['support'] : selectedStaffDepartments;
    if (!selected.length) {
      container.innerHTML = '<span class="employee-no-departments">No department access assigned</span>';
      return;
    }
    container.innerHTML = selected.map((department) => {
      const label = department === 'support' ? 'Support' : DEPARTMENT_LABELS[department];
      return `<span class="employee-department-chip">${escapeHtml(label)}<button type="button" data-remove-department="${escapeHtml(department)}" aria-label="Remove ${escapeHtml(label)} access">&times;</button></span>`;
    }).join('');
    container.querySelectorAll('[data-remove-department]').forEach((button) => {
      button.addEventListener('click', () => {
        const department = button.getAttribute('data-remove-department');
        if (department === 'support') supportStaffAccess = false;
        else selectedStaffDepartments = selectedStaffDepartments.filter((item) => item !== department);
        renderSelectedStaffDepartments();
      });
    });
  }

  function addStaffDepartment() {
    const select = document.getElementById('employeeDepartmentChoice');
    const department = select.value;
    if (department === 'support') {
      selectedStaffDepartments = [];
      supportStaffAccess = true;
    } else {
      supportStaffAccess = false;
      if (!selectedStaffDepartments.includes(department)) {
        selectedStaffDepartments.push(department);
      }
    }
    renderSelectedStaffDepartments();
  }

  function editStaff(id) {
    const employee = state.staff.find((entry) => String(entry.id) === String(id));
    if (!employee) return;
    document.getElementById('employeeEditId').value = employee.id;
    document.getElementById('employeeName').value = employee.name || '';
    document.getElementById('employeeEmail').value = employee.email;
    document.getElementById('employeeEmail').disabled = true;
    selectedStaffDepartments = Array.isArray(employee.departments)
      ? employee.departments.slice()
      : (DEPARTMENT_TABS[employee.role] ? [employee.role] : []);
    supportStaffAccess = employee.role === 'support';
    document.getElementById('employeeDepartmentChoice').value = supportStaffAccess ? 'support' : (selectedStaffDepartments[0] || 'finance');
    renderSelectedStaffDepartments();
    document.getElementById('employeePassword').value = '';
    document.getElementById('employeePassword').required = false;
    document.getElementById('employeeSaveBtn').textContent = 'Save Employee Changes';
    document.getElementById('employeeForm').scrollIntoView({ behavior: 'smooth', block: 'center' });
  }

  async function saveStaff(event) {
    event.preventDefault();
    const id = document.getElementById('employeeEditId').value;
    const payload = {
      name: document.getElementById('employeeName').value.trim(),
      role: supportStaffAccess ? 'support' : (selectedStaffDepartments[0] || 'unassigned'),
      departments: supportStaffAccess ? [] : selectedStaffDepartments.slice(),
      password: document.getElementById('employeePassword').value
    };
    if (id) payload.id = id;
    else payload.email = document.getElementById('employeeEmail').value.trim();
    if (!id && !payload.password) {
      showToast('Set an initial password for the new employee account.');
      return;
    }
    const button = document.getElementById('employeeSaveBtn');
    button.disabled = true;
    try {
      const response = await adminFetch('/api/admin/staff', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      await requireSuccessfulResponse(response);
      showToast(id ? 'Employee account updated.' : 'Employee account created.');
      resetStaffForm();
      await reloadData();
    } catch (error) {
      showToast(error.message || 'Could not save the employee account.');
    } finally {
      button.disabled = false;
    }
  }

  async function setStaffActive(id, isActive) {
    const employee = state.staff.find((entry) => String(entry.id) === String(id));
    if (!employee) return;
    const action = isActive ? 'reactivate' : 'deactivate';
    if (!confirm(`${action.charAt(0).toUpperCase() + action.slice(1)} access for ${employee.email}?`)) return;
    try {
      const response = await adminFetch('/api/admin/staff', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: employee.id, is_active: isActive })
      });
      await requireSuccessfulResponse(response);
      showToast(`Employee account ${isActive ? 'activated' : 'deactivated'}.`);
      await reloadData();
    } catch (error) {
      showToast(error.message || 'Could not update employee access.');
    }
  }

  function currentAdminTheme() {
    try {
      const saved = localStorage.getItem('fp_admin_theme');
      if (saved === 'light' || saved === 'dark') return saved;
    } catch (e) {}
    return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
  }

  function applyAdminTheme(theme) {
    const next = theme === 'light' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    document.documentElement.style.colorScheme = next;
    try { localStorage.setItem('fp_admin_theme', next); } catch (e) {}
    document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
      btn.classList.toggle('is-active', btn.getAttribute('data-theme-choice') === next);
    });
  }

  function setupThemeToggle() {
    applyAdminTheme(currentAdminTheme());
    document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
      btn.addEventListener('click', () => {
        applyAdminTheme(btn.getAttribute('data-theme-choice'));
      });
    });
  }

  // ── Tab Navigation ──
  function setupNavigation() {
    document.querySelectorAll('.sidebar-nav-item button').forEach(btn => {
      btn.addEventListener('click', () => {
        const targetTab = btn.getAttribute('data-tab');
        switchTab(targetTab);
      });
    });

    // Sub tabs
    document.querySelectorAll('.sub-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const page = btn.getAttribute('data-page');
        const view = btn.getAttribute('data-view');
        switchSubTab(page, view);
      });
    });

    // Sign out
    const logoutBtn = document.getElementById('adminLogoutBtn');
    if (logoutBtn) {
      logoutBtn.addEventListener('click', () => {
        if (confirm('Are you sure you want to sign out of the Executive Admin Console?')) {
          if (window.FinPropAdminSession) window.FinPropAdminSession.clear();
          else localStorage.removeItem('fp_admin_session');
          fetch('/api/admin/logout', {
            method: 'POST',
            credentials: 'include',
            headers: api ? api.authHeaders() : {}
          })
            .catch(function () {})
            .finally(function () {
              window.location.replace('../index.html');
            });
        }
      });
    }

    // Refresh button
    const refreshBtn = document.getElementById('refreshDataBtn');
    if (refreshBtn) {
      refreshBtn.addEventListener('click', async () => {
        showToast('Refreshing live data...');
        await reloadData();
      });
    }

    window.addEventListener('hashchange', () => {
      const tab = readSavedView();
      if (tab && tab !== state.currentTab) {
        switchTab(tab);
      } else if (TAB_TO_PAGE[tab]) {
        applySubTab(TAB_TO_PAGE[tab]);
        writeAdminLocation();
      }
    });
  }

  function switchTab(tabId) {
    const allowed = allowedAdminTabs();
    if (allowed.indexOf(tabId) === -1) tabId = 'overview';
    state.currentTab = tabId;

    // Update sidebar active classes
    document.querySelectorAll('.sidebar-nav-item').forEach(li => {
      const btn = li.querySelector('button');
      if (btn && btn.getAttribute('data-tab') === tabId) {
        li.classList.add('active');
      } else {
        li.classList.remove('active');
      }
    });

    // Update view sections
    document.querySelectorAll('.view-section').forEach(sec => {
      if (sec.id === `view-${tabId}`) {
        sec.classList.add('active');
      } else {
        sec.classList.remove('active');
      }
    });

    const page = TAB_TO_PAGE[tabId];
    if (page) applySubTab(page);

    writeAdminLocation();
    renderCurrentView();
  }

  function applySubTab(page) {
    state.currentSubTab[page] = 'items';

    const bar = document.getElementById(`subtabs-${page}`);
    if (bar) {
      bar.querySelectorAll('.sub-tab-btn').forEach((btn) => {
        btn.classList.toggle('active', btn.getAttribute('data-view') === 'items');
      });
    }

    const subs = document.getElementById(`${page}-submissions-panel`);
    const items = document.getElementById(`${page}-items-panel`);
    if (subs) subs.hidden = true;
    if (items) items.hidden = false;

    const section = (bar && bar.closest('.view-section')) || document.getElementById(`view-${page === 'realEstate' ? 'real-estate' : page === 'interior' ? 'interior-design' : page}`);
    if (section) {
      section.querySelectorAll('.header-add-item').forEach((btn) => {
        btn.hidden = false;
      });
    }
  }

  function switchSubTab(page) {
    applySubTab(page);
    writeAdminLocation();
  }

  function setupSearchAndFilters() {
    const searchInput = document.getElementById('allSearchInput');
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        state.searchQuery = e.target.value.toLowerCase().trim();
        renderAllSubmissionsTable();
      });
    }

    const clientSearch = document.getElementById('clientSearchInput');
    if (clientSearch) {
      clientSearch.addEventListener('input', (e) => {
        state.clientSearch = e.target.value.toLowerCase().trim();
        renderClientsTable();
      });
    }

    const statusFilter = document.getElementById('allStatusFilter');
    if (statusFilter) {
      statusFilter.addEventListener('change', (e) => {
        state.statusFilter = e.target.value;
        renderAllSubmissionsTable();
      });
    }

    const pageFilter = document.getElementById('allPageFilter');
    if (pageFilter) {
      pageFilter.addEventListener('change', (e) => {
        state.pageFilter = e.target.value;
        renderAllSubmissionsTable();
      });
    }

    const formTypeFilter = document.getElementById('allFormTypeFilter');
    if (formTypeFilter) {
      formTypeFilter.addEventListener('change', (e) => {
        state.formTypeFilter = e.target.value;
        renderAllSubmissionsTable();
      });
    }

    const exportBtn = document.getElementById('exportCsvBtn');
    if (exportBtn) {
      exportBtn.addEventListener('click', exportToCsv);
    }

    document.querySelectorAll('.section-search').forEach(input => {
      input.addEventListener('input', (e) => {
        const page = e.target.getAttribute('data-page');
        state.sectionSearch[page] = e.target.value.toLowerCase().trim();
        if (page === 'all') {
          renderAllSubmissionsTable();
        } else {
          renderPageSubmissionsTable(page);
        }
      });
    });

    document.querySelectorAll('.select-all').forEach(box => {
      box.addEventListener('change', () => {
        const page = box.getAttribute('data-page');
        document.querySelectorAll(`.row-check[data-scope="${page}"]`).forEach(cb => {
          cb.checked = box.checked;
        });
      });
    });

    document.querySelectorAll('.select-all-items').forEach(box => {
      box.addEventListener('change', () => {
        const page = box.getAttribute('data-page');
        document.querySelectorAll(`.item-check[data-page="${page}"]`).forEach(cb => {
          cb.checked = box.checked;
        });
      });
    });
  }

  // ── Data Fetching & Syncing ──
  async function reloadData() {
    try {
      // 1. Fetch Submissions
      const subResp = await adminFetch('/api/submissions');
      if (subResp.ok) {
        const subData = await subResp.json();
        state.submissions = subData.submissions || [];
      } else {
        state.submissions = [];
      }
    } catch (e) {
      state.submissions = [];
    }

    try {
      // 2. Fetch Admin Dynamic Items
      const itemResp = await adminFetch('/api/admin/items');
      if (itemResp.ok) {
        const itemData = await itemResp.json();
        state.items = itemData.items || [];
      } else {
        state.items = [];
      }
    } catch (e) {
      state.items = [];
    }

    try {
      const clientResp = await adminFetch('/api/admin/clients');
      if (clientResp.ok) {
        const clientData = await clientResp.json();
        state.clients = clientData.clients || [];
      } else {
        state.clients = [];
      }
    } catch (e) {
      state.clients = [];
    }

    try {
      const staffResp = await adminFetch('/api/admin/staff');
      const staffData = await requireSuccessfulResponse(staffResp);
      state.staff = staffData.staff || [];
      state.staffError = '';
    } catch (error) {
      state.staff = [];
      state.staffError = error.message || 'Could not load employee accounts.';
    }

    try {
      const reportResp = await adminFetch('/api/admin/reports');
      state.reports = await requireSuccessfulResponse(reportResp);
      state.reportsError = '';
    } catch (error) {
      state.reports = {};
      state.reportsError = error.message || 'Could not load reports.';
    }

    updateCounters();
    renderCurrentView();
  }

  // ── Counters ──
  function updateCounters() {
    const counts = {
      total: state.submissions.length,
      finance: state.submissions.filter(s => s.page === 'finance').length,
      realEstate: state.submissions.filter(s => s.page === 'real-estate').length,
      architecture: state.submissions.filter(s => s.page === 'architecture').length,
      interior: state.submissions.filter(s => s.page === 'interior-design').length,
      home: state.submissions.filter(s => s.page === 'home').length,
      items: state.items.length
    };

    setCount('badge-count-all', counts.total);
    setCount('badge-count-clients', (state.clients || []).length);
    setCount('badge-count-finance', state.items.filter(i => i.page === 'finance').length);
    setCount('badge-count-real-estate', state.items.filter(i => i.page === 'real-estate').length);
    setCount('badge-count-architecture', state.items.filter(i => i.page === 'architecture').length);
    setCount('badge-count-interior', state.items.filter(i => i.page === 'interior-design').length);
    setCount('badge-count-home', state.items.filter(i => i.page === 'home').length);

    // Overview metric cards
    setCount('metric-total-leads', counts.total);
    setCount('metric-finance-leads', counts.finance);
    setCount('metric-re-leads', counts.realEstate);
    setCount('metric-arch-leads', counts.architecture);
    setCount('metric-int-leads', counts.interior);
    setCount('metric-published-items', counts.items);

    // Sub-tab counts
    setCount('sub-count-finance-subs', counts.finance);
    setCount('sub-count-finance-items', state.items.filter(i => i.page === 'finance').length);
    setCount('sub-count-re-subs', counts.realEstate);
    setCount('sub-count-re-items', state.items.filter(i => i.page === 'real-estate').length);
    setCount('sub-count-arch-subs', counts.architecture);
    setCount('sub-count-arch-items', state.items.filter(i => i.page === 'architecture').length);
    setCount('sub-count-int-subs', counts.interior);
    setCount('sub-count-int-items', state.items.filter(i => i.page === 'interior-design').length);
    setCount('sub-count-home-subs', counts.home);
    setCount('sub-count-home-items', state.items.filter(i => i.page === 'home').length);
  }

  function setCount(id, val) {
    const el = document.getElementById(id);
    if (el) el.textContent = val;
  }

  // ── Render View Router ──
  function renderCurrentView() {
    switch (state.currentTab) {
      case 'overview':
        renderRecentOverviewTable();
        break;
      case 'finance':
        renderPageItemsGrid('finance');
        break;
      case 'real-estate':
        renderPageItemsGrid('real-estate');
        break;
      case 'architecture':
        renderPageItemsGrid('architecture');
        break;
      case 'interior-design':
        renderPageItemsGrid('interior-design');
        break;
      case 'home':
        renderPageItemsGrid('home');
        break;
      case 'all':
        renderAllSubmissionsTable();
        break;
      case 'clients':
        renderClientsTable();
        break;
      case 'employees':
        renderStaffTable();
        break;
      case 'reports':
        renderReports();
        break;
    }
  }

  // ── Table Rendering Helpers ──
  function digitsOnly(value) {
    return String(value || '').replace(/\D/g, '');
  }

  function whatsappHref(phone) {
    const d = digitsOnly(phone);
    if (d.length < 10) return '';
    const full = d.length === 10 ? '91' + d : d;
    return 'https://wa.me/' + full;
  }

  function contactButtons(email, phone, name, clientId) {
    const safeName = escapeHtml(name || 'Client');
    const safeId = escapeHtml(clientId || '');
    const subject = encodeURIComponent('FinProp follow-up' + (clientId ? ' · ' + clientId : ''));
    const body = encodeURIComponent('Hello ' + (name || 'there') + ',\n\nRegarding your FinProp request' + (clientId ? ' (Client ID ' + clientId + ')' : '') + '.\n\n');
    const mail = email && email.includes('@') && !String(email).endsWith('@finprop.local')
      ? `<a class="btn-primary contact-mini" href="mailto:${escapeHtml(email)}?subject=${subject}&body=${body}">Email</a>`
      : '';
    const tel = digitsOnly(phone).length >= 10
      ? `<a class="btn-secondary contact-mini" href="tel:${digitsOnly(phone)}">Call</a>`
      : '';
    const wa = whatsappHref(phone)
      ? `<a class="btn-secondary contact-mini" target="_blank" rel="noopener" href="${whatsappHref(phone)}?text=${encodeURIComponent('Hello ' + (name || '') + ', this is FinProp' + (clientId ? ' regarding Client ID ' + clientId : '') + '.')}">WhatsApp</a>`
      : '';
    return `${mail}${tel}${wa}`;
  }

  function copyClientId(id) {
    if (!id) return;
    const done = () => showToast('Client ID copied: ' + id);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(id).then(done).catch(() => {
        window.prompt('Copy Client ID', id);
      });
    } else {
      window.prompt('Copy Client ID', id);
    }
  }

  function clientsFromSubmissions() {
    const map = {};
    (state.submissions || []).forEach((s) => {
      const key = s.user_public_id || (s.email || '').toLowerCase() || digitsOnly(s.phone).slice(-10);
      if (!key) return;
      if (!map[key]) {
        map[key] = {
          public_id: s.user_public_id || '',
          name: s.name || '',
          email: s.email || '',
          phone: s.phone || '',
          form_count: 0,
          last_login_at: s.created_at || '',
          created_at: s.created_at || ''
        };
      }
      map[key].form_count += 1;
      if ((s.created_at || '') > (map[key].last_login_at || '')) {
        map[key].last_login_at = s.created_at;
      }
    });
    return Object.values(map);
  }

  function formsForClient(client) {
    if (!client) return [];
    const pid = String(client.public_id || '').trim().toUpperCase();
    const email = String(client.email || '').trim().toLowerCase();
    const phone = digitsOnly(client.phone).slice(-10);
    const seen = {};
    const out = [];
    const add = (s) => {
      if (!s || !s.id || seen[s.id]) return;
      seen[s.id] = true;
      out.push(s);
    };
    (client.submissions || []).forEach(add);
    (state.selectedClientForms || []).forEach(add);
    (state.submissions || []).forEach((s) => {
      const match =
        (pid && String(s.user_public_id || '').toUpperCase() === pid) ||
        (email && String(s.email || '').trim().toLowerCase() === email) ||
        (phone.length >= 10 && digitsOnly(s.phone).slice(-10) === phone);
      if (match) add(s);
    });
    out.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
    return out;
  }

  function findClient(publicId) {
    const pid = String(publicId || '').trim().toUpperCase();
    return (state.clients || []).find((c) => String(c.public_id || '').toUpperCase() === pid)
      || clientsFromSubmissions().find((c) => String(c.public_id || '').toUpperCase() === pid)
      || null;
  }

  function clientFormsTableRows(forms) {
    if (!forms.length) {
      return `<tr><td colspan="8" class="empty-state"><h4>No submitted forms yet</h4><p>When this client sends Get in Touch, a quotation, or a scheduled visit, every form will list here.</p></td></tr>`;
    }
    return forms.map((s) => {
      const kind = classifyForm(s);
      const safeId = escapeHtml(s.id || '');
      const msg = (s.message || '').trim();
      return `
        <tr>
          <td><span class="${formKindClass(kind)}">${escapeHtml(kind)}</span></td>
          <td>
            <div style="display:flex; flex-direction:column; gap:0.2rem;">
              <span class="service-tag">${escapeHtml(s.service || 'Consultation')}</span>
              <span style="font-size:0.7rem; color:var(--text-dim);">${escapeHtml(formatPageName(s.page || 'home'))}${s.origin_page ? ' · ' + escapeHtml(s.origin_page) : ''}</span>
            </div>
          </td>
          <td>${escapeHtml(scheduleDisplay(s))}</td>
          <td>${escapeHtml(s.status || 'New')}</td>
          <td style="font-size:0.75rem; color:var(--text-dim); white-space:nowrap;">${escapeHtml(s.created_at || '')}</td>
          <td style="font-size:0.75rem; color:var(--text-muted); max-width:220px;">${msg ? escapeHtml(msg.length > 90 ? msg.slice(0, 87) + '…' : msg) : '—'}</td>
          <td style="font-size:0.72rem; color:var(--text-dim);">${escapeHtml(s.id || '')}</td>
          <td>
            <div class="action-btns">
              <button class="btn-action edit" type="button" onclick="window.FinPropAdmin.viewClientForm('${safeId}')">View</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  }

  function renderSelectedClientForms() {
    const panel = document.getElementById('clientFormsDesk');
    const title = document.getElementById('clientFormsDeskTitle');
    const meta = document.getElementById('clientFormsDeskMeta');
    const tbody = document.getElementById('clientFormsDeskBody');
    if (!panel || !tbody) return;

    const client = findClient(state.selectedClientId);
    if (!client) {
      panel.hidden = true;
      return;
    }

    const forms = formsForClient(client);
    state.selectedClientForms = forms;
    panel.hidden = false;
    if (title) {
      title.textContent = 'Submitted forms — ' + (client.name || 'Client') + ' (' + (client.public_id || 'No ID') + ')';
    }
    if (meta) {
      meta.textContent = forms.length + ' form' + (forms.length === 1 ? '' : 's') + ' · ' + (client.email || '') + (client.phone ? ' · ' + client.phone : '');
    }
    tbody.innerHTML = clientFormsTableRows(forms);
  }

  function renderClientsTable() {
    const tbody = document.getElementById('clientsTableBody');
    if (!tbody) return;
    const query = (state.clientSearch || '').toLowerCase();
    let list = (state.clients && state.clients.length) ? state.clients.slice() : clientsFromSubmissions();
    list = list.map((u) => {
      const forms = formsForClient(u);
      return Object.assign({}, u, { form_count: Math.max(Number(u.form_count || 0), forms.length) });
    });
    if (query) {
      list = list.filter((u) => {
        const blob = `${u.public_id || ''} ${u.name || ''} ${u.email || ''} ${u.phone || ''}`.toLowerCase();
        return blob.includes(query);
      });
    }
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state"><h4>No Clients Yet</h4><p>When someone signs up or submits a form, they receive a unique Client ID here.</p></td></tr>`;
      renderSelectedClientForms();
      return;
    }
    tbody.innerHTML = list.map((u) => {
      const pid = escapeHtml(u.public_id || '');
      const selected = state.selectedClientId && String(u.public_id || '').toUpperCase() === String(state.selectedClientId).toUpperCase();
      const count = Number(u.form_count || 0);
      return `
        <tr class="${selected ? 'is-selected-client' : ''}">
          <td>
            ${pid ? `<button type="button" class="user-id-chip" onclick="window.FinPropAdmin.openClientProfile('${pid}')">${pid}</button>` : '<span style="color:var(--text-dim);">Pending</span>'}
          </td>
          <td><button type="button" class="linkish" onclick="window.FinPropAdmin.openClientProfile('${pid}')">${escapeHtml(u.name || 'Client')}</button></td>
          <td>${escapeHtml(u.email || '')}</td>
          <td>${escapeHtml(u.phone || '')}</td>
          <td>
            <button type="button" class="forms-count-btn" onclick="window.FinPropAdmin.showClientForms('${pid}')">
              ${count} form${count === 1 ? '' : 's'}
            </button>
          </td>
          <td>${escapeHtml(u.last_login_at || u.created_at || '')}</td>
          <td><div class="action-btns">${contactButtons(u.email, u.phone, u.name, u.public_id)}</div></td>
        </tr>
      `;
    }).join('');
    renderSelectedClientForms();
  }

  async function showClientForms(publicId) {
    if (!publicId) return;
    state.selectedClientId = publicId;
    switchTab('clients');
    await openClientProfile(publicId, { keepDesk: true });
    renderClientsTable();
    const desk = document.getElementById('clientFormsDesk');
    if (desk) desk.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function openClientProfile(publicId, options) {
    if (!publicId) return;
    const opts = options || {};
    const modal = document.getElementById('clientProfileModal');
    const content = document.getElementById('clientProfileContent');
    if (!modal || !content) return;
    content.innerHTML = '<p style="color:var(--text-muted);">Loading all submitted forms…</p>';
    if (!opts.keepDesk) modal.classList.add('open');
    state.selectedClientId = publicId;

    let profile = null;
    try {
      const resp = await adminFetch('/api/admin/clients?id=' + encodeURIComponent(publicId));
      if (resp.ok) {
        const data = await resp.json();
        profile = data.client || null;
      }
    } catch (e) {}

    if (!profile) {
      profile = findClient(publicId) || {};
      profile.public_id = profile.public_id || publicId;
    }

    const forms = formsForClient(profile);
    state.selectedClientForms = forms;
    profile.submissions = forms;
    profile.form_count = forms.length;

    content.innerHTML = `
      <div class="client-profile">
        <div class="client-profile-head">
          <div>
            <span class="form-label">Client ID</span>
            <div class="client-id-xl">${escapeHtml(profile.public_id || '')}
              <button type="button" class="btn-secondary" style="padding:0.25rem 0.55rem; font-size:0.72rem; margin-left:0.4rem;" onclick="window.FinPropAdmin.copyClientId('${escapeHtml(profile.public_id || '')}')">Copy</button>
            </div>
          </div>
          <div class="action-btns">${contactButtons(profile.email, profile.phone, profile.name, profile.public_id)}</div>
        </div>
        <div class="client-profile-grid">
          <div><span class="form-label">Name</span><div>${escapeHtml(profile.name || '')}</div></div>
          <div><span class="form-label">Email</span><div><a href="mailto:${escapeHtml(profile.email || '')}">${escapeHtml(profile.email || '')}</a></div></div>
          <div><span class="form-label">Phone</span><div><a href="tel:${digitsOnly(profile.phone)}">${escapeHtml(profile.phone || '')}</a></div></div>
          <div><span class="form-label">Submitted forms</span><div>${forms.length}</div></div>
        </div>
        <h4 class="client-forms-heading">All submitted forms (${forms.length})</h4>
        <p style="margin:0 0 0.75rem; color:var(--text-muted); font-size:0.82rem;">Every Get in Touch, quotation, and scheduled visit for this client.</p>
        <div class="table-responsive">
          <table class="data-table">
            <thead>
              <tr>
                <th>Form Type</th>
                <th>Service / Page</th>
                <th>Scheduled Date / Time</th>
                <th>Status</th>
                <th>Received</th>
                <th>Message</th>
                <th>Form ID</th>
                <th>View</th>
              </tr>
            </thead>
            <tbody>${clientFormsTableRows(forms)}</tbody>
          </table>
        </div>
        <p class="reminder-note">If a form has a real date and time, reminder emails go to the client and to admin automatically: 24 hours before, 2 hours before, and at the scheduled time.</p>
      </div>
    `;
    renderSelectedClientForms();
    if (opts.keepDesk) {
      /* desk on the directory page is the main view; profile stays available */
    }
  }

  function viewClientForm(id) {
    viewSubmission(id);
  }

  function classifyForm(item) {
    const details = item.details || {};
    const explicit = String(item.form_type || details['Form Type'] || details.form_type || '').trim();
    const key = explicit.toLowerCase();
    if (key === 'quote' || key === 'quotation') return 'Quote';
    if (key === 'schedule' || key === 'visit') return 'Schedule';
    if (key === 'contact') return 'Contact';
    if (key === 'inquiry' || key === 'enquiry') return 'Inquiry';
    if (key === 'booking') {
      if (item.scheduled_at || /\d{4}-\d{2}-\d{2}| at \d/.test(item.slot || '')) return 'Schedule';
      return 'Contact';
    }
    const blob = `${explicit} ${item.subject || ''} ${item.service || ''} ${item.slot || ''} ${item.message || ''}`.toLowerCase();
    if (/quote|quotation|boq|estimate|proposal/.test(blob)) return 'Quote';
    if (item.scheduled_at || /visit|walkthrough|site visit|\d{4}-\d{2}-\d{2}| at \d/.test(blob)) return 'Schedule';
    if (/contact|get in touch|callback|consultation/.test(blob)) return 'Contact';
    return 'Inquiry';
  }

  function formKindClass(kind) {
    const key = String(kind || 'inquiry').toLowerCase();
    return 'form-kind form-kind-' + key.replace(/\s+/g, '-');
  }

  function scheduleDisplay(item) {
    return item.scheduled_label || item.slot || 'Flexible · Within 24 hours';
  }

  function renderRecentOverviewTable() {
    const card = document.getElementById('overviewLedgerCard');
    const countEl = document.getElementById('overviewLedgerCount');
    if (countEl) countEl.textContent = String(state.submissions.length);
    if (!card) {
      const tbody = document.getElementById('overviewRecentTableBody');
      if (!tbody) return;
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state"><h4>Forms are received in Master Ledger only</h4><p>Open Master Inquiries &amp; Schedules to review contact, quote, and appointment submissions.</p></td></tr>`;
    }
  }

  function renderPageSubmissionsTable(pageKey) {
    const tbody = document.getElementById(`${pageKey}SubmissionsTableBody`);
    if (!tbody) return;
    const query = (state.sectionSearch[pageKey] || '').toLowerCase();
    const filtered = state.submissions.filter(s => {
      if (s.page !== pageKey) return false;
      if (!query) return true;
      const text = `${s.user_public_id || ''} ${s.name || ''} ${s.email || ''} ${s.phone || ''} ${s.service || ''} ${s.message || ''}`.toLowerCase();
      return text.includes(query);
    });
    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state"><h4>No ${formatPageName(pageKey)} Form Submissions Yet</h4><p>Forms submitted on the ${formatPageName(pageKey)} page will appear here. You can edit or delete them at any time.</p></td></tr>`;
      return;
    }
    tbody.innerHTML = filtered.map(item => renderSubmissionRow(item, false, pageKey)).join('');
    bindRowEvents(tbody);
  }

  function renderAllSubmissionsTable() {
    const tbody = document.getElementById('allSubmissionsTableBody');
    if (!tbody) return;

    let list = state.submissions;
    if (state.statusFilter !== 'all') {
      list = list.filter(s => (s.status || 'New') === state.statusFilter);
    }
    if (state.pageFilter !== 'all') {
      list = list.filter(s => s.page === state.pageFilter);
    }
    if (state.formTypeFilter && state.formTypeFilter !== 'all') {
      list = list.filter(s => classifyForm(s) === state.formTypeFilter);
    }
    if (state.searchQuery) {
      list = list.filter(s => {
        const kind = classifyForm(s);
        const text = `${s.user_public_id || ''} ${s.name || ''} ${s.email || ''} ${s.phone || ''} ${s.service || ''} ${s.message || ''} ${s.page || ''} ${s.origin_page || ''} ${kind} ${s.slot || ''} ${s.scheduled_label || ''}`.toLowerCase();
        return text.includes(state.searchQuery);
      });
    }

    if (list.length === 0) {
      tbody.innerHTML = `<tr><td colspan="9" class="empty-state"><h4>No Matching Submissions</h4><p>Try adjusting your search, form type, page, or status filter.</p></td></tr>`;
      return;
    }

    tbody.innerHTML = list.map(item => renderSubmissionRow(item, true, 'all')).join('');
    bindRowEvents(tbody);
  }

  function renderSubmissionRow(item, showPageBadge = false, scope = 'all') {
    const pageNames = {
      'finance': 'Finance',
      'real-estate': 'Real Estate',
      'architecture': 'Architecture',
      'interior-design': 'Interior Design',
      'home': 'Main Page'
    };
    const pageLabel = pageNames[item.page] || item.page || 'General';
    const originLabel = item.origin_page || (item.page === 'home' ? 'Main Page' : pageLabel + ' Page');
    const status = item.status || 'New';
    const dateStr = item.created_at || 'Recently';
    const safeId = escapeHtml(item.id || '');
    const kind = classifyForm(item);

    return `
      <tr data-id="${safeId}">
        <td>
          <input type="checkbox" class="row-check" data-scope="${scope}" data-id="${safeId}" aria-label="Select ${escapeHtml(item.name || 'submission')}">
        </td>
        ${showPageBadge ? `
          <td>
            <div style="display:flex; flex-direction:column; gap:0.25rem;">
              <span class="service-tag" style="background:rgba(212,175,106,0.12);color:var(--gold);font-weight:700;">${pageLabel}</span>
              <span style="font-size:0.7rem; color:var(--text-dim);">${escapeHtml(originLabel)}</span>
            </div>
          </td>
          <td>
            <span class="${formKindClass(kind)}">${escapeHtml(kind)}</span>
          </td>
        ` : ''}
        <td>
          <div class="client-cell">
            ${item.user_public_id ? `<button type="button" class="user-id-chip" title="Open client profile" onclick="window.FinPropAdmin.openClientProfile('${escapeHtml(item.user_public_id)}')">${escapeHtml(item.user_public_id)}</button>` : ''}
            <span class="client-name">${escapeHtml(item.name || 'Valued Client')}</span>
            <span class="client-email">${escapeHtml(item.email || 'No email')}</span>
            <span class="client-phone">${escapeHtml(item.phone || '')}</span>
            <span class="client-email">Assigned: ${escapeHtml(item.assigned_to || 'Unassigned')}</span>
          </div>
        </td>
        <td>
          <div style="display:flex; flex-direction:column; gap:0.25rem;">
            <span class="service-tag" title="${escapeHtml(item.service || '')}">${escapeHtml(item.service || 'Consultation Request')}</span>
            ${item.message ? `<span style="font-size:0.72rem; color:var(--text-dim); max-width:220px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">"${escapeHtml(item.message)}"</span>` : ''}
          </div>
        </td>
        <td>
          <div style="display:flex; flex-direction:column; gap:0.2rem;">
            <span style="font-size:0.8rem; color:var(--text-main);">${escapeHtml(scheduleDisplay(item))}</span>
            ${item.scheduled_at ? `<span style="font-size:0.68rem; color:var(--text-dim);">Timed booking</span>` : ''}
          </div>
        </td>
        <td>
          <span style="font-size:0.75rem; color:var(--text-dim); white-space:nowrap;">${escapeHtml(dateStr)}</span>
        </td>
        <td>
          <select class="status-select" data-id="${safeId}" data-status="${status}">
            <option value="New" ${status === 'New' ? 'selected' : ''}>New</option>
            <option value="In Review" ${status === 'In Review' ? 'selected' : ''}>In Review</option>
            <option value="In Progress" ${status === 'In Progress' ? 'selected' : ''}>In Progress</option>
            <option value="Contacted" ${status === 'Contacted' ? 'selected' : ''}>Contacted</option>
            <option value="Completed" ${status === 'Completed' ? 'selected' : ''}>Completed</option>
          </select>
        </td>
        <td>
          <div class="action-btns">
            <button class="btn-action edit" type="button" title="View form summary" onclick="window.FinPropAdmin.viewSubmission('${safeId}')">View</button>
            <button class="btn-action edit" type="button" title="Edit this record" onclick="window.FinPropAdmin.openEditSubmissionModal('${safeId}')">
              <svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
              Edit
            </button>
            <button class="btn-action delete" type="button" title="Delete this record" onclick="window.FinPropAdmin.deleteSubmission('${safeId}')">
              <svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
              Delete
            </button>
          </div>
        </td>
      </tr>
    `;
  }

  function bindRowEvents(container) {
    container.querySelectorAll('.status-select').forEach(sel => {
      sel.addEventListener('change', async (e) => {
        const id = sel.getAttribute('data-id');
        const newStatus = sel.value;
        sel.setAttribute('data-status', newStatus);
        await updateSubmissionStatus(id, newStatus);
      });
    });
  }

  async function updateSubmissionStatus(id, status) {
    // 1. Local update
    const item = state.submissions.find(s => s.id === id);
    if (item) item.status = status;

    // 2. Server update
    try {
      await adminFetch('/api/submissions/status', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id, status })
      }).then(requireSuccessfulResponse);
      showToast(`Submission status marked as ${status}`);
    } catch (error) {
      showToast(error.message || 'Could not update enquiry status.');
      await reloadData();
    }
  }

  async function persistDeletes(payload, toastMsg) {
    updateCounters();
    renderCurrentView();
    try {
      await adminFetch('/api/submissions/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      }).then(requireSuccessfulResponse);
      showToast(toastMsg);
    } catch (error) {
      showToast(error.message || 'Could not delete the selected enquiries.');
      await reloadData();
    }
  }

  async function deleteSubmission(id) {
    const sub = state.submissions.find(s => s.id === id);
    const clientName = sub ? sub.name : 'this client';
    if (!confirm(`Delete the inquiry from "${clientName}"? This cannot be undone.`)) return;

    state.submissions = state.submissions.filter(s => s.id !== id);
    await persistDeletes({ ids: [id] }, 'Record deleted.');
  }

  function getSelectedIds(scope) {
    return Array.from(document.querySelectorAll(`.row-check[data-scope="${scope}"]:checked`))
      .map(cb => cb.getAttribute('data-id'))
      .filter(Boolean);
  }

  async function deleteSelected(scope) {
    const ids = getSelectedIds(scope);
    if (!ids.length) {
      showToast('Select at least one record to delete.');
      return;
    }
    if (!confirm(`Delete ${ids.length} selected record(s)? This cannot be undone.`)) return;
    state.submissions = state.submissions.filter(s => !ids.includes(s.id));
    await persistDeletes({ ids }, `${ids.length} record(s) deleted.`);
  }

  async function deleteAllInSection(pageKey) {
    const label = pageKey === 'all' ? 'the entire Master Ledger' : formatPageName(pageKey) + ' forms';
    const count = pageKey === 'all'
      ? state.submissions.length
      : state.submissions.filter(s => s.page === pageKey).length;
    if (!count) {
      showToast('There are no records to delete in this section.');
      return;
    }
    if (!confirm(`Delete all ${count} record(s) from ${label}? This cannot be undone.`)) return;
    if (pageKey === 'all') {
      state.submissions = [];
    } else {
      state.submissions = state.submissions.filter(s => s.page !== pageKey);
    }
    await persistDeletes({ page: pageKey }, `All ${label} deleted.`);
  }

  function deleteFromEditModal() {
    const id = document.getElementById('editSubId').value;
    if (!id) return;
    closeModal('submissionEditModal');
    deleteSubmission(id);
  }

  function viewSubmission(id) {
    const sub = (state.submissions || []).find(s => s.id === id)
      || (state.selectedClientForms || []).find(s => s.id === id);
    if (!sub) return;

    const modal = document.getElementById('submissionDetailModal');
    const content = document.getElementById('submissionDetailContent');
    if (!modal || !content) return;

    content.innerHTML = `
      <div style="display:flex; flex-direction:column; gap:1.1rem;">
        <div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--border-subtle); padding-bottom:0.75rem;">
          <div>
            <span style="font-size:0.72rem; color:var(--gold); text-transform:uppercase; font-weight:700;">Client ID</span>
            <div style="font-weight:700; color:var(--heading); font-size:1.05rem; display:flex; align-items:center; gap:0.5rem; flex-wrap:wrap;">
              <span>${escapeHtml(sub.user_public_id || 'Assigning…')}</span>
              ${sub.user_public_id ? `<button type="button" class="btn-secondary" style="padding:0.25rem 0.55rem; font-size:0.72rem;" onclick="window.FinPropAdmin.copyClientId('${escapeHtml(sub.user_public_id)}')">Copy</button>
              <button type="button" class="btn-secondary" style="padding:0.25rem 0.55rem; font-size:0.72rem;" onclick="window.FinPropAdmin.openClientProfile('${escapeHtml(sub.user_public_id)}')">Full Profile</button>` : ''}
            </div>
            <div style="font-size:0.72rem; color:var(--text-dim); margin-top:0.25rem;">Form ${escapeHtml(sub.id || 'N/A')} · ${escapeHtml(classifyForm(sub))}</div>
          </div>
          <div style="display:flex; gap:0.5rem; align-items:center;">
            <span class="brand-badge">${escapeHtml(sub.page ? sub.page.toUpperCase() : 'GENERAL')}</span>
            <span style="font-size:0.7rem; padding:0.2rem 0.6rem; border-radius:999px; background:rgba(255,255,255,0.08); color:var(--text-muted);">${escapeHtml(sub.origin_page || 'Website')}</span>
          </div>
        </div>

        ${formSummaryBlock(sub)}

        <div style="display:grid; grid-template-columns:1fr 1fr; gap:1rem;">
          <div>
            <label class="form-label">Client Name</label>
            <div style="color:var(--heading); font-weight:600;">${escapeHtml(sub.name || 'Valued Client')}</div>
          </div>
          <div>
            <label class="form-label">Contact Email</label>
            <div><a href="mailto:${escapeHtml(sub.email)}" style="color:var(--gold-light); text-decoration:none;">${escapeHtml(sub.email || 'N/A')}</a></div>
          </div>
          <div>
            <label class="form-label">Contact Phone</label>
            <div><a href="tel:${escapeHtml(sub.phone)}" style="color:var(--gold-light); text-decoration:none;">${escapeHtml(sub.phone || 'N/A')}</a></div>
          </div>
          <div>
            <label class="form-label">Service / Loan Requested</label>
            <div style="color:var(--heading);">${escapeHtml(sub.service || 'General Inquiry')}</div>
          </div>
        </div>

        <div>
          <label class="form-label">Requested Date / Time Slot</label>
          <div style="color:var(--text-muted); font-size:0.9rem;">${escapeHtml(scheduleDisplay(sub))}</div>
        </div>

        <div>
          <label class="form-label">Client Notes &amp; Message</label>
          <div style="background:var(--bg-surface); padding:1rem; border-radius:8px; border:1px solid var(--border-subtle); color:var(--text-main); font-size:0.88rem; line-height:1.6; white-space:pre-wrap;">${escapeHtml(sub.message || '(No detailed message provided by client)')}</div>
        </div>

        ${sub.admin_notes ? `
          <div>
            <label class="form-label" style="color:var(--status-review-text);">Internal Admin Remarks</label>
            <div style="background:rgba(234, 179, 8, 0.08); padding:0.85rem; border-radius:8px; border:1px solid rgba(234, 179, 8, 0.25); color:var(--status-review-text); font-size:0.85rem; line-height:1.5; white-space:pre-wrap;">${escapeHtml(sub.admin_notes)}</div>
          </div>
        ` : ''}

        <div style="display:flex; justify-content:space-between; align-items:center; font-size:0.75rem; color:var(--text-dim); margin-top:0.5rem; flex-wrap:wrap; gap:0.5rem;">
          <span>Submitted on: ${escapeHtml(sub.created_at || 'Recently')}</span>
          <div style="display:flex; gap:0.6rem; flex-wrap:wrap;">
            ${contactButtons(sub.email, sub.phone, sub.name, sub.user_public_id)}
            <button type="button" class="btn-secondary" style="padding:0.45rem 0.85rem; font-size:0.78rem;" onclick="window.FinPropAdmin.closeModal('submissionDetailModal'); window.FinPropAdmin.openEditSubmissionModal('${sub.id}');">
              Edit
            </button>
            <button type="button" class="btn-danger" style="padding:0.45rem 0.85rem; font-size:0.78rem;" onclick="window.FinPropAdmin.closeModal('submissionDetailModal'); window.FinPropAdmin.deleteSubmission('${sub.id}');">
              Delete
            </button>
          </div>
        </div>
      </div>
    `;

    modal.classList.add('open');
    noteChatViewed(sub);
  }

  // ── Open Edit Submission Modal ──
  function openEditSubmissionModal(id) {
    const sub = state.submissions.find(s => s.id === id);
    if (!sub) return;

    const modal = document.getElementById('submissionEditModal');
    if (!modal) return;

    document.getElementById('editSubId').value = sub.id;
    document.getElementById('editSubName').value = sub.name || '';
    document.getElementById('editSubEmail').value = sub.email || '';
    document.getElementById('editSubPhone').value = sub.phone || '';
    const pageSelect = document.getElementById('editSubPage');
    pageSelect.value = sub.page || 'finance';
    const assignedPages = adminDepartments().map((department) => ({
      finance: 'finance',
      real_estate: 'real-estate',
      architecture: 'architecture',
      interior: 'interior-design'
    }[department])).filter(Boolean);
    const canChooseAnyPage = state.admin.role === 'support' || state.admin.role === 'super_admin';
    Array.from(pageSelect.options).forEach((option) => {
      option.hidden = !canChooseAnyPage && assignedPages.length > 0 && !assignedPages.includes(option.value);
    });
    pageSelect.disabled = !canChooseAnyPage && assignedPages.length < 2;
    document.getElementById('editSubService').value = sub.service || '';
    document.getElementById('editSubSlot').value = sub.slot || '';
    document.getElementById('editSubStatus').value = sub.status || 'New';
    document.getElementById('editSubMessage').value = sub.message || '';
    document.getElementById('editSubAdminNotes').value = sub.admin_notes || '';
    populateAssigneeSelect(sub.assigned_to || '', sub.page);

    modal.classList.add('open');
  }

  function populateAssigneeSelect(selectedEmail, page) {
    const select = document.getElementById('editSubAssignedTo');
    if (!select) return;
    const departmentRole = {
      finance: 'finance',
      'real-estate': 'real_estate',
      architecture: 'architecture',
      'interior-design': 'interior'
    }[page];
    const employees = (state.staff || []).filter(employee => (
      employee.is_active && (
        employee.role === 'support'
        || (Array.isArray(employee.departments)
          ? employee.departments.includes(departmentRole)
          : employee.role === departmentRole)
      )
    ));
    let options = '<option value="">Unassigned</option>';
    employees.forEach((employee) => {
      options += `<option value="${escapeHtml(employee.email)}">${escapeHtml(employee.name || employee.email)} · ${escapeHtml(employee.role_label)}</option>`;
    });
    if (selectedEmail && !employees.some(employee => employee.email.toLowerCase() === selectedEmail.toLowerCase())) {
      options += `<option value="${escapeHtml(selectedEmail)}">${escapeHtml(selectedEmail)} · current assignment</option>`;
    }
    select.innerHTML = options;
    select.value = selectedEmail;
  }

  // ── Handle Save Submission Edit ──
  async function handleSaveSubmissionEdit(e) {
    e.preventDefault();
    const id = document.getElementById('editSubId').value;
    const sub = state.submissions.find(s => s.id === id);
    if (!sub) return;

    const updatedData = {
      id: id,
      name: document.getElementById('editSubName').value.trim(),
      email: document.getElementById('editSubEmail').value.trim(),
      phone: document.getElementById('editSubPhone').value.trim(),
      page: document.getElementById('editSubPage').value,
      service: document.getElementById('editSubService').value.trim(),
      slot: document.getElementById('editSubSlot').value.trim(),
      status: document.getElementById('editSubStatus').value,
      message: document.getElementById('editSubMessage').value.trim(),
      admin_notes: document.getElementById('editSubAdminNotes').value.trim(),
      assigned_to: document.getElementById('editSubAssignedTo').value,
      origin_page: sub.origin_page || 'Website Form'
    };

    try {
      await adminFetch('/api/submissions/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updatedData)
      }).then(requireSuccessfulResponse);
      Object.assign(sub, updatedData);
      showToast('Submission details updated successfully.');
    } catch (err) {
      showToast(err.message || 'Could not update the enquiry.');
      await reloadData();
    }

    closeModal('submissionEditModal');
    updateCounters();
    renderCurrentView();
  }

  function renderItemRow(item, pageKey) {
    const live = item.visible !== false;
    const dateStr = item.updated_at || item.created_at || 'Active';
    const safeId = escapeHtml(item.id || '');
    const rawAvailableFlats = item.details && item.details.availableFlats;
    const availableFlats = Number.isSafeInteger(Number(rawAvailableFlats)) && rawAvailableFlats !== '' && rawAvailableFlats != null
      ? Number(rawAvailableFlats)
      : null;
    return `
      <tr data-item-id="${safeId}">
        <td><input type="checkbox" class="row-check item-check" data-page="${pageKey}" data-id="${safeId}" aria-label="Select ${escapeHtml(item.title || 'item')}"></td>
        <td>
          <div class="client-cell">
            <span class="client-name">${escapeHtml(item.title || 'Untitled')}</span>
            <span class="client-email">${escapeHtml(item.location || item.subtitle || item.badge || '')}</span>
          </div>
        </td>
        <td><span class="service-tag">${escapeHtml(item.type || 'Update')}</span></td>
        ${pageKey === 'real-estate' ? `<td>${availableFlats == null ? 'Not set' : availableFlats}</td>` : ''}
        <td>
          <span class="service-tag ${live ? 'visibility-live' : 'visibility-hidden'}">
            ${live ? 'Live on website' : 'Hidden'}
          </span>
        </td>
        <td><span style="font-size:0.75rem;color:var(--text-dim);white-space:nowrap;">${escapeHtml(String(dateStr).split('T')[0])}</span></td>
        <td>
          <div class="action-btns">
            ${pageKey === 'real-estate' ? `<button class="btn-action edit" type="button" onclick="window.FinPropAdmin.openBuildingInventory('${safeId}')">Legacy records</button>` : ''}
            <button class="btn-action edit" type="button" onclick="window.FinPropAdmin.openEditItemModal('${safeId}')">
              <svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
              Edit
            </button>
            <button class="btn-action delete" type="button" onclick="window.FinPropAdmin.deleteItem('${safeId}')">
              <svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
              Delete
            </button>
          </div>
        </td>
      </tr>
    `;
  }

  // ── Dynamic Items Rendering (4 Pages Control) ──
  function renderPageItemsGrid(pageKey) {
    const items = state.items.filter(i => i.page === pageKey);
    const tbody = document.getElementById(`${pageKey}ItemsTableBody`);
    if (tbody) {
      if (items.length === 0) {
        const columnCount = pageKey === 'real-estate' ? 7 : 6;
        tbody.innerHTML = `<tr><td colspan="${columnCount}" class="empty-state"><h4>No uploaded ${pageKey === 'real-estate' ? 'Live Availability' : formatPageName(pageKey) + ' schemes'} yet</h4><p>Use ${pageKey === 'real-estate' ? 'Add Live Availability' : pageKey === 'finance' ? 'Add Finance Scheme' : 'Add Scheme / Update'} to publish content. You can edit or delete any upload later.</p></td></tr>`;
      } else {
        tbody.innerHTML = items.map(item => renderItemRow(item, pageKey)).join('');
      }
    }

    const grid = document.getElementById(`${pageKey}ItemsGrid`);
    if (!grid) return;

    if (items.length === 0) {
      grid.innerHTML = '';
      return;
    }

    grid.innerHTML = items.map(item => `
      <article class="published-card" data-item-id="${item.id}">
        ${item.imageUrl ? `
          <div class="card-img-wrap">
            <img src="${escapeHtml(item.imageUrl)}" alt="${escapeHtml(item.title)}">
            ${item.badge ? `<span class="card-badge">${escapeHtml(item.badge)}</span>` : ''}
          </div>
        ` : ''}
        <div class="card-body">
          <div class="card-type-tag">${escapeHtml(item.type || 'Featured')}</div>
          <h3 class="card-title">${escapeHtml(item.title)}</h3>
          ${item.location ? `<div class="card-subtitle">${escapeHtml(item.location)}</div>` : ''}
          ${item.subtitle ? `<div class="card-subtitle">${escapeHtml(item.subtitle)}</div>` : ''}
          ${pageKey === 'real-estate' && item.details && item.details.availableFlats != null ? `<div class="card-specs">${escapeHtml(String(item.details.availableFlats))} flats available</div>` : ''}
          <p class="card-desc">${escapeHtml(item.description || '')}</p>
          ${item.specs ? `<div class="card-specs">${escapeHtml(item.specs)}</div>` : ''}
          <div class="card-footer">
            <span class="card-date">Published: ${item.created_at ? item.created_at.split(' ')[0] : 'Active'}</span>
            <div class="action-btns">
              ${pageKey === 'real-estate' ? `<button class="btn-action edit" type="button" onclick="window.FinPropAdmin.openBuildingInventory('${escapeHtml(item.id)}')">Legacy records</button>` : ''}
              <button class="btn-action edit" type="button" title="Edit this published item" onclick="window.FinPropAdmin.openEditItemModal('${item.id}')">
                <svg viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                Edit
              </button>
              <button class="btn-action delete" type="button" title="Delete this item from the website" onclick="window.FinPropAdmin.deleteItem('${item.id}')">
                <svg viewBox="0 0 24 24"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
                Delete
              </button>
            </div>
          </div>
        </div>
      </article>
    `).join('');
  }

  function setupInventoryManager() {
    const form = document.getElementById('buildingInventoryForm');
    const list = document.getElementById('buildingInventoryList');
    const reset = document.getElementById('inventoryResetBtn');
    if (form) {
      form.addEventListener('submit', saveBuildingInventory);
      form.addEventListener('input', updateInventoryCountSummary);
    }
    if (reset) reset.addEventListener('click', resetInventoryForm);
    if (list) list.addEventListener('click', (event) => {
      const edit = event.target.closest('[data-inventory-edit]');
      const remove = event.target.closest('[data-inventory-delete]');
      if (edit) editBuildingInventory(edit.getAttribute('data-inventory-edit'));
      if (remove) deleteBuildingInventory(remove.getAttribute('data-inventory-delete'));
    });
  }

  function setupInlineInventoryEditor() {
    const addButton = document.getElementById('reAddInventoryBuilding');
    const list = document.getElementById('reInlineInventoryList');
    if (addButton) addButton.addEventListener('click', addInlineInventoryBuilding);
    if (list) {
      list.addEventListener('input', (event) => {
        const building = event.target.closest('.inline-inventory-building');
        if (building) updateInlineInventorySummary(building);
      });
      list.addEventListener('click', (event) => {
        const remove = event.target.closest('[data-inline-inventory-remove]');
        if (!remove) return;
        const index = Number(remove.getAttribute('data-inline-inventory-remove'));
        const building = inlineInventoryBuildings[index];
        if (!building) return;
        if (building.id) {
          const name = building.building_name || 'this building';
          if (!confirm(`Remove "${name}" from this form? It will be deleted from the property when you save.`)) return;
          if (!inlineInventoryDeletedIds.includes(building.id)) {
            inlineInventoryDeletedIds.push(building.id);
          }
        }
        inlineInventoryBuildings.splice(index, 1);
        renderInlineInventoryBuildings();
        const status = document.getElementById('reInlineInventoryStatus');
        if (status && inlineInventoryDeletedIds.length) {
          status.textContent = 'Removed buildings will be deleted when you save this property.';
        } else if (status && !inlineInventoryBuildings.length) {
          status.textContent = 'No building inventory added yet.';
        }
      });
    }
  }

  function resetInlineInventoryEditor(isLoaded) {
    inlineInventoryRequestVersion += 1;
    inlineInventoryBuildings = [];
    inlineInventoryDeletedIds = [];
    inlineInventoryLoaded = isLoaded !== false;
    const status = document.getElementById('reInlineInventoryStatus');
    if (status) status.textContent = inlineInventoryLoaded
      ? 'No building inventory added yet.'
      : 'Loading saved building inventory…';
    renderInlineInventoryBuildings();
  }

  function addInlineInventoryBuilding() {
    if (!inlineInventoryLoaded) return;
    inlineInventoryBuildings.push({
      id: '',
      building_name: '',
      flat_types: {},
      last_updated: ''
    });
    renderInlineInventoryBuildings();
    const status = document.getElementById('reInlineInventoryStatus');
    if (status) status.textContent = 'Enter a building name and flat counts. Available flats update automatically.';
    const fields = document.querySelectorAll('#reInlineInventoryList [data-inline-building-name]');
    const lastField = fields[fields.length - 1];
    if (lastField) lastField.focus();
  }

  function renderInlineInventoryBuildings() {
    const list = document.getElementById('reInlineInventoryList');
    const addButton = document.getElementById('reAddInventoryBuilding');
    if (!list) return;
    if (addButton) addButton.disabled = !inlineInventoryLoaded;
    list.innerHTML = inlineInventoryBuildings.map((building, index) => {
      const typeRows = INVENTORY_FLAT_TYPES.map((flatType) => {
        const counts = (building.flat_types || {})[flatType] || {};
        const total = Number(counts.total) || 0;
        const booked = Number(counts.booked) || 0;
        const underDiscussion = Number(counts.underDiscussion) || 0;
        const available = Math.max(0, total - booked - underDiscussion);
        return `
          <tr data-flat-type="${escapeHtml(flatType)}">
            <th scope="row">${escapeHtml(flatType)}</th>
            <td><input type="number" min="0" max="2147483647" step="1" required value="${total}" data-inline-status="total" aria-label="${escapeHtml(flatType)} total flats"></td>
            <td><output data-inline-available>${available}</output></td>
            <td><input type="number" min="0" max="2147483647" step="1" required value="${booked}" data-inline-status="booked" aria-label="${escapeHtml(flatType)} booked flats"></td>
          </tr>
        `;
      }).join('');
      const lastUpdated = building.last_updated
        ? `Last updated ${escapeHtml(String(building.last_updated).slice(0, 10))}`
        : 'Last updated when saved';
      return `
        <article class="inline-inventory-building" data-inline-inventory-index="${index}">
          <div class="inline-inventory-building-header">
            <div class="form-group">
              <label class="form-label">Building / tower name
                <input class="form-control" type="text" maxlength="150" required data-inline-building-name value="${escapeHtml(building.building_name || '')}" placeholder="e.g. Tower A">
              </label>
              <small class="inline-inventory-last-updated">${lastUpdated}</small>
            </div>
            <button type="button" class="btn-danger" data-inline-inventory-remove="${index}">Remove building</button>
          </div>
          <div class="table-responsive">
            <table class="data-table inventory-count-table inline-inventory-count-table">
              <thead><tr><th>Flat type</th><th>Total</th><th>Available</th><th>Booked</th></tr></thead>
              <tbody>${typeRows}</tbody>
            </table>
          </div>
          <div class="inventory-count-summary" data-inline-inventory-summary></div>
        </article>
      `;
    }).join('');
    list.querySelectorAll('.inline-inventory-building').forEach(updateInlineInventorySummary);
  }

  function updateInlineInventorySummary(building) {
    const inventory = inlineInventoryBuildings[Number(building.getAttribute('data-inline-inventory-index'))] || {};
    const totals = { total: 0, available: 0, booked: 0 };
    building.querySelectorAll('tbody tr[data-flat-type]').forEach((row) => {
      const countFor = (status) => {
        const input = row.querySelector(`[data-inline-status="${status}"]`);
        return input && input.value !== '' ? Number(input.value) : 0;
      };
      const total = countFor('total');
      const booked = countFor('booked');
      const savedTypeCounts = ((inventory.flat_types || {})[row.getAttribute('data-flat-type')] || {});
      const underDiscussion = Number(savedTypeCounts.underDiscussion) || 0;
      const available = total - booked - underDiscussion;
      const totalInput = row.querySelector('[data-inline-status="total"]');
      if (totalInput) {
        totalInput.setCustomValidity(available < 0
          ? 'Booked and previously allocated flats cannot exceed this flat-type total.'
          : '');
      }
      const availableOutput = row.querySelector('[data-inline-available]');
      if (availableOutput) availableOutput.textContent = String(Math.max(0, available));
      totals.total += total;
      totals.available += Math.max(0, available);
      totals.booked += booked;
    });
    const summary = building.querySelector('[data-inline-inventory-summary]');
    if (summary) {
      summary.textContent = `Total: ${totals.total} · Available: ${totals.available} · Booked: ${totals.booked}`;
    }
  }

  async function loadInlineBuildingInventory(propertyId) {
    resetInlineInventoryEditor(false);
    const version = inlineInventoryRequestVersion;
    try {
      const response = await adminFetch('/api/admin/property-inventory?property_id=' + encodeURIComponent(propertyId));
      const data = await requireSuccessfulResponse(response);
      if (version !== inlineInventoryRequestVersion) return;
      inlineInventoryBuildings = (data.buildings || []).map((building) => ({
        id: building.id,
        building_name: building.building_name,
        flat_types: building.flat_types || {},
        last_updated: building.last_updated || ''
      }));
      inlineInventoryLoaded = true;
      const status = document.getElementById('reInlineInventoryStatus');
      if (status) status.textContent = inlineInventoryBuildings.length
        ? 'Edit existing building counts or add another building.'
        : 'No building inventory added yet.';
      renderInlineInventoryBuildings();
    } catch (error) {
      if (version !== inlineInventoryRequestVersion) return;
      const status = document.getElementById('reInlineInventoryStatus');
      if (status) status.textContent = 'Saved inventory could not be loaded. Existing counts will not be changed from this form.';
      renderInlineInventoryBuildings();
      showToast(error.message || 'Could not load building inventory.');
    }
  }

  function collectInlineInventoryChanges() {
    if (!inlineInventoryLoaded) {
      throw new Error('Building inventory is still loading. Please wait and try again.');
    }
    const names = new Set();
    const buildings = [];
    const articles = document.querySelectorAll('#reInlineInventoryList .inline-inventory-building');
    for (const article of articles) {
      const index = Number(article.getAttribute('data-inline-inventory-index'));
      const building = inlineInventoryBuildings[index];
      const nameInput = article.querySelector('[data-inline-building-name]');
      const buildingName = nameInput ? nameInput.value.trim() : '';
      if (!buildingName || buildingName.length > 150) {
        if (nameInput) nameInput.focus();
        throw new Error('Enter a building name of 1 to 150 characters.');
      }
      const normalizedName = buildingName.toLowerCase();
      if (names.has(normalizedName)) {
        if (nameInput) nameInput.focus();
        throw new Error(`The building name "${buildingName}" is duplicated in this form.`);
      }
      names.add(normalizedName);

      const flatTypes = {};
      let totalFlats = 0;
      for (const row of article.querySelectorAll('tbody tr[data-flat-type]')) {
        const savedCounts = (building.flat_types || {})[row.getAttribute('data-flat-type')] || {};
        const counts = {
          total: 0,
          booked: 0,
          underDiscussion: Number(savedCounts.underDiscussion) || 0
        };
        for (const input of row.querySelectorAll('[data-inline-status]')) {
          const value = input.value === '' ? 0 : Number(input.value);
          if (!input.validity.valid || !Number.isSafeInteger(value) || value < 0 || value > 2147483647) {
            input.focus();
            throw new Error('Flat counts must be non-negative whole numbers within the supported range.');
          }
          counts[input.getAttribute('data-inline-status')] = value;
        }
        const available = counts.total - counts.booked - counts.underDiscussion;
        if (available < 0) {
          row.querySelector('[data-inline-status="total"]').focus();
          throw new Error('Booked and previously allocated flats cannot exceed each flat-type total.');
        }
        flatTypes[row.getAttribute('data-flat-type')] = {
          total: counts.total,
          available,
          booked: counts.booked,
          underDiscussion: counts.underDiscussion
        };
        totalFlats += counts.total;
      }
      if (totalFlats > 2147483647) {
        throw new Error('A building total cannot exceed the supported inventory limit.');
      }
      buildings.push(Object.assign(building, {
        building_name: buildingName,
        flat_types: flatTypes,
        total_flats: totalFlats
      }));
    }
    return { buildings, deletedIds: inlineInventoryDeletedIds.slice() };
  }

  async function saveInlineInventoryChanges(propertyId, changes) {
    for (const building of changes.buildings) {
      const response = await adminFetch('/api/admin/property-inventory', {
        method: 'POST',
        body: JSON.stringify({
          action: 'save',
          id: building.id || undefined,
          property_id: propertyId,
          building_name: building.building_name,
          flat_types: building.flat_types,
          total_flats: building.total_flats
        })
      });
      const data = await requireSuccessfulResponse(response);
      building.id = data.building.id;
      building.last_updated = data.building.last_updated;
    }
    for (const buildingId of changes.deletedIds) {
      const response = await adminFetch('/api/admin/property-inventory', {
        method: 'POST',
        body: JSON.stringify({ action: 'delete', id: buildingId, property_id: propertyId })
      });
      await requireSuccessfulResponse(response);
      inlineInventoryDeletedIds = inlineInventoryDeletedIds.filter((id) => id !== buildingId);
    }
    inlineInventoryDeletedIds = [];
    const status = document.getElementById('reInlineInventoryStatus');
    if (status) status.textContent = 'Building availability saved with this property.';
    renderInlineInventoryBuildings();
  }

  function updateInventoryCountSummary() {
    const totals = { total: 0, available: 0, booked: 0, underDiscussion: 0 };
    document.querySelectorAll('#buildingInventoryForm tbody tr[data-flat-type]').forEach((row) => {
      const countFor = (status) => {
        const input = row.querySelector(`input[data-inventory-status="${status}"]`);
        return input && input.value !== '' ? Number(input.value) : 0;
      };
      const flatTotal = countFor('total');
      const booked = countFor('booked');
      const underDiscussion = countFor('underDiscussion');
      const available = flatTotal - booked - underDiscussion;
      const totalInput = row.querySelector('input[data-inventory-status="total"]');
      if (totalInput) {
        totalInput.setCustomValidity(available < 0 ? 'Booked and under-discussion flats cannot exceed this flat-type total.' : '');
      }
      const availableOutput = row.querySelector('[data-inventory-available]');
      if (availableOutput) availableOutput.textContent = String(Math.max(0, available));
      totals.total += flatTotal;
      totals.available += Math.max(0, available);
      totals.booked += booked;
      totals.underDiscussion += underDiscussion;
    });
    const summary = document.getElementById('inventoryCountSummary');
    if (summary) {
      summary.textContent = `Total: ${totals.total} · Available: ${totals.available} · Booked: ${totals.booked} · Under discussion: ${totals.underDiscussion}`;
    }
  }

  function resetInventoryForm() {
    const form = document.getElementById('buildingInventoryForm');
    if (form) form.reset();
    document.getElementById('inventoryBuildingId').value = '';
    document.getElementById('inventoryFormHeading').textContent = 'Add a building';
    updateInventoryCountSummary();
  }

  async function openBuildingInventory(propertyId) {
    const property = state.items.find((item) => item.id === propertyId && item.page === 'real-estate');
    if (!property) {
      showToast('This Real Estate listing is not available in the admin list.');
      return;
    }
    inventoryPropertyId = propertyId;
    const version = ++inventoryRequestVersion;
    inventoryBuildings = [];
    inventoryHistory = [];
    resetInventoryForm();
    document.getElementById('buildingInventoryTitle').textContent = 'Building Inventory';
    document.getElementById('buildingInventoryProperty').textContent =
      `Project: ${(property.details && property.details.projectName) || property.title}`;
    document.getElementById('buildingInventoryList').textContent = 'Loading buildings…';
    document.getElementById('buildingInventoryHistory').textContent = 'Loading history…';
    document.getElementById('buildingInventoryModal').classList.add('open');
    try {
      const response = await adminFetch('/api/admin/property-inventory?property_id=' + encodeURIComponent(propertyId));
      const data = await requireSuccessfulResponse(response);
      if (version !== inventoryRequestVersion) return;
      inventoryBuildings = data.buildings || [];
      inventoryHistory = data.history || [];
      renderBuildingInventory();
    } catch (error) {
      if (version !== inventoryRequestVersion) return;
      document.getElementById('buildingInventoryList').textContent = error.message || 'Could not load building inventory.';
      document.getElementById('buildingInventoryHistory').textContent = 'History could not be loaded.';
      showToast(error.message || 'Could not load building inventory.');
    }
  }

  function renderBuildingInventory() {
    const list = document.getElementById('buildingInventoryList');
    const historyList = document.getElementById('buildingInventoryHistory');
    if (list) {
      list.innerHTML = inventoryBuildings.length ? inventoryBuildings.map((building) => `
        <article class="inventory-admin-building">
          <div><strong>${escapeHtml(building.building_name)}</strong>
            <small>${building.total_flats} flats · ${building.available_flats} available · ${building.booked_flats} booked · ${building.under_discussion_flats} under discussion</small>
            <small>Updated ${escapeHtml(String(building.last_updated || '').slice(0, 10))}</small>
          </div>
          <div class="action-btns">
            <button type="button" class="btn-action edit" data-inventory-edit="${escapeHtml(building.id)}">Edit</button>
            <button type="button" class="btn-action delete" data-inventory-delete="${escapeHtml(building.id)}">Delete</button>
          </div>
        </article>
      `).join('') : '<p class="form-help">No buildings have been added to this project.</p>';
    }
    if (historyList) {
      historyList.innerHTML = inventoryHistory.length ? inventoryHistory.map((entry) => `
        <div class="inventory-history-entry">
          <strong>${escapeHtml(entry.action)}</strong> · ${escapeHtml(entry.snapshot.building_name || 'Building')} ·
          ${entry.snapshot.total_flats} total (${entry.snapshot.available_flats} available, ${entry.snapshot.booked_flats} booked, ${entry.snapshot.under_discussion_flats} under discussion)<br>
          ${escapeHtml(String(entry.created_at || '').replace('T', ' ').slice(0, 16))} · ${escapeHtml(entry.changed_by || 'Admin')}
        </div>
      `).join('') : '<p class="form-help">Inventory changes will appear here.</p>';
    }
  }

  function editBuildingInventory(buildingId) {
    const building = inventoryBuildings.find((entry) => entry.id === buildingId);
    if (!building) return;
    resetInventoryForm();
    document.getElementById('inventoryBuildingId').value = building.id;
    document.getElementById('inventoryBuildingName').value = building.building_name;
    document.getElementById('inventoryFormHeading').textContent = 'Edit building';
    document.querySelectorAll('#buildingInventoryForm tbody tr[data-flat-type]').forEach((row) => {
      const counts = (building.flat_types || {})[row.getAttribute('data-flat-type')] || {};
      row.querySelectorAll('input[data-inventory-status]').forEach((input) => {
        input.value = counts[input.getAttribute('data-inventory-status')] || 0;
      });
    });
    updateInventoryCountSummary();
  }

  async function refreshBuildingInventory() {
    const response = await adminFetch('/api/admin/property-inventory?property_id=' + encodeURIComponent(inventoryPropertyId));
    const data = await requireSuccessfulResponse(response);
    inventoryBuildings = data.buildings || [];
    inventoryHistory = data.history || [];
    renderBuildingInventory();
  }

  async function saveBuildingInventory(event) {
    event.preventDefault();
    const form = event.currentTarget;
    if (!form.reportValidity()) return;
    const flatTypes = {};
    let total = 0;
    for (const row of form.querySelectorAll('tbody tr[data-flat-type]')) {
      const counts = { available: 0, total: 0, booked: 0, underDiscussion: 0 };
      for (const input of row.querySelectorAll('input[data-inventory-status]')) {
        const value = input.value === '' ? 0 : Number(input.value);
        if (!input.validity.valid || !Number.isSafeInteger(value) || value < 0 || value > 2147483647) {
          showToast('Flat counts must be non-negative whole numbers within the supported range.');
          input.focus();
          return;
        }
        counts[input.getAttribute('data-inventory-status')] = value;
      }
      counts.available = counts.total - counts.booked - counts.underDiscussion;
      if (counts.available < 0) {
        showToast('Booked and under-discussion flats cannot exceed each flat-type total.');
        return;
      }
      total += counts.total;
      flatTypes[row.getAttribute('data-flat-type')] = counts;
    }
    if (total > 2147483647) {
      showToast('Total flats exceed the supported inventory limit.');
      return;
    }
    try {
      const response = await adminFetch('/api/admin/property-inventory', {
        method: 'POST',
        body: JSON.stringify({
          action: 'save',
          id: document.getElementById('inventoryBuildingId').value || undefined,
          property_id: inventoryPropertyId,
          building_name: document.getElementById('inventoryBuildingName').value.trim(),
          flat_types: flatTypes,
          total_flats: total
        })
      });
      await requireSuccessfulResponse(response);
      await refreshBuildingInventory();
      resetInventoryForm();
      showToast('Building inventory saved and published.');
    } catch (error) {
      showToast(error.message || 'Could not save building inventory.');
    }
  }

  async function deleteBuildingInventory(buildingId) {
    const building = inventoryBuildings.find((entry) => entry.id === buildingId);
    if (!building || !confirm(`Delete inventory for "${building.building_name}"? The deletion will be recorded in history.`)) return;
    try {
      const response = await adminFetch('/api/admin/property-inventory', {
        method: 'POST',
        body: JSON.stringify({ action: 'delete', id: buildingId, property_id: inventoryPropertyId })
      });
      await requireSuccessfulResponse(response);
      await refreshBuildingInventory();
      resetInventoryForm();
      showToast('Building inventory deleted.');
    } catch (error) {
      showToast(error.message || 'Could not delete building inventory.');
    }
  }

  function val(id) {
    const el = document.getElementById(id);
    return el ? String(el.value || '').trim() : '';
  }

  function setVal(id, value) {
    const el = document.getElementById(id);
    if (el) el.value = value || '';
  }

  function toggleReListingForm(page) {
    const re = document.getElementById('reListingBlock');
    const generic = document.getElementById('genericItemFields');
    const extra = document.getElementById('genericItemExtra');
    const modalBox = document.querySelector('#itemModal .modal-box');
    const isRe = page === 'real-estate';
    if (re) re.hidden = !isRe;
    if (generic) generic.hidden = isRe;
    if (extra) extra.hidden = isRe;
    if (modalBox) modalBox.classList.toggle('wide-listing', isRe);
  }

  function configureItemPageForm(page) {
    const finance = page === 'finance';
    const pageSelect = document.getElementById('itemPageSelect');
    const scopeHint = document.getElementById('itemPageScopeHint');
    if (pageSelect) pageSelect.disabled = finance;
    if (scopeHint) scopeHint.hidden = !finance;

    const labels = finance
      ? {
          type: 'Finance scheme type',
          badge: 'Finance highlight',
          title: 'Finance scheme / update title *',
          subtitle: 'Rate / key summary',
          description: 'Finance details and customer benefits',
          specs: 'Rates, eligibility, fees, or loan terms'
        }
      : {
          type: 'Category / Type Tag',
          badge: 'Badge Highlight',
          title: 'Property / item title *',
          subtitle: 'Subtitle / Key Tagline',
          description: 'Detailed Description',
          specs: 'Key Specifications (Bullet points or pipe-separated)'
        };
    document.getElementById('itemTypeLabel').textContent = labels.type;
    document.getElementById('itemBadgeLabel').textContent = labels.badge;
    document.getElementById('itemTitleLabel').textContent = labels.title;
    document.getElementById('itemSubtitleLabel').textContent = labels.subtitle;
    document.getElementById('itemDescLabel').textContent = labels.description;
    document.getElementById('itemSpecsLabel').textContent = labels.specs;
    document.getElementById('itemTitleInput').placeholder = finance
      ? 'e.g. Home Loan Special Rate'
      : 'e.g. 3 BHK Premium Apartment, Baner';
    document.getElementById('itemSubtitleInput').placeholder = finance
      ? 'e.g. Competitive rates with flexible tenure'
      : 'e.g. Fixed ROI for up to 30 years';
    document.getElementById('itemDescInput').placeholder = finance
      ? 'Describe the finance offer, eligibility, and customer benefits...'
      : 'Provide full details, client benefits, or property overview...';
    document.getElementById('itemSpecsInput').placeholder = finance
      ? 'e.g. Interest rate: 8.5% | Tenure: Up to 30 years | Processing fee: 0.5%'
      : 'e.g. Max Loan: ₹15 Cr | LTV: Up to 80%';
    const locationGroup = document.getElementById('itemLocationGroup');
    if (locationGroup) locationGroup.hidden = finance;
  }

  function selectedAmenities() {
    return Array.from(document.querySelectorAll('#reAmenityGrid input[type="checkbox"]:checked'))
      .map(cb => cb.value);
  }

  function setAmenities(list) {
    const wanted = new Set(Array.isArray(list) ? list : []);
    document.querySelectorAll('#reAmenityGrid input[type="checkbox"]').forEach(cb => {
      cb.checked = wanted.has(cb.value);
    });
  }

  let rePreviewCoords = null;

  function listingLocationQuery() {
    const maps = val('reMaps');
    if (maps) return maps;
    return listingAddressQuery();
  }

  function listingAddressQuery() {
    const specific = [
      val('reProject'),
      val('reAddress'),
      val('reLocality'),
      val('reLandmark'),
      val('rePincode')
    ].filter(Boolean).join(', ');
    if (!specific) return '';
    return [specific, val('reCity') || 'Pune', val('reState') || 'Maharashtra'].filter(Boolean).join(', ');
  }

  function showLocationPreview(coords, label) {
    const wrap = document.getElementById('reMapPreviewWrap');
    const frame = document.getElementById('reMapPreview');
    const text = document.getElementById('reMapPreviewLabel');
    if (!wrap || !frame || !coords) return;
    wrap.hidden = false;
    frame.src = 'https://maps.google.com/maps?q=' + coords.lat + ',' + coords.lng + '&z=16&hl=en&output=embed';
    if (text) text.textContent = (label || 'This area') + ' will show on Live Availability.';
  }

  async function previewListingLocation() {
    const snapshot = listingLocationQuery();
    const queries = [snapshot, listingAddressQuery()].filter((query, index, list) => query && list.indexOf(query) === index);
    const wrap = document.getElementById('reMapPreviewWrap');
    if (!queries.length || (!val('reMaps') && !val('reLocality') && !val('reAddress') && !val('reProject') && !val('rePincode'))) {
      rePreviewCoords = null;
      if (wrap) wrap.hidden = true;
      return null;
    }
    for (const query of queries) {
      try {
        const resp = await fetch('/api/geocode?q=' + encodeURIComponent(query));
        const json = await resp.json().catch(() => ({}));
        if (resp.ok && json.success && json.lat && json.lng && snapshot === listingLocationQuery()) {
          rePreviewCoords = { lat: json.lat, lng: json.lng };
          showLocationPreview(rePreviewCoords, val('reLocality') || val('reAddress') || query);
          return rePreviewCoords;
        }
      } catch (err) {
        console.error('Could not preview the listing location.', err);
      }
    }
    return null;
  }

  function bindLocationPreview() {
    if (bindLocationPreview._done) return;
    bindLocationPreview._done = true;
    const btn = document.getElementById('reLocateBtn');
    if (btn) {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        const found = await previewListingLocation();
        btn.disabled = false;
        showToast(found ? 'This area will appear on Live Availability.' : 'Could not locate that area. Add a Maps link or a clearer locality.');
      });
    }
    ['reMaps', 'reLocality', 'reAddress', 'reCity', 'rePincode', 'reLandmark', 'reProject'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('input', () => {
          rePreviewCoords = null;
          const wrap = document.getElementById('reMapPreviewWrap');
          if (wrap) wrap.hidden = true;
        });
        el.addEventListener('blur', () => { previewListingLocation(); });
      }
    });
  }

  function collectReDetails() {
    const gallery = val('reGallery').split(/\n+/).map(s => s.trim()).filter(Boolean);
    const availableFlats = val('reAvailableFlats');
    return {
      whyBuy: val('reWhyBuy'),
      nearbyFacilities: val('reNearby'),
      specialFeatures: val('reFeatures'),
      facing: val('reFacing'),
      investmentPotential: val('reInvestment'),
      investmentScore: val('reInvestmentScore'),
      propertyType: val('rePropertyType') || 'Apartment / Flat',
      purpose: val('rePurpose') || 'Buy',
      projectName: val('reProject'),
      availableFlats: availableFlats === '' ? null : Number(availableFlats),
      address: val('reAddress'),
      locality: val('reLocality'),
      city: val('reCity') || 'Pune',
      state: val('reState') || 'Maharashtra',
      pincode: val('rePincode'),
      maps: val('reMaps'),
      landmark: val('reLandmark'),
      carpetArea: val('reCarpet'),
      builtUpArea: val('reBuiltup'),
      plotArea: val('rePlot'),
      bhk: val('reBhk'),
      floorNumber: val('reFloor'),
      propertyAge: val('reAge'),
      furnishing: val('reFurnishing') || 'Unfurnished',
      price: val('rePrice'),
      priceNote: val('rePriceNote'),
      amenities: selectedAmenities(),
      coverImage: val('reCover'),
      gallery: gallery,
      video: val('reVideo'),
      virtualTour: val('reVirtual'),
      floorPlan: val('reFloorPlan')
    };
  }

  function fillReDetails(details) {
    const d = details || {};
    setVal('reWhyBuy', d.whyBuy);
    setVal('reNearby', d.nearbyFacilities);
    setVal('reFeatures', d.specialFeatures);
    setVal('reFacing', d.facing);
    setVal('reInvestment', d.investmentPotential);
    setVal('reInvestmentScore', d.investmentScore == null ? '' : String(d.investmentScore));
    setVal('rePropertyType', d.propertyType || 'Apartment / Flat');
    setVal('rePurpose', d.purpose || 'Buy');
    setVal('reProject', d.projectName);
    setVal('reAvailableFlats', d.availableFlats == null ? '' : String(d.availableFlats));
    setVal('reAddress', d.address);
    setVal('reLocality', d.locality);
    setVal('reCity', d.city || 'Pune');
    setVal('reState', d.state || 'Maharashtra');
    setVal('rePincode', d.pincode);
    setVal('reMaps', d.maps);
    setVal('reLandmark', d.landmark);
    setVal('reCarpet', d.carpetArea);
    setVal('reBuiltup', d.builtUpArea);
    setVal('rePlot', d.plotArea);
    setVal('reBhk', d.bhk);
    setVal('reFloor', d.floorNumber);
    setVal('reAge', d.propertyAge);
    setVal('reFurnishing', d.furnishing || 'Unfurnished');
    setVal('rePrice', d.price);
    setVal('rePriceNote', d.priceNote);
    setVal('reCover', d.coverImage);
    setVal('reGallery', Array.isArray(d.gallery) ? d.gallery.join('\n') : (d.gallery || ''));
    setVal('reVideo', d.video);
    setVal('reVirtual', d.virtualTour);
    setVal('reFloorPlan', d.floorPlan);
    setVal('itemBadgeInputRe', d.badge || '');
    setAmenities(d.amenities);
    if (d.locationCoordinatesSource === 'admin' && d.lat && d.lng) {
      rePreviewCoords = { lat: Number(d.lat), lng: Number(d.lng) };
      showLocationPreview(rePreviewCoords, [d.locality, d.address, d.city].filter(Boolean).join(', '));
    } else {
      rePreviewCoords = null;
      previewListingLocation();
    }
  }

  function applyAiListing(data) {
    const d = data || {};
    const keepAvailableFlats = val('reAvailableFlats');
    const keepCover = val('reCover');
    const keepGallery = val('reGallery');
    const keepVideo = val('reVideo');
    const keepVirtual = val('reVirtual');
    const keepFloor = val('reFloorPlan');
    fillReDetails(d);
    if (keepAvailableFlats) setVal('reAvailableFlats', keepAvailableFlats);
    if (keepCover) setVal('reCover', keepCover);
    if (keepGallery) setVal('reGallery', keepGallery);
    if (keepVideo) setVal('reVideo', keepVideo);
    if (keepVirtual) setVal('reVirtual', keepVirtual);
    if (keepFloor) setVal('reFloorPlan', keepFloor);
    if (d.title) setVal('itemTitleInput', d.title);
    if (d.subtitle) setVal('itemSubtitleInput', d.subtitle);
    if (d.propertyType) setVal('itemTypeInput', d.propertyType);
    if (d.badge) {
      setVal('itemBadgeInput', d.badge);
      setVal('itemBadgeInputRe', d.badge);
    }
  }

  function setAiStatus(text, tone) {
    const el = document.getElementById('reAiStatus');
    if (!el) return;
    el.textContent = text || '';
    el.className = 'ai-assist-status' + (tone ? ' is-' + tone : '');
  }

  async function fillListingWithAi() {
    const btn = document.getElementById('reAiFillBtn');
    const notes = val('reAiNotes') || [
      val('itemTitleInput'),
      val('reLocality'),
      val('reBhk'),
      val('rePrice'),
      val('rePropertyType')
    ].filter(Boolean).join(', ');
    if (!notes) {
      setAiStatus('Add a one-line description or pick a suggestion first.', 'error');
      return;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Filling…';
    }
    setAiStatus('Building the listing from your notes…', 'processing');
    try {
      const resp = await adminFetch('/api/admin/listing-recommend', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          notes,
          fields: Object.assign(collectReDetails(), {
            title: val('itemTitleInput'),
            subtitle: val('itemSubtitleInput')
          })
        })
      });
      const json = await resp.json().catch(() => ({}));
      if (!json.success || !json.listing) {
        throw new Error(json.message || 'AI could not fill this listing.');
      }
      applyAiListing(json.listing);
      setAiStatus('Filled. Review the fields, add photos, then save.', 'success');
      showToast('AI recommendation filled the property listing.');
    } catch (err) {
      setAiStatus(err.message || 'Could not fill the listing.', 'error');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Fill with AI Recommendation';
      }
    }
  }

  function composeReLocation(details) {
    return [details.locality, details.city, details.landmark].filter(Boolean).join(', ')
      || details.address
      || details.maps
      || '';
  }

  function composeReSpecs(details) {
    return [
      details.bhk,
      details.carpetArea ? ('Carpet: ' + details.carpetArea) : '',
      details.builtUpArea ? ('Built-up: ' + details.builtUpArea) : '',
      details.plotArea ? ('Plot: ' + details.plotArea) : '',
      details.floorNumber ? ('Floor: ' + details.floorNumber) : '',
      details.furnishing,
      details.price
    ].filter(Boolean).join(' | ');
  }

  async function uploadListingFile(file) {
    const data = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('Could not read file'));
      reader.readAsDataURL(file);
    });
    const resp = await adminFetch('/api/admin/upload', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename: file.name, data })
    });
    const json = await resp.json().catch(() => ({}));
    if (!json.success || !json.path) {
      throw new Error(json.message || 'Upload failed');
    }
    return json.path;
  }

  function bindListingUploads() {
    if (bindListingUploads._done) return;
    bindListingUploads._done = true;
    const cover = document.getElementById('reCoverFile');
    const gallery = document.getElementById('reGalleryFile');
    const video = document.getElementById('reVideoFile');
    const floor = document.getElementById('reFloorPlanFile');
    if (cover) {
      cover.addEventListener('change', async () => {
        if (!cover.files || !cover.files[0]) return;
        try {
          setVal('reCover', await uploadListingFile(cover.files[0]));
          showToast('Cover image uploaded.');
        } catch (err) {
          showToast(err.message || 'Cover upload failed.');
        }
      });
    }
    if (gallery) {
      gallery.addEventListener('change', async () => {
        if (!gallery.files || !gallery.files.length) return;
        try {
          const paths = [];
          for (let i = 0; i < gallery.files.length; i++) {
            paths.push(await uploadListingFile(gallery.files[i]));
          }
          const current = val('reGallery');
          setVal('reGallery', [current, paths.join('\n')].filter(Boolean).join('\n'));
          showToast('Property images uploaded.');
        } catch (err) {
          showToast(err.message || 'Image upload failed.');
        }
      });
    }
    if (video) {
      video.addEventListener('change', async () => {
        if (!video.files || !video.files[0]) return;
        try {
          setVal('reVideo', await uploadListingFile(video.files[0]));
          showToast('Video uploaded.');
        } catch (err) {
          showToast(err.message || 'Video upload failed.');
        }
      });
    }
    if (floor) {
      floor.addEventListener('change', async () => {
        if (!floor.files || !floor.files[0]) return;
        try {
          setVal('reFloorPlan', await uploadListingFile(floor.files[0]));
          showToast('Floor plan uploaded.');
        } catch (err) {
          showToast(err.message || 'Floor plan upload failed.');
        }
      });
    }
    const aiBtn = document.getElementById('reAiFillBtn');
    if (aiBtn) aiBtn.addEventListener('click', fillListingWithAi);
    document.querySelectorAll('.ai-chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        const notesEl = document.getElementById('reAiNotes');
        if (notesEl) notesEl.value = chip.getAttribute('data-ai-chip') || chip.textContent;
        fillListingWithAi();
      });
    });
  }

  // ── Add/Edit Item Modal Handling ──
  function openAddItemModal(defaultPage = 'finance') {
    const modal = document.getElementById('itemModal');
    const form = document.getElementById('itemForm');
    if (!modal || !form) return;

    form.reset();
    document.getElementById('itemModalTitle').textContent = defaultPage === 'real-estate'
      ? 'Add Live Availability'
      : defaultPage === 'finance'
        ? 'Add Finance Scheme'
        : `Add New ${formatPageName(defaultPage)} Live Item`;
    document.getElementById('itemEditId').value = '';
    document.getElementById('itemPageSelect').value = defaultPage;
    configureItemPageForm(defaultPage);
    document.getElementById('itemVisibility').checked = true;
    fillReDetails({ city: 'Pune', state: 'Maharashtra', propertyType: 'Apartment / Flat', purpose: 'Buy', furnishing: 'Unfurnished' });
    setAmenities([]);
    setAiStatus('');

    updateFormPresets(defaultPage);
    toggleReListingForm(defaultPage);
    bindListingUploads();
    bindLocationPreview();
    const deleteBtn = document.getElementById('itemDeleteBtn');
    if (deleteBtn) deleteBtn.style.display = 'none';
    modal.classList.add('open');
  }

  function onItemPageChange() {
    const page = document.getElementById('itemPageSelect').value;
    configureItemPageForm(page);
    toggleReListingForm(page);
    const editId = document.getElementById('itemEditId').value;
    if (!editId) {
      updateFormPresets(page);
    }
  }

  function openEditItemModal(itemId) {
    const item = state.items.find(i => i.id === itemId);
    if (!item) return;

    const modal = document.getElementById('itemModal');
    if (!modal) return;

    document.getElementById('itemModalTitle').textContent = item.page === 'real-estate'
      ? 'Edit Live Availability'
      : item.page === 'finance'
        ? 'Edit Finance Scheme'
        : `Edit ${formatPageName(item.page)} Item`;
    document.getElementById('itemEditId').value = item.id;
    document.getElementById('itemPageSelect').value = item.page;
    configureItemPageForm(item.page);
    document.getElementById('itemTypeInput').value = item.type || '';
    document.getElementById('itemTitleInput').value = item.title || '';
    document.getElementById('itemSubtitleInput').value = item.subtitle || '';
    const locInput = document.getElementById('itemLocationInput');
    if (locInput) locInput.value = item.location || '';
    document.getElementById('itemBadgeInput').value = item.badge || '';
    document.getElementById('itemDescInput').value = item.description || '';
    document.getElementById('itemSpecsInput').value = item.specs || '';
    document.getElementById('itemImageInput').value = item.imageUrl || '';
    document.getElementById('itemVisibility').checked = item.visible !== false;
    const details = Object.assign({}, item.details || {}, { badge: (item.details && item.details.badge) || item.badge || '' });
    if (!details.coverImage) details.coverImage = item.imageUrl || '';
    if (!details.whyBuy) details.whyBuy = item.description || '';
    if (!details.price && item.specs) details.price = item.specs;
    fillReDetails(details);
    toggleReListingForm(item.page);
    bindListingUploads();
    bindLocationPreview();

    const deleteBtn = document.getElementById('itemDeleteBtn');
    if (deleteBtn) deleteBtn.style.display = 'inline-flex';
    modal.classList.add('open');
  }

  function updateFormPresets(page) {
    const typeInput = document.getElementById('itemTypeInput');
    const badgeInput = document.getElementById('itemBadgeInput');
    const imgInput = document.getElementById('itemImageInput');
    const locInput = document.getElementById('itemLocationInput');
    if (locInput) {
      locInput.placeholder = page === 'real-estate'
        ? 'e.g. Hinjewadi Phase 1, Pune'
        : 'e.g. Pune, Maharashtra';
    }

    if (page === 'finance') {
      typeInput.value = 'Loan Scheme';
      badgeInput.value = 'Special 2026 Rate';
      imgInput.value = 'images/fin1.png';
    } else if (page === 'real-estate') {
      typeInput.value = 'Apartment / Flat';
      badgeInput.value = 'Prime Pune Locality';
      imgInput.value = 'images/real%20estate.jpeg';
      if (!val('reCover')) setVal('reCover', 'images/real%20estate.jpeg');
      if (!val('reCity')) setVal('reCity', 'Pune');
      if (!val('reState')) setVal('reState', 'Maharashtra');
    } else if (page === 'architecture') {
      typeInput.value = 'Architectural Concept';
      badgeInput.value = 'Featured Project';
      imgInput.value = 'images/architecture.png';
    } else if (page === 'interior-design') {
      typeInput.value = 'Interior Package';
      badgeInput.value = 'New Collection';
      imgInput.value = 'images/intd%201.png';
    } else if (page === 'home') {
      typeInput.value = 'Executive Highlight';
      badgeInput.value = 'Signature Advisory';
      imgInput.value = 'images/real%20estate.jpeg';
    }
  }

  async function handleSaveItem(e) {
    e.preventDefault();
    const editId = document.getElementById('itemEditId').value;
    const page = document.getElementById('itemPageSelect').value;
    let type = document.getElementById('itemTypeInput').value.trim();
    const title = document.getElementById('itemTitleInput').value.trim();
    const subtitle = document.getElementById('itemSubtitleInput').value.trim();
    let location = (document.getElementById('itemLocationInput') && document.getElementById('itemLocationInput').value.trim()) || '';
    let badge = document.getElementById('itemBadgeInput').value.trim();
    let description = document.getElementById('itemDescInput').value.trim();
    let specs = document.getElementById('itemSpecsInput').value.trim();
    let imageUrl = document.getElementById('itemImageInput').value.trim();
    const visible = document.getElementById('itemVisibility').checked;
    let details = {};
    if (page === 'finance') location = '';

    if (!title) {
      alert('Please enter a title for this item.');
      return;
    }

    if (page === 'real-estate') {
      details = collectReDetails();
      if (!Number.isSafeInteger(details.availableFlats) || details.availableFlats < 0 || details.availableFlats > 2147483647) {
        alert('Enter a whole number of available flats between 0 and 2,147,483,647.');
        document.getElementById('reAvailableFlats').focus();
        return;
      }
      details.badge = val('itemBadgeInputRe') || badge;
      type = details.propertyType;
      badge = details.badge;
      location = composeReLocation(details);
      description = details.whyBuy || description;
      specs = composeReSpecs(details);
      imageUrl = details.coverImage || imageUrl;
      if (!details.whyBuy) {
        alert('Please add why someone should buy this property.');
        return;
      }
      if (!details.price) {
        alert('Please add pricing details.');
        return;
      }
      if (!details.locality && !details.address && !details.maps) {
        alert('Please add the area / locality or a Google Maps location so it appears on Live Availability.');
        return;
      }
    }

    const payload = {
      id: editId || ('item-' + page + '-' + Date.now()),
      page,
      type,
      title,
      subtitle,
      location,
      badge,
      description,
      specs,
      imageUrl,
      details,
      visible,
      updated_at: new Date().toISOString()
    };

    let savedItem;
    try {
      const response = await adminFetch('/api/admin/items', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const result = await requireSuccessfulResponse(response);
      savedItem = result.item || payload;
      const existingIndex = state.items.findIndex(i => i.id === savedItem.id);
      if (existingIndex >= 0) {
        state.items[existingIndex] = { ...state.items[existingIndex], ...savedItem };
      } else {
        state.items.unshift(savedItem);
      }
    } catch (error) {
      showToast(error.message || `Could not save this ${formatPageName(page)} item.`);
      return;
    }

    showToast(page === 'real-estate'
      ? 'Live Availability published to the Real Estate page.'
      : page === 'finance'
        ? 'Finance scheme published to the Finance page.'
        : `Item successfully published to ${formatPageName(page)}!`);
    closeModal('itemModal');
    updateCounters();
    renderCurrentView();
  }

  async function persistItemDeletes(payload, toastMsg) {
    updateCounters();
    renderCurrentView();
    try {
      const response = await adminFetch('/api/admin/items/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      await requireSuccessfulResponse(response);
      showToast(toastMsg);
    } catch (error) {
      showToast(error.message || 'Could not delete the selected website content.');
      await reloadData();
    }
  }

  async function deleteItem(id) {
    const item = state.items.find(i => i.id === id);
    const title = item ? item.title : 'this upload';
    if (!confirm(`Delete "${title}" from the live website? This cannot be undone.`)) return;

    state.items = state.items.filter(i => i.id !== id);
    closeModal('itemModal');
    await persistItemDeletes({ ids: [id] }, 'Upload deleted from the website.');
  }

  function getSelectedItemIds(pageKey) {
    return Array.from(document.querySelectorAll(`.item-check[data-page="${pageKey}"]:checked`))
      .map(cb => cb.getAttribute('data-id'))
      .filter(Boolean);
  }

  async function deleteSelectedItems(pageKey) {
    const ids = getSelectedItemIds(pageKey);
    if (!ids.length) {
      showToast('Select at least one uploaded scheme to delete.');
      return;
    }
    if (!confirm(`Delete ${ids.length} uploaded item(s) from the live website?`)) return;
    state.items = state.items.filter(i => !ids.includes(i.id));
    await persistItemDeletes({ ids }, `${ids.length} upload(s) deleted.`);
  }

  async function deleteAllItemsInSection(pageKey) {
    const count = state.items.filter(i => i.page === pageKey).length;
    if (!count) {
      showToast('There are no uploaded schemes to delete in this section.');
      return;
    }
    const kind = pageKey === 'real-estate' ? 'Live Availability listing(s)' : formatPageName(pageKey) + ' scheme(s)';
    if (!confirm(`Delete all ${count} uploaded ${kind} from the live website?`)) return;
    state.items = state.items.filter(i => i.page !== pageKey);
    await persistItemDeletes({ page: pageKey }, pageKey === 'real-estate' ? 'All Live Availability listings deleted.' : `All ${formatPageName(pageKey)} uploads deleted.`);
  }

  function deleteFromItemModal() {
    const id = document.getElementById('itemEditId').value;
    if (!id) return;
    deleteItem(id);
  }

  // ── CSV Export ──
  function exportToCsv() {
    if (state.submissions.length === 0) {
      alert('No submission data available to export.');
      return;
    }

    const headers = ['Client ID', 'Submission ID', 'Form Type', 'Page', 'Client Name', 'Email', 'Phone', 'Service / Requirement', 'Assigned To', 'Scheduled Date / Time', 'Status', 'Received', 'Internal Notes', 'Customer Message'];
    const csvCell = (value) => {
      let text = String(value == null ? '' : value);
      if (/^[\u0000-\u0020]*[=+\-@]/.test(text)) text = "'" + text;
      return `"${text.replace(/"/g, '""')}"`;
    };
    const rows = state.submissions.map(s => [
      s.user_public_id,
      s.id,
      classifyForm(s),
      s.page,
      s.name,
      s.email,
      s.phone,
      s.service,
      s.assigned_to,
      scheduleDisplay(s),
      s.status || 'New',
      s.created_at,
      s.admin_notes,
      s.message
    ]);

    const csvContent = [headers, ...rows].map(row => row.map(csvCell).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\ufeff' + csvContent], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.setAttribute('href', url);
    link.setAttribute('download', `FinProp_Client_Leads_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function requireSuccessfulResponse(response) {
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      throw new Error(response.ok ? 'The server returned an invalid response.' : `Request failed (${response.status}).`);
    }
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      throw new Error('The server returned an invalid response.');
    }
    if (!response.ok || data.success === false) {
      throw new Error(data.message || `Request failed (${response.status}).`);
    }
    return data;
  }

  // ── Toast Utility ──
  function showToast(msg) {
    const toast = document.getElementById('adminToast');
    const toastMsg = document.getElementById('adminToastMsg');
    if (!toast || !toastMsg) return;
    toastMsg.textContent = msg;
    toast.classList.add('show');
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => toast.classList.remove('show'), 3500);
  }

  function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove('open');
  }

  function formatPageName(key) {
    const map = {
      'finance': 'Finance',
      'real-estate': 'Real Estate',
      'architecture': 'Architecture',
      'interior-design': 'Interior Design',
      'home': 'Main / Home Page'
    };
    return map[key] || key;
  }

  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // ── Public API on window ──
  window.FinPropAdmin = {
    viewSubmission,
    viewClientForm,
    openClientProfile,
    showClientForms,
    copyClientId,
    deleteSubmission,
    deleteSelected,
    deleteAllInSection,
    deleteFromEditModal,
    openEditSubmissionModal,
    handleSaveSubmissionEdit,
    saveStaff,
    editStaff,
    setStaffActive,
    resetStaffForm,
    openAddItemModal,
    openEditItemModal,
    openBuildingInventory,
    editBuildingInventory,
    onItemPageChange,
    deleteItem,
    deleteSelectedItems,
    deleteAllItemsInSection,
    deleteFromItemModal,
    closeModal,
    handleSaveItem,
    fillListingWithAi,
    showToast,
    openMasterLedger() {
      switchTab('all');
    }
  };

  function reminderStatusLabel(sub) {
    if (!sub) return 'No timed booking';
    if (sub.reminder_status && sub.reminder_status.label) return sub.reminder_status.label;
    if (!sub.scheduled_at) return 'No timed booking';
    const pending = [];
    if (!sub.reminder_24h_sent) pending.push('24h');
    if (!sub.reminder_2h_sent) pending.push('2h');
    if (!sub.reminder_due_sent) pending.push('at time');
    return pending.length ? ('Pending: ' + pending.join(', ')) : 'All reminders sent';
  }

  function formSummaryBlock(sub) {
    const msg = (sub.message || '').trim();
    const shortMsg = msg.length > 220 ? msg.slice(0, 217) + '…' : msg;
    return `
      <div class="form-summary">
        <h4>Form summary</h4>
        <ul>
          <li><strong>Client:</strong> ${escapeHtml(sub.name || 'Client')} · ${escapeHtml(sub.user_public_id || '—')}</li>
          <li><strong>Contact:</strong> ${escapeHtml(sub.email || '—')} · ${escapeHtml(sub.phone || '—')}</li>
          <li><strong>Form:</strong> ${escapeHtml(classifyForm(sub))} · ${escapeHtml(sub.service || '—')} from ${escapeHtml(sub.origin_page || sub.page || 'website')}</li>
          <li><strong>Schedule:</strong> ${escapeHtml(scheduleDisplay(sub))}</li>
          <li><strong>Status:</strong> ${escapeHtml(sub.status || 'New')} · ${escapeHtml(reminderStatusLabel(sub))}</li>
          ${shortMsg ? `<li><strong>Message:</strong> ${escapeHtml(shortMsg)}</li>` : ''}
        </ul>
      </div>
    `;
  }

  function setupAdminChat() {
    const fab = document.getElementById('adminChatFab');
    const panel = document.getElementById('adminChatPanel');
    const closeBtn = document.getElementById('adminChatClose');
    const form = document.getElementById('adminChatForm');
    const input = document.getElementById('adminChatInput');
    if (!fab || !panel || !form) return;

    const openChat = () => {
      panel.hidden = false;
      fab.setAttribute('aria-expanded', 'true');
      if (input) input.focus();
    };
    const closeChat = () => {
      panel.hidden = true;
      fab.setAttribute('aria-expanded', 'false');
    };

    fab.addEventListener('click', () => {
      if (panel.hidden) openChat();
      else closeChat();
    });
    if (closeBtn) closeBtn.addEventListener('click', closeChat);

    document.querySelectorAll('.admin-chat-quick button').forEach((btn) => {
      btn.addEventListener('click', () => {
        const preset = btn.getAttribute('data-chat') || '';
        if (preset === 'send mail') {
          if (input) {
            input.value = 'send mail to FP-XXXX: ';
            input.focus();
          }
          return;
        }
        sendAdminChat(preset);
      });
    });

    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const text = (input && input.value || '').trim();
      if (!text) return;
      if (input) input.value = '';
      sendAdminChat(text);
    });

    refreshAdminDesk();
    appendChat('bot', 'I can send mail, open the next client, check reminders, and summarise submitted forms. Type help for the portal guide.');
  }

  function noteChatViewed(sub) {
    if (!sub || !sub.id) return;
    state.chatAfterId = sub.id;
    refreshAdminDesk(sub.id);
  }

  async function refreshAdminDesk(afterId) {
    const id = afterId || state.chatAfterId || '';
    try {
      const resp = await adminFetch('/api/admin/desk' + (id ? ('?after=' + encodeURIComponent(id)) : ''));
      if (!resp.ok) return;
      const data = await resp.json();
      state.desk = data.desk || {};
    } catch (e) {}
  }

  function appendChat(who, text) {
    const log = document.getElementById('adminChatLog');
    if (!log) return;
    const div = document.createElement('div');
    div.className = 'admin-chat-msg ' + (who === 'user' ? 'is-user' : 'is-bot');
    div.innerHTML = escapeHtml(text).replace(/\n/g, '<br>');
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
  }

  async function sendAdminChat(text, options) {
    const opts = options || {};
    if (!opts.silentUser) appendChat('user', text);
    try {
      const resp = await adminFetch('/api/admin/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, after_id: state.chatAfterId || '' })
      });
      const data = await resp.json();
      if (data.desk) state.desk = data.desk;
      appendChat('bot', data.reply || 'Done.');
      (data.actions || []).forEach((action) => {
        if (action.type === 'open_form' && action.id && !opts.silentUser) {
          viewSubmission(action.id);
        }
        if (action.type === 'open_client' && action.id) {
          openClientProfile(action.id);
        }
      });
    } catch (e) {
      appendChat('bot', 'The desk assistant could not reach the server. Make sure the FinProp server is running.');
    }
  }

  // Launch on DOM Ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
