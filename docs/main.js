(function () {
  'use strict';

  const header = document.getElementById('siteHeader');
  const inner = header ? header.querySelector('.header-inner') : null;
  const menu = document.getElementById('site-menu');
  const menuBtn = header ? header.querySelector('.menu-button') : null;
  const supportsPopover = Object.hasOwn(HTMLElement.prototype, 'popover');

  let lastMeasuredWidth = 0;

  function syncNavLayout() {
    if (!header || !inner || !menu) return;

    const currentWidth = header.getBoundingClientRect().width;
    const isCurrentlyWide = header.classList.contains('is-wide');
    if (!isCurrentlyWide && currentWidth <= lastMeasuredWidth && lastMeasuredWidth > 0) {
      return;
    }

    const wasOpen = supportsPopover && menu.matches(':popover-open');
    header.classList.add('is-measuring');
    header.classList.add('is-wide');
    menu.removeAttribute('popover');

    const fitsInline = inner.scrollWidth <= inner.clientWidth;
    header.classList.toggle('is-wide', fitsInline);

    if (!fitsInline) {
      menu.setAttribute('popover', 'auto');
      if (wasOpen && typeof menu.showPopover === 'function') {
        try {
          menu.showPopover();
        } catch (_) {}
      }
    } else if (!supportsPopover) {
      menu.classList.remove(':popover-open');
    }

    lastMeasuredWidth = currentWidth;
    requestAnimationFrame(() => header.classList.remove('is-measuring'));
  }

  // Fallback toggle for browsers lacking native Popover API
  if (!supportsPopover && menuBtn && menu) {
    menuBtn.addEventListener('click', () => {
      const open = menu.classList.toggle(':popover-open');
      menuBtn.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && menu.classList.contains(':popover-open')) {
        menu.classList.remove(':popover-open');
        menuBtn.setAttribute('aria-expanded', 'false');
        menuBtn.focus();
      }
    });
  }

  // Close mobile popover when jumping to an in-page section
  if (menu) {
    menu.addEventListener('click', (e) => {
      const link = e.target.closest('a[href^="#"]');
      if (!link || header.classList.contains('is-wide')) return;
      if (supportsPopover && typeof menu.hidePopover === 'function') {
        try {
          menu.hidePopover();
        } catch (_) {}
      } else {
        menu.classList.remove(':popover-open');
      }
    });
  }

  if (header && typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => syncNavLayout());
    ro.observe(header);
    if (menu) ro.observe(menu);
  }
  syncNavLayout();

  // Copy-to-clipboard buttons for code snippets
  document.querySelectorAll('.copy-btn[data-copy-target]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const targetId = btn.getAttribute('data-copy-target');
      const codeEl = targetId ? document.getElementById(targetId) : null;
      if (!codeEl) return;

      const text = codeEl.textContent.trim();
      const origLabel = btn.textContent;
      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = 'Copied';
      } catch (_) {
        const range = document.createRange();
        range.selectNodeContents(codeEl);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        btn.textContent = 'Selected';
      }
      setTimeout(() => {
        btn.textContent = origLabel;
      }, 1800);
    });
  });

  // Update active section indicator in nav while scrolling
  const navLinks = Array.from(document.querySelectorAll('.site-menu a[href^="#"]'));
  const sections = navLinks
    .map((a) => document.querySelector(a.getAttribute('href')))
    .filter(Boolean);

  if (sections.length && 'IntersectionObserver' in window) {
    const io = new IntersectionObserver(
      (entries) => {
        const visible = entries.find((entry) => entry.isIntersecting);
        if (!visible) return;
        const id = '#' + visible.target.id;
        navLinks.forEach((link) => {
          if (link.getAttribute('href') === id) {
            link.setAttribute('aria-current', 'location');
          } else {
            link.removeAttribute('aria-current');
          }
        });
      },
      { rootMargin: '-25% 0px -65% 0px' }
    );
    sections.forEach((sec) => io.observe(sec));
  }
})();
