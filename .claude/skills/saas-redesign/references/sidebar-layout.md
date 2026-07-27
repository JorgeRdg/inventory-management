# Sidebar Layout

The shell change: `header` + `main` stacked vertically becomes `aside` + `main-column` side by side. Hand this file's specs to `vue-expert`.

## Root layout

The root component becomes a flex row. The sidebar owns its own scroll; the main column owns the page scroll.

```vue
<template>
  <div class="app-shell">
    <AppSidebar
      :collapsed="sidebarCollapsed"
      @toggle="sidebarCollapsed = !sidebarCollapsed"
      @show-profile-details="showProfileDetails = true"
      @show-tasks="showTasks = true"
    />
    <div class="app-main">
      <FilterBar />
      <main class="main-content">
        <router-view />
      </main>
    </div>
    <!-- modals stay at shell level, unchanged -->
  </div>
</template>
```

```css
.app-shell {
  display: flex;
  min-height: 100vh;
  background: var(--bg-app);
}

.app-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  /* Without min-width:0 a flex child refuses to shrink below its
     content width, so wide tables push the layout out and clip
     the left edge. This one line prevents that. */
  min-width: 0;
}

.main-content {
  flex: 1;
  width: 100%;
  max-width: var(--content-max);
  margin: 0 auto;
  padding: var(--space-5) var(--space-6);
}
```

## Sticky offset — the required fix

Anything previously stuck below the top nav used its height as an offset. In this repo `FilterBar.vue` has:

```css
.filters-bar { position: sticky; top: 70px; }   /* 70px = removed header */
```

With the header gone this leaves a 70px dead gap and the bar detaches from the viewport edge on scroll. Change to `top: 0`. Also drop `.filters-container`'s `max-width: 1600px; margin: 0 auto` if the bar should span the main column — otherwise its content will not align with `.main-content` beneath it. Grep for other `top:` offsets before finishing.

## AppSidebar.vue

Structure: brand → nav sections → footer. Nav items come from a data array so labels, routes, and icons stay in one place.

```vue
<template>
  <aside class="sidebar" :class="{ collapsed }">
    <div class="sidebar-brand">
      <router-link to="/" class="brand-link">
        <span class="brand-mark" aria-hidden="true">FI</span>
        <span v-if="!collapsed" class="brand-text">
          <span class="brand-name">{{ t('nav.companyName') }}</span>
          <span class="brand-sub">{{ t('nav.subtitle') }}</span>
        </span>
      </router-link>
    </div>

    <nav class="sidebar-nav" :aria-label="t('nav.primary')">
      <div v-for="section in navSections" :key="section.id" class="nav-section">
        <p v-if="!collapsed" class="nav-section-label">{{ t(section.labelKey) }}</p>
        <router-link
          v-for="item in section.items"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: $route.path === item.path }"
          :title="collapsed ? t(item.labelKey) : null"
        >
          <span class="nav-icon" aria-hidden="true" v-html="item.icon"></span>
          <span v-if="!collapsed" class="nav-label">{{ t(item.labelKey) }}</span>
        </router-link>
      </div>
    </nav>

    <div class="sidebar-footer">
      <LanguageSwitcher v-if="!collapsed" />
      <ProfileMenu
        :compact="collapsed"
        @show-profile-details="$emit('show-profile-details')"
        @show-tasks="$emit('show-tasks')"
      />
      <button
        class="collapse-btn"
        :aria-label="collapsed ? t('nav.expand') : t('nav.collapse')"
        :aria-expanded="!collapsed"
        @click="$emit('toggle')"
      >
        <!-- chevron SVG, rotated via CSS when collapsed -->
      </button>
    </div>
  </aside>
</template>
```

Route→label mapping for this app (reuse the existing `nav.*` keys — do not invent new ones for these):

| Path | Key | Icon concept |
|---|---|---|
| `/` | `nav.overview` | 2x2 grid |
| `/inventory` | `nav.inventory` | box / package |
| `/orders` | `nav.orders` | clipboard list |
| `/spending` | `nav.finance` | currency / trend line |
| `/demand` | `nav.demandForecast` | chart with rising line |
| `/reports` | `nav.reports` *(new key — `Reports` is hardcoded today)* | document |

Suggested grouping: **Operations** (`/`, `/inventory`, `/orders`) and **Analytics** (`/spending`, `/demand`, `/reports`).

New i18n keys required in **every** file in `client/src/locales/`: `nav.reports`, `nav.primary`, `nav.expand`, `nav.collapse`, and the two section labels. Adding them to English only leaves other locales rendering raw key strings.

## Sidebar styles

```css
.sidebar {
  width: var(--sidebar-width);
  flex-shrink: 0;               /* never let content squeeze the sidebar */
  display: flex;
  flex-direction: column;
  background: var(--bg-sidebar);
  border-right: 1px solid var(--border);
  position: sticky;
  top: 0;
  height: 100vh;
  overflow-y: auto;
  transition: width var(--transition);
}

.sidebar.collapsed { width: var(--sidebar-width-collapsed); }

.sidebar-nav {
  flex: 1;                      /* pushes the footer to the bottom */
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.nav-section-label {
  padding: 0 var(--space-3);
  margin-bottom: var(--space-2);
  font-size: var(--text-xs);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: var(--tracking-wide);
  color: var(--text-on-dark-muted);
}

.nav-item {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  color: var(--text-on-dark-muted);
  text-decoration: none;
  font-size: var(--text-sm);
  font-weight: 500;
  white-space: nowrap;          /* labels must not wrap mid-collapse */
  transition: background var(--transition), color var(--transition);
}

.nav-item:hover { background: rgb(255 255 255 / 0.06); color: #fff; }

.nav-item.active {
  background: rgb(37 99 235 / 0.16);
  color: #fff;
}

/* Active marker on the leading edge — the sidebar equivalent of
   the underline the top nav used. */
.nav-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  width: 3px;
  height: 20px;
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: var(--accent);
}
.nav-item { position: relative; }

.nav-icon {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  display: grid;
  place-items: center;
}
.nav-icon :deep(svg) { width: 20px; height: 20px; }

.sidebar-footer {
  padding: var(--space-3);
  border-top: 1px solid rgb(255 255 255 / 0.08);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
```

## Responsive

Auto-collapse below 1024px rather than leaving a wide sidebar on narrow screens:

```css
@media (max-width: 1024px) {
  .sidebar { width: var(--sidebar-width-collapsed); }
  .sidebar .nav-label,
  .sidebar .nav-section-label,
  .sidebar .brand-text { display: none; }
}
```

Below 768px, either move the sidebar off-canvas behind a toggle or keep the icon rail. Do not let it overlap content.

## Icons

Inline SVG only, no emoji, no icon font. Uniform spec so they optically match:

```html
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor"
     stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
  <!-- paths -->
</svg>
```

`stroke="currentColor"` is what makes icons inherit nav hover and active colors automatically.
