# Installed Design Plugins & Craft Tooling

This repository is integrated with five industry-standard UI/UX and developer craft plugins:

---

## 1. Awesome DESIGN.md (`awesome-design-md`)
- **Source**: [VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md)
- **Role**: Curated library of 84+ real-world design system specifications.
- **Key References**:
  - `Linear.app`: High-density, precision-engineered dark/light developer canvas.
  - `Stripe`: Ultra-clean financial tables, crisp borders, subtle elevation.
  - `Apple`: Restrained minimalism, generous whitespace, deliberate typography.
  - `Supabase & Vercel`: Modern developer dashboards, subtle dividers, accent badges.

---

## 2. Impeccable Design (`impeccable`)
- **Source**: [pbakaus/impeccable](https://github.com/pbakaus/impeccable) (v4.8.0 by Paul Bakaus)
- **Role**: Complete frontend design craft suite with 24 specialized workflows.
- **Core Commands & Capabilities**:
  - `shape`: UX/UI structural planning before code implementation.
  - `audit` & `critique`: In-depth accessibility (a11y), responsive behavior, and heuristic scoring.
  - `polish`: Final quality pass for typography, contrast, alignment, and spacing.
  - `bolder` / `quieter`: Calibrating visual weight without altering functionality.
  - `harden`: Ensuring edge cases, empty states, and error handling are production-ready.

---

## 3. Taste Skill (`taste-skill`)
- **Source**: [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) (v2.1.5 by Leon)
- **Role**: Anti-slop frontend art direction and real-browser inspection.
- **Key Guidance**:
  - `app-screens.md`: Purpose-built guidelines for dashboards, work queues, admin views, and data grids.
  - Eliminates generic AI templates, unnecessary decorative gradients, and cluttered cards.
  - Enforces optical alignment, intentional whitespace, and balanced typography.

---

## 4. Web Interface Guidelines (`web-interface-guidelines`)
- **Source**: [vercel-labs/web-interface-guidelines](https://github.com/vercel-labs/web-interface-guidelines)
- **Role**: Vercel Labs engineering standards for accessible, fast, and delightful interfaces.
- **Strict Guardrails**:
  - Visible `:focus-visible` without raw `outline: none`.
  - Hit targets $\ge 24\text{px}$ (mobile $\ge 44\text{px}$).
  - Mobile inputs font size $\ge 16\text{px}$ to prevent iOS Safari auto-zoom.
  - Never block paste in inputs/textareas.
  - Async updates announced via `aria-live="polite"`.
  - GPU-accelerated motion only (`transform`, `opacity`); never `transition: all`.

---

## 5. Playwright MCP (`playwright-mcp`)
- **Source**: [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp) (Microsoft)
- **Role**: Real-browser automation and end-to-end testing protocol.
- **Capabilities**:
  - Live accessibility tree inspection.
  - Multi-viewport layout testing (Desktop 1440px, Tablet 820px, Mobile 390px).
  - Automated interaction and form validation verification.
