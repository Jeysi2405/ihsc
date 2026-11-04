/**
 * Scanner Controller for IHSC Station Queues
 * Supports:
 *  1. Physical USB barcode/QR scanner input (keyboard wedge with Enter).
 *  2. Offline HTML5 Camera Scanner modal via html5-qrcode.min.js.
 *  3. Auto-focus management so station staff can simply point and scan.
 */
document.addEventListener('DOMContentLoaded', function () {
  const scanForm = document.getElementById('stationScanForm');
  const scanInput = document.getElementById('stationScanInput');
  const cameraBtn = document.getElementById('openCameraScannerBtn');
  const cameraModal = document.getElementById('cameraScannerModal');
  const closeCameraBtn = document.getElementById('closeCameraScannerBtn');
  const cancelCameraBtn = document.getElementById('cancelCameraScannerBtn');
  const cameraFeedback = document.getElementById('cameraScanFeedback');
  const qrReaderContainerId = 'station-qr-reader';

  let html5QrCodeScanner = null;
  let isScanningCamera = false;

  // 1. Auto-focus scan input on load
  if (scanInput) {
    scanInput.focus();

    // Re-focus scan input if clicked outside interactive elements
    document.addEventListener('click', function (e) {
      // Don't steal focus if interacting with inputs, selects, modals, or buttons
      const target = e.target;
      if (
        cameraModal && cameraModal.classList.contains('active')
      ) {
        return;
      }
      if (
        ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(target.tagName) ||
        target.closest('.modal') ||
        target.closest('.dropdown')
      ) {
        return;
      }
      if (scanInput && document.activeElement !== scanInput) {
        // Only re-focus if user is not selecting text
        const selection = window.getSelection();
        if (!selection || selection.toString().length === 0) {
          scanInput.focus();
        }
      }
    });

    // Handle USB Scanner Enter / Form submission
    if (scanForm) {
      scanForm.addEventListener('submit', function (e) {
        const val = (scanInput.value || '').trim();
        if (!val) {
          e.preventDefault();
          scanInput.focus();
        }
      });
    }
  }

  // 2. Camera Scanner Integration via html5-qrcode
  function openCameraModal() {
    if (!cameraModal) return;
    cameraModal.classList.add('active');
    cameraModal.style.display = 'flex';
    cameraFeedback.textContent = 'Initializing camera...';
    cameraFeedback.className = 'scanner-feedback-text text-muted';

    // Verify secure context for camera
    const isSecure = window.isSecureContext || location.hostname === 'localhost' || location.hostname === '127.0.0.1';
    if (!isSecure) {
      cameraFeedback.textContent = 'Camera access requires HTTPS or localhost.';
      cameraFeedback.className = 'scanner-feedback-text text-danger';
      return;
    }

    if (typeof Html5Qrcode === 'undefined') {
      cameraFeedback.textContent = 'Camera scanner library not loaded. Please refresh or use manual/USB scan.';
      cameraFeedback.className = 'scanner-feedback-text text-danger';
      return;
    }

    try {
      html5QrCodeScanner = new Html5Qrcode(qrReaderContainerId);
      isScanningCamera = true;

      const config = {
        fps: 10,
        qrbox: { width: 250, height: 250 },
        aspectRatio: 1.0
      };

      html5QrCodeScanner.start(
        { facingMode: 'environment' },
        config,
        onQrScanSuccess,
        onQrScanError
      ).catch(function (err) {
        console.warn('Facing mode environment failed, trying default camera:', err);
        // Fallback to any available video source
        html5QrCodeScanner.start(
          {},
          config,
          onQrScanSuccess,
          onQrScanError
        ).catch(function (e) {
          console.error('Camera start error:', e);
          cameraFeedback.textContent = 'Unable to access camera: ' + (e.message || e);
          cameraFeedback.className = 'scanner-feedback-text text-danger';
        });
      });
    } catch (err) {
      console.error('Html5Qrcode init error:', err);
      cameraFeedback.textContent = 'Error initializing camera: ' + err.message;
      cameraFeedback.className = 'scanner-feedback-text text-danger';
    }
  }

  function stopCameraModal() {
    if (html5QrCodeScanner && isScanningCamera) {
      html5QrCodeScanner.stop().then(function () {
        html5QrCodeScanner.clear();
        isScanningCamera = false;
      }).catch(function (err) {
        console.warn('Error stopping camera:', err);
        isScanningCamera = false;
      });
    }
    if (cameraModal) {
      cameraModal.classList.remove('active');
      cameraModal.style.display = 'none';
    }
    if (scanInput) {
      scanInput.focus();
    }
  }

  function onQrScanSuccess(decodedText, decodedResult) {
    if (!decodedText) return;
    cameraFeedback.textContent = 'Code detected: ' + decodedText + ' - Submitting...';
    cameraFeedback.className = 'scanner-feedback-text text-success';

    // Beep sound feedback (audio context)
    playBeep();

    // Fill form and submit
    if (scanInput && scanForm) {
      scanInput.value = decodedText.trim();
      setTimeout(function () {
        stopCameraModal();
        scanForm.submit();
      }, 350);
    } else {
      stopCameraModal();
    }
  }

  function onQrScanError(errorMessage) {
    // Routine scan frame parse failure, ignore in idle
  }

  function playBeep() {
    try {
      const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, audioCtx.currentTime); // A5 note
      gain.gain.setValueAtTime(0.1, audioCtx.currentTime);
      osc.start();
      osc.stop(audioCtx.currentTime + 0.12);
    } catch (e) {
      // AudioContext not allowed or not supported, ignore
    }
  }

  if (cameraBtn) {
    cameraBtn.addEventListener('click', openCameraModal);
  }
  if (closeCameraBtn) {
    closeCameraBtn.addEventListener('click', stopCameraModal);
  }
  if (cancelCameraBtn) {
    cancelCameraBtn.addEventListener('click', stopCameraModal);
  }

  // Close modal on Escape
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && cameraModal && cameraModal.classList.contains('active')) {
      stopCameraModal();
    }
  });
});

