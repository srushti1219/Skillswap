/* SkillSwap front-end behaviour (vanilla ES6+) */
(function () {
  'use strict';

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const CSRF_TOKEN = csrfMeta ? csrfMeta.getAttribute('content') : '';

  const $ = (selector, root) => (root || document).querySelector(selector);
  const $all = (selector, root) => Array.from((root || document).querySelectorAll(selector));

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  /* ------------------------------------------------------------------
   * Navigation + flash messages
   * ---------------------------------------------------------------- */
  function initNav() {
    const toggle = $('#nav-toggle');
    const menu = $('#nav-menu');
    if (!toggle || !menu) return;
    toggle.addEventListener('click', () => {
      const open = menu.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  function initFlash() {
    document.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-dismiss="flash"]');
      if (btn) {
        const flash = btn.closest('.flash');
        if (flash) flash.remove();
      }
    });
    $all('.flash-success').forEach((flash) => {
      setTimeout(() => {
        flash.style.opacity = '0';
        setTimeout(() => flash.remove(), 350);
      }, 6000);
    });
  }

  /* ------------------------------------------------------------------
   * Modals
   * ---------------------------------------------------------------- */
  let lastFocused = null;

  function openModal(modal) {
    if (!modal) return;
    lastFocused = document.activeElement;
    modal.hidden = false;
    document.body.classList.add('modal-open');
    modal.dispatchEvent(new CustomEvent('modal:open'));
    const focusTarget = modal.querySelector(
      'input:not([type="hidden"]):not([disabled]), select:not([disabled]), textarea:not([disabled])'
    );
    if (focusTarget) focusTarget.focus();
  }

  function closeModal(modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    if (!$('.modal:not([hidden])')) document.body.classList.remove('modal-open');
    modal.dispatchEvent(new CustomEvent('modal:close'));
    if (lastFocused && typeof lastFocused.focus === 'function') lastFocused.focus();
  }

  function initModals() {
    document.addEventListener('click', (event) => {
      const closer = event.target.closest('[data-close-modal]');
      if (closer) {
        closeModal(closer.closest('.modal'));
        return;
      }
      if (event.target.classList && event.target.classList.contains('modal')) {
        closeModal(event.target);
      }
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        $all('.modal:not([hidden])').forEach(closeModal);
      }
    });
  }

  /* ------------------------------------------------------------------
   * Form validation + confirm dialogs + double-submit protection
   * ---------------------------------------------------------------- */
  const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  function errorAnchor(input) {
    if (input.type === 'radio') return input.closest('.star-rating') || input.parentNode;
    return input;
  }

  function clearError(input) {
    input.classList.remove('invalid');
    input.removeAttribute('aria-invalid');
    const anchor = errorAnchor(input);
    const next = anchor.nextElementSibling;
    if (next && next.classList.contains('field-error')) next.remove();
  }

  function showError(input, message) {
    clearError(input);
    input.classList.add('invalid');
    input.setAttribute('aria-invalid', 'true');
    const anchor = errorAnchor(input);
    const err = el('div', 'field-error', message);
    err.setAttribute('role', 'alert');
    anchor.parentNode.insertBefore(err, anchor.nextSibling);
  }

  function fieldMessage(input, form) {
    if (input.type === 'radio') {
      const group = $all('input[type="radio"][name="' + input.name + '"]', form);
      const required = group.some((r) => r.required);
      return required && !group.some((r) => r.checked) ? 'Please choose a rating.' : '';
    }

    const raw = input.value || '';
    const value = input.type === 'password' ? raw : raw.trim();

    if (input.required && value === '') {
      return input.tagName === 'SELECT' ? 'Please choose an option.' : 'This field is required.';
    }
    if (value === '') return '';

    if (input.minLength > 0 && value.length < input.minLength) {
      return 'Must be at least ' + input.minLength + ' characters.';
    }
    if (input.maxLength > -1 && value.length > input.maxLength) {
      return 'Must be at most ' + input.maxLength + ' characters.';
    }
    if (input.type === 'email' && !EMAIL_RE.test(value)) {
      return 'Please enter a valid email address.';
    }
    if (input.hasAttribute('data-password')) {
      if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
        return 'Password needs at least one letter and one number.';
      }
    }
    if (input.hasAttribute('data-match')) {
      const other = form.elements[input.getAttribute('data-match')];
      if (other && other.value !== value) return 'Passwords do not match.';
    }
    return '';
  }

  function validateForm(form) {
    let firstInvalid = null;
    const seenRadios = new Set();

    Array.from(form.elements).forEach((input) => {
      if (!input.name || input.disabled) return;
      if (['hidden', 'submit', 'button', 'reset'].includes(input.type)) return;
      if (input.type === 'radio') {
        if (seenRadios.has(input.name)) return;
        seenRadios.add(input.name);
      }
      const message = fieldMessage(input, form);
      if (message) {
        showError(input, message);
        if (!firstInvalid) firstInvalid = input;
      } else {
        clearError(input);
      }
    });

    if (firstInvalid) firstInvalid.focus();
    return firstInvalid === null;
  }

  function initForms() {
    document.addEventListener('submit', (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;

      if (form.hasAttribute('data-validate') && !validateForm(form)) {
        event.preventDefault();
        return;
      }
      const message = form.getAttribute('data-confirm');
      if (message && !window.confirm(message)) {
        event.preventDefault();
        return;
      }
      // Lock real POST forms to prevent double submission
      if (form.method && form.method.toLowerCase() === 'post') {
        $all('button[type="submit"]', form).forEach((btn) => { btn.disabled = true; });
      }
    });

    const clearOnEdit = (event) => {
      const input = event.target;
      if (input && input.form && input.form.hasAttribute('data-validate')) clearError(input);
    };
    document.addEventListener('input', clearOnEdit);
    document.addEventListener('change', clearOnEdit);

    // Re-enable buttons if the browser restores the page from cache (Back button)
    window.addEventListener('pageshow', (event) => {
      if (event.persisted) {
        $all('form button[type="submit"]').forEach((btn) => { btn.disabled = false; });
      }
    });
  }

  /* ------------------------------------------------------------------
   * Explore page: live search + category filter + swap modal
   * ---------------------------------------------------------------- */
  function initExplore() {
    const results = $('#results');
    if (!results) return;

    const apiUrl = results.getAttribute('data-api-url');
    const canSwap = results.getAttribute('data-can-swap') === 'true';
    const searchInput = $('#search-input');
    const categorySelect = $('#category-filter');
    const clearBtn = $('#clear-filters');
    const countEl = $('#result-count');

    const swapModal = $('#swap-modal');
    const swapForm = $('#swap-form');
    const partnerEl = $('#swap-partner');
    const receiverInput = $('#swap-receiver-id');
    const offeredSelect = $('#offered-skill-select');
    const requestedSelect = $('#requested-skill-select');

    let debounceTimer = null;
    let controller = null;
    let requestSeq = 0;

    function initials(name) {
      const parts = String(name).trim().split(/\s+/).filter(Boolean);
      if (!parts.length) return '?';
      const first = parts[0].charAt(0);
      const last = parts.length > 1 ? parts[parts.length - 1].charAt(0) : '';
      return (first + last).toUpperCase();
    }

    function skillGroup(title, skills, chipClass) {
      const group = el('div', 'skill-group');
      group.appendChild(el('p', 'skill-group-title', title));
      const row = el('div', 'chip-row');
      if (skills.length === 0) {
        row.appendChild(el('span', 'muted small', 'None listed'));
      } else {
        skills.forEach((skill) => {
          const chip = el('span', 'chip ' + chipClass, skill.skill_name);
          chip.title = skill.category + (skill.description ? ' - ' + skill.description : '');
          row.appendChild(chip);
        });
      }
      group.appendChild(row);
      return group;
    }

    function buildCard(student) {
      const card = el('article', 'card student-card');

      const head = el('div', 'student-head');
      const avatar = el('div', 'avatar', initials(student.name));
      avatar.setAttribute('aria-hidden', 'true');
      const info = el('div');
      info.appendChild(el('h3', 'student-name', student.name));
      if (student.college) info.appendChild(el('p', 'muted small', student.college));
      head.appendChild(avatar);
      head.appendChild(info);
      card.appendChild(head);

      if (student.avg_rating !== null && student.avg_rating !== undefined) {
        const plural = student.review_count === 1 ? '' : 's';
        const rating = el('p', 'small');
        rating.appendChild(el('span', 'rating', '\u2605 ' + student.avg_rating));
        rating.appendChild(el('span', 'muted', ' (' + student.review_count + ' review' + plural + ')'));
        card.appendChild(rating);
      } else {
        card.appendChild(el('p', 'muted small', 'No reviews yet'));
      }

      if (student.bio) {
        const bio = student.bio.length > 140 ? student.bio.slice(0, 140) + '\u2026' : student.bio;
        card.appendChild(el('p', 'student-bio', bio));
      }

      card.appendChild(skillGroup('Can teach', student.teach_skills, 'chip-teach'));
      card.appendChild(skillGroup('Wants to learn', student.learn_skills, 'chip-learn'));

      const btn = el('button', 'btn btn-primary btn-block', 'Request swap');
      btn.type = 'button';
      if (!canSwap) {
        btn.disabled = true;
        btn.title = 'Add a skill you can teach first';
      } else if (student.teach_skills.length === 0) {
        btn.disabled = true;
        btn.title = 'This student has no skills to teach yet';
      } else {
        btn.addEventListener('click', () => openSwap(student));
      }
      card.appendChild(btn);
      return card;
    }

    function render(students) {
      results.textContent = '';
      if (students.length === 0) {
        results.appendChild(el('p', 'empty', 'No students match your search. Try different keywords or clear the filters.'));
        countEl.textContent = '0 students found';
        return;
      }
      students.forEach((student) => results.appendChild(buildCard(student)));
      countEl.textContent = students.length + ' student' + (students.length === 1 ? '' : 's') + ' found';
    }

    function showFetchError() {
      results.textContent = '';
      results.appendChild(el('p', 'empty', 'Could not load students. Please check your connection and try again.'));
      countEl.textContent = '';
    }

    function updateUrl(params) {
      const qs = params.toString();
      try {
        window.history.replaceState(null, '', window.location.pathname + (qs ? '?' + qs : ''));
      } catch (e) { /* ignore */ }
    }

    function load() {
      const params = new URLSearchParams();
      const q = searchInput.value.trim();
      if (q) params.set('q', q);
      if (categorySelect.value) params.set('category', categorySelect.value);
      updateUrl(params);

      requestSeq += 1;
      const mySeq = requestSeq;
      if (controller) controller.abort();
      controller = 'AbortController' in window ? new AbortController() : null;
      countEl.textContent = 'Searching\u2026';

      const qs = params.toString();
      fetch(apiUrl + (qs ? '?' + qs : ''), {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
        signal: controller ? controller.signal : undefined,
      })
        .then((res) => {
          if (res.status === 401 || res.status === 403) {
            window.location.reload();
            throw new Error('auth');
          }
          if (!res.ok) throw new Error('HTTP ' + res.status);
          return res.json();
        })
        .then((data) => {
          if (mySeq === requestSeq) render(data.students || []);
        })
        .catch((err) => {
          if (err && (err.name === 'AbortError' || err.message === 'auth')) return;
          if (mySeq === requestSeq) showFetchError();
        });
    }

    function openSwap(student) {
      if (!swapModal) return;
      partnerEl.textContent = student.name;
      receiverInput.value = student.id;

      requestedSelect.textContent = '';
      const placeholder = document.createElement('option');
      placeholder.value = '';
      placeholder.disabled = true;
      placeholder.selected = true;
      placeholder.textContent = 'Choose their skill\u2026';
      requestedSelect.appendChild(placeholder);
      student.teach_skills.forEach((skill) => {
        const opt = document.createElement('option');
        opt.value = skill.id;
        opt.textContent = skill.skill_name + ' (' + skill.category + ')';
        requestedSelect.appendChild(opt);
      });

      offeredSelect.selectedIndex = 0;
      $all('input, select', swapForm).forEach((field) => {
        if (field.type !== 'hidden') clearError(field);
      });
      openModal(swapModal);
    }

    searchInput.addEventListener('input', () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(load, 300);
    });
    searchInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        clearTimeout(debounceTimer);
        load();
      }
    });
    categorySelect.addEventListener('change', load);
    clearBtn.addEventListener('click', () => {
      searchInput.value = '';
      categorySelect.value = '';
      clearTimeout(debounceTimer);
      load();
      searchInput.focus();
    });

    load();
  }

  /* ------------------------------------------------------------------
   * Chat modal (dashboard)
   * ---------------------------------------------------------------- */
  function initChat() {
    const modal = $('#chat-modal');
    if (!modal) return;

    const titleEl = $('#chat-title');
    const box = $('#chat-messages');
    const note = $('#chat-note');
    const form = $('#chat-form');
    const input = $('#chat-input');
    const sendBtn = $('button[type="submit"]', form);
    const POLL_MS = 4000;

    let messagesUrl = null;
    let lastId = 0;
    let pollTimer = null;
    let sending = false;
    let rendered = new Set();

    function setNote(text, isError) {
      note.textContent = text || '';
      note.classList.toggle('error', Boolean(isError));
    }

    function refreshEmptyState() {
      const empty = $('.chat-empty', box);
      if (rendered.size === 0 && !empty) {
        box.appendChild(el('p', 'chat-empty', 'No messages yet. Say hello!'));
      } else if (rendered.size > 0 && empty) {
        empty.remove();
      }
    }

    function addMessages(list, forceScroll) {
      const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
      list.forEach((msg) => {
        if (rendered.has(msg.id)) return;
        rendered.add(msg.id);
        lastId = Math.max(lastId, msg.id);

        const bubble = el('div', 'chat-msg ' + (msg.is_mine ? 'mine' : 'theirs'));
        bubble.appendChild(el('div', 'chat-meta', (msg.is_mine ? 'You' : msg.sender_name) + ' \u00b7 ' + msg.created_at));
        bubble.appendChild(el('div', 'chat-text', msg.message_text));
        box.appendChild(bubble);
      });
      refreshEmptyState();
      if (forceScroll || nearBottom) box.scrollTop = box.scrollHeight;
    }

    function fetchMessages(initial) {
      if (!messagesUrl) return;
      const requestUrl = messagesUrl;
      fetch(requestUrl + '?after_id=' + lastId, {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      })
        .then((res) => {
          if (res.status === 401 || res.status === 403) {
            window.location.reload();
            throw new Error('auth');
          }
          if (!res.ok) throw new Error('HTTP ' + res.status);
          return res.json();
        })
        .then((data) => {
          if (requestUrl !== messagesUrl) return;
          addMessages(data.messages || [], initial);
          if (initial) setNote('');
        })
        .catch((err) => {
          if (err && err.message === 'auth') return;
          if (initial && requestUrl === messagesUrl) setNote('Could not load messages.', true);
        });
    }

    function stopPolling() {
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = null;
    }

    document.addEventListener('click', (event) => {
      const btn = event.target.closest('.js-open-chat');
      if (!btn) return;

      stopPolling();
      messagesUrl = btn.getAttribute('data-messages-url');
      titleEl.textContent = btn.getAttribute('data-chat-title') || 'Messages';
      lastId = 0;
      rendered = new Set();
      box.textContent = '';
      refreshEmptyState();
      setNote(btn.getAttribute('data-swap-status') === 'completed'
        ? 'This swap is completed. You can still chat.' : '');
      input.value = '';

      openModal(modal);
      fetchMessages(true);
      pollTimer = setInterval(() => {
        if (!document.hidden) fetchMessages(false);
      }, POLL_MS);
    });

    modal.addEventListener('modal:close', () => {
      stopPolling();
      messagesUrl = null;
    });

    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const text = input.value.trim();
      if (!text || sending || !messagesUrl) return;

      sending = true;
      sendBtn.disabled = true;
      const requestUrl = messagesUrl;

      fetch(requestUrl, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
          'X-CSRF-Token': CSRF_TOKEN,
        },
        body: JSON.stringify({ message_text: text }),
      })
        .then((res) =>
          res.json().catch(() => ({})).then((data) => ({ ok: res.ok, status: res.status, data }))
        )
        .then((result) => {
          if (result.status === 401 || result.status === 403) {
            window.location.reload();
            return;
          }
          if (!result.ok) {
            setNote(result.data.error || 'Could not send your message.', true);
            return;
          }
          if (requestUrl === messagesUrl) {
            addMessages([result.data.message], true);
            input.value = '';
            setNote('');
          }
        })
        .catch(() => setNote('Network error. Your message was not sent.', true))
        .then(() => {
          sending = false;
          sendBtn.disabled = false;
          input.focus();
        });
    });
  }

  /* ------------------------------------------------------------------
   * Admin: tabs + table filters
   * ---------------------------------------------------------------- */
  function initAdmin() {
    const tabButtons = $all('.tab-btn[data-tab-target]');
    if (tabButtons.length) {
      const STORAGE_KEY = 'skillswap-admin-tab';

      const activate = (targetId) => {
        tabButtons.forEach((btn) => {
          const on = btn.getAttribute('data-tab-target') === targetId;
          btn.classList.toggle('active', on);
          btn.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        $all('.tab-panel').forEach((panel) => panel.classList.toggle('active', panel.id === targetId));
        try { sessionStorage.setItem(STORAGE_KEY, targetId); } catch (e) { /* ignore */ }
      };

      tabButtons.forEach((btn) => {
        btn.addEventListener('click', () => activate(btn.getAttribute('data-tab-target')));
      });

      let saved = null;
      try { saved = sessionStorage.getItem(STORAGE_KEY); } catch (e) { /* ignore */ }
      if (saved && document.getElementById(saved)) activate(saved);
    }

    $all('input.table-filter[data-filter-table]').forEach((filterInput) => {
      const table = document.getElementById(filterInput.getAttribute('data-filter-table'));
      if (!table) return;
      filterInput.addEventListener('input', () => {
        const term = filterInput.value.trim().toLowerCase();
        $all('tbody tr', table).forEach((row) => {
          if (row.querySelector('td.empty')) return;
          row.hidden = term !== '' && row.textContent.toLowerCase().indexOf(term) === -1;
        });
      });
    });
  }

  /* ------------------------------------------------------------------
   * Boot
   * ---------------------------------------------------------------- */
  function init() {
    initNav();
    initFlash();
    initModals();
    initForms();
    initExplore();
    initChat();
    initAdmin();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();