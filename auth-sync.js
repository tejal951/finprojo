/**
 * FinProp Global Authentication & Mailbox Notification System
 * - Syncs user profile & email across all pages
 * - Autofills forms with user credentials
 * - Dispatches on-screen notifications and luxury email pop-ups from finprop.support@gmail.com
 */

(function () {
  'use strict';

  const STORAGE_KEY = 'finprop_auth_user';
  const OFFICIAL_EMAIL = 'finprop.support@gmail.com';

  const FinPropAuth = {
    getUser() {
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        return raw ? JSON.parse(raw) : null;
      } catch (e) {
        return null;
      }
    },

    phoneDigits(value) {
      return String(value || '').replace(/\D/g, '');
    },

    isVerifiedClient(user) {
      if (!user || typeof user !== 'object') return false;
      const name = String(user.name || '').trim();
      const email = String(user.email || '').trim();
      const phoneOk = this.phoneDigits(user.phone).length >= 10;
      if (name.length < 2) return false;
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return false;
      if (!phoneOk) return false;
      if (user.verified === true) return true;
      return user.method === 'otp';
    },

    getVerifiedUser() {
      const user = this.getUser();
      return this.isVerifiedClient(user) ? user : null;
    },

    purgeUnverifiedUser() {
      const user = this.getUser();
      if (user && !this.isVerifiedClient(user)) {
        localStorage.removeItem(STORAGE_KEY);
      }
    },

    setUser(userData) {
      if (!userData) {
        localStorage.removeItem(STORAGE_KEY);
      } else if (!this.isVerifiedClient(userData)) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(userData));
      }
      this.syncUI();
      this.autofillForms();
    },

    logout() {
      localStorage.removeItem(STORAGE_KEY);
      this.syncUI();
      this.showToast('You have been signed out.', 'Info');
      setTimeout(() => {
        if (window.location.pathname.includes('auth.html')) {
          window.location.reload();
        }
      }, 400);
    },

    init() {
      // Background iframe of a live page — keep it quiet
      if (window.self !== window.top) {
        document.documentElement.classList.add('fp-embed-bg');
        this.syncUI();
        this.hookRollNumbers();
        return;
      }

      // Proactively eradicate any legacy mailbox modals or toasts in DOM
      document.querySelectorAll('#fpMailboxModal, .fp-mailbox-modal-bg, .fp-email-toast, [class*="fp-mailbox"]').forEach(el => el.remove());
      sessionStorage.removeItem('finprop_pending_mail');

      this.purgeUnverifiedUser();
      this.hideSignupOverlay();
      this.injectMailboxModal();
      this.hookSignupGates();
      this.hookAuthMessages();
      this.hookRollNumbers();
      this.syncUI();
      this.autofillForms();
      this.hookAllForms();
      this.resumePendingAction();

      // Unified mobile navbar toggle handling
      const navToggle = document.getElementById('navToggle') || document.getElementById('menu-btn') || document.querySelector('.hbg');
      const navLinks = document.getElementById('navLinks') || document.getElementById('header-nav') || document.getElementById('navUl');
      const navBar = document.getElementById('nav') || document.querySelector('.nav, .navbar, .site-header');

      if (navToggle && navLinks) {
        navToggle.addEventListener('click', (e) => {
          e.stopPropagation();
          const open = navLinks.classList.toggle('open');
          if (navBar) navBar.classList.toggle('open', open);
          navToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
        });

        // Close on link click
        navLinks.querySelectorAll('a').forEach(a => {
          a.addEventListener('click', () => {
            navLinks.classList.remove('open');
            if (navBar) navBar.classList.remove('open');
            navToggle.setAttribute('aria-expanded', 'false');
          });
        });

        // Close on click outside
        document.addEventListener('click', (e) => {
          if (!e.target.closest('#nav, .nav, .navbar, .site-header')) {
            navLinks.classList.remove('open');
            if (navBar) navBar.classList.remove('open');
            navToggle.setAttribute('aria-expanded', 'false');
          }
        });
      }

      // Unified scroll glass effect across all pages
      if (navBar) {
        const hero = document.querySelector('.hero');
        let navScrollTrigger = hero ? hero.offsetHeight - navBar.offsetHeight : 12;
        const updateNavScroll = () => {
          const isScrolled = window.scrollY > navScrollTrigger;
          if (navBar.classList.contains('scrolled') !== isScrolled) {
            navBar.classList.toggle('scrolled', isScrolled);
          }
        };
        const updateNavScrollTrigger = () => {
          navScrollTrigger = hero ? hero.offsetHeight - navBar.offsetHeight : 12;
          updateNavScroll();
        };
        updateNavScroll();
        window.addEventListener('scroll', updateNavScroll, { passive: true });
        window.addEventListener('resize', updateNavScrollTrigger);
      }

      // Close dropdowns on outside click
      document.addEventListener('click', (e) => {
        if (!e.target.closest('.fp-auth-nav-item')) {
          document.querySelectorAll('.fp-user-dropdown').forEach(d => d.classList.remove('is-open'));
        }
        // Auto-fill forms whenever a modal is opened via any Get In Touch button
        if (e.target.closest('#navContactBtn, .nav-cta, .nav-cta-mobile, #consult-btn, #footer-consult, #bookConsultBtn, [data-open="contactModal"], #fpBookNowBtn')) {
          setTimeout(() => this.autofillForms(), 180);
        }
      });
    },

    /* ── Render Header Navigation Pill ── */
    syncUI() {
      // Do not inject navigation auth controls on the auth page itself
      if (window.location.pathname.includes('auth.html') || document.querySelector('.auth-card')) {
        return;
      }

      const user = this.getVerifiedUser();
      this.applyGateLocks();

      // Proactively remove any existing auth nav items to prevent duplicates
      document.querySelectorAll('.fp-auth-nav-item').forEach(el => el.remove());

      // 1. Primary Target: Dedicated Actions Container (#navActions)
      const actionsContainer = document.getElementById('navActions') || document.querySelector('.nav-actions');

      if (actionsContainer) {
        const container = document.createElement('div');
        container.className = 'fp-auth-nav-item';
        this.renderAuthItemContent(container, user);

        const ctaBtn = actionsContainer.querySelector('.nav-cta');
        if (ctaBtn) {
          actionsContainer.insertBefore(container, ctaBtn);
        } else {
          actionsContainer.appendChild(container);
        }
        return;
      }

      // 2. Fallback Target: Primary nav list
      const targetNav = document.getElementById('header-nav') ||
                        document.getElementById('navLinks') ||
                        document.getElementById('navUl') ||
                        document.querySelector('.nav-links');

      if (!targetNav) return;

      const isUl = targetNav.tagName === 'UL';
      const container = document.createElement(isUl ? 'li' : 'div');
      container.className = 'fp-auth-nav-item';
      this.renderAuthItemContent(container, user);
      targetNav.appendChild(container);
    },

    renderAuthItemContent(container, user) {
      if (!user) {
        container.innerHTML = `
          <button type="button" class="fp-auth-btn" id="fpNavSignupBtn" title="Create Account">
            <svg viewBox="0 0 24 24"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
            <span>Sign Up</span>
          </button>
        `;
        const navSignup = container.querySelector('#fpNavSignupBtn');
        if (navSignup) {
          navSignup.addEventListener('click', (e) => {
            e.preventDefault();
            this.saveAuthReturn(null, navSignup);
            this.showSignupOverlay();
          });
        }
      } else {
        // Logged In State -> Profile Pill + Dropdown
        const initials = user.name
          ? user.name.split(' ').map(n => n[0]).slice(0, 2).join('').toUpperCase()
          : (user.email ? user.email.slice(0, 2).toUpperCase() : 'FP');
        const firstName = user.name ? user.name.split(' ')[0] : user.email.split('@')[0];

        container.innerHTML = `
          <div class="fp-user-pill" id="fpUserPill" title="${user.email}">
            <div class="fp-user-avatar">
              ${user.avatar ? `<img src="${user.avatar}" alt="${user.name || 'User'}">` : initials}
            </div>
            <div class="fp-user-meta">
              <span class="fp-user-name">${firstName}</span>
              <span class="fp-user-tag">${user.method === 'google' ? 'Google' : 'Member'}</span>
            </div>
          </div>
          <div class="fp-user-dropdown" id="fpUserDropdown">
            <div class="fp-user-dropdown-header">
              <div style="font-weight:700; color:#FFF; font-size:0.9rem;">${user.name || 'Client Account'}</div>
              <div class="fp-user-dropdown-email">${user.email}</div>
            </div>
            <a href="https://mail.google.com" target="_blank" rel="noopener" class="fp-dropdown-item" style="text-decoration:none;">
              <svg viewBox="0 0 24 24"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>
              <span>Open Gmail Inbox</span>
            </a>
            <button type="button" class="fp-dropdown-item" id="fpBookNowBtn">
              <svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
              <span>Book Slot / Consultation</span>
            </button>
            <button type="button" class="fp-dropdown-item fp-dropdown-logout" id="fpLogoutBtn">
              <svg viewBox="0 0 24 24"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>
              <span>Sign Out</span>
            </button>
          </div>
        `;

        const pill = container.querySelector('#fpUserPill');
        const dropdown = container.querySelector('#fpUserDropdown');
        if (pill && dropdown) {
          pill.addEventListener('click', (e) => {
            e.stopPropagation();
            dropdown.classList.toggle('is-open');
          });
        }

        const logoutBtn = container.querySelector('#fpLogoutBtn');
        if (logoutBtn) {
          logoutBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            FinPropAuth.logout();
          });
        }

        const bookBtn = container.querySelector('#fpBookNowBtn');
        if (bookBtn) {
          bookBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            dropdown.classList.remove('is-open');
            const consultBtn = document.getElementById('navContactBtn') ||
                               document.getElementById('consult-btn') ||
                               document.getElementById('openContactBtn');
            if (consultBtn) {
              consultBtn.click();
            } else if (typeof window.openModal === 'function') {
              if (document.getElementById('modal-bg')) window.openModal();
              else window.openModal('contact');
            } else if (typeof window.openContact === 'function') {
              window.openContact();
            }
          });
        }
      }
    },

    /* ── Autofill Email & User details across all forms in website ── */
    autofillForms() {
      const user = this.getVerifiedUser();
      if (!user) return;

      const emailInputs = document.querySelectorAll('input[type="email"], input[name*="email" i], input[id*="email" i], input[id="c-email"], input[id="contactEmail"], input[id="cfEmail"], input[id="qfEmail"], input[id="mEmail"], input[id="vEmail"]');
      const nameInputs = document.querySelectorAll('input[name*="name" i], input[id*="name" i], input[id="c-name"], input[id="contactName"], input[id="cfName"], input[id="qfName"], input[id="mName"], input[id="vName"]');
      const phoneInputs = document.querySelectorAll('input[type="tel"], input[name*="phone" i], input[id*="phone" i], input[id="c-phone"], input[id="contactPhone"], input[id="cfPhone"], input[id="qfPhone"], input[id="mPhone"], input[id="vPhone"]');

      emailInputs.forEach(input => {
        if (!input.value || input.getAttribute('data-autofilled') === 'true') {
          input.value = user.email;
          input.setAttribute('data-autofilled', 'true');
          this.attachAutofillHint(input);
        }
      });

      nameInputs.forEach(input => {
        if (user.name && (!input.value || input.getAttribute('data-autofilled') === 'true')) {
          input.value = user.name;
          input.setAttribute('data-autofilled', 'true');
        }
      });

      phoneInputs.forEach(input => {
        if (user.phone && (!input.value || input.getAttribute('data-autofilled') === 'true')) {
          input.value = user.phone;
          input.setAttribute('data-autofilled', 'true');
        }
      });
    },

    attachAutofillHint(input) {
      if (input.parentNode.querySelector('.fp-autofill-hint')) return;
      const hint = document.createElement('div');
      hint.className = 'fp-autofill-hint';
      hint.innerHTML = `<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg> Fetched from your FinProp account`;
      input.parentNode.insertBefore(hint, input.nextSibling);
    },

    /* ── Intercept/Hook Consultation Forms Across the Website for Email Dispatch ── */
    hookAllForms() {
      // NEVER hook forms on the auth / sign up / login page or admin portal
      const pathName = (window.location.pathname || '').toLowerCase();
      if (pathName.includes('auth.html') || pathName.includes('/admin') || document.querySelector('.auth-card') || document.getElementById('signupForm') || document.getElementById('loginForm')) {
        return;
      }

      const forms = document.querySelectorAll('form');
      forms.forEach(form => {
        // Exclude signup, login, or auth forms explicitly
        if (form.id === 'signupForm' || form.id === 'loginForm' || form.closest('.auth-container') || form.closest('.auth-card') || form.closest('.admin-layout')) {
          return;
        }

        const formId = (form.id || '').toLowerCase();
        // Dedicated page handlers already send these into the admin Master Ledger
        if (/(contact|visit|quote|consult|enquiry|inquiry|estimator)/.test(formId)) {
          return;
        }

        if (form.getAttribute('data-fp-hooked')) return;
        form.setAttribute('data-fp-hooked', 'true');

        form.addEventListener('submit', (e) => {
          // Identify inputs
          const emailInput = form.querySelector('input[type="email"], input[name*="email" i], input[id*="email" i]');
          const nameInput = form.querySelector('input[name*="name" i], input[id*="name" i]');
          const phoneInput = form.querySelector('input[type="tel"], input[name*="phone" i], input[id*="phone" i]');
          const serviceInput = form.querySelector('select, input[name*="service" i], input[id*="service" i]');
          const msgInput = form.querySelector('textarea, input[name*="msg" i], input[id*="msg" i]');
          const dateInput = form.querySelector('input[type="date"], input[name*="date" i]');
          const timeInput = form.querySelector('input[type="time"], select[id*="time" i], select[name*="time" i]');

          const user = this.getVerifiedUser();
          const clientEmail = (emailInput && emailInput.value) || (user && user.email) || '';
          if (!clientEmail || !clientEmail.includes('@')) return;

          const clientName = (nameInput && nameInput.value) || (user && user.name) || 'Valued Client';
          const clientPhone = (phoneInput && phoneInput.value) || (user && user.phone) || 'Not provided';
          const service = (serviceInput && serviceInput.value) || document.title.split('—')[0].trim() || 'Private Consultation';
          const notes = msgInput ? msgInput.value : '';
          let slot = 'Scheduled within 24 Hours';
          if (dateInput && dateInput.value) {
            slot = dateInput.value;
            if (timeInput && timeInput.value) slot += ' at ' + timeInput.value;
          }
          const typeHint = this.ledgerFormTypeFromForm(form, slot);

          // Detect page origin
          const path = window.location.pathname.toLowerCase();
          let pageCategory = 'home';
          let originPageName = 'Main Page';
          if (path.includes('finance')) { pageCategory = 'finance'; originPageName = 'Finance Page'; }
          else if (path.includes('real-estate')) { pageCategory = 'real-estate'; originPageName = 'Real Estate Page'; }
          else if (path.includes('architecture')) { pageCategory = 'architecture'; originPageName = 'Architecture Page'; }
          else if (path.includes('interior')) { pageCategory = 'interior-design'; originPageName = 'Interior Design Page'; }

          setTimeout(() => {
            FinPropAuth.showEmailNotification({
              to: clientEmail,
              name: clientName,
              phone: clientPhone,
              subject: `Booking Confirmed: ${service}`,
              service: service,
              slot: slot,
              message: notes || 'Your consultation request has been confirmed. A dedicated senior advisor will reach out.',
              type: typeHint,
              page: pageCategory,
              origin_page: originPageName
            });
          }, 300);
        });
      });
    },

    ledgerFormTypeFromForm(form, slot) {
      const blob = `${(form && form.id) || ''} ${(form && form.className) || ''} ${slot || ''}`.toLowerCase();
      if (/quote|quotation|estimate|boq/.test(blob)) return 'quote';
      if (/visit|schedule|appointment|\d{4}-\d{2}-\d{2}| at \d/.test(blob)) return 'schedule';
      if (/contact|enquiry|inquiry|get.?in.?touch/.test(blob)) return 'contact';
      return 'contact';
    },

    ledgerFormType(type, slot) {
      const t = String(type || '').toLowerCase();
      const slotText = String(slot || '');
      if (t === 'quote' || t === 'quotation') return 'Quote';
      if (t === 'schedule' || t === 'visit') return 'Schedule';
      if (t === 'contact') return 'Contact';
      if (/\d{4}-\d{2}-\d{2}| at \d{1,2}:/.test(slotText)) return 'Schedule';
      if (/quote|quotation/.test(t)) return 'Quote';
      return 'Contact';
    },

    /* ── Minimal Neutral Floating Alert (for validation messages only, NO mail popup) ── */
    injectMailboxModal() {
      // Remove any leftover mailbox modals
      document.querySelectorAll('#fpMailboxModal, .fp-mailbox-modal-bg, .fp-email-toast, [class*="fp-mailbox"]').forEach(el => el.remove());

      if (document.getElementById('fpSimpleAlert')) return;

      const alertHtml = `
        <div class="fp-simple-alert" id="fpSimpleAlert" role="alert" aria-live="polite">
          <span id="fpAlertText"></span>
        </div>
      `;

      document.body.insertAdjacentHTML('beforeend', alertHtml);
    },

    pageFileFromPath(pathname) {
      const raw = decodeURIComponent((pathname || '').split(/[\\/]/).pop() || 'index.html').toLowerCase();
      const allowed = ['index.html', 'finance-page.html', 'real-estate.html', 'architecture.html', 'interior-design.html'];
      return allowed.indexOf(raw) >= 0 ? raw : 'index.html';
    },

    originPageFile() {
      return this.pageFileFromPath(window.location.pathname);
    },

    signupUrl() {
      const inAdmin = (window.location.pathname || '').toLowerCase().includes('/admin/');
      const base = (inAdmin ? '../' : '') + 'auth.html';
      const from = this.originPageFile();
      return base + '?from=' + encodeURIComponent(from) + '#signup';
    },

    embedSignupUrl() {
      const from = this.originPageFile();
      return 'auth.html?from=' + encodeURIComponent(from) + '&embed=1#signup';
    },

    saveAuthReturn(gate, clickTarget) {
      const payload = {
        href: window.location.href,
        page: this.originPageFile(),
        feature: (gate && gate.getAttribute('data-require-signup')) || '',
        gateId: (gate && gate.id) || '',
        clickId: (clickTarget && clickTarget.id) || '',
        clickOpen: (clickTarget && clickTarget.getAttribute && clickTarget.getAttribute('data-open')) || '',
        clickText: (clickTarget && clickTarget.textContent) ? clickTarget.textContent.replace(/\s+/g, ' ').trim().slice(0, 60) : '',
        timestamp: Date.now()
      };
      try {
        sessionStorage.setItem('finprop_auth_return', JSON.stringify(payload));
      } catch (e) {}
      return payload;
    },

    showSignupOverlay() {
      if (document.querySelector('.auth-card')) return;
      let overlay = document.getElementById('fpAuthOverlay');
      if (!overlay) {
        overlay = document.createElement('div');
        overlay.id = 'fpAuthOverlay';
        overlay.className = 'fp-auth-overlay';
        overlay.hidden = true;
        overlay.innerHTML =
          '<button type="button" class="fp-auth-overlay-close" id="fpAuthOverlayClose" aria-label="Close">×</button>' +
          '<iframe class="fp-auth-overlay-frame" id="fpAuthOverlayFrame" title="Sign up"></iframe>';
        document.body.appendChild(overlay);
        const closeBtn = document.getElementById('fpAuthOverlayClose');
        if (closeBtn) closeBtn.addEventListener('click', () => {
          this._pendingGateReplay = null;
          this.hideSignupOverlay();
        });
        overlay.addEventListener('click', (e) => {
          if (e.target === overlay) {
            this._pendingGateReplay = null;
            this.hideSignupOverlay();
          }
        });
        document.addEventListener('keydown', (e) => {
          if (e.key === 'Escape' && document.body.classList.contains('fp-auth-overlay-open')) {
            this._pendingGateReplay = null;
            this.hideSignupOverlay();
          }
        });
      }
      const frame = document.getElementById('fpAuthOverlayFrame');
      if (frame) frame.src = this.embedSignupUrl();
      overlay.hidden = false;
      document.body.classList.add('fp-auth-overlay-open');
    },

    hideSignupOverlay() {
      const overlay = document.getElementById('fpAuthOverlay');
      const frame = document.getElementById('fpAuthOverlayFrame');
      if (frame) frame.src = 'about:blank';
      if (overlay) overlay.hidden = true;
      document.body.classList.remove('fp-auth-overlay-open');
    },

    hookAuthMessages() {
      window.addEventListener('message', (e) => {
        if (e.origin !== window.location.origin) return;
        if (!e.data || !e.data.type) return;
        if (e.data.type === 'fp-auth-dismiss') {
          this._pendingGateReplay = null;
          this.hideSignupOverlay();
          return;
        }
        if (e.data.type === 'fp-admin-enter') {
          this.hideSignupOverlay();
          window.location.replace(e.data.href || '/admin/dashboard.html?stay=1');
          return;
        }
        if (e.data.type !== 'fp-auth-complete') return;
        this.hideSignupOverlay();
        this.syncUI();
        this.autofillForms();
        this.resumePendingAction();
      });
    },

    resumePendingAction() {
      if (!this.getVerifiedUser()) return;
      const replay = this._pendingGateReplay;
      this._pendingGateReplay = null;

      const runClick = (el) => {
        if (!el || typeof el.click !== 'function') return;
        setTimeout(() => el.click(), 380);
      };

      if (replay && document.contains(replay)) {
        const gate = replay.closest ? replay.closest('[data-require-signup]') : null;
        const scrollEl = gate || replay;
        if (scrollEl.scrollIntoView) {
          scrollEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
        runClick(replay);
        try { sessionStorage.removeItem('finprop_auth_return'); } catch (e) {}
        try { sessionStorage.removeItem('finprop_auth_resume'); } catch (e) {}
        return;
      }

      if (sessionStorage.getItem('finprop_auth_resume') !== '1') return;
      sessionStorage.removeItem('finprop_auth_resume');
      let data = null;
      try { data = JSON.parse(sessionStorage.getItem('finprop_auth_return') || 'null'); } catch (e) {}
      try { sessionStorage.removeItem('finprop_auth_return'); } catch (e) {}
      if (!data) return;
      if (data.timestamp && (Date.now() - data.timestamp > 45 * 60 * 1000)) return;

      const gate = (data.gateId && document.getElementById(data.gateId)) ||
        (data.feature && document.querySelector('[data-require-signup="' + String(data.feature).replace(/"/g, '') + '"]'));
      if (gate && gate.scrollIntoView) {
        gate.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      let target = data.clickId ? document.getElementById(data.clickId) : null;
      if (!target && data.clickOpen && gate) {
        target = gate.querySelector('[data-open="' + String(data.clickOpen).replace(/"/g, '') + '"]');
      }
      if (!target && data.clickText && gate) {
        const nodes = gate.querySelectorAll('button, a, [data-open], .learn-more');
        nodes.forEach((node) => {
          if (target) return;
          if ((node.textContent || '').replace(/\s+/g, ' ').trim() === data.clickText) target = node;
        });
      }
      runClick(target);
    },

    injectSignupPrompt() {
      return;
    },

    showSignupPrompt() {
      this.showSignupOverlay();
    },

    hideSignupPrompt() {
      this.hideSignupOverlay();
    },

    continueSignupGuest() {
      this.hideSignupOverlay();
    },

    applyGateLocks() {
      if (document.querySelector('.auth-card') || (window.location.pathname || '').includes('auth.html')) return;
      document.querySelectorAll('[data-require-signup]').forEach((el) => {
        el.classList.remove('fp-gate-locked');
        Array.from(el.children).forEach((child) => {
          if (child.classList && child.classList.contains('fp-gate-veil')) child.remove();
        });
      });
    },

    openSignupFromGate(gate, clickTarget) {
      this._pendingGateReplay = clickTarget || gate;
      this.saveAuthReturn(gate, clickTarget || gate);
      this.showSignupOverlay();
    },

    hookSignupGates() {
      if (document.querySelector('.auth-card') || (window.location.pathname || '').includes('auth.html')) return;
      document.addEventListener('click', (e) => {
        if (this._signupBypass) return;
        if (this.getVerifiedUser()) return;
        const gate = e.target.closest('[data-require-signup]');
        if (!gate) return;
        const action = e.target.closest('button, a, [data-open], .learn-more, .prop-card, .prop-loc-btn, .time-slot, .cal-date, .tag');
        if (!action) return;
        if (action.hasAttribute('data-signup-bypass')) return;
        if (action.id === 'calPrev' || action.id === 'calNext') return;
        if (action.closest('input, select, textarea')) return;
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation();
        this.openSignupFromGate(gate, action);
      }, true);
    },

    /* ── Persistent Recording of all Leads / Bookings in Admin Dashboard ── */
    recordSubmission({ page, name, email, phone, service, slot, message, subject, origin_page, form_type }) {
      if (!email || !email.includes('@')) return;

      const path = window.location.pathname.toLowerCase();
      let targetPage = page;
      let origin = origin_page;
      if (!targetPage) {
        if (path.includes('finance')) { targetPage = 'finance'; origin = origin || 'Finance Page'; }
        else if (path.includes('real-estate')) { targetPage = 'real-estate'; origin = origin || 'Real Estate Page'; }
        else if (path.includes('architecture')) { targetPage = 'architecture'; origin = origin || 'Architecture Page'; }
        else if (path.includes('interior')) { targetPage = 'interior-design'; origin = origin || 'Interior Design Page'; }
        else { targetPage = 'home'; origin = origin || 'Main Page'; }
      }

      const payload = {
        page: targetPage,
        origin_page: origin || (targetPage === 'home' ? 'Main Page' : targetPage.charAt(0).toUpperCase() + targetPage.slice(1) + ' Page'),
        name: name || 'Valued Client',
        email: email,
        phone: phone || 'Not provided',
        service: service || subject || 'Consultation Request',
        slot: slot || 'Scheduled within 24 Hours',
        message: message || '',
        subject: subject || `Inquiry: ${service || 'General'}`,
        status: 'New',
        form_type: form_type || this.ledgerFormType('contact', slot),
        user_public_id: (this.getVerifiedUser() && this.getVerifiedUser().public_id) || '',
        created_at: new Date().toISOString().replace('T', ' ').substring(0, 19)
      };

      // Transmit only to the server; admin Master Ledger is the sole inbox.
      try {
        fetch('/api/submissions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        }).catch(() => {});
      } catch (e) {}
    },

    /* ── Dispatch real email quietly to user's Gmail inbox (NO on-screen mail popup) ── */
    showEmailNotification({ to, name, phone, subject, service, slot, message, type = 'booking', page, origin_page }) {
      const user = this.getVerifiedUser();
      const targetEmail = to || (user && user.email) || 'client@example.com';
      const targetName = name || (user && user.name) || 'Valued Client';
      const refId = 'FP-' + new Date().getFullYear() + '-' + Math.floor(1000 + Math.random() * 9000);

      // Determine page for dashboard classification
      let detectedPage = page;
      let origin = origin_page;
      if (!detectedPage) {
        const path = window.location.pathname.toLowerCase();
        if (path.includes('finance')) { detectedPage = 'finance'; origin = origin || 'Finance Page'; }
        else if (path.includes('real-estate')) { detectedPage = 'real-estate'; origin = origin || 'Real Estate Page'; }
        else if (path.includes('architecture')) { detectedPage = 'architecture'; origin = origin || 'Architecture Page'; }
        else if (path.includes('interior')) { detectedPage = 'interior-design'; origin = origin || 'Interior Design Page'; }
        else { detectedPage = 'home'; origin = origin || 'Main Page'; }
      }

      const formType = this.ledgerFormType(type, slot);
      let note = message || '';
      if (formType === 'Schedule') {
        const extra = ' We will email reminders to ' + targetEmail +
          ' 24 hours before, 2 hours before, and at your visit time (' + (slot || 'the booked slot') + ').';
        if (note.toLowerCase().indexOf('we will email reminders') === -1) {
          note = (note ? note.replace(/\s+$/, '') + extra : extra.trim());
        }
      }

      // Automatically log submission in Admin Master Inquiries & Schedules Ledger only
      this.recordSubmission({
        page: detectedPage,
        origin_page: origin || (detectedPage === 'home' ? 'Main Page' : detectedPage.charAt(0).toUpperCase() + detectedPage.slice(1) + ' Page'),
        name: targetName,
        email: targetEmail,
        phone: phone || 'Not provided',
        service: service || subject,
        slot: slot || 'Scheduled within 24 Hours',
        message: note,
        subject: subject,
        form_type: formType
      });

      // Dispatch real email via server.py with Google SMTP directly to recipient's Gmail inbox
      try {
        fetch('/api/send-email', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            to: targetEmail,
            name: targetName,
            subject: subject || 'Confirmation from FinProp Management',
            message: note,
            page: detectedPage,
            origin_page: origin || '',
            phone: phone || '',
            slot: slot || 'Scheduled within 24 Hours',
            skip_submission: true,
            details: Object.assign({
              'Client Name': targetName,
              'Client Email': targetEmail,
              'Client Phone': phone || 'Not provided',
              'Service': service || 'Private Client Consultation',
              'Slot': slot || 'Scheduled within 24 Hours',
              'Form Type': formType,
              'Reference ID': refId
            }, formType === 'Schedule' ? { 'Email reminders': '24 hours before, 2 hours before, and at the scheduled time' } : {})
          })
        }).catch(() => {});
      } catch (e) {}

      // Save as latest email in storage for reference
      try {
        localStorage.setItem('finprop_last_email', JSON.stringify({
          to: targetEmail,
          name: targetName,
          subject: subject,
          service: service,
          slot: slot,
          message: message,
          refId: refId,
          timestamp: new Date().toISOString()
        }));
      } catch (e) {}
    },

    /* ── Render published content on public pages (data only — no admin UI) ── */
    renderAdminItems() {
      const container = document.getElementById('featuredLiveSection') || document.getElementById('adminLiveSection');
      if (!container) return;

      const path = window.location.pathname.toLowerCase();
      let pageKey = 'home';
      let pageTitle = 'Featured Highlights';
      let pageDesc = 'Selected schemes, properties, and studio work from FinProp.';

      if (path.includes('finance')) {
        pageKey = 'finance';
        pageTitle = 'Featured Loan Schemes & Advisory Updates';
        pageDesc = 'Live updates, preferential interest rates, and loan packages published by the FinProp Finance Desk.';
      } else if (path.includes('real-estate')) {
        pageKey = 'real-estate';
        pageTitle = 'Exclusive Properties & Pre-Launch Alerts';
        pageDesc = 'Prime Pune properties and off-market opportunities published directly by our Acquisitions Desk.';
      } else if (path.includes('architecture')) {
        pageKey = 'architecture';
        pageTitle = 'Architectural Concepts & Studio Showcases';
        pageDesc = 'Bespoke residential designs and structural packages published by our Principal Architects.';
      } else if (path.includes('interior')) {
        pageKey = 'interior-design';
        pageTitle = 'Curated Turnkey Concepts & Collections';
        pageDesc = 'Bespoke interior concepts, material palettes, and turnkey collections published by our Interior Atelier.';
      }

      const renderHTML = (items) => {
        const visibleItems = (items || []).filter(i => i.page === pageKey && i.visible !== false);
        if (!visibleItems.length) {
          container.style.display = 'none';
          return;
        }

        container.style.display = 'block';
        container.innerHTML = `
          <div class="admin-live-inner">
            <div class="admin-live-header">
              <div>
                <div class="admin-live-eyebrow">Featured</div>
                <h2 class="admin-live-title">${pageTitle}</h2>
                <p class="admin-live-desc">${pageDesc}</p>
              </div>
            </div>
            <div class="admin-live-grid">
              ${visibleItems.map(item => `
                <article class="admin-live-card" data-id="${item.id}">
                  ${item.imageUrl ? `
                    <div class="admin-live-card-img">
                      <img src="${item.imageUrl}" alt="${item.title}" loading="lazy">
                      ${item.badge ? `<span class="admin-live-card-badge">${item.badge}</span>` : ''}
                    </div>
                  ` : ''}
                  <div class="admin-live-card-body">
                    <div class="admin-live-card-type">${item.type || 'Exclusive'}</div>
                    <h3 class="admin-live-card-title">${item.title}</h3>
                    ${item.subtitle ? `<div class="admin-live-card-sub">${item.subtitle}</div>` : ''}
                    <p class="admin-live-card-desc">${item.description || ''}</p>
                    ${item.specs ? `<div class="admin-live-card-specs">${item.specs}</div>` : ''}
                    <button type="button" class="admin-live-card-btn" data-item-title="${item.title}">
                      <span>Inquire / Book Now &rarr;</span>
                    </button>
                  </div>
                </article>
              `).join('')}
            </div>
          </div>
        `;

        // Hook card action buttons to open modals with pre-fill
        container.querySelectorAll('.admin-live-card-btn').forEach(btn => {
          btn.addEventListener('click', () => {
            const title = btn.getAttribute('data-item-title');
            if (typeof window.openContact === 'function') {
              window.openContact(title);
            } else if (typeof window.openModal === 'function') {
              if (pageKey === 'real-estate') window.openModal('contactModal');
              else if (pageKey === 'architecture') window.openModal('contact');
              else window.openModal();
            } else {
              const mainConsultModal = document.getElementById('modal-bg');
              if (mainConsultModal) mainConsultModal.classList.add('open');
            }
          });
        });
      };

      // Public pages only receive content published by staff.
      fetch(`/api/admin/items?page=${pageKey}`)
        .then(r => r.json())
        .then(data => {
          renderHTML(data && Array.isArray(data.items) ? data.items : []);
        })
        .catch(() => renderHTML([]));
    },

    hookRollNumbers() {
      const elements = Array.from(document.querySelectorAll('#stats .roll-num[data-target]'));
      if (!elements.length) return;

      const formatNum = (n) => (n >= 1000 ? n.toLocaleString('en-IN') : String(n));

      const animate = (el, target, prefix, suffix, duration) => {
        const start = performance.now();
        const frame = (now) => {
          const t = Math.min(1, (now - start) / duration);
          const eased = 1 - Math.pow(1 - t, 3);
          const current = Math.round(target * eased);
          el.textContent = prefix + formatNum(current) + suffix;
          if (t < 1) {
            requestAnimationFrame(frame);
          } else {
            el.textContent = prefix + formatNum(target) + suffix;
          }
        };
        requestAnimationFrame(frame);
      };

      const run = (el, delay) => {
        if (el.getAttribute('data-rolled') === 'true') return;
        el.setAttribute('data-rolled', 'true');
        const target = parseInt(el.getAttribute('data-target'), 10) || 0;
        const prefix = el.getAttribute('data-prefix') || '';
        const suffix = el.getAttribute('data-suffix') || '';
        const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (reduceMotion) {
          el.textContent = prefix + formatNum(target) + suffix;
          return;
        }
        el.textContent = prefix + '0' + suffix;
        setTimeout(() => animate(el, target, prefix, suffix, 1600), delay);
      };

      const startGroup = () => {
        elements.forEach((el, i) => run(el, i * 90));
      };

      const section = document.getElementById('stats');
      if (!section || !('IntersectionObserver' in window)) {
        startGroup();
        return;
      }

      const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            startGroup();
            observer.disconnect();
          }
        });
      }, { threshold: 0.25 });
      observer.observe(section);
    },

    openMailbox() {
      window.open('https://mail.google.com', '_blank', 'noopener');
    },

    showToast(msg) {
      if (!msg) return;
      const alertBox = document.getElementById('fpSimpleAlert');
      const alertText = document.getElementById('fpAlertText');
      if (alertBox && alertText) {
        alertText.textContent = msg;
        alertBox.classList.add('is-shown');
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => {
          alertBox.classList.remove('is-shown');
        }, 2800);
      }
    }
  };

  window.FinPropAuth = FinPropAuth;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => FinPropAuth.init());
  } else {
    FinPropAuth.init();
  }
})();
