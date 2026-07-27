<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
      <p class="filters-note">{{ t('restocking.filtersNotApplicable') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <!-- Budget slider -->
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
        </div>
        <p class="budget-hint">{{ t('restocking.budgetHint') }}</p>
        <div class="budget-slider">
          <div class="budget-value">{{ formatCurrency(budgetUsd, currentCurrency) }}</div>
          <div class="slider-track-wrapper">
            <input
              type="range"
              class="budget-range"
              v-model.number="budgetUsd"
              :min="budgetHint.min"
              :max="budgetHint.max"
              :step="budgetHint.step"
              :disabled="updating"
            />
            <div
              v-if="fullCoverageLeftPercent !== null"
              class="full-coverage-marker"
              :style="{ left: fullCoverageLeftPercent + '%' }"
            >
              <span class="marker-tick"></span>
              <span class="marker-label">{{ t('restocking.fullCoverage') }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- Summary -->
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.summary.budget') }}</div>
          <div class="stat-value">{{ formatCurrency(plan.budget, currentCurrency) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.summary.allocated') }}</div>
          <div class="stat-value">{{ formatCurrency(plan.allocated_cost, currentCurrency) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.summary.unallocated') }}</div>
          <div class="stat-value">{{ formatCurrency(plan.unallocated_budget, currentCurrency) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.summary.coverage') }}</div>
          <div class="stat-value">{{ plan.coverage_percent_units }}%</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.summary.lines') }}</div>
          <div class="stat-value">{{ plan.funded_line_count }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.summary.units') }}</div>
          <div class="stat-value">{{ plan.funded_units }}</div>
        </div>
      </div>

      <div v-if="plan.coverage_percent_units === 100" class="banner success">
        {{ t('restocking.fullyFunded') }}
      </div>

      <!-- Recommendations table -->
      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }}</h3>
        </div>
        <div v-if="plan.recommendations.length === 0" class="loading">
          {{ t('restocking.noRecommendations') }}
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.supplier') }}</th>
                <th>{{ t('restocking.table.shortfall') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.recommendedQuantity') }}</th>
                <th>{{ t('restocking.table.lineCost') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
                <th>{{ t('restocking.table.coverage') }}</th>
                <th>{{ t('restocking.table.status') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in plan.recommendations" :key="rec.item_sku">
                <td><strong>{{ rec.item_sku }}</strong></td>
                <td>{{ translateProductName(rec.item_name) }}</td>
                <td>{{ rec.supplier }}</td>
                <td>{{ rec.shortfall_gap }}</td>
                <td>{{ formatCurrencyWithDecimals(rec.unit_cost, currentCurrency, 2) }}</td>
                <td>{{ rec.recommended_quantity }}</td>
                <td>{{ formatCurrencyWithDecimals(rec.line_cost, currentCurrency, 2) }}</td>
                <td>{{ t('restocking.leadTimeDays', { days: rec.lead_time_days }) }}</td>
                <td>
                  <div class="coverage-bar-wrapper">
                    <div class="coverage-bar" :style="{ width: Math.min(100, rec.coverage_percent) + '%' }"></div>
                    <span class="coverage-percent-label">{{ rec.coverage_percent }}%</span>
                  </div>
                </td>
                <td>
                  <span :class="['badge', fundingStatusClass(rec.funding_status)]">
                    {{ t(`restocking.status.${rec.funding_status}`) }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Excluded items -->
      <div v-if="plan.excluded.length > 0" class="excluded-block">
        <div class="excluded-title">{{ t('restocking.excluded') }}</div>
        <div v-for="item in plan.excluded" :key="item.item_sku" class="excluded-item">
          <span class="excluded-name">{{ translateProductName(item.item_name) }}</span>
          <span class="excluded-reason">{{ t('restocking.excludedReason') }}</span>
        </div>
      </div>

      <!-- Shipment preview -->
      <div class="card" v-if="plan.shipments.length > 0">
        <div class="card-header">
          <h3 class="card-title">{{ t('orders.restockTable.shipments') }}</h3>
        </div>
        <div class="shipment-list">
          <div v-for="shipment in plan.shipments" :key="shipment.supplier" class="shipment-item">
            <div class="shipment-main">
              <strong>{{ shipment.supplier }}</strong>
              <span>{{ t('restocking.leadTimeDays', { days: shipment.lead_time_days }) }}</span>
            </div>
            <div class="shipment-meta">
              {{ shipment.line_count }} {{ t('orders.restockTable.items') }}
              &middot; {{ shipment.unit_count }} {{ t('restocking.summary.units') }}
              &middot; {{ formatCurrencyWithDecimals(shipment.shipment_cost, currentCurrency, 2) }}
            </div>
          </div>
        </div>
      </div>

      <!-- Place order -->
      <div class="card place-order-card">
        <div v-if="orderResult" class="banner success">
          {{ t('restocking.orderPlaced', { orderNumber: orderResult.order_number }) }}
        </div>
        <div v-if="orderError" class="banner error-banner">
          {{ t('restocking.orderFailed') }}
        </div>
        <button
          class="place-order-btn"
          :disabled="submitting"
          @click="placeOrder"
        >
          {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
        </button>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const updating = ref(false)
    const initializing = ref(true)

    const plan = ref({
      budget: 0,
      budget_hint: { min: 0, max: 0, step: 100, default: 0 },
      total_shortfall_cost: 0,
      total_shortfall_units: 0,
      allocated_cost: 0,
      unallocated_budget: 0,
      funded_units: 0,
      funded_line_count: 0,
      candidate_count: 0,
      coverage_percent_units: 0,
      coverage_percent_cost: 0,
      recommendations: [],
      excluded: [],
      shipments: []
    })

    const budgetUsd = ref(0)
    const submitting = ref(false)
    const orderResult = ref(null)
    const orderError = ref(false)

    let debounceTimer = null

    const budgetHint = computed(() => plan.value.budget_hint || { min: 0, max: 0, step: 100 })

    const fullCoverageLeftPercent = computed(() => {
      const hint = plan.value.budget_hint
      if (!hint) return null
      const range = hint.max - hint.min
      if (range <= 0) return null
      const pct = ((plan.value.total_shortfall_cost - hint.min) / range) * 100
      return Math.min(100, Math.max(0, pct))
    })

    const loadRecommendations = async (budget) => {
      try {
        if (initializing.value) {
          loading.value = true
        } else {
          updating.value = true
        }
        error.value = null
        const data = await api.getRestockRecommendations(budget)
        plan.value = data
      } catch (err) {
        error.value = 'Failed to load restock recommendations: ' + err.message
      } finally {
        loading.value = false
        updating.value = false
      }
    }

    const init = async () => {
      // Initial fetch with no budget: backend returns budget_hint + a default-budget plan
      await loadRecommendations()
      budgetUsd.value = plan.value.budget_hint.default
      initializing.value = false
    }

    // Debounce re-fetching while the slider is being dragged. Compare against
    // the currently loaded plan's budget (not an `initializing` flag) since
    // watch() callbacks run asynchronously -- by the time one fires after
    // init() sets the initial value, any such flag would already be false.
    watch(budgetUsd, (newVal) => {
      if (newVal === plan.value.budget) return
      if (debounceTimer) clearTimeout(debounceTimer)
      debounceTimer = setTimeout(() => {
        loadRecommendations(budgetUsd.value)
      }, 150)
    })

    const fundingStatusClass = (status) => {
      const map = { full: 'success', partial: 'warning', unfunded: 'danger' }
      return map[status] || 'info'
    }

    const placeOrder = async () => {
      submitting.value = true
      orderResult.value = null
      orderError.value = false
      try {
        const order = await api.createRestockOrder({ budget: budgetUsd.value })
        orderResult.value = order
      } catch (err) {
        orderError.value = true
        console.error('Failed to place restock order:', err)
      } finally {
        submitting.value = false
      }
    }

    onMounted(init)

    return {
      t,
      currentCurrency,
      translateProductName,
      formatCurrency,
      formatCurrencyWithDecimals,
      loading,
      error,
      updating,
      plan,
      budgetHint,
      budgetUsd,
      fullCoverageLeftPercent,
      fundingStatusClass,
      submitting,
      orderResult,
      orderError,
      placeOrder
    }
  }
}
</script>

<style scoped>
.filters-note {
  margin-top: 0.375rem;
  font-size: 0.813rem;
  color: #94a3b8;
  font-style: italic;
}

.budget-hint {
  color: #64748b;
  font-size: 0.875rem;
  margin-bottom: 1.25rem;
}

.budget-slider {
  padding-bottom: 1.5rem;
}

.budget-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: #0f172a;
  margin-bottom: 1.25rem;
}

.slider-track-wrapper {
  position: relative;
  padding-bottom: 2rem;
}

.budget-range {
  width: 100%;
  -webkit-appearance: none;
  appearance: none;
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
  outline: none;
  cursor: pointer;
}

.budget-range:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.budget-range::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #3b82f6;
  border: 2px solid #ffffff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.3);
  cursor: pointer;
  transition: background 0.15s ease;
}

.budget-range::-webkit-slider-thumb:hover {
  background: #2563eb;
}

.budget-range::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #3b82f6;
  border: 2px solid #ffffff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.3);
  cursor: pointer;
  transition: background 0.15s ease;
}

.budget-range::-moz-range-thumb:hover {
  background: #2563eb;
}

.budget-range::-moz-range-track {
  height: 6px;
  border-radius: 3px;
  background: #e2e8f0;
}

.full-coverage-marker {
  position: absolute;
  top: 12px;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  pointer-events: none;
}

.marker-tick {
  width: 2px;
  height: 10px;
  background: #64748b;
  margin-bottom: 0.25rem;
}

.marker-label {
  font-size: 0.688rem;
  color: #64748b;
  white-space: nowrap;
}

.banner {
  padding: 1rem 1.25rem;
  border-radius: 8px;
  font-size: 0.938rem;
  margin-bottom: 1.25rem;
}

.banner.success {
  background: #d1fae5;
  color: #065f46;
  border: 1px solid #a7f3d0;
}

.banner.error-banner {
  background: #fef2f2;
  color: #991b1b;
  border: 1px solid #fecaca;
}

.coverage-bar-wrapper {
  position: relative;
  width: 100px;
  height: 16px;
  background: #f1f5f9;
  border-radius: 4px;
  overflow: hidden;
}

.coverage-bar {
  position: absolute;
  top: 0;
  left: 0;
  bottom: 0;
  background: #3b82f6;
  border-radius: 4px;
}

.coverage-percent-label {
  position: relative;
  z-index: 1;
  font-size: 0.688rem;
  font-weight: 600;
  color: #0f172a;
  padding-left: 0.375rem;
  line-height: 16px;
}

.excluded-block {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 1rem 1.25rem;
  margin-bottom: 1.25rem;
}

.excluded-title {
  font-size: 0.813rem;
  font-weight: 700;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 0.625rem;
}

.excluded-item {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.375rem 0;
  font-size: 0.875rem;
  color: #475569;
}

.excluded-item:not(:last-child) {
  border-bottom: 1px solid #e2e8f0;
}

.excluded-reason {
  color: #94a3b8;
  font-style: italic;
}

.shipment-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.shipment-item {
  padding: 0.75rem 1rem;
  background: #f8fafc;
  border-radius: 8px;
}

.shipment-main {
  display: flex;
  justify-content: space-between;
  color: #0f172a;
  font-size: 0.938rem;
  margin-bottom: 0.25rem;
}

.shipment-meta {
  font-size: 0.813rem;
  color: #64748b;
}

.place-order-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1rem;
}

.place-order-btn {
  background: #3b82f6;
  color: #ffffff;
  border: none;
  border-radius: 8px;
  padding: 0.75rem 1.75rem;
  font-size: 0.938rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #2563eb;
}

.place-order-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
</style>
