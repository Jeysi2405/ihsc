/**

 * IHSC ClinicOS — Modern Client-Side Controller & Animations (main.js)

 * Architecture: Clean, Simple, High-Performance Clinical Management UI

 * Features:

 *  - High-Speed Lightweight Architecture (Locked 60 FPS, No Lag)

 *  - Enforced Clinical Light Mode

 *  - Responsive Mobile Sidebar Controller

 *  - Smooth Flash & Toast Notification Stack

 *  - Dropdown & Popover Event Handlers

 *  - Simple, User-Friendly Validation UX

 *  - Global CSRF Protection Fetch/AJAX Interceptor

 */



// ==========================================================================

// 1. High-Performance Clinical UI Architecture

// ==========================================================================



function initFastUI() {

  // Clear legacy mode switches from previous iterations

  localStorage.removeItem("ihsc_low_spec_mode");

  localStorage.removeItem("ihsc_theme");

  document.documentElement.setAttribute("data-theme", "light");

  if (localStorage.getItem("ihsc_sidebar_rail") === "true" && window.innerWidth >= 992) {

    const layout = document.getElementById("appLayout");

    if (layout) layout.classList.add("rail-mode");

  }

}



// Backward compatibility stubs

function toggleLowSpecMode() { return false; }

function applyLowSpecMode() {}

function toggleAppTheme() {}



window.toggleLowSpecMode = toggleLowSpecMode;

window.applyLowSpecMode = applyLowSpecMode;

window.toggleAppTheme = toggleAppTheme;



// ==========================================================================

// 2. Global CSRF Fetch & AJAX Setup

// ==========================================================================



function getCsrfToken() {

  const meta = document.querySelector('meta[name="csrf-token"]');

  return meta ? meta.getAttribute('content') : '';

}



function initCsrfInterceptor() {

  const csrfToken = getCsrfToken();

  if (!csrfToken) return;



  // Intercept window.fetch to automatically append X-CSRFToken header for mutating requests

  const originalFetch = window.fetch;

  window.fetch = function (input, init) {

    init = init || {};

    const method = (init.method || 'GET').toUpperCase();

    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {

      if (!init.headers) {

        init.headers = {};

      }

      if (init.headers instanceof Headers) {

        if (!init.headers.has('X-CSRFToken')) {

          init.headers.set('X-CSRFToken', csrfToken);

        }

      } else if (Array.isArray(init.headers)) {

        const hasHeader = init.headers.some(h => h[0].toLowerCase() === 'x-csrftoken');

        if (!hasHeader) {

          init.headers.push(['X-CSRFToken', csrfToken]);

        }

      } else {

        if (!init.headers['X-CSRFToken']) {

          init.headers['X-CSRFToken'] = csrfToken;

        }

      }

    }

    return originalFetch(input, init);

  };

}



// ==========================================================================

// 3. Mobile & Desktop Sidebar Controllers (Collapsible 64px Rail)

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



// Global Ctrl+B shortcut to toggle sidebar rail

document.addEventListener("keydown", function(e) {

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

    this.container = document.getElementById("globalFlashContainer");

    if (!this.container) {

      this.container = document.querySelector(".global-flash-container");

    }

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

    toasts.forEach((toast) => {

      this.setupDismiss(toast);

    });

  }



  setupDismiss(toast, duration = 3500) {

    if (toast.dataset.dismissInit) return;

    toast.dataset.dismissInit = "true";

    let timer = null;

    let maxTimeout = null;



    if (duration > 0) {

      timer = setTimeout(() => {

        this.dismiss(toast);

      }, duration);

      // Hard timeout fallback: never stay permanently stuck on screen

      maxTimeout = setTimeout(() => {

        this.dismiss(toast);

      }, duration + 3000);

    }



    // Clicking anywhere on toast or close button immediately dismisses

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

        timer = setTimeout(() => {

          this.dismiss(toast);

        }, 1000);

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

        <span class="saas-toast-text">${message}</span>

      </div>

      <button type="button" class="saas-toast-close" aria-label="Close notification">

        <svg class="material-icon" viewBox="0 0 24 24" fill="currentColor" width="16" height="16">

          <path d="M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z"/>

        </svg>

      </button>

      <div class="flash-progress-bar"></div>

    `;



    this.container.appendChild(toast);

    this.setupDismiss(toast, duration);

  }

}



// ==========================================================================

// 5. Dropdown & Popover Event Handlers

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



// ==========================================================================

// 6. User-Friendly Form Validation UX

// ==========================================================================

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



  // Intercept HTML5 invalid events on form fields

  document.addEventListener("invalid", function (e) {

    const field = e.target;

    if (!field || !field.tagName) return;



    // Suppress default browser tooltip

    e.preventDefault();



    removeBubble();



    // Visual outline on field

    field.classList.add("field-invalid");



    // Extract field-specific readable message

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



    // Create toast-styled floating bubble

    const bubble = document.createElement("div");

    bubble.className = "validation-hint-bubble";

    bubble.setAttribute("role", "tooltip");

    bubble.innerHTML = `

      <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" style="flex-shrink:0;">

        <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/>

      </svg>

      <span>${msg}</span>

    `;



    document.body.appendChild(bubble);

    activeBubble = bubble;



    // Position bubble neatly below the invalid element

    const rect = field.getBoundingClientRect();

    const top = rect.bottom + window.scrollY + 6;

    const left = Math.max(12, Math.min(rect.left + window.scrollX, window.innerWidth - 300));



    bubble.style.top = `${top}px`;

    bubble.style.left = `${left}px`;



    // Smooth scroll to invalid input

    field.scrollIntoView({ behavior: "smooth", block: "center" });

    try {

      field.focus({ preventScroll: true });

    } catch (_) {

      field.focus();

    }



    // Auto-dismiss bubble after 4 seconds

    activeTimeout = setTimeout(removeBubble, 4000);



    // Remove red halo once user begins typing or changing value

    const clearInvalid = () => {

      field.classList.remove("field-invalid");

      removeBubble();

      field.removeEventListener("input", clearInvalid);

      field.removeEventListener("change", clearInvalid);

    };

    field.addEventListener("input", clearInvalid);

    field.addEventListener("change", clearInvalid);

  }, true);



  // Close validation bubble on outside click or scroll

  window.addEventListener("scroll", removeBubble, { passive: true });

  document.addEventListener("click", function (e) {

    if (activeBubble && !e.target.classList.contains("field-invalid")) {

      removeBubble();

    }

  });

}



// ==========================================================================
// 7. Live Queue & Records Client-Side Filtering + Safe Confirm Handler
// ==========================================================================
function filterTableBodyRows(query, selector) {
  const q = String(query || '').toLowerCase().trim();
  const tbody = document.querySelector(selector);
  if (!tbody) return;
  tbody.querySelectorAll('tr').forEach((row) => {
    const text = (row.textContent || '').toLowerCase();
    row.style.display = !q || text.includes(q) ? '' : 'none';
  });
}

window.filterLiveQueueRows = function (query) {
  filterTableBodyRows(query, '#queueTableBody, .queue-card table tbody');
};

window.filterRecordsRows = function (query) {
  filterTableBodyRows(query, '.queue-card table tbody');
};

function initConfirmForms() {
  document.addEventListener('submit', function (e) {
    const form = e.target;
    if (!form || !form.dataset || !form.dataset.confirmMessage) return;
    if (!window.confirm(form.dataset.confirmMessage)) {
      e.preventDefault();
    }
  });
}

function initSidebarEscape() {
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      const sidebar = document.getElementById('appSidebar');
      if (sidebar && sidebar.classList.contains('is-open')) {
        toggleMobileSidebar(false);
        const menuBtn = document.querySelector('.mobile-menu-btn');
        if (menuBtn) menuBtn.focus();
      }
    }
  });
}

// ==========================================================================
// 8. Global Initialization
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
  initConfirmForms();
  initSidebarEscape();
}



if (document.readyState === "loading") {

  document.addEventListener("DOMContentLoaded", initGlobalApp);

} else {

  initGlobalApp();

}

