/**
 * IHSC ClinicOS — Live Workstation Queue Controller
 * Real-time queue synchronization via Server-Sent Events (SSE) with silent background polling fallback.
 * Follows DESIGN_SYSTEM.md semantic pills, tabular-nums alignment, and non-blocking toast alerts.
 */

class LiveQueueManager {
  constructor(options = {}) {
    this.stationCode = options.stationCode || '';
    this.searchQuery = options.searchQuery || '';
    this.tableBodyId = options.tableBodyId || 'queueTableBody';
    this.tableWrapperId = options.tableWrapperId || 'queueTableWrapper';
    this.emptyStateId = options.emptyStateId || 'queueEmptyState';
    this.isLab = Boolean(options.isLab);

    const qParam = this.searchQuery ? `?q=${encodeURIComponent(this.searchQuery)}` : '';
    this.streamUrl = `/stream/queue/${encodeURIComponent(this.stationCode)}${qParam}`;
    this.pollUrl = `/stream/queue/${encodeURIComponent(this.stationCode)}/poll${qParam}`;

    this.eventSource = null;
    this.pollTimer = null;
    this.reconnectTimer = null;
    this.knownIds = new Set();
    this.isInitialized = false;

    this.init();
  }

  init() {
    this.collectExistingIds();

    if ('EventSource' in window) {
      this.updateStreamStatus('reconnecting');
      this.connectSSE();
    } else {
      this.startPolling();
    }
  }

  updateStreamStatus(state) {
    if (typeof window.setStreamStatus === 'function') {
      window.setStreamStatus(state);
      return;
    }
    const dot = document.getElementById('liveStreamStatusDot');
    if (!dot) return;

    dot.dataset.streamState = state;
    dot.classList.remove('status-connected', 'status-polling', 'status-reconnecting', 'status-offline');
    dot.classList.add(`status-${state}`);

    const labels = {
      connected: 'Live queue connected (SSE)',
      polling: 'Live queue syncing (Polling)',
      reconnecting: 'Reconnecting live queue...',
      offline: 'Queue stream offline'
    };
    const label = labels[state] || state;
    dot.setAttribute('title', label);
    dot.setAttribute('aria-label', label);
  }

  collectExistingIds() {
    const tbody = document.getElementById(this.tableBodyId);
    if (!tbody) return;
    tbody.querySelectorAll('tr[data-encounter-id]').forEach((tr) => {
      const id = tr.getAttribute('data-encounter-id');
      if (id) this.knownIds.add(id);
    });
  }

  getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta) return meta.getAttribute('content') || '';
    const input = document.querySelector('input[name="csrf_token"]');
    if (input) return input.value || '';
    return '';
  }

  connectSSE() {
    if (this.eventSource) {
      try { this.eventSource.close(); } catch (_) {}
      this.eventSource = null;
    }

    try {
      this.eventSource = new EventSource(this.streamUrl);

      this.eventSource.onopen = () => {
        if (this.reconnectTimer) {
          clearTimeout(this.reconnectTimer);
          this.reconnectTimer = null;
        }
        if (this.pollTimer) {
          clearInterval(this.pollTimer);
          this.pollTimer = null;
        }
        this.updateStreamStatus('connected');
      };

      this.eventSource.addEventListener('queue_update', (e) => {
        try {
          const payload = JSON.parse(e.data);
          this.updateStreamStatus('connected');
          this.handleQueueData(payload);
        } catch (err) {
          console.error('Failed to parse SSE payload:', err);
        }
      });

      this.eventSource.addEventListener('reconnect', () => {
        this.updateStreamStatus('reconnecting');
        this.reconnect();
      });

      this.eventSource.onerror = () => {
        // Close failed EventSource and switch seamlessly to background polling
        try { this.eventSource.close(); } catch (_) {}
        this.eventSource = null;
        this.updateStreamStatus('polling');
        this.startPolling();
      };
    } catch (err) {
      this.startPolling();
    }
  }

  reconnect() {
    if (this.reconnectTimer) return;
    if (this.eventSource) {
      try { this.eventSource.close(); } catch (_) {}
      this.eventSource = null;
    }
    this.updateStreamStatus('reconnecting');

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connectSSE();
    }, 4000);
  }

  startPolling() {
    if (this.pollTimer) return;
    this.updateStreamStatus('polling');

    const poll = async () => {
      try {
        const res = await fetch(this.pollUrl, {
          headers: { 'Accept': 'application/json' }
        });
        if (res.ok) {
          const payload = await res.json();
          this.updateStreamStatus('polling');
          this.handleQueueData(payload);
        } else {
          this.updateStreamStatus('reconnecting');
        }
      } catch (_) {
        this.updateStreamStatus('reconnecting');
      }
    };

    poll();
    this.pollTimer = setInterval(poll, 5000);
  }

  handleQueueData(payload) {
    const encounters = payload.encounters || [];
    const newlyAddedIds = [];
    const newlyAddedEncounters = [];

    encounters.forEach((enc) => {
      const encId = String(enc.encounter_id);
      if (this.isInitialized && !this.knownIds.has(encId)) {
        newlyAddedIds.push(encId);
        newlyAddedEncounters.push(enc);
      }
    });

    this.renderQueueTable(encounters, newlyAddedIds);

    // Update known set
    this.knownIds = new Set(encounters.map((e) => String(e.encounter_id)));
    this.isInitialized = true;

    // Non-blocking toast notification for newly arrived patients (FlashNotificationManager sets textContent safely)
    if (newlyAddedEncounters.length > 0 && window.flashManager && typeof window.flashManager.showToast === 'function') {
      let patientLabel = '';
      if (newlyAddedEncounters.length === 1) {
        const p = newlyAddedEncounters[0];
        const fullName = `${p.last_name || ''}, ${p.first_name || ''}`;
        const uid = p.patient_number || '';
        patientLabel = `New patient in queue: ${fullName} (${uid})`;
      } else {
        patientLabel = `${newlyAddedEncounters.length} new patients added to queue`;
      }
      window.flashManager.showToast(patientLabel, 'info', 3500);
    }
  }

  renderQueueTable(encounters, newlyAddedIds) {
    const tableWrapper = document.getElementById(this.tableWrapperId);
    const emptyState = document.getElementById(this.emptyStateId);
    const tbody = document.getElementById(this.tableBodyId);

    // Dynamically update the patient/specimen counter badge in the header
    const countPill = document.querySelector('.queue-count-pill');
    if (countPill) {
      countPill.classList.add('tabular-nums');
      const countLabel = this.isLab
        ? (encounters.length === 1 ? '1 Specimen' : `${encounters.length} Specimens`)
        : (encounters.length === 1 ? '1 Patient' : `${encounters.length} Patients`);
      countPill.textContent = countLabel;
    }

    if (!tbody) return;

    if (encounters.length === 0) {
      if (tableWrapper) tableWrapper.style.display = 'none';
      if (emptyState) emptyState.style.display = 'block';
      tbody.innerHTML = '';
      return;
    }

    if (tableWrapper) tableWrapper.style.display = '';
    if (emptyState) emptyState.style.display = 'none';

    let html = '';
    encounters.forEach((e) => {
      const isNew = newlyAddedIds.includes(String(e.encounter_id));
      html += this.isLab ? this.buildLabRow(e, isNew) : this.buildGenericRow(e, isNew);
    });

    tbody.innerHTML = html;
    this.hydrateIcons(tbody);
    this.reapplyActiveFilter();
  }

  hydrateIcons(container) {
    if (typeof window.hydrateLucideIcons === 'function') {
      window.hydrateLucideIcons(container);
    } else if (typeof window.initLucideIcons === 'function') {
      window.initLucideIcons(container);
    } else if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }

    // Fallback inline SVG hydration if no external/global hydrator replaced <i data-lucide>
    const fallbackSvgs = {
      'lock': '<svg class="lucide" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
      'printer': '<svg class="lucide" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><path d="M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6"/><rect x="6" y="14" width="12" height="8" rx="1"/></svg>',
      'arrow-right': '<svg class="lucide" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>',
      'flask-conical': '<svg class="lucide" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 2v7.527a2 2 0 0 1-.211.896L4.72 20.55a1 1 0 0 0 .9 1.45h12.76a1 1 0 0 0 .9-1.45l-5.069-10.127A2 2 0 0 1 14 9.527V2"/><path d="M8.5 2h7"/><path d="M7 16h10"/></svg>',
      'file-text': '<svg class="lucide" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/></svg>'
    };

    if (!container) return;
    container.querySelectorAll('i[data-lucide]').forEach((el) => {
      if (el.children.length > 0) return;
      const iconName = el.getAttribute('data-lucide');
      if (fallbackSvgs[iconName]) {
        el.outerHTML = fallbackSvgs[iconName];
      }
    });
  }

  reapplyActiveFilter() {
    const localInput = document.getElementById('stationSearchInput') || document.querySelector('.search-toolbar input[name="q"]');
    const globalInput = document.getElementById('globalPatientSearch');
    const query = (globalInput && globalInput.value) || (localInput && localInput.value) || '';
    if (query && typeof window.filterLiveQueueRows === 'function') {
      window.filterLiveQueueRows(query);
    }
  }

  escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  buildGenericRow(e, isNew) {
    const rowClass = isNew ? 'row-newly-added' : '';
    let statusCell = '';

    if (e.is_locked) {
      const reason = this.escapeHtml(e.lock_reason || 'Route Locked');
      statusCell = `
        <span class="badge badge-route-locked rounded-pill px-2 py-1 fw-semibold small" title="${reason}">
          <i data-lucide="lock" style="width: 13px; height: 13px;"></i>
          <span>${reason}</span>
        </span>`;
    } else if (e.station_result_status === 'Needs Correction') {
      statusCell = `<span class="badge badge-retest rounded-pill px-2 py-1 fw-semibold small">Pending Re-Test</span>`;
    } else if (['For Medical Review', 'For Review', 'Flagged', 'Abnormal'].includes(e.station_result_status)) {
      statusCell = `<span class="badge badge-retest rounded-pill px-2 py-1 fw-semibold small">For Medical Review</span>`;
    } else if (['Within Range', 'Normal', 'Passed', 'Completed'].includes(e.station_result_status) || e.workflow_status === 'Completed') {
      statusCell = `<span class="badge badge-normal rounded-pill px-2 py-1 fw-semibold small">Normal / Cleared</span>`;
    } else {
      statusCell = `<span class="badge badge-in-progress rounded-pill px-2 py-1 fw-semibold small">In Progress</span>`;
    }

    let actionCell = '';
    if (e.is_locked) {
      actionCell = `
        <button type="button" class="btn-locked-icon" title="${this.escapeHtml(e.lock_reason || 'Prerequisite station incomplete')}" disabled aria-label="Locked">
          <i data-lucide="lock" style="width: 15px; height: 15px;"></i>
        </button>`;
    } else {
      const enterUrl = `/station/enter/${encodeURIComponent(this.stationCode)}/${e.encounter_id}`;
      if (e.station_result_status) {
        actionCell = `
          <a href="${enterUrl}" class="btn btn-primary btn-compact" title="Edit Results">
            <span>Edit</span>
          </a>`;
        if (this.stationCode === 'XRAY') {
          actionCell += `
            <a href="/station/print/form020/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 020: Chest X-Ray Report">
              <i data-lucide="printer" style="width: 16px; height: 16px;"></i>
            </a>`;
        } else if (this.stationCode === 'AUDIO') {
          actionCell += `
            <a href="/station/print/form022/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 022: Audiometry Report">
              <i data-lucide="printer" style="width: 16px; height: 16px;"></i>
            </a>`;
        }
      } else {
        actionCell = `
          <a href="${enterUrl}" class="btn btn-primary btn-compact" title="Enter Examination">
            <span>Enter</span>
            <i data-lucide="arrow-right" style="width: 14px; height: 14px;"></i>
          </a>`;
      }
    }

    const regTime = e.registered_at
      ? `<div class="small tabular-nums" style="color: var(--ihsc-muted, #64748b); font-size: 0.75rem;">${this.escapeHtml(e.registered_at)}</div>`
      : '';

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td class="py-2 px-3">
          <code class="font-mono tabular-nums fw-bold" style="color: var(--ihsc-navy, #1e3a8a); background: transparent; padding: 0; border: none; white-space: nowrap;">${this.escapeHtml(e.patient_number)}</code>
        </td>
        <td class="py-2 px-3">
          <strong style="color: var(--ihsc-text, #0f172a);">${this.escapeHtml(e.last_name)}, ${this.escapeHtml(e.first_name)}</strong>
          ${regTime}
        </td>
        <td class="py-2 px-3">
          ${this.escapeHtml(e.gender)} <span style="color: var(--ihsc-muted, #64748b);">&bull;</span> <span class="tabular-nums">${this.escapeHtml(e.dob)}</span>
        </td>
        <td class="py-2 px-3">${this.escapeHtml(e.agency_name)}</td>
        <td class="py-2 px-3"><span class="package-tag">${this.escapeHtml(e.package_name)}</span></td>
        <td class="py-2 px-3">${statusCell}</td>
        <td class="action-cell py-2 px-3">
          <div class="action-btn-group">
            ${actionCell}
          </div>
        </td>
      </tr>
    `;
  }

  buildLabRow(e, isNew) {
    const rowClass = isNew ? 'row-newly-added' : '';
    let statusCell = '';

    if (e.is_locked) {
      const reason = this.escapeHtml(e.lock_reason || 'Route Locked');
      statusCell = `
        <span class="badge badge-route-locked rounded-pill px-2 py-1 fw-semibold small" title="${reason}">
          <i data-lucide="lock" style="width: 13px; height: 13px;"></i>
          <span>${reason}</span>
        </span>`;
    } else if (e.lab_status === 'Needs Correction') {
      statusCell = `<span class="badge badge-retest rounded-pill px-2 py-1 fw-semibold small">Pending Re-Test</span>`;
    } else if (['For Medical Review', 'For Review', 'Flagged', 'Abnormal'].includes(e.lab_status)) {
      statusCell = `<span class="badge badge-retest rounded-pill px-2 py-1 fw-semibold small">For Medical Review</span>`;
    } else if (['Within Range', 'Completed', 'Passed', 'Normal'].includes(e.lab_status)) {
      statusCell = `<span class="badge badge-normal rounded-pill px-2 py-1 fw-semibold small">Normal / Cleared</span>`;
    } else if (e.has_submitted_sample) {
      statusCell = `<span class="badge badge-in-progress rounded-pill px-2 py-1 fw-semibold small">Sample Submitted</span>`;
    } else {
      statusCell = `<span class="badge badge-pending-station rounded-pill px-2 py-1 fw-semibold small">Pending Specimen</span>`;
    }

    let actionCell = '';
    if (e.is_locked) {
      actionCell = `
        <button type="button" class="btn-locked-icon" title="${this.escapeHtml(e.lock_reason || 'Prerequisite station incomplete')}" disabled aria-label="Locked">
          <i data-lucide="lock" style="width: 15px; height: 15px;"></i>
        </button>`;
    } else {
      if (!e.has_submitted_sample) {
        actionCell += `
          <form action="/station/lab/receive_specimen/${e.encounter_id}" method="POST" style="display: inline; margin: 0;">
            <input type="hidden" name="csrf_token" value="${this.escapeHtml(this.getCsrfToken())}">
            <button type="submit" class="btn btn-secondary btn-compact fw-semibold" title="Mark sample as received & validate route clearance" style="color: var(--ihsc-navy, #1e3a8a); border-color: #bfdbfe; background-color: #eff6ff;">
              <span>Receive Sample</span>
            </button>
          </form>`;
      }

      actionCell += `
        <a href="/station/lab/entry/${e.encounter_id}" class="btn btn-primary btn-compact" title="${e.lab_status ? 'Edit Results' : 'Enter Results'}">
          <span>${e.lab_status ? 'Edit' : 'Enter'}</span>
        </a>
        <a href="/station/print/lab_request/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 003: Lab Request Slip">
          <i data-lucide="flask-conical" style="width: 16px; height: 16px;"></i>
        </a>
        <a href="/station/print/form007/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Form 007">
          <i data-lucide="file-text" style="width: 16px; height: 16px;"></i>
        </a>`;
    }

    const regTime = e.registered_at
      ? `<div class="small tabular-nums" style="color: var(--ihsc-muted, #64748b); font-size: 0.75rem;">${this.escapeHtml(e.registered_at)}</div>`
      : '';

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td class="py-2 px-3">
          <code class="font-mono tabular-nums fw-bold" style="color: var(--ihsc-navy, #1e3a8a); background: transparent; padding: 0; border: none; white-space: nowrap;">${this.escapeHtml(e.patient_number)}</code>
        </td>
        <td class="py-2 px-3">
          <strong style="color: var(--ihsc-text, #0f172a);">${this.escapeHtml(e.last_name)}, ${this.escapeHtml(e.first_name)}</strong>
          ${regTime}
        </td>
        <td class="py-2 px-3">
          ${this.escapeHtml(e.gender)} <span style="color: var(--ihsc-muted, #64748b);">&bull;</span> <span class="tabular-nums">${this.escapeHtml(e.dob)}</span>
        </td>
        <td class="py-2 px-3">${this.escapeHtml(e.agency_name)}</td>
        <td class="py-2 px-3"><span class="package-tag">${this.escapeHtml(e.package_name)}</span></td>
        <td class="py-2 px-3">${statusCell}</td>
        <td class="action-cell py-2 px-3">
          <div class="action-btn-group">
            ${actionCell}
          </div>
        </td>
      </tr>
    `;
  }
}

window.LiveQueueManager = LiveQueueManager;
