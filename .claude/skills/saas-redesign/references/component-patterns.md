# Component Patterns

Target end state for each surface type. Pass the relevant sections to `vue-expert` when polishing a view so all views come out consistent.

Every value below references a token from `design-tokens.css`. If a needed value is not in the scale, add it to the token layer — do not hardcode it in a view.

## Page header

Every view opens the same way. Consistency here does more for perceived polish than any individual component.

```vue
<div class="page-header">
  <div>
    <h2>{{ t('inventory.title') }}</h2>
    <p>{{ t('inventory.subtitle') }}</p>
  </div>
  <div class="page-actions"><!-- optional buttons --></div>
</div>
```

```css
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}
.page-header h2 {
  font-size: var(--text-xl);
  font-weight: 600;
  letter-spacing: var(--tracking-tight);
  color: var(--text-primary);
}
.page-header p {
  margin-top: var(--space-1);
  font-size: var(--text-sm);
  color: var(--text-muted);
}
```

Note the weight drop from 700 to 600 and size from `1.875rem` to `--text-xl`. Oversized bold headings are the strongest "dated dashboard" signal; the sidebar already provides page context, so the heading does not have to shout.

## Stat tiles

```vue
<div class="stats-grid">
  <div class="stat-card" v-for="s in stats" :key="s.id">
    <div class="stat-label">{{ s.label }}</div>
    <div class="stat-value">{{ s.value }}</div>
    <div v-if="s.delta" class="stat-delta" :class="s.direction">{{ s.delta }}</div>
  </div>
</div>
```

```css
.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: var(--space-4);
  margin-bottom: var(--space-5);
}
.stat-label {
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: var(--tracking-wide);
  color: var(--text-muted);
  margin-bottom: var(--space-2);
}
.stat-value {
  font-size: var(--text-2xl);
  font-weight: 600;
  letter-spacing: var(--tracking-tight);
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}
.stat-delta { margin-top: var(--space-1); font-size: var(--text-xs); font-weight: 600; }
.stat-delta.up   { color: var(--success); }
.stat-delta.down { color: var(--danger); }
```

Keep semantic color on the delta, not the whole number. The existing `.stat-card.warning/.success/.danger` modifiers that recolor `.stat-value` should be retired in favor of this — a large colored number reads as an error state even when it is just a metric. Retire them by rewriting the modifier rules, not by editing every call site.

## Tables

Denser than default, with a sticky header for long lists.

```css
thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: var(--bg-subtle);
  padding: var(--space-2) var(--space-3);
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: var(--tracking-wide);
  color: var(--text-secondary);
  border-bottom: 1px solid var(--border);
  text-align: left;
}
td {
  padding: var(--space-3);
  font-size: var(--text-sm);
  color: var(--text-secondary);
  border-top: 1px solid var(--bg-subtle);
}
tbody tr { transition: background var(--transition); }
tbody tr:hover { background: var(--bg-subtle); }

/* Numeric columns right-align with tabular figures so decimal
   points line up down the column. */
th.numeric, td.numeric { text-align: right; font-variant-numeric: tabular-nums; }
```

Wrap every table in `.table-container { overflow-x: auto; }`. A table that widens the page body instead of scrolling itself is the most common source of horizontal page scroll.

## Buttons

Three variants, no more.

```css
.btn {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
  font-size: var(--text-sm);
  font-weight: 500;
  border: 1px solid transparent;
  cursor: pointer;
  transition: background var(--transition), border-color var(--transition);
}
.btn-primary   { background: var(--accent); color: #fff; }
.btn-primary:hover { background: var(--accent-hover); }
.btn-secondary { background: var(--bg-surface); color: var(--text-secondary); border-color: var(--border); }
.btn-secondary:hover { border-color: var(--border-strong); background: var(--bg-subtle); }
.btn-ghost     { background: transparent; color: var(--text-muted); }
.btn-ghost:hover { background: var(--bg-subtle); color: var(--text-primary); }
.btn:disabled  { opacity: 0.5; cursor: not-allowed; }
```

## Form controls

Selects and inputs share one appearance — the filter bar's controls should be indistinguishable from any in-view control.

```css
.filter-select, input[type="text"], input[type="search"], select {
  height: 36px;
  padding: 0 var(--space-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg-surface);
  color: var(--text-primary);
  font-size: var(--text-sm);
  font-family: inherit;
  transition: border-color var(--transition), box-shadow var(--transition);
}
.filter-select:focus, input:focus, select:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgb(37 99 235 / 0.12);
}
```

The focus ring replaces the outline here, so this is not a regression on the accessibility rule in the token file.

## Sub-header / filter bar

Once the top nav is gone the filter bar becomes the top edge of the main column and should read as a toolbar, not a second nav.

```css
.filters-bar {
  position: sticky;
  top: 0;                        /* was 70px — see sidebar-layout.md */
  z-index: 20;
  min-height: var(--subheader-height);
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-6);
  background: rgb(255 255 255 / 0.85);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
}
```

## Empty, loading, and error states

A view that renders nothing for empty data looks broken. All three states share one frame.

```css
.state-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-7) var(--space-5);
  text-align: center;
  color: var(--text-muted);
  font-size: var(--text-sm);
}
```

For loading, prefer skeleton blocks matching the shape of the content over a centered "Loading…" — the layout does not jump when data arrives:

```css
.skeleton {
  background: linear-gradient(90deg, var(--bg-subtle) 25%, #e9eef5 50%, var(--bg-subtle) 75%);
  background-size: 200% 100%;
  animation: skeleton-shift 1.4s ease-in-out infinite;
  border-radius: var(--radius-sm);
}
@keyframes skeleton-shift {
  from { background-position: 200% 0; }
  to   { background-position: -200% 0; }
}
```

The `prefers-reduced-motion` block in the token file already neutralizes this animation.

## Charts

Charts here are hand-written SVG. Restyle, do not replace.

- Series colors from tokens; never more than one accent hue per chart unless the series are genuinely categorical.
- Gridlines `var(--border)` at 1px; axis labels `var(--text-muted)` at `--text-xs`.
- Bars and areas get `--radius-sm` on the leading edge only.
- Every chart needs a `<title>` element inside the SVG for screen readers.
- If a chart needs real redesign work rather than restyling, load the `dataviz` skill — it covers palette construction and chart-form choice properly.

## Modals

The app has five modal components. They must all match.

```css
.modal-backdrop {
  position: fixed; inset: 0;
  background: rgb(15 23 42 / 0.5);
  backdrop-filter: blur(2px);
  display: grid; place-items: center;
  padding: var(--space-5);
  z-index: 100;
}
.modal {
  background: var(--bg-surface);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-lg);
  width: 100%;
  max-width: 640px;
  max-height: 85vh;
  display: flex;
  flex-direction: column;    /* header/footer fixed, body scrolls */
}
.modal-body { overflow-y: auto; padding: var(--space-5); }
```

Modals sit above the sidebar — their `z-index` must exceed it.
