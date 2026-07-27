---
name: saas-redesign
description: Redesign a Vue 3 app's UI into a modern SaaS interface — vertical left sidebar navigation replacing the top nav bar, a shared design-token layer, consistent spacing, and polished cards/tables/forms. Use when asked to modernize, restyle, or redesign the frontend look and feel, move navigation to a sidebar, make the UI look professional/SaaS-like, or clean up inconsistent spacing and styling across views.
---

# SaaS UI Redesign

Converts a top-nav Vue 3 app into a modern SaaS-style shell: fixed vertical sidebar, token-driven styling, and consistent surfaces across every view.

The redesign is **visual only**. Never change data flow, API calls, computed properties, router paths, or i18n keys. If a view's markup must change to restyle it, keep the same bindings and `v-for` keys.

## Non-negotiables

- **Delegate every `.vue` create/modify to the `vue-expert` subagent** (project rule in `CLAUDE.md`). This skill's job is to plan the redesign, write the token layer, and hand `vue-expert` precise specs — not to edit components directly.
- **No emojis in UI.** Sidebar icons are inline SVG (24x24 viewBox, `stroke="currentColor"`, `fill="none"`, `stroke-width="1.5"`). Never icon fonts, never emoji glyphs.
- **Verify in the browser with Playwright MCP** (`mcp__playwright__*`) against `http://localhost:3000`. A redesign is not done until it has been seen.
- Keep the existing slate/gray palette family. This is a polish pass, not a rebrand.

## Workflow

### 1. Audit before touching anything

Read the app shell and inventory what exists:

- The root component holding the nav (here: `client/src/App.vue`) — it also holds the **global unscoped stylesheet**, which is where tokens go.
- Every view in `client/src/views/*.vue` and shared component in `client/src/components/*.vue`.
- Any element positioned relative to the top nav's height. In this repo `FilterBar.vue` is `position: sticky; top: 70px` — that hardcoded offset **will break** when the header is removed, and is the single most common regression in this redesign.

Record: nav links and their routes, the global class vocabulary (`.card`, `.stat-card`, `.badge`, `.page-header`, …), and hardcoded hex colors and spacing values that should become tokens.

### 2. Install the design-token layer

Read `references/design-tokens.css` and merge it into the global `<style>` block of the root component. Add tokens *first*, then convert existing global rules to reference them.

Do not delete existing global classes — views depend on them. Rewrite their internals in terms of tokens so every view inherits the polish for free. This is what makes spacing consistent without editing seven view files.

### 3. Build the sidebar shell

Read `references/sidebar-layout.md` for the full `AppSidebar.vue` component and the root-layout restructure.

Hand `vue-expert` this spec:
- Create `components/AppSidebar.vue` — brand block, nav sections with SVG icons, collapse toggle, footer slot for the profile/language controls that lived in the top nav.
- Restructure the root component to `.app-shell` (flex row): sidebar + `.app-main` (flex column) containing any sticky sub-header, then `<main>`.
- Preserve every existing route link, `active` state, and i18n `t()` call. The sidebar reuses `nav.*` translation keys; new labels (section headings) need keys added to **all** locale files in `client/src/locales/`, not just English.
- Fix the sticky offset found in step 1 — `top: 0` once the top nav is gone.

### 4. Polish views one at a time

For each view, in a **separate `vue-expert` invocation**: one view per agent, run independently. Do not batch — a single agent rewriting seven large views produces inconsistent results and unreviewable diffs.

Give each agent the same spec so output stays uniform. Read `references/component-patterns.md` and pass the relevant patterns: page headers, stat tiles, card surfaces, table density, badges, empty and loading states.

Rules for every view pass:
- Replace hardcoded hex/px with tokens.
- Vertical rhythm comes from tokens only — no ad-hoc `margin-bottom: 13px`.
- Charts are custom SVG here. Restyle strokes/fills to token colors; do not swap in a chart library.
- If the view is large (`Dashboard.vue` and `Spending.vue` are 1200+ and 850+ lines), tell the agent to restyle in place rather than restructure. Extracting components is a separate task with its own review.

### 5. Verify

With the app running (`/start` skill if it isn't), drive Playwright MCP:
- Visit every route. Confirm the sidebar renders, the active item matches the route, and no content sits under the sidebar.
- Check the sub-header/filter bar sticks correctly on scroll — the step-1 regression.
- Screenshot at 1440px and 1024px. Below the collapse breakpoint the sidebar must collapse to icons, not overlap content.
- Confirm no horizontal scrollbar on `body` at any width.

Report what you actually saw. If a view still looks off, say which one.

## Common failures

| Symptom | Cause |
|---|---|
| Filter bar floats mid-page or hides under content | Hardcoded `top: 70px` from the removed header |
| Content clipped on the left | `.app-main` missing `min-width: 0` in a flex row |
| Sidebar scrolls away | Needs `position: sticky; top: 0; height: 100vh` |
| Labels vanish in one language | New i18n keys added to `en` only |
| Views drift stylistically | Views polished in one batched agent call instead of one each |
