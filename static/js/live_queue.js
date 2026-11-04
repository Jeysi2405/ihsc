/**
 * IHSC ClinicOS — Live Queue Controller via Server-Sent Events (SSE)
 * Automatically syncs workstation queues in real-time without full page reloads.
 * Fallbacks to 15s polling if EventSource is not supported or stream drops.
 */

class LiveQueueManager {
  constructor(options) {
    this.stationCode = options.stationCode || '';
    this.searchQuery = options.searchQuery || '';
    this.tableBodyId = options.tableBodyId || 'queueTableBody';
    this.tableWrapperId = options.tableWrapperId || 'queueTableWrapper';
    this.emptyStateId = options.emptyStateId || 'queueEmptyState';
    this.statusPillId = options.statusPillId || 'liveStatusPill';
    this.statusTextId = options.statusTextId || 'liveStatusText';
    this.isLab = Boolean(options.isLab);

    this.streamUrl = `/stream/queue/${encodeURIComponent(this.stationCode)}${this.searchQuery ? '?q=' + encodeURIComponent(this.searchQuery) : ''}`;
    this.pollUrl = `/stream/queue/${encodeURIComponent(this.stationCode)}/poll${this.searchQuery ? '?q=' + encodeURIComponent(this.searchQuery) : ''}`;

    this.eventSource = null;
    this.pollTimer = null;
    this.reconnectTimer = null;
    this.knownIds = new Set();
    this.isInitialized = false;

    this.init();
  }

  init() {
    this.collectExistingIds();
    this.updateStatus('connecting', 'Connecting...');

    if ('EventSource' in window) {
      this.connectSSE();
    } else {
      console.warn('EventSource not supported. Falling back to polling mode.');
      this.startPolling();
    }
  }

  collectExistingIds() {
    const tbody = document.getElementById(this.tableBodyId);
    if (!tbody) return;
    tbody.querySelectorAll('tr[data-encounter-id]').forEach(tr => {
      const id = tr.getAttribute('data-encounter-id');
      if (id) this.knownIds.add(id);
    });
  }

  updateStatus(state, label) {
    const pill = document.getElementById(this.statusPillId);
    const text = document.getElementById(this.statusTextId);
    if (!pill) return;

    pill.classList.remove('is-live', 'is-reconnecting', 'is-polling');
    if (state === 'live') {
      pill.classList.add('is-live');
    } else if (state === 'reconnecting') {
      pill.classList.add('is-reconnecting');
    } else if (state === 'polling') {
      pill.classList.add('is-polling');
    }

    if (text) {
      text.textContent = label;
    }
  }

  connectSSE() {
    if (this.eventSource) {
      try { this.eventSource.close(); } catch (_) {}
    }

    try {
      this.eventSource = new EventSource(this.streamUrl);

      this.eventSource.onopen = () => {
        this.updateStatus('live', 'Live Queue');
        if (this.reconnectTimer) {
          clearTimeout(this.reconnectTimer);
          this.reconnectTimer = null;
        }
      };

      this.eventSource.addEventListener('queue_update', (e) => {
        try {
          const payload = JSON.parse(e.data);
          this.handleQueueData(payload);
        } catch (err) {
          console.error('Failed to parse SSE payload:', err);
        }
      });

      this.eventSource.addEventListener('reconnect', () => {
        this.reconnect();
      });

      this.eventSource.onerror = () => {
        this.updateStatus('reconnecting', 'Reconnecting...');
        this.reconnect();
      };
    } catch (err) {
      console.error('SSE initialization error:', err);
      this.startPolling();
    }
  }

  reconnect() {
    if (this.reconnectTimer) return;
    if (this.eventSource) {
      try { this.eventSource.close(); } catch (_) {}
      this.eventSource = null;
    }

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connectSSE();
    }, 3500);
  }

  startPolling() {
    this.updateStatus('polling', 'Live (Polling)');
    if (this.pollTimer) clearInterval(this.pollTimer);

    const poll = async () => {
      try {
        const res = await fetch(this.pollUrl, {
          headers: { 'Accept': 'application/json' }
        });
        if (res.ok) {
          const payload = await res.json();
          this.handleQueueData(payload);
          this.updateStatus('polling', 'Live (Polling)');
        }
      } catch (err) {
        this.updateStatus('reconnecting', 'Retrying...');
      }
    };

    poll();
    this.pollTimer = setInterval(poll, 15000);
  }

  handleQueueData(payload) {
    const encounters = payload.encounters || [];
    const isInitial = payload.initial && !this.isInitialized;

    const newlyAddedIds = [];
    encounters.forEach(enc => {
      const encId = String(enc.encounter_id);
      if (this.isInitialized && !this.knownIds.has(encId)) {
        newlyAddedIds.push(encId);
      }
    });

    this.renderQueueTable(encounters, newlyAddedIds);

    // Update known set
    this.knownIds = new Set(encounters.map(e => String(e.encounter_id)));
    this.isInitialized = true;

    // Toast notification for newly arrived patients
    if (newlyAddedIds.length > 0 && window.flashManager) {
      const patientLabel = newlyAddedIds.length === 1 ? 'New patient added to queue' : `${newlyAddedIds.length} new patients added to queue`;
      window.flashManager.showToast(patientLabel, 'info', 3000);
    }
  }

  renderQueueTable(encounters, newlyAddedIds) {
    const tableWrapper = document.getElementById(this.tableWrapperId);
    const emptyState = document.getElementById(this.emptyStateId);
    const tbody = document.getElementById(this.tableBodyId);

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
    encounters.forEach(e => {
      const isNew = newlyAddedIds.includes(String(e.encounter_id));
      html += this.isLab ? this.buildLabRow(e, isNew) : this.buildGenericRow(e, isNew);
    });

    tbody.innerHTML = html;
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
      statusCell = `
        <div class="status-locked-box" title="${this.escapeHtml(e.lock_reason || 'Prerequisite station must be completed first.')}">
          <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/>
          </svg>
          <span>${this.escapeHtml(e.lock_reason || 'Prerequisite station must be completed first.')}</span>
        </div>`;
    } else if (e.station_result_status === 'Within Range' || e.workflow_status === 'Completed') {
      statusCell = `<span class="badge badge-completed">Passed</span>`;
    } else {
      statusCell = `<span class="badge badge-in-progress">Pending Examination</span>`;
    }

    let actionCell = '';
    if (e.is_locked) {
      actionCell = `
        <button class="btn-locked-icon" title="${this.escapeHtml(e.lock_reason || 'Prerequisite station incomplete')}" disabled aria-label="Locked">
          <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/>
          </svg>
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
              <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
              </svg>
            </a>`;
        } else if (this.stationCode === 'AUDIO') {
          actionCell += `
            <a href="/station/print/form022/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 022: Audiometry Report">
              <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
                <path stroke-linecap="round" stroke-linejoin="round" d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z"/>
              </svg>
            </a>`;
        }
      } else {
        actionCell = `
          <a href="${enterUrl}" class="btn btn-primary btn-compact" title="Enter Examination">
            <span>Enter</span>
            <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
              <path stroke-linecap="round" stroke-linejoin="round" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
          </a>`;
      }
    }

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td>
          <code class="font-mono" style="font-weight: 700; color: var(--primary-600); background: var(--primary-50); padding: 0.2rem 0.5rem; border-radius: var(--radius-xs); border: 1px solid var(--primary-200);">${this.escapeHtml(e.patient_number)}</code>
        </td>
        <td><strong>${this.escapeHtml(e.last_name)}, ${this.escapeHtml(e.first_name)}</strong></td>
        <td>${this.escapeHtml(e.gender)} <span style="color: var(--slate-400);">&bull;</span> ${this.escapeHtml(e.dob)}</td>
        <td>${this.escapeHtml(e.agency_name)}</td>
        <td><span class="package-tag">${this.escapeHtml(e.package_name)}</span></td>
        <td>${statusCell}</td>
        <td class="action-cell">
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
      statusCell = `
        <div class="status-locked-box" title="Prerequisite Station Incomplete">
          <svg width="14" height="14" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/>
          </svg>
          <span>Prerequisite station must be completed first.</span>
        </div>`;
    } else if (e.lab_status === 'Within Range') {
      statusCell = `<span class="badge badge-completed">Within Range</span>`;
    } else if (e.lab_status === 'For Medical Review') {
      statusCell = `<span class="badge badge-in-progress" style="background-color: #fff7ed; color: #c2410c; border-color: #fed7aa;">For Review</span>`;
    } else if (e.has_submitted_sample) {
      statusCell = `<span class="badge badge-pending">Sample Submitted</span>`;
    } else {
      statusCell = `<span class="badge badge-in-progress">Pending Specimen</span>`;
    }

    let actionCell = '';
    if (e.is_locked) {
      actionCell = `
        <button class="btn-locked-icon" title="Prerequisite station incomplete" disabled aria-label="Locked">
          <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"/>
          </svg>
        </button>`;
    } else {
      if (!e.has_submitted_sample) {
        actionCell += `
          <form action="/station/lab/receive_specimen/${e.encounter_id}" method="POST" style="display: inline; margin: 0;">
            <button type="submit" class="btn btn-secondary btn-compact" title="Mark sample as received & validate route clearance" style="font-weight: 700; color: var(--primary-700); border-color: var(--primary-200); background-color: var(--primary-50);">
              <span>Receive Sample</span>
            </button>
          </form>`;
      }

      actionCell += `
        <a href="/station/lab/entry/${e.encounter_id}" class="btn btn-primary btn-compact" title="${e.lab_status ? 'Edit Results' : 'Enter Results'}">
          <span>${e.lab_status ? 'Edit' : 'Enter'}</span>
        </a>
        <a href="/station/lab/request_slip/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 003: Lab Request Slip">
          <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z"/>
          </svg>
        </a>
        <a href="/station/lab/print_form007/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Form 007">
          <svg width="16" height="16" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="2">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
          </svg>
        </a>`;
    }

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td>
          <code class="font-mono" style="font-weight: 700; color: var(--primary-600); background: var(--primary-50); padding: 0.2rem 0.5rem; border-radius: var(--radius-xs); border: 1px solid var(--primary-200);">${this.escapeHtml(e.patient_number)}</code>
        </td>
        <td><strong>${this.escapeHtml(e.last_name)}, ${this.escapeHtml(e.first_name)}</strong></td>
        <td>${this.escapeHtml(e.gender)} <span style="color: var(--slate-400);">&bull;</span> ${this.escapeHtml(e.dob)}</td>
        <td>${this.escapeHtml(e.agency_name)}</td>
        <td><span class="package-tag">${this.escapeHtml(e.package_name)}</span></td>
        <td>${statusCell}</td>
        <td class="action-cell">
          <div class="action-btn-group">
            ${actionCell}
          </div>
        </td>
      </tr>
    `;
  }
}

window.LiveQueueManager = LiveQueueManager;

