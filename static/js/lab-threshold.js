/**
 * IHSC Laboratory Form 007 — Keyboard-First Spreadsheet & Live Threshold Engine
 * - Non-blocking inline evaluation on input/blur against data-min / data-max
 * - Sequential vertical Tab, ArrowUp, ArrowDown, and Enter navigation
 * - RBAC-aware sensitive Serology / HIV / Hepatitis masking toggle
 * - Live side-by-side Pre-Commit Verification Table with abnormal counter
 * - sessionStorage draft auto-save keyed by patient_number + route
 */
(function () {
  'use strict';

  function initLabEntry() {
    var form = document.getElementById('labEntryForm');
    if (!form) return;

    var patientUid = form.getAttribute('data-patient-uid') || 'unknown';
    var draftKey = 'ihsc_lab_draft:' + patientUid + ':' + window.location.pathname;
    var preCommitBody = document.getElementById('preCommitTableBody');
    var abnormalBadge = document.getElementById('preCommitAbnormalBadge');
    var enteredBadge = document.getElementById('preCommitEnteredBadge');
    var footerAbnormal = document.getElementById('footerAbnormalSummary');
    var draftStatusEl = document.getElementById('labDraftStatus');
    var clearDraftBtn = document.getElementById('clearLabDraftBtn');
    var drugCheckbox = document.getElementById('toggleDrugTest');
    var drugSection = document.getElementById('drugTestSection');
    var drugHiddenVal = document.getElementById('drug_test_required_val');
    var activeFilter = 'all';

    function setPill(container, text, pillClass) {
      if (!container) return;
      container.textContent = '';
      var span = document.createElement('span');
      span.className = 'badge rounded-pill px-2 py-1 fw-semibold small lab-status-pill ' + pillClass;
      span.textContent = text;
      container.appendChild(span);
    }

    function isFieldMasked(el) {
      var wrap = el.closest('.sensitive-field-wrap');
      return !!(wrap && wrap.classList.contains('is-masked'));
    }

    function isDrugSectionHidden(el) {
      return !!(drugSection && el.closest('#drugTestSection') && drugSection.style.display === 'none');
    }

    function parseNumericValue(el, raw) {
      if (raw === '') return NaN;
      if (el.getAttribute('data-allow-unit-suffix') === 'true') {
        var match = raw.match(/^[+-]?(\d+(\.\d+)?|\.\d+)/);
        return match ? parseFloat(match[0]) : NaN;
      }
      return Number(raw);
    }

    function evaluateControl(el) {
      var param = el.getAttribute('data-param') || el.name;
      var label = el.getAttribute('data-label') || param;
      var unit = el.getAttribute('data-unit') || '';
      var row = el.closest('tr');
      var pillCell = row ? row.querySelector('.lab-pill-cell') : null;
      var raw = (el.value || '').trim();

      if (isFieldMasked(el)) {
        el.classList.remove('input-flagged', 'input-ok');
        setPill(pillCell, 'MASKED', 'badge-info');
        return {
          param: param,
          label: label,
          unit: unit,
          raw: '••••••',
          entered: true,
          abnormal: false,
          masked: true,
          statusText: 'MASKED',
          pillClass: 'badge-info',
          hiddenSection: isDrugSectionHidden(el)
        };
      }

      if (isDrugSectionHidden(el)) {
        return {
          param: param,
          label: label,
          unit: unit,
          raw: raw,
          entered: false,
          abnormal: false,
          masked: false,
          statusText: 'HIDDEN',
          pillClass: 'badge-info',
          hiddenSection: true
        };
      }

      var minAttr = el.getAttribute('data-min');
      var maxAttr = el.getAttribute('data-max');
      var hasMin = minAttr !== null && minAttr !== '';
      var hasMax = maxAttr !== null && maxAttr !== '';

      if (hasMin || hasMax) {
        if (raw === '') {
          el.classList.remove('input-flagged', 'input-ok');
          setPill(pillCell, 'Pending', 'lab-pill-pending');
          return {
            param: param,
            label: label,
            unit: unit,
            raw: '',
            entered: false,
            abnormal: false,
            masked: false,
            statusText: 'Pending',
            pillClass: 'lab-pill-pending',
            hiddenSection: false
          };
        }

        var numVal = parseNumericValue(el, raw);
        if (Number.isNaN(numVal) || !Number.isFinite(numVal)) {
          el.classList.remove('input-flagged', 'input-ok');
          setPill(pillCell, 'Recorded', 'badge-info');
          return {
            param: param,
            label: label,
            unit: unit,
            raw: raw,
            entered: true,
            abnormal: false,
            masked: false,
            statusText: 'Recorded',
            pillClass: 'badge-info',
            hiddenSection: false
          };
        }

        var minVal = hasMin ? parseFloat(minAttr) : null;
        var maxVal = hasMax ? parseFloat(maxAttr) : null;

        if (hasMin && !Number.isNaN(minVal) && numVal < minVal) {
          el.classList.add('input-flagged');
          el.classList.remove('input-ok');
          setPill(pillCell, '[LOW]', 'badge-low');
          return {
            param: param,
            label: label,
            unit: unit,
            raw: raw,
            entered: true,
            abnormal: true,
            masked: false,
            statusText: '[LOW]',
            pillClass: 'badge-low',
            hiddenSection: false
          };
        }

        if (hasMax && !Number.isNaN(maxVal) && numVal > maxVal) {
          el.classList.add('input-flagged');
          el.classList.remove('input-ok');
          setPill(pillCell, '[HIGH]', 'badge-high');
          return {
            param: param,
            label: label,
            unit: unit,
            raw: raw,
            entered: true,
            abnormal: true,
            masked: false,
            statusText: '[HIGH]',
            pillClass: 'badge-high',
            hiddenSection: false
          };
        }

        el.classList.remove('input-flagged');
        el.classList.add('input-ok');
        setPill(pillCell, '[NORMAL]', 'badge-normal');
        return {
          param: param,
          label: label,
          unit: unit,
          raw: raw,
          entered: true,
          abnormal: false,
          masked: false,
          statusText: '[NORMAL]',
          pillClass: 'badge-normal',
          hiddenSection: false
        };
      }

      // Qualitative evaluation
      if (raw === '') {
        el.classList.remove('input-flagged', 'input-ok');
        setPill(pillCell, 'Pending', 'lab-pill-pending');
        return {
          param: param,
          label: label,
          unit: unit,
          raw: '',
          entered: false,
          abnormal: false,
          masked: false,
          statusText: 'Pending',
          pillClass: 'lab-pill-pending',
          hiddenSection: false
        };
      }

      var normalAttr = el.getAttribute('data-normal-values');
      if (normalAttr) {
        var allowed = normalAttr.split(',').map(function (s) {
          return s.trim().toUpperCase();
        }).filter(Boolean);
        var upperRaw = raw.toUpperCase();
        var isNormalQual = allowed.indexOf(upperRaw) !== -1;

        if (!isNormalQual) {
          var isReactiveOrPos = (
            (upperRaw.indexOf('REACTIVE') !== -1 && upperRaw.indexOf('NON-REACTIVE') === -1 && upperRaw.indexOf('NONREACTIVE') === -1) ||
            upperRaw.indexOf('POSITIVE') !== -1 ||
            upperRaw.indexOf('TRACE') !== -1 ||
            /^\+?[1-4]\+?$/.test(upperRaw)
          );
          if (isReactiveOrPos || allowed.length > 0) {
            el.classList.add('input-flagged');
            el.classList.remove('input-ok');
            var tagText = upperRaw.indexOf('REACTIVE') !== -1 ? '[REACTIVE]' : (upperRaw.indexOf('POSITIVE') !== -1 ? '[POSITIVE]' : '[ABNORMAL]');
            setPill(pillCell, tagText, 'badge-out-of-range');
            return {
              param: param,
              label: label,
              unit: unit,
              raw: raw,
              entered: true,
              abnormal: true,
              masked: false,
              statusText: tagText,
              pillClass: 'badge-out-of-range',
              hiddenSection: false
            };
          }
        }

        el.classList.remove('input-flagged');
        el.classList.add('input-ok');
        setPill(pillCell, '[NORMAL]', 'badge-normal');
        return {
          param: param,
          label: label,
          unit: unit,
          raw: raw,
          entered: true,
          abnormal: false,
          masked: false,
          statusText: '[NORMAL]',
          pillClass: 'badge-normal',
          hiddenSection: false
        };
      }

      el.classList.remove('input-flagged', 'input-ok');
      setPill(pillCell, 'Recorded', 'badge-info');
      return {
        param: param,
        label: label,
        unit: unit,
        raw: raw,
        entered: true,
        abnormal: false,
        masked: false,
        statusText: 'Recorded',
        pillClass: 'badge-info',
        hiddenSection: false
      };
    }

    function updateVerificationTable(results) {
      var activeEntered = results.filter(function (r) {
        return !r.hiddenSection && r.entered;
      });
      var abnormalList = activeEntered.filter(function (r) {
        return r.abnormal;
      });
      var normalOrOther = activeEntered.filter(function (r) {
        return !r.abnormal;
      });

      if (abnormalBadge) {
        abnormalBadge.className = 'badge rounded-pill px-2 py-1 fw-semibold small tabular-nums ' +
          (abnormalList.length > 0 ? 'badge-high' : 'badge-normal');
        abnormalBadge.textContent = abnormalList.length + ' Abnormal';
      }

      if (enteredBadge) {
        enteredBadge.textContent = activeEntered.length + ' Entered';
      }

      if (footerAbnormal) {
        if (abnormalList.length > 0) {
          footerAbnormal.className = 'badge rounded-pill px-2 py-1 fw-semibold small tabular-nums badge-high';
          footerAbnormal.textContent = abnormalList.length + ' Flagged Parameter' + (abnormalList.length === 1 ? '' : 's') + ' (Advisory)';
        } else {
          footerAbnormal.className = 'badge rounded-pill px-2 py-1 fw-semibold small tabular-nums badge-normal';
          footerAbnormal.textContent = '0 Abnormal Parameters';
        }
      }

      if (!preCommitBody) return;
      preCommitBody.textContent = '';

      var rowsToShow = activeFilter === 'abnormal'
        ? abnormalList
        : abnormalList.concat(normalOrOther);

      if (rowsToShow.length === 0) {
        var emptyTr = document.createElement('tr');
        var emptyTd = document.createElement('td');
        emptyTd.colSpan = 3;
        emptyTd.className = 'precommit-empty-cell';
        emptyTd.textContent = activeFilter === 'abnormal'
          ? 'No out-of-range or abnormal parameters flagged.'
          : 'Enter lab values on the left to preview verification summary.';
        emptyTr.appendChild(emptyTd);
        preCommitBody.appendChild(emptyTr);
        return;
      }

      rowsToShow.forEach(function (item) {
        var tr = document.createElement('tr');
        if (item.abnormal) {
          tr.className = 'precommit-row-flagged';
        }

        var tdParam = document.createElement('td');
        tdParam.className = 'precommit-param-col';
        tdParam.textContent = item.label;

        var tdVal = document.createElement('td');
        tdVal.className = 'precommit-val-col tabular-nums';
        tdVal.textContent = item.unit && !item.masked && item.raw.indexOf(item.unit) === -1
          ? (item.raw + ' ' + item.unit)
          : item.raw;

        var tdStatus = document.createElement('td');
        tdStatus.className = 'precommit-status-col';
        var pill = document.createElement('span');
        pill.className = 'badge rounded-pill px-2 py-1 fw-semibold small lab-status-pill ' + item.pillClass;
        pill.textContent = item.statusText;
        tdStatus.appendChild(pill);

        tr.appendChild(tdParam);
        tr.appendChild(tdVal);
        tr.appendChild(tdStatus);
        preCommitBody.appendChild(tr);
      });
    }

    function evaluateAll() {
      var controls = Array.prototype.slice.call(form.querySelectorAll('.lab-nav-input'));
      var results = controls.map(evaluateControl);
      updateVerificationTable(results);
    }

    // ------------------------------------------------------------------
    // Keyboard-first vertical navigation (Tab, ArrowUp, ArrowDown, Enter)
    // ------------------------------------------------------------------
    function syncTabIndices() {
      var controls = form.querySelectorAll('.lab-nav-input');
      controls.forEach(function (el) {
        if (!el.hasAttribute('data-orig-tabindex')) {
          el.setAttribute('data-orig-tabindex', el.getAttribute('tabindex') || '0');
        }
        if (isFieldMasked(el)) {
          el.setAttribute('tabindex', '-1');
          el.setAttribute('aria-hidden', 'true');
        } else {
          el.setAttribute('tabindex', el.getAttribute('data-orig-tabindex'));
          el.removeAttribute('aria-hidden');
        }
      });
    }

    function getNavigableControls() {
      return Array.prototype.slice.call(form.querySelectorAll('.lab-nav-input')).filter(function (el) {
        if (isFieldMasked(el)) return false;
        if (isDrugSectionHidden(el)) return false;
        if (el.offsetParent === null) return false;
        return !el.disabled;
      });
    }

    function moveVertical(currentEl, delta) {
      var navList = getNavigableControls();
      var idx = navList.indexOf(currentEl);
      if (idx === -1) return;
      var nextIdx = idx + delta;
      if (nextIdx < 0 || nextIdx >= navList.length) return;
      var nextEl = navList[nextIdx];
      nextEl.focus();
      if (nextEl.tagName === 'INPUT' && typeof nextEl.select === 'function') {
        try {
          nextEl.select();
        } catch (err) {}
      }
    }

    form.addEventListener('keydown', function (e) {
      var target = e.target;
      if (!target || !target.classList || !target.classList.contains('lab-nav-input')) return;

      if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey) {
        e.preventDefault();
        moveVertical(target, 1);
        return;
      }

      if (target.tagName === 'INPUT') {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          moveVertical(target, 1);
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          moveVertical(target, -1);
        }
      }
    });

    // Listen on input, blur, and change for live non-blocking evaluation & autosave
    form.addEventListener('input', function (e) {
      var target = e.target;
      if (target && target.classList && target.classList.contains('lab-nav-input')) {
        evaluateControl(target);
        evaluateAll();
        saveDraft();
      }
    });

    form.addEventListener('blur', function (e) {
      var target = e.target;
      if (target && target.classList && target.classList.contains('lab-nav-input')) {
        evaluateControl(target);
        evaluateAll();
      }
    }, true);

    form.addEventListener('change', function (e) {
      var target = e.target;
      if (target && target.classList && target.classList.contains('lab-nav-input')) {
        evaluateControl(target);
        evaluateAll();
        saveDraft();
      }
    });

    // ------------------------------------------------------------------
    // RBAC-aware Sensitive Serology / HIV / Hepatitis Masking Toggles
    // ------------------------------------------------------------------
    function setWrapMasked(wrap, masked) {
      if (!wrap) return;
      wrap.classList.toggle('is-masked', masked);
      var btn = wrap.querySelector('[data-sensitive-toggle]');
      if (btn) {
        btn.setAttribute('aria-pressed', masked ? 'false' : 'true');
        btn.textContent = masked ? 'Reveal' : 'Mask';
      }
    }

    function updateMasterToggleState() {
      var masterBtn = document.getElementById('toggleAllSensitiveBtn');
      if (!masterBtn) return;
      var wraps = Array.prototype.slice.call(form.querySelectorAll('.sensitive-field-wrap'));
      var anyMasked = wraps.some(function (w) { return w.classList.contains('is-masked'); });
      masterBtn.setAttribute('aria-pressed', anyMasked ? 'false' : 'true');
      masterBtn.textContent = anyMasked ? 'Reveal Sensitive Serology / HIV / Hep' : 'Mask Sensitive Fields';
    }

    form.addEventListener('click', function (e) {
      var btn = e.target.closest('[data-sensitive-toggle]');
      if (!btn) return;
      e.preventDefault();
      var wrap = btn.closest('.sensitive-field-wrap');
      if (!wrap) return;
      var nextMasked = !wrap.classList.contains('is-masked');
      setWrapMasked(wrap, nextMasked);
      syncTabIndices();
      updateMasterToggleState();
      evaluateAll();
    });

    var masterToggleBtn = document.getElementById('toggleAllSensitiveBtn');
    if (masterToggleBtn) {
      masterToggleBtn.addEventListener('click', function (e) {
        e.preventDefault();
        var wraps = Array.prototype.slice.call(form.querySelectorAll('.sensitive-field-wrap'));
        var anyMasked = wraps.some(function (w) { return w.classList.contains('is-masked'); });
        wraps.forEach(function (w) {
          setWrapMasked(w, !anyMasked ? true : false);
        });
        syncTabIndices();
        updateMasterToggleState();
        evaluateAll();
      });
    }

    // ------------------------------------------------------------------
    // Pre-Commit Filter Buttons (All Entered vs Abnormal Only)
    // ------------------------------------------------------------------
    document.querySelectorAll('[data-verif-filter]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        activeFilter = btn.getAttribute('data-verif-filter') || 'all';
        document.querySelectorAll('[data-verif-filter]').forEach(function (other) {
          var isSelected = other === btn;
          other.classList.toggle('is-active', isSelected);
          other.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
        });
        evaluateAll();
      });
    });

    // ------------------------------------------------------------------
    // Conditional Drug Test Section Toggle
    // ------------------------------------------------------------------
    window.toggleDrugTestFields = function (skipSave) {
      if (!drugCheckbox || !drugSection || !drugHiddenVal) return;
      if (drugCheckbox.checked) {
        drugSection.style.display = 'block';
        drugHiddenVal.value = '1';
      } else {
        drugSection.style.display = 'none';
        drugHiddenVal.value = '0';
      }
      evaluateAll();
      if (!skipSave) {
        saveDraft();
      }
    };

    // ------------------------------------------------------------------
    // sessionStorage Draft Auto-Save (keyed by patient_number + route)
    // ------------------------------------------------------------------
    function saveDraft() {
      try {
        var fields = {};
        form.querySelectorAll('input[name], select[name], textarea[name]').forEach(function (el) {
          if (!el.name || el.name === 'csrf_token') return;
          if (el.type === 'checkbox' || el.type === 'radio') {
            if (el.checked) fields[el.name] = el.value;
          } else {
            fields[el.name] = el.value;
          }
        });
        var payload = {
          fields: fields,
          drug_test_required: drugCheckbox && drugCheckbox.checked ? '1' : '0',
          savedAt: new Date().toISOString()
        };
        window.sessionStorage.setItem(draftKey, JSON.stringify(payload));
        if (draftStatusEl) {
          draftStatusEl.textContent = 'Draft auto-saved';
        }
        if (clearDraftBtn) {
          clearDraftBtn.style.display = 'inline-flex';
        }
      } catch (err) {}
    }

    function restoreDraft() {
      try {
        var raw = window.sessionStorage.getItem(draftKey);
        if (!raw) return false;
        var parsed = JSON.parse(raw);
        if (!parsed || !parsed.fields) return false;

        var controlsByName = {};
        Array.prototype.forEach.call(form.elements, function (el) {
          if (el.name && el.name !== 'csrf_token') {
            controlsByName[el.name] = el;
          }
        });

        Object.keys(parsed.fields).forEach(function (name) {
          if (name === 'csrf_token') return;
          var el = controlsByName[name];
          if (!el) return;
          el.value = parsed.fields[name];
        });

        if (drugCheckbox && typeof parsed.drug_test_required === 'string') {
          drugCheckbox.checked = parsed.drug_test_required === '1';
        }

        if (draftStatusEl) {
          draftStatusEl.textContent = 'Restored local draft';
        }
        if (clearDraftBtn) {
          clearDraftBtn.style.display = 'inline-flex';
        }
        return true;
      } catch (err) {
        return false;
      }
    }

    if (clearDraftBtn) {
      clearDraftBtn.addEventListener('click', function () {
        try {
          window.sessionStorage.removeItem(draftKey);
        } catch (err) {}
        form.reset();
        if (drugCheckbox && drugHiddenVal) {
          drugCheckbox.checked = drugHiddenVal.value === '1';
        }
        window.toggleDrugTestFields(true);
        if (draftStatusEl) {
          draftStatusEl.textContent = 'Draft cleared';
        }
        clearDraftBtn.style.display = 'none';
        evaluateAll();
      });
    }

    form.addEventListener('submit', function () {
      try {
        window.sessionStorage.removeItem(draftKey);
      } catch (err) {}
    });

    // Initialize state
    restoreDraft();
    window.toggleDrugTestFields(true);
    syncTabIndices();
    updateMasterToggleState();
    evaluateAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLabEntry);
  } else {
    initLabEntry();
  }
})();
