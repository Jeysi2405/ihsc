/**
 * IHSC ClinicOS — Live Workstation Queue Controller
 * Real-time queue synchronization via Server-Sent Events (SSE) with silent background polling fallback.
 * Operates seamlessly without intrusive "Connecting" status indicators.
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
      this.connectSSE();
    } else {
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
        // Silently close failed EventSource and switch to background polling
        try { this.eventSource.close(); } catch (_) {}
        this.eventSource = null;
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

    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connectSSE();
    }, 4000);
  }

  startPolling() {
    if (this.pollTimer) return;

    const poll = async () => {
      try {
        const res = await fetch(this.pollUrl, {
          headers: { 'Accept': 'application/json' }
        });
        if (res.ok) {
          const payload = await res.json();
          this.handleQueueData(payload);
        }
      } catch (_) {
        // Silent recovery
      }
    };

    poll();
    this.pollTimer = setInterval(poll, 5000);
  }

  handleQueueData(payload) {
    const encounters = payload.encounters || [];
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

    // Dynamically update the patient/specimen counter badge in the header
    const countPill = document.querySelector('.queue-count-pill');
    if (countPill) {
      const countLabel = this.isLab ? (encounters.length === 1 ? '1 Specimen' : `${encounters.length} Specimens`) : (encounters.length === 1 ? '1 Patient' : `${encounters.length} Patients`);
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
          <span class="material-symbols-sharp" style="font-size: 14px; vertical-align: middle;">lock</span>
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
          <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">lock</span>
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
              <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">print</span>
            </a>`;
        } else if (this.stationCode === 'AUDIO') {
          actionCell += `
            <a href="/station/print/form022/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Print Form 022: Audiometry Report">
              <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">print</span>
            </a>`;
        }
      } else {
        actionCell = `
          <a href="${enterUrl}" class="btn btn-primary btn-compact" title="Enter Examination">
            <span>Enter</span>
            <span class="material-symbols-sharp" style="font-size: 14px; vertical-align: middle;">arrow_forward</span>
          </a>`;
      }
    }

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td>
          <code class="font-mono" style="font-weight: 700; color: var(--primary-600); background: transparent; padding: 0; border: none;">${this.escapeHtml(e.patient_number)}</code>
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
          <span class="material-symbols-sharp" style="font-size: 14px; vertical-align: middle;">lock</span>
          <span>Prerequisite station must be completed first.</span>
        </div>`;
    } else if (['Within Range', 'Completed', 'Passed'].includes(e.lab_status)) {
      statusCell = `<span class="badge badge-completed">Normal</span>`;
    } else if (['For Medical Review', 'For Review'].includes(e.lab_status)) {
      statusCell = `<span class="badge badge-pending">Review</span>`;
    } else if (e.has_submitted_sample) {
      statusCell = `<span class="badge badge-pending">Submitted</span>`;
    } else {
      statusCell = `<span class="badge badge-in-progress">Specimen</span>`;
    }

    let actionCell = '';
    if (e.is_locked) {
      actionCell = `
        <button class="btn-locked-icon" title="Prerequisite station incomplete" disabled aria-label="Locked">
          <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">lock</span>
        </button>`;
    } else {
      if (!e.has_submitted_sample) {
        actionCell += `
          <form action="/station/lab/receive_specimen/${e.encounter_id}" method="POST" style="display: inline; margin: 0;">
            <input type="hidden" name="csrf_token" value="${this.getCsrfToken()}">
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
          <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">science</span>
        </a>
        <a href="/station/lab/print_form007/${e.encounter_id}" target="_blank" class="btn btn-secondary btn-icon-only" title="Form 007">
          <span class="material-symbols-sharp" style="font-size: 16px; vertical-align: middle;">description</span>
        </a>`;
    }

    return `
      <tr data-encounter-id="${e.encounter_id}" class="${rowClass}">
        <td>
          <code class="font-mono" style="font-weight: 700; color: var(--primary-600); background: transparent; padding: 0; border: none;">${this.escapeHtml(e.patient_number)}</code>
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
