# IHSC Clinic Management System — UI Design System

## 1. Core Design Philosophy
- **Work-Centric & Keyboard-First:** Prioritize speed, high scanability, and zero-popup clinical workflows over decorative UI.
- **Stack:** Bootstrap 5, Vanilla JavaScript, Jinja2 templates, and Flask-SocketIO (LAN-first, zero external CDN dependencies in production).
- **Compliance & Safety:** Advisory threshold badges never alter values or block typing. Sensitive fields (HIV, Hepatitis) remain masked unless authorized by RBAC.

## 2. Color Tokens (`static/css/clinic-theme.css`)
- `--ihsc-navy`: `#1e3a8a` (Sidebar, primary headers, active navigation)
- `--ihsc-blue`: `#0284c7` (Primary action buttons, active focus rings)
- `--ihsc-bg`: `#f8fafc` (Page background)
- `--ihsc-surface`: `#ffffff` (Cards, tables, drawers; `1px solid #e2e8f0` border, `8px` radius)
- `--ihsc-text`: `#0f172a` (Primary text)
- `--ihsc-muted`: `#64748b` (Labels, timestamps, reference ranges)

## 3. Semantic Status Badges
Use pill badges (`rounded-pill px-2 py-1 fw-semibold small`) consistently across all queues and tables:
- **Normal / Cleared / Paid:** BG `#dcfce7`, Text `#166534`, Border `#86efac`
- **High / Low / Out-of-Range / Unfit:** BG `#fef2f2`, Text `#dc2626`, Border `1.5px solid #dc2626`
- **Pending Payment / Route Locked:** BG `#fef3c7`, Text `#b45309`, Border `#fcd34d`
- **In Progress / Pending Station:** BG `#e0f2fe`, Text `#0369a1`, Border `#7dd3fc`
- **Pending Re-Test:** BG `#f3e8ff`, Text `#7e22ce`, Border `#d8b4fe`

## 4. Typography & Density
- **Font Family:** `'Inter', system-ui, -apple-system, sans-serif`
- **Tabular Alignment:** Apply `font-variant-numeric: tabular-nums;` to all Patient UIDs, lab counts, reference ranges, timestamps, and PHP currency amounts.
- **Table Density:** Compact rows (`py-2 px-3`), sticky table headers (`position: sticky; top: 0;`), subtle row hover (`#f1f5f9`).

## 5. Layout & Interaction Rules
- **App Shell (`base.html`):** Fixed `240px` role-filtered left sidebar + sticky `56px` top bar (`Ctrl+K` global patient search, active role badge, Socket.IO connection indicator).
- **Lab Encoding UX:** Never trigger `alert()` or blocking modals on keystrokes. Evaluate numeric inputs on `input`/`blur` against `data-min` and `data-max` and toggle inline red borders + `[HIGH]`/`[LOW]` pills.
- **LAN Resilience:** Auto-save active form inputs to `sessionStorage` keyed by `patient_uid` + route, clearing only on successful POST commit.