/**
 * IHSC ClinicOS — Global Client-Side Controller (static/js/main.js)
 * Architecture: Offline-first Vanilla JS, Zero External CDN Dependencies
 * Features:
 *  - Global CSRF Protection Fetch/AJAX Interceptor
 *  - Smooth Flash & Toast Notification Stack (window.flashManager.showToast)
 *  - Ctrl+K / Cmd+K Global Patient Search & Live Queue Filtering
 *  - Global sessionStorage Form Draft Auto-Save & Unobtrusive Restoration
 *  - Lightweight Bootstrap 5 Offcanvas & Modal Controllers (window.bootstrap)
 *  - Local Inline SVG Icon Hydration for [data-lucide] (window.lucide)
 *  - Live Stream Status Indicator Controller (window.setStreamStatus)
 */

// ==========================================================================
// 1. High-Performance Clinical UI Architecture & Compatibility Stubs
// ==========================================================================
function initFastUI() {
  localStorage.removeItem("ihsc_low_spec_mode");
  localStorage.removeItem("ihsc_theme");
  document.documentElement.setAttribute("data-theme", "light");
  if (localStorage.getItem("ihsc_sidebar_rail") === "true" && window.innerWidth >= 992) {
    const layout = document.getElementById("appLayout");
    if (layout) layout.classList.add("rail-mode");
  }
}

function toggleLowSpecMode() { return false; }
function applyLowSpecMode() {}
function toggleAppTheme() {}

window.toggleLowSpecMode = toggleLowSpecMode;
window.applyLowSpecMode = applyLowSpecMode;
window.toggleAppTheme = toggleAppTheme;

// ==========================================================================
// 2. Global CSRF Fetch & AJAX Interceptor
// ==========================================================================
function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute("content") : "";
}

function initCsrfInterceptor() {
  const csrfToken = getCsrfToken();
  if (!csrfToken) return;

  const originalFetch = window.fetch;
  window.fetch = function (input, init) {
    init = init || {};
    const method = (init.method || "GET").toUpperCase();

    if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
      if (!init.headers) {
        init.headers = {};
      }
      if (init.headers instanceof Headers) {
        if (!init.headers.has("X-CSRFToken")) {
          init.headers.set("X-CSRFToken", csrfToken);
        }
      } else if (Array.isArray(init.headers)) {
        const hasHeader = init.headers.some((h) => h[0].toLowerCase() === "x-csrftoken");
        if (!hasHeader) {
          init.headers.push(["X-CSRFToken", csrfToken]);
        }
      } else {
        if (!init.headers["X-CSRFToken"]) {
          init.headers["X-CSRFToken"] = csrfToken;
        }
      }
    }

    return originalFetch(input, init);
  };
}

// ==========================================================================
// 3. Mobile & Desktop Sidebar Controllers (Collapsible Rail + Mobile Drawer)
// ==========================================================================
function toggleDesktopSidebar() {
  const layout = document.getElementById("appLayout");
  if (!layout) return;
  const isRail = layout.classList.toggle("rail-mode");
  try {
    localStorage.setItem("ihsc_sidebar_rail", isRail ? "true" : "false");
  } catch (e) {}
}

window.toggleDesktopSidebar = toggleDesktopSidebar;

document.addEventListener("keydown", function (e) {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
    const active = document.activeElement;
    if (active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA" || active.isContentEditable)) {
      return;
    }
    e.preventDefault();
    toggleDesktopSidebar();
  }
});

function toggleMobileSidebar(show) {
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const layout = document.getElementById("appLayout");
  const menuBtn = document.querySelector(".mobile-menu-btn");

  let isOpen = false;
  if (sidebar && backdrop) {
    if (show === undefined) {
      isOpen = sidebar.classList.toggle("is-open");
      backdrop.classList.toggle("is-visible");
    } else if (show) {
      sidebar.classList.add("is-open");
      backdrop.classList.add("is-visible");
      isOpen = true;
    } else {
      sidebar.classList.remove("is-open");
      backdrop.classList.remove("is-visible");
      isOpen = false;
    }

    if (layout) layout.classList.toggle("sidebar-collapsed", !isOpen);
    if (menuBtn) {
      menuBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
    }
  }
}

window.toggleMobileSidebar = toggleMobileSidebar;

// ==========================================================================
// 4. Smooth Flash Notification Stack & Toast Manager
// ==========================================================================
window.dismissToast = function (el) {
  if (!el) return;
  const toast = el.closest ? el.closest(".saas-toast") : el;
  if (!toast || toast.dataset.dismissing === "true") return;
  toast.dataset.dismissing = "true";

  toast.style.setProperty("animation", "none", "important");
  toast.style.setProperty("transition", "opacity 0.25s cubic-bezier(0.16, 1, 0.3, 1), transform 0.25s cubic-bezier(0.16, 1, 0.3, 1)", "important");
  toast.style.setProperty("opacity", "0", "important");
  toast.style.setProperty("transform", "translateY(-16px) scale(0.95)", "important");
  toast.style.setProperty("pointer-events", "none", "important");
  toast.classList.add("fade-out");

  setTimeout(() => {
    try {
      toast.remove();
    } catch (e) {
      if (toast.parentElement) {
        toast.parentElement.removeChild(toast);
      }
    }
  }, 260);
};

class FlashNotificationManager {
  constructor() {
    this.container = document.getElementById("globalFlashContainer") || document.querySelector(".global-flash-container");
    if (!this.container) {
      this.container = document.createElement("div");
      this.container.id = "globalFlashContainer";
      this.container.className = "global-flash-container";
      this.container.setAttribute("aria-live", "polite");
      document.body.appendChild(this.container);
    }
    this.initExistingToasts();
  }

  initExistingToasts() {
    const toasts = document.querySelectorAll(".saas-toast");
    toasts.forEach((toast) => this.setupDismiss(toast));
  }

  setupDismiss(toast, duration = 3500) {
    if (toast.dataset.dismissInit) return;
    toast.dataset.dismissInit = "true";
    let timer = null;
    let maxTimeout = null;

    if (duration > 0) {
      timer = setTimeout(() => this.dismiss(toast), duration);
      maxTimeout = setTimeout(() => this.dismiss(toast), duration + 3000);
    }

    toast.addEventListener("click", () => {
      if (timer) clearTimeout(timer);
      if (maxTimeout) clearTimeout(maxTimeout);
      this.dismiss(toast);
    });

    toast.addEventListener("mouseenter", () => {
      if (timer) clearTimeout(timer);
    });

    toast.addEventListener("mouseleave", () => {
      if (duration > 0 && toast.dataset.dismissing !== "true") {
        timer = setTimeout(() => this.dismiss(toast), 1000);
      }
    });
  }

  dismiss(toast) {
    window.dismissToast(toast);
  }

  showToast(message, type = "info", duration = 3500) {
    const toast = document.createElement("div");
    toast.className = `saas-toast ${type}`;
    toast.setAttribute("role", "alert");

    let iconSvg = "";
    switch (type) {
      case "success":
        iconSvg = `<svg class="saas-toast-icon material-icon" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/>
        </svg>`;
        break;
      case "danger":
      case "error":
        iconSvg = `<svg class="saas-toast-icon material-icon" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>
        </svg>`;
        break;
      case "warning":
        iconSvg = `<svg class="saas-toast-icon material-icon" viewBox="0 0 24 24" fill="currentColor">
          <path d="M1 21h22L12 2 1 21zm12-3h-2v-2h2v2zm0-4h-2v-4h2v4z"/>
        </svg>`;
        break;
      case "info":
      default:
        iconSvg = `<svg class="saas-toast-icon material-icon" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-6h2v6zm0-8h-2V7h2v2z"/>
        </svg>`;
        break;
    }

    toast.innerHTML = `
      <div class="saas-toast-content">
        ${iconSvg}
        <span class="saas-toast-text"></span>
      </div>
      <button type="button" class="saas-toast-close" aria-label="Close notification">
        <svg class="material-icon" viewBox="0 0 24 24" fill="currentColor" width="16" height="16">
          <path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>
        </svg>
      </button>
      <div class="flash-progress-bar"></div>
    `;

    const textSpan = toast.querySelector(".saas-toast-text");
    if (textSpan) textSpan.textContent = String(message == null ? "" : message);

    this.container.appendChild(toast);
    this.setupDismiss(toast, duration);
  }
}

// ==========================================================================
// 5. Dropdown & Form Validation UX
// ==========================================================================
function initDropdowns() {
  document.addEventListener("click", function (e) {
    const toggle = e.target.closest("[data-toggle='dropdown']");
    const activeDropdown = document.querySelector(".dropdown-menu.show");

    if (toggle) {
      e.preventDefault();
      const parent = toggle.closest(".dropdown");
      const menu = parent ? parent.querySelector(".dropdown-menu") : null;
      if (menu) {
        const isShown = menu.classList.contains("show");
        if (activeDropdown && activeDropdown !== menu) {
          activeDropdown.classList.remove("show");
        }
        menu.classList.toggle("show", !isShown);
      }
    } else if (activeDropdown && !e.target.closest(".dropdown-menu")) {
      activeDropdown.classList.remove("show");
    }
  });
}

function initFormValidationUX() {
  let activeBubble = null;
  let activeTimeout = null;

  const removeBubble = () => {
    if (activeBubble) {
      activeBubble.remove();
      activeBubble = null;
    }
    if (activeTimeout) {
      clearTimeout(activeTimeout);
      activeTimeout = null;
    }
  };

  document.addEventListener("invalid", function (e) {
    const field = e.target;
    if (!field || !field.tagName) return;

    e.preventDefault();
    removeBubble();
    field.classList.add("field-invalid");

    let msg = "";
    if (field.validity.valueMissing) {
      const label = document.querySelector(`label[for="${field.id}"]`);
      const name = label ? label.textContent.replace(/[*:]/g, "").trim() : (field.getAttribute("placeholder") || "This field");
      msg = `${name} is required.`;
    } else if (field.validity.typeMismatch) {
      msg = `Please enter a valid ${field.type}.`;
    } else if (field.validity.patternMismatch) {
      msg = field.getAttribute("title") || "Please match the requested format.";
    } else if (field.validity.tooShort) {
      msg = `Must be at least ${field.getAttribute("minlength")} characters.`;
    } else if (field.validity.rangeUnderflow) {
      msg = `Value must be at least ${field.getAttribute("min")}.`;
    } else if (field.validity.rangeOverflow) {
      msg = `Value must not exceed ${field.getAttribute("max")}.`;
    } else {
      msg = field.validationMessage || "Please enter a valid value.";
    }

    const bubble = document.createElement("div");
    bubble.className = "validation-hint-bubble";
    bubble.setAttribute("role", "tooltip");
    bubble.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" style="flex-shrink:0;">
        <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>
      </svg>
      <span></span>
    `;
    const span = bubble.querySelector("span");
    if (span) span.textContent = msg;

    document.body.appendChild(bubble);
    activeBubble = bubble;

    const rect = field.getBoundingClientRect();
    const top = rect.bottom + window.scrollY + 6;
    const left = Math.max(12, Math.min(rect.left + window.scrollX, window.innerWidth - 300));
    bubble.style.top = `${top}px`;
    bubble.style.left = `${left}px`;

    field.scrollIntoView({ behavior: "smooth", block: "center" });
    try {
      field.focus({ preventScroll: true });
    } catch (_) {
      field.focus();
    }

    activeTimeout = setTimeout(removeBubble, 4000);

    const clearInvalid = () => {
      field.classList.remove("field-invalid");
      removeBubble();
      field.removeEventListener("input", clearInvalid);
      field.removeEventListener("change", clearInvalid);
    };

    field.addEventListener("input", clearInvalid);
    field.addEventListener("change", clearInvalid);
  }, true);

  window.addEventListener("scroll", removeBubble, { passive: true });
  document.addEventListener("click", function (e) {
    if (activeBubble && !e.target.classList.contains("field-invalid")) {
      removeBubble();
    }
  });
}

// ==========================================================================
// 6. Live Queue & Ctrl+K Global Patient Search + Confirm Handler
// ==========================================================================
function filterTableBodyRows(query, selector) {
  const q = String(query || "").toLowerCase().trim();
  const bodies = document.querySelectorAll(selector);
  if (!bodies.length) return;
  bodies.forEach((tbody) => {
    if (tbody.closest("[data-no-global-search], .lab-entry-table, .audio-threshold-table, #preCommitTable")) return;
    tbody.querySelectorAll("tr").forEach((row) => {
      const text = (row.textContent || "").toLowerCase();
      row.style.display = !q || text.includes(q) ? "" : "none";
    });
  });
}

window.filterLiveQueueRows = function (query) {
  filterTableBodyRows(query, "#queueTableBody, #labTableBody, .queue-card table tbody");
};

window.filterRecordsRows = function (query) {
  filterTableBodyRows(query, ".queue-card table tbody, .records-table-wrap tbody, .clean-records-table tbody");
};

function applyGlobalPatientFilter(query) {
  const q = String(query || "");
  const dashFilter = document.getElementById("patientFilterInput");
  if (dashFilter && typeof window.filterPatientTable === "function") {
    dashFilter.value = q;
    window.filterPatientTable();
    return;
  }

  const queueBody = document.getElementById("queueTableBody");
  const labBody = document.getElementById("labTableBody");
  if (queueBody || labBody) {
    filterTableBodyRows(q, "#queueTableBody, #labTableBody");
    return;
  }

  filterTableBodyRows(
    q,
    ".listing-pane.active tbody, .queue-card table tbody, .records-table-wrap tbody, .clean-records-table tbody, table[data-patient-table] tbody"
  );
}

function initGlobalPatientSearch() {
  const input = document.getElementById("globalPatientSearch");

  document.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      if (!input) return;
      e.preventDefault();
      input.focus();
      input.select();
    }
  });

  if (!input) return;

  input.addEventListener("input", function () {
    applyGlobalPatientFilter(input.value);
  });

  input.addEventListener("search", function () {
    applyGlobalPatientFilter(input.value);
  });

  input.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      if (input.value) {
        input.value = "";
        applyGlobalPatientFilter("");
      } else {
        input.blur();
      }
    }
  });

  // Re-apply active global filter if SSE live queue replaces tbody rows
  if (typeof MutationObserver !== "undefined") {
    ["queueTableBody", "labTableBody"].forEach((bodyId) => {
      const targetBody = document.getElementById(bodyId);
      if (!targetBody) return;
      const obs = new MutationObserver(() => {
        if (input.value && input.value.trim()) {
          filterTableBodyRows(input.value, `#${bodyId}`);
        }
      });
      obs.observe(targetBody, { childList: true });
    });
  }
}

function initConfirmForms() {
  document.addEventListener("submit", function (e) {
    const form = e.target;
    if (!form || !form.dataset || !form.dataset.confirmMessage) return;
    if (!window.confirm(form.dataset.confirmMessage)) {
      e.preventDefault();
    }
  });
}

function initSidebarEscape() {
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      const sidebar = document.getElementById("appSidebar");
      if (sidebar && sidebar.classList.contains("is-open")) {
        toggleMobileSidebar(false);
        const menuBtn = document.querySelector(".mobile-menu-btn");
        if (menuBtn) menuBtn.focus();
      }
    }
  });
}

// ==========================================================================
// 7. Global sessionStorage Form Draft Auto-Save
// ==========================================================================
function initFormDraftAutosave() {
  if (typeof window.sessionStorage === "undefined") return;

  const forms = document.querySelectorAll('form[data-autosave="true"], form[data-patient-uid]');
  forms.forEach((form) => {
    if (form.dataset.autosaveInit === "true") return;
    if ((form.getAttribute("method") || "GET").toUpperCase() === "GET") return;
    if (form.dataset.autosave === "false" || form.dataset.autosaveManaged === "custom") return;
    if (form.id === "labEntryForm" && window.__ihscLabAutosaveActive) return;
    form.dataset.autosaveInit = "true";

    const uid = (form.getAttribute("data-patient-uid") || form.dataset.patientUid || "session").trim();
    const formScope = form.id || form.getAttribute("action") || "form";
    const draftKey = `ihsc_draft:${uid}:${window.location.pathname}:${formScope}`;

    const getTrackableControls = () =>
      Array.from(form.querySelectorAll("input, select, textarea")).filter((el) => {
        if (!el.name && !el.id) return false;
        const type = (el.type || "").toLowerCase();
        if (["hidden", "password", "file", "submit", "button", "reset", "image"].includes(type)) return false;
        if (el.name === "csrf_token") return false;
        if (el.hasAttribute("data-no-autosave") || el.disabled) return false;
        return true;
      });

    const getControlKey = (el) => {
      const type = (el.type || "").toLowerCase();
      if (type === "radio") return `radio:${el.name}`;
      return el.name || `#${el.id}`;
    };

    // Snapshot initial server-rendered values for clean discard/revert
    const initialSnapshot = {};
    getTrackableControls().forEach((el) => {
      const key = getControlKey(el);
      const type = (el.type || "").toLowerCase();
      if (type === "checkbox") {
        initialSnapshot[key] = el.checked;
      } else if (type === "radio") {
        if (el.checked) initialSnapshot[key] = el.value;
        else if (!(key in initialSnapshot)) initialSnapshot[key] = "";
      } else if (el.tagName === "SELECT" && el.multiple) {
        initialSnapshot[key] = Array.from(el.selectedOptions).map((o) => o.value);
      } else {
        initialSnapshot[key] = el.value;
      }
    });

    const restoreSnapshot = (values, fireEvents) => {
      getTrackableControls().forEach((el) => {
        const key = getControlKey(el);
        if (!(key in values)) return;
        const type = (el.type || "").toLowerCase();
        if (type === "checkbox") {
          el.checked = Boolean(values[key]);
        } else if (type === "radio") {
          el.checked = el.value === values[key];
        } else if (el.tagName === "SELECT" && el.multiple && Array.isArray(values[key])) {
          Array.from(el.options).forEach((opt) => {
            opt.selected = values[key].includes(opt.value);
          });
        } else {
          el.value = values[key] == null ? "" : String(values[key]);
        }
        if (fireEvents) {
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
        }
      });
    };

    // Attempt draft restore
    try {
      const raw = sessionStorage.getItem(draftKey);
      if (raw) {
        const parsed = JSON.parse(raw);
        const savedFields = parsed && parsed.fields ? parsed.fields : null;
        if (savedFields && typeof savedFields === "object") {
          const hasDiff = Object.keys(savedFields).some((k) => {
            const cur = initialSnapshot[k];
            const nxt = savedFields[k];
            return JSON.stringify(cur) !== JSON.stringify(nxt);
          });
          if (hasDiff) {
            restoreSnapshot(savedFields, true);
            if (!form.querySelector(".ihsc-draft-banner")) {
              const banner = document.createElement("div");
              banner.className = "ihsc-draft-banner";
              banner.setAttribute("role", "status");
              banner.innerHTML = `
                <span>Unsaved local draft restored for this session.</span>
                <button type="button" class="ihsc-draft-discard">Discard Draft</button>
              `;
              banner.querySelector(".ihsc-draft-discard").addEventListener("click", () => {
                try { sessionStorage.removeItem(draftKey); } catch (_) {}
                restoreSnapshot(initialSnapshot, true);
                banner.remove();
              });
              form.insertBefore(banner, form.firstChild);
            }
          }
        }
      }
    } catch (_) {}

    let saveTimer = null;
    const saveDraft = () => {
      try {
        const fields = {};
        getTrackableControls().forEach((el) => {
          const key = getControlKey(el);
          const type = (el.type || "").toLowerCase();
          if (type === "checkbox") {
            fields[key] = el.checked;
          } else if (type === "radio") {
            if (el.checked) fields[key] = el.value;
            else if (!(key in fields)) fields[key] = "";
          } else if (el.tagName === "SELECT" && el.multiple) {
            fields[key] = Array.from(el.selectedOptions).map((o) => o.value);
          } else {
            fields[key] = el.value;
          }
        });
        sessionStorage.setItem(draftKey, JSON.stringify({ savedAt: Date.now(), fields }));
      } catch (_) {}
    };

    const scheduleSave = () => {
      if (saveTimer) clearTimeout(saveTimer);
      saveTimer = setTimeout(saveDraft, 250);
    };

    form.addEventListener("input", scheduleSave);
    form.addEventListener("change", scheduleSave);
    form.addEventListener("submit", () => {
      if (saveTimer) clearTimeout(saveTimer);
      try { sessionStorage.removeItem(draftKey); } catch (_) {}
    });
  });
}

// ==========================================================================
// 8. Lightweight Vanilla JS Bootstrap 5 Offcanvas & Modal Controllers
// ==========================================================================
(function initBootstrapCompat() {
  const offcanvasMap = new WeakMap();
  const modalMap = new WeakMap();

  function resolveElement(target) {
    if (!target) return null;
    if (typeof target === "string") return document.querySelector(target);
    return target;
  }

  function resolveTargetFromTrigger(trigger) {
    if (!trigger) return null;
    const sel = trigger.getAttribute("data-bs-target") || trigger.getAttribute("href");
    if (!sel || sel === "#") return null;
    try {
      return document.querySelector(sel);
    } catch (_) {
      return null;
    }
  }

  function makeBsEvent(name, relatedTarget, cancelable) {
    const evt = new CustomEvent(name, {
      bubbles: true,
      cancelable: Boolean(cancelable),
      detail: { relatedTarget: relatedTarget || null },
    });
    try {
      Object.defineProperty(evt, "relatedTarget", { value: relatedTarget || null });
    } catch (_) {}
    return evt;
  }

  class OffcanvasController {
    constructor(element, options = {}) {
      this._element = resolveElement(element);
      this._options = options || {};
      this._backdrop = null;
      this._isShown = false;
      this._opener = null;
      if (this._element) {
        offcanvasMap.set(this._element, this);
      }
    }

    static getInstance(element) {
      const el = resolveElement(element);
      return el ? offcanvasMap.get(el) || null : null;
    }

    static getOrCreateInstance(element, options) {
      const el = resolveElement(element);
      if (!el) return null;
      return offcanvasMap.get(el) || new OffcanvasController(el, options);
    }

    show(relatedTarget) {
      const el = this._element;
      if (!el || this._isShown) return;

      const showEvt = makeBsEvent("show.bs.offcanvas", relatedTarget, true);
      if (!el.dispatchEvent(showEvt)) return;

      // Close other open offcanvas drawers first
      document.querySelectorAll(".offcanvas.show").forEach((other) => {
        if (other !== el) {
          const inst = OffcanvasController.getInstance(other);
          if (inst) inst.hide();
        }
      });

      this._opener = relatedTarget || document.activeElement;
      this._isShown = true;

      const backdropOpt = el.getAttribute("data-bs-backdrop") ?? this._options.backdrop ?? "true";
      if (backdropOpt !== "false") {
        const bd = document.createElement("div");
        bd.className = "offcanvas-backdrop fade";
        document.body.appendChild(bd);
        void bd.offsetWidth;
        bd.classList.add("show");
        if (backdropOpt !== "static") {
          bd.addEventListener("click", () => this.hide());
        }
        this._backdrop = bd;
      }

      document.body.classList.add("offcanvas-open");
      el.removeAttribute("aria-hidden");
      el.setAttribute("aria-modal", "true");
      el.setAttribute("role", "dialog");
      el.classList.add("show");

      const firstFocus = el.querySelector("[autofocus], input:not([type='hidden']), select, textarea, button:not(.btn-close)");
      if (firstFocus && typeof firstFocus.focus === "function") {
        setTimeout(() => firstFocus.focus(), 40);
      }

      el.dispatchEvent(makeBsEvent("shown.bs.offcanvas", relatedTarget, false));
    }

    hide() {
      const el = this._element;
      if (!el || (!this._isShown && !el.classList.contains("show"))) return;

      const hideEvt = makeBsEvent("hide.bs.offcanvas", null, true);
      if (!el.dispatchEvent(hideEvt)) return;

      this._isShown = false;
      el.classList.remove("show", "showing", "hiding");
      el.setAttribute("aria-hidden", "true");
      el.removeAttribute("aria-modal");

      if (this._backdrop) {
        this._backdrop.remove();
        this._backdrop = null;
      }
      if (!document.querySelector(".offcanvas.show")) {
        document.body.classList.remove("offcanvas-open");
      }

      el.dispatchEvent(makeBsEvent("hidden.bs.offcanvas", null, false));
      if (this._opener && typeof this._opener.focus === "function") {
        try { this._opener.focus(); } catch (_) {}
      }
    }

    toggle(relatedTarget) {
      if (this._isShown || (this._element && this._element.classList.contains("show"))) {
        this.hide();
      } else {
        this.show(relatedTarget);
      }
    }

    dispose() {
      this.hide();
      if (this._element) offcanvasMap.delete(this._element);
      this._element = null;
    }
  }

  class ModalController {
    constructor(element, options = {}) {
      this._element = resolveElement(element);
      this._options = options || {};
      this._backdrop = null;
      this._isShown = false;
      this._opener = null;
      if (this._element) {
        modalMap.set(this._element, this);
        this._element.addEventListener("click", (e) => {
          if (e.target === this._element) {
            const bdOpt = this._element.getAttribute("data-bs-backdrop") ?? this._options.backdrop ?? "true";
            if (bdOpt !== "static") this.hide();
          }
        });
      }
    }

    static getInstance(element) {
      const el = resolveElement(element);
      return el ? modalMap.get(el) || null : null;
    }

    static getOrCreateInstance(element, options) {
      const el = resolveElement(element);
      if (!el) return null;
      return modalMap.get(el) || new ModalController(el, options);
    }

    show(relatedTarget) {
      const el = this._element;
      if (!el || this._isShown) return;

      const showEvt = makeBsEvent("show.bs.modal", relatedTarget, true);
      if (!el.dispatchEvent(showEvt)) return;

      this._opener = relatedTarget || document.activeElement;
      this._isShown = true;

      const bdOpt = el.getAttribute("data-bs-backdrop") ?? this._options.backdrop ?? "true";
      if (bdOpt !== "false") {
        const bd = document.createElement("div");
        bd.className = "modal-backdrop fade";
        document.body.appendChild(bd);
        void bd.offsetWidth;
        bd.classList.add("show");
        this._backdrop = bd;
      }

      document.body.classList.add("modal-open");
      el.style.display = "block";
      void el.offsetWidth;
      el.classList.add("show");
      el.removeAttribute("aria-hidden");
      el.setAttribute("aria-modal", "true");
      el.setAttribute("role", "dialog");

      const firstFocus = el.querySelector("[autofocus], .modal-body input:not([type='hidden']), .modal-body select, .modal-body textarea");
      if (firstFocus && typeof firstFocus.focus === "function") {
        setTimeout(() => firstFocus.focus(), 40);
      }

      el.dispatchEvent(makeBsEvent("shown.bs.modal", relatedTarget, false));
    }

    hide() {
      const el = this._element;
      if (!el || (!this._isShown && !el.classList.contains("show"))) return;

      const hideEvt = makeBsEvent("hide.bs.modal", null, true);
      if (!el.dispatchEvent(hideEvt)) return;

      this._isShown = false;
      el.classList.remove("show");
      el.style.display = "none";
      el.setAttribute("aria-hidden", "true");
      el.removeAttribute("aria-modal");

      if (this._backdrop) {
        this._backdrop.remove();
        this._backdrop = null;
      }
      if (!document.querySelector(".modal.show")) {
        document.body.classList.remove("modal-open");
      }

      el.dispatchEvent(makeBsEvent("hidden.bs.modal", null, false));
      if (this._opener && typeof this._opener.focus === "function") {
        try { this._opener.focus(); } catch (_) {}
      }
    }

    toggle(relatedTarget) {
      if (this._isShown || (this._element && this._element.classList.contains("show"))) {
        this.hide();
      } else {
        this.show(relatedTarget);
      }
    }

    dispose() {
      this.hide();
      if (this._element) modalMap.delete(this._element);
      this._element = null;
    }
  }

  document.addEventListener("click", function (e) {
    const dismissOffcanvas = e.target.closest('[data-bs-dismiss="offcanvas"]');
    if (dismissOffcanvas) {
      e.preventDefault();
      const panel = resolveTargetFromTrigger(dismissOffcanvas) || dismissOffcanvas.closest(".offcanvas");
      if (panel) OffcanvasController.getOrCreateInstance(panel).hide();
      return;
    }

    const toggleOffcanvas = e.target.closest('[data-bs-toggle="offcanvas"]');
    if (toggleOffcanvas) {
      e.preventDefault();
      const panel = resolveTargetFromTrigger(toggleOffcanvas);
      if (panel) OffcanvasController.getOrCreateInstance(panel).toggle(toggleOffcanvas);
      return;
    }

    const dismissModal = e.target.closest('[data-bs-dismiss="modal"]');
    if (dismissModal) {
      e.preventDefault();
      const modal = resolveTargetFromTrigger(dismissModal) || dismissModal.closest(".modal");
      if (modal) ModalController.getOrCreateInstance(modal).hide();
      return;
    }

    const toggleModal = e.target.closest('[data-bs-toggle="modal"]');
    if (toggleModal) {
      e.preventDefault();
      const modal = resolveTargetFromTrigger(toggleModal);
      if (modal) ModalController.getOrCreateInstance(modal).show(toggleModal);
      return;
    }

    const dismissAlert = e.target.closest('[data-bs-dismiss="alert"]');
    if (dismissAlert) {
      const alertEl = dismissAlert.closest(".alert");
      if (alertEl) alertEl.remove();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    const openModals = document.querySelectorAll(".modal.show");
    if (openModals.length) {
      const topModal = openModals[openModals.length - 1];
      if (topModal.getAttribute("data-bs-keyboard") !== "false") {
        ModalController.getOrCreateInstance(topModal).hide();
      }
      return;
    }
    const openOffcanvas = document.querySelectorAll(".offcanvas.show");
    if (openOffcanvas.length) {
      const topDrawer = openOffcanvas[openOffcanvas.length - 1];
      if (topDrawer.getAttribute("data-bs-keyboard") !== "false") {
        OffcanvasController.getOrCreateInstance(topDrawer).hide();
      }
    }
  });

  window.bootstrap = window.bootstrap || {};
  window.bootstrap.Offcanvas = OffcanvasController;
  window.bootstrap.Modal = ModalController;
})();

// ==========================================================================
// 9. Local Inline SVG Icon Registry & Hydration (Zero CDN Replacement for Lucide)
// ==========================================================================
const LUCIDE_ICON_PATHS = {
  "activity": '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  "alert-circle": '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
  "alert-triangle": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  "anchor": '<path d="M12 22V8"/><path d="M5 12H2a10 10 0 0 0 20 0h-3"/><circle cx="12" cy="5" r="3"/>',
  "archive": '<rect width="20" height="5" x="2" y="3" rx="1"/><path d="M4 8v11a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8"/><path d="M10 12h4"/>',
  "arrow-down": '<path d="M12 5v14"/><path d="m19 12-7 7-7-7"/>',
  "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  "arrow-left-right": '<path d="M8 3 4 7l4 4"/><path d="M4 7h16"/><path d="m16 21 4-4-4-4"/><path d="M20 17H4"/>',
  "arrow-right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  "badge-check": '<path d="M3.85 8.62a4 4 0 0 1 4.78-4.77 4 4 0 0 1 6.74 0 4 4 0 0 1 4.78 4.78 4 4 0 0 1 0 6.74 4 4 0 0 1-4.77 4.78 4 4 0 0 1-6.75 0 4 4 0 0 1-4.78-4.77 4 4 0 0 1 0-6.76Z"/><path d="m9 12 2 2 4-4"/>',
  "ban": '<circle cx="12" cy="12" r="10"/><path d="m4.9 4.9 14.2 14.2"/>',
  "banknote": '<rect width="20" height="12" x="2" y="6" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01M18 12h.01"/>',
  "bar-chart-2": '<line x1="18" x2="18" y1="20" y2="10"/><line x1="12" x2="12" y1="20" y2="4"/><line x1="6" x2="6" y1="20" y2="14"/>',
  "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
  "book-open": '<path d="M12 7v14"/><path d="M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
  "brain": '<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/><path d="M15 13a4.5 4.5 0 0 1-3-4 4.5 4.5 0 0 1-3 4"/>',
  "briefcase-medical": '<path d="M12 11v4"/><path d="M14 13h-4"/><path d="M16 6V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/><path d="M18 6v14"/><path d="M6 6v14"/><rect width="20" height="14" x="2" y="6" rx="2"/>',
  "building": '<rect width="16" height="20" x="4" y="2" rx="2" ry="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01"/><path d="M16 6h.01"/><path d="M12 6h.01"/><path d="M12 10h.01"/><path d="M12 14h.01"/><path d="M16 10h.01"/><path d="M16 14h.01"/><path d="M8 10h.01"/><path d="M8 14h.01"/>',
  "building-2": '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
  "calendar": '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
  "check": '<path d="M20 6 9 17l-5-5"/>',
  "check-circle": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/>',
  "check-circle-2": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  "chevron-left": '<path d="m15 18-6-6 6-6"/>',
  "chevron-right": '<path d="m9 18 6-6-6-6"/>',
  "chevron-up": '<path d="m18 15-6-6-6 6"/>',
  "circle-alert": '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
  "circle-check": '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  "circle-user": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="10" r="3"/><path d="M7 20.662V19a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v1.662"/>',
  "circle-x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
  "clipboard": '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/>',
  "clipboard-check": '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="m9 14 2 2 4-4"/>',
  "clipboard-list": '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/>',
  "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  "contact": '<path d="M16 2v2"/><path d="M7 22v-2a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v2"/><path d="M8 2v2"/><circle cx="12" cy="11" r="3"/><rect x="3" y="4" width="18" height="18" rx="2"/>',
  "credit-card": '<rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/>',
  "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
  "ear": '<path d="M6 8.5a6.5 6.5 0 1 1 13 0c0 6-6 6-6 10a3.5 3.5 0 1 1-7 0"/><path d="M15 8.5a2.5 2.5 0 0 0-5 0v1a2 2 0 1 1 0 4"/>',
  "edit": '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z"/>',
  "edit-2": '<path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z"/>',
  "edit-3": '<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>',
  "external-link": '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  "eye": '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/>',
  "eye-off": '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/>',
  "file-check": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="m9 15 2 2 4-4"/>',
  "file-text": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
  "filter": '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>',
  "flag": '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" x2="4" y1="22" y2="15"/>',
  "flask-conical": '<path d="M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2"/><path d="M6.453 15h11.094"/><path d="M8.5 2h7"/>',
  "folder-open": '<path d="m6 14 1.5-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.54 6a2 2 0 0 1-1.95 1.5H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h3.9a2 2 0 0 1 1.69.9l.81 1.2a2 2 0 0 0 1.67.9H18a2 2 0 0 1 2 2v2"/>',
  "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
  "heart-pulse": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/><path d="M3.22 12H9.5l.5-1 2 4.5 2-7 1.5 3.5h5.27"/>',
  "help-circle": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
  "history": '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
  "home": '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  "hourglass": '<path d="M5 22h14"/><path d="M5 2h14"/><path d="M17 22v-4.172a2 2 0 0 0-.586-1.414L12 12l-4.414 4.414A2 2 0 0 0 7 17.828V22"/><path d="M7 2v4.172a2 2 0 0 0 .586 1.414L12 12l4.414-4.414A2 2 0 0 0 17 6.172V2"/>',
  "id-card": '<path d="M16 10h2"/><path d="M16 14h2"/><path d="M6.17 15a3 3 0 0 1 5.66 0"/><circle cx="9" cy="11" r="2"/><rect x="2" y="5" width="20" height="14" rx="2"/>',
  "inbox": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  "info": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  "key": '<path d="m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"/><path d="m21 2-9.6 9.6"/><circle cx="7.5" cy="15.5" r="5.5"/>',
  "key-round": '<path d="M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z"/><circle cx="16.5" cy="7.5" r=".5"/>',
  "layout-dashboard": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  "list": '<path d="M3 12h.01"/><path d="M3 18h.01"/><path d="M3 6h.01"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M8 6h13"/>',
  "loader-2": '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>',
  "lock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  "lock-open": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
  "log-in": '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><polyline points="10 17 15 12 10 7"/><line x1="15" x2="3" y1="12" y2="12"/>',
  "log-out": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
  "mail": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
  "menu": '<line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/><line x1="4" x2="20" y1="18" y2="18"/>',
  "microscope": '<path d="M6 18h8"/><path d="M3 22h18"/><path d="M14 22a7 7 0 1 0 0-14h-1"/><path d="M9 14h2"/><path d="M9 12a2 2 0 0 1-2-2V6h6v4a2 2 0 0 1-2 2Z"/><path d="M12 6V3a1 1 0 0 0-1-1H9a1 1 0 0 0-1 1v3"/>',
  "minus": '<path d="M5 12h14"/>',
  "minus-circle": '<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/>',
  "package": '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/><path d="m7.5 4.27 9 5.15"/>',
  "phone": '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>',
  "pill": '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/>',
  "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
  "plus-circle": '<circle cx="12" cy="12" r="10"/><path d="M8 12h8"/><path d="M12 8v8"/>',
  "printer": '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><path d="M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6"/><rect x="6" y="14" width="12" height="8" rx="1"/>',
  "qr-code": '<rect width="5" height="5" x="3" y="3" rx="1"/><rect width="5" height="5" x="16" y="3" rx="1"/><rect width="5" height="5" x="3" y="16" rx="1"/><path d="M21 16h-3a2 2 0 0 0-2 2v3"/><path d="M21 21v.01"/><path d="M12 7v3a2 2 0 0 1-2 2H7"/><path d="M3 12h.01"/><path d="M12 3h.01"/><path d="M12 16v.01"/><path d="M16 12h1"/><path d="M21 12v.01"/><path d="M12 21v-1"/>',
  "radio": '<path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/><path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/>',
  "receipt-text": '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M14 8H8"/><path d="M16 12H8"/><path d="M13 16H8"/>',
  "refresh-cw": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  "route": '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
  "save": '<path d="M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7"/><path d="M7 3v4a1 1 0 0 0 1 1h7"/>',
  "scan": '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7 12h10"/>',
  "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  "send": '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
  "settings": '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
  "shield-alert": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
  "shield-check": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  "sliders-horizontal": '<line x1="21" x2="14" y1="4" y2="4"/><line x1="10" x2="3" y1="4" y2="4"/><line x1="21" x2="12" y1="12" y2="12"/><line x1="8" x2="3" y1="12" y2="12"/><line x1="21" x2="16" y1="20" y2="20"/><line x1="12" x2="3" y1="20" y2="20"/><line x1="14" x2="14" y1="2" y2="6"/><line x1="8" x2="8" y1="10" y2="14"/><line x1="16" x2="16" y1="18" y2="22"/>',
  "smile": '<circle cx="12" cy="12" r="10"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><line x1="9" x2="9.01" y1="9" y2="9"/><line x1="15" x2="15.01" y1="9" y2="9"/>',
  "stethoscope": '<path d="M11 2v2"/><path d="M5 2v2"/><path d="M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1"/><path d="M8 15a6 6 0 0 0 12 0v-3"/><circle cx="20" cy="10" r="2"/>',
  "syringe": '<path d="m18 2 4 4"/><path d="m17 7 3-3"/><path d="M19 9 8.7 19.3c-1 1-2.5 1-3.4 0l-.6-.6c-1-1-1-2.5 0-3.4L15 5"/><path d="m9 11 4 4"/><path d="m5 19-3 3"/><path d="m14 4 6 6"/>',
  "table": '<path d="M12 3v18"/><rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 9h18"/><path d="M3 15h18"/>',
  "test-tube": '<path d="M14.5 2v17.5c0 1.4-1.1 2.5-2.5 2.5c-1.4 0-2.5-1.1-2.5-2.5V2"/><path d="M8.5 2h7"/><path d="M14.5 16h-5"/>',
  "thermometer": '<path d="M14 4v10.54a4 4 0 1 1-4 0V4a2 2 0 0 1 4 0Z"/>',
  "trash": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  "trash-2": '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/>',
  "triangle-alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  "unlock": '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
  "user": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  "user-check": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><polyline points="16 11 18 13 22 9"/>',
  "user-cog": '<circle cx="18" cy="15" r="3"/><circle cx="9" cy="7" r="4"/><path d="M10 15H6a4 4 0 0 0-4 4v2"/><path d="m21.7 16.4-.9-.3"/><path d="m15.2 13.9-.9-.3"/><path d="m16.6 18.7.3-.9"/><path d="m19.1 12.2.3-.9"/><path d="m19.6 18.7-.4-1"/><path d="m16.8 12.3-.4-1"/><path d="m14.3 16.6 1-.4"/><path d="m20.7 13.8 1-.4"/>',
  "user-minus": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="22" x2="16" y1="11" y2="11"/>',
  "user-plus": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="19" x2="19" y1="8" y2="14"/><line x1="22" x2="16" y1="11" y2="11"/>',
  "user-search": '<circle cx="10" cy="7" r="4"/><path d="M10.3 15H7a4 4 0 0 0-4 4v2"/><circle cx="17" cy="17" r="3"/><path d="m21 21-1.9-1.9"/>',
  "user-x": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="17" x2="22" y1="8" y2="13"/><line x1="22" x2="17" y1="8" y2="13"/>',
  "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  "wifi": '<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.859a10 10 0 0 1 14 0"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/>',
  "wifi-off": '<path d="M12 20h.01"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/><path d="M5 12.859a10 10 0 0 1 5.17-2.69"/><path d="M19 12.859a10 10 0 0 0-2.007-1.523"/><path d="M2 8.82a15 15 0 0 1 4.177-2.643"/><path d="M22 8.82a15 15 0 0 0-11.288-3.764"/><path d="m2 2 20 20"/>',
  "x": '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  "x-circle": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>'
};

function hydrateLucideIcons(options) {
  const root =
    options && options.nodeType
      ? options
      : options && options.root && options.root.nodeType
      ? options.root
      : document;

  const nodes = [];
  if (root !== document && root.hasAttribute && root.hasAttribute("data-lucide")) {
    nodes.push(root);
  }
  root.querySelectorAll("[data-lucide]").forEach((el) => nodes.push(el));

  nodes.forEach((el) => {
    const name = (el.getAttribute("data-lucide") || "").trim();
    if (!name) return;

    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("xmlns", svgNS);
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "24");
    svg.setAttribute("height", "24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "2");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");

    Array.from(el.attributes).forEach((attr) => {
      if (attr.name === "data-lucide") {
        svg.setAttribute("data-lucide-name", name);
      } else if (attr.name === "class") {
        svg.setAttribute("class", `lucide lucide-${name} ${attr.value}`.trim());
      } else {
        svg.setAttribute(attr.name, attr.value);
      }
    });

    if (!svg.hasAttribute("class")) {
      svg.setAttribute("class", `lucide lucide-${name}`);
    }
    if (!svg.hasAttribute("aria-label") && !svg.hasAttribute("aria-hidden")) {
      svg.setAttribute("aria-hidden", "true");
    }

    svg.innerHTML = LUCIDE_ICON_PATHS[name] || '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/>';
    if (el.parentNode) {
      el.parentNode.replaceChild(svg, el);
    }
  });
}

window.lucide = { createIcons: hydrateLucideIcons };

function initLucideObserver() {
  hydrateLucideIcons();
  if (typeof MutationObserver === "undefined" || !document.body) return;
  let queued = false;
  const observer = new MutationObserver((mutations) => {
    const hasNewIcons = mutations.some(
      (m) => m.addedNodes && m.addedNodes.length > 0
    );
    if (hasNewIcons && !queued) {
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        if (document.querySelector("[data-lucide]")) {
          hydrateLucideIcons();
        }
      });
    }
  });
  observer.observe(document.body, { childList: true, subtree: true });
}

// ==========================================================================
// 10. Live Stream Status Indicator (window.setStreamStatus)
// ==========================================================================
window.setStreamStatus = function (state) {
  const normalized = ["ready", "connected", "polling", "reconnecting", "offline"].includes(state)
    ? state
    : "ready";

  const labels = {
    ready: "LAN Ready",
    connected: "Live",
    polling: "Polling",
    reconnecting: "Reconnecting",
    offline: "Offline",
  };
  const titles = {
    ready: "LAN Ready — local clinic workstation",
    connected: "Real-time stream connected",
    polling: "Background LAN polling active",
    reconnecting: "Reconnecting real-time stream...",
    offline: "Network offline — drafts saved locally",
  };

  const dot = document.getElementById("liveStreamStatusDot");
  if (dot) {
    dot.className = `stream-status-dot status-${normalized}`;
    dot.setAttribute("data-state", normalized);
    dot.setAttribute("title", titles[normalized]);
    dot.setAttribute("aria-label", titles[normalized]);
  }

  const labelEl = document.getElementById("liveStreamStatusLabel");
  if (labelEl) {
    labelEl.textContent = labels[normalized];
  }
};

function initStreamStatusListeners() {
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    window.setStreamStatus("offline");
  } else {
    window.setStreamStatus("ready");
  }
  window.addEventListener("offline", () => window.setStreamStatus("offline"));
  window.addEventListener("online", () => window.setStreamStatus("ready"));
}

// ==========================================================================
// 11. Global Initialization
// ==========================================================================
let isAppInitialized = false;
function initGlobalApp() {
  if (isAppInitialized) return;
  isAppInitialized = true;
  initFastUI();
  initCsrfInterceptor();
  window.flashManager = new FlashNotificationManager();
  initDropdowns();
  initFormValidationUX();
  initGlobalPatientSearch();
  initConfirmForms();
  initSidebarEscape();
  initFormDraftAutosave();
  initLucideObserver();
  initStreamStatusListeners();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initGlobalApp);
} else {
  initGlobalApp();
}
