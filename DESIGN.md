---
name: ihsc-clinic-design-system
description: "Unified Medical SaaS Design System for IHSC Clinic Management System: minimalist, modern, sleek, high-precision healthcare management aesthetic."
version: 1.0.0

colors:
  primary: "#2563EB"
  primary-hover: "#1D4ED8"
  primary-light: "#EFF6FF"
  primary-subtle: "#F5F9FF"
  sidebar-brand: "#0F52BA"
  sidebar-brand-hover: "#0c4194"
  
  canvas: "#F8FAFC"
  surface: "#FFFFFF"
  surface-hover: "#F1F5F9"
  
  text-main: "#0F172A"
  text-secondary: "#475569"
  text-muted: "#64748B"
  
  border: "#E2E8F0"
  border-subtle: "#F1F5F9"
  border-strong: "#CBD5E1"
  
  status-success: "#16A34A"
  status-success-bg: "#DCFCE7"
  status-warning: "#F59E0B"
  status-warning-bg: "#FEF3C7"
  status-danger: "#DC2626"
  status-danger-bg: "#FEE2E2"
  status-info: "#0EA5E9"
  status-info-bg: "#E0F2FE"

typography:
  font-family: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
  font-family-mono: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"
  display-title:
    fontSize: "1.75rem"
    fontWeight: "700"
    letterSpacing: "-0.025em"
  section-heading:
    fontSize: "1.25rem"
    fontWeight: "600"
    letterSpacing: "-0.015em"
  card-title:
    fontSize: "1.0rem"
    fontWeight: "600"
  body:
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
  caption:
    fontSize: "0.75rem"
    fontWeight: "500"

radii:
  sm: "4px"
  md: "6px"
  lg: "8px"
  card: "10px"

shadows:
  xs: "0 1px 2px rgba(15, 23, 42, 0.04)"
  sm: "0 1px 3px rgba(15, 23, 42, 0.06), 0 1px 2px rgba(15, 23, 42, 0.04)"
  md: "0 4px 6px -1px rgba(15, 23, 42, 0.07), 0 2px 4px -2px rgba(15, 23, 42, 0.04)"
  lg: "0 10px 15px -3px rgba(15, 23, 42, 0.08), 0 4px 6px -4px rgba(15, 23, 42, 0.03)"
---

# IHSC Clinic Design System Specification

## Visual Hierarchy & Craft Rules
1. **Clinical Light Mode**: Enforced clean slate background (`#F8FAFC`) with crisp white surface cards (`#FFFFFF`).
2. **Restrained Blue Palette**: Primary accent blue (`#2563EB`) reserved for interactive states, primary actions, and active navigation indicators; Sapphire Blue (`#0F52BA`) for sidebar and primary branding containers. Avoid uncalibrated secondary blues (`#1E63B8`, `#1e3a8a`, `#035afc`).
3. **Subtle Elevation & Borders**: Hairline borders (`#E2E8F0`) paired with micro-shadows (`var(--shadow-xs)`). No heavy drop-shadows or jarring borders.
4. **Subtle Rounded Corners**: Uniform `8px` corner radius across cards, inputs, and buttons. No exaggerated pill shapes or completely square elements.
5. **High-Density Usability**: Tables, queues, and entry forms are optimized for high-throughput clinical staff (vitals, laboratory, physician review, billing).
6. **Sharp & Crisp Google Fonts Iconography**: Standardized on Google Fonts **Material Symbols Sharp** (with **Material Symbols Outlined** fallback). Rendered with razor-sharp anti-aliasing (`text-rendering: geometricPrecision; -webkit-font-smoothing: antialiased; font-variation-settings: 'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24`). Active navigation states use filled glyphs (`'FILL' 1`). Colors are context-calibrated: white on primary buttons, crisp slate on default navigation, semantic green on receipts, and indigo/purple on laboratory and psychology slips.
