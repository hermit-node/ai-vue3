<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiGet } from '../lib/api'

const rows = ref([])
const dbTables = ref([])
const dbStatus = ref(null)
const dbError = ref('')
const loading = ref(false)
const error = ref('')
const mode = ref('database')
const search = ref('')
const sector = ref('All')
const minRs = ref(0)
const selectedTable = ref('')
const sortBy = ref([{ key: 'relativeStrength', order: 'desc' }])

const headers = [
  { title: 'Ticker', key: 'ticker' },
  { title: 'Name', key: 'name' },
  { title: 'Source/Sector', key: 'sector' },
  { title: 'Price', key: 'price', align: 'end' },
  { title: 'Change %', key: 'changePct', align: 'end' },
  { title: 'Rel Strength', key: 'relativeStrength', align: 'end' },
  { title: 'Volume', key: 'volume', align: 'end' },
  { title: 'Timestamp', key: 'timestamp' },
]

const tableItems = computed(() => dbTables.value.map(table => ({
  title: `${table.table_name} (${table.columns?.length || 0} cols)`,
  value: table.table_name,
})))

const sectors = computed(() => ['All', ...new Set(rows.value.map(row => row.sector).filter(Boolean))])

const filteredRows = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return rows.value.filter(row => {
    const matchesSearch = !needle || `${row.ticker} ${row.name} ${row.sector}`.toLowerCase().includes(needle)
    const matchesSector = sector.value === 'All' || row.sector === sector.value
    const matchesRs = Number(row.relativeStrength || 0) >= minRs.value
    return matchesSearch && matchesSector && matchesRs
  })
})

const selectedTableColumns = computed(() => {
  const table = dbTables.value.find(item => item.table_name === selectedTable.value)
  return table?.columns || []
})

async function loadDbStatus() {
  dbError.value = ''
  try {
    dbStatus.value = await apiGet('/api/db/health')
  } catch (exc) {
    dbError.value = exc.message || String(exc)
    dbStatus.value = { ok: false, error: dbError.value }
  }
}

async function loadDbTables() {
  try {
    const data = await apiGet('/api/db/tables')
    dbTables.value = data.tables || []
    const preferred = dbStatus.value?.config?.stock_table
    const hasPreferred = dbTables.value.some(table => table.table_name === preferred)
    selectedTable.value = hasPreferred ? preferred : (dbTables.value[0]?.table_name || '')
  } catch (exc) {
    dbError.value = exc.message || String(exc)
    dbTables.value = []
  }
}

async function loadRows() {
  loading.value = true
  error.value = ''
  try {
    if (mode.value === 'database') {
      if (!selectedTable.value) {
        throw new Error('No PostgreSQL table selected. Check DB_SCHEMA and DB_STOCK_TABLE in backend/.env.')
      }
      const params = new URLSearchParams({ table: selectedTable.value, limit: '300' })
      const data = await apiGet(`/api/stocks/db/screener?${params.toString()}`)
      rows.value = data.rows || []
    } else {
      const data = await apiGet('/api/stocks/sample')
      rows.value = data.rows || []
    }
  } catch (exc) {
    error.value = exc.message || String(exc)
    rows.value = []
  } finally {
    loading.value = false
  }
}

async function refreshAll() {
  await loadDbStatus()
  if (dbStatus.value?.ok) {
    await loadDbTables()
    mode.value = 'database'
  } else {
    mode.value = 'sample'
  }
  await loadRows()
}

onMounted(refreshAll)
</script>

<template>
  <div>
    <v-card class="soft-card pa-5" rounded="xl">
      <div class="d-flex flex-column flex-md-row align-start align-md-center justify-space-between ga-4">
        <div>
          <div class="text-overline text-primary">PostgreSQL-ready page</div>
          <h1 class="text-h4 font-weight-bold">Stock Screener</h1>
          <p class="text-body-2 text-medium-emphasis mt-2">
            Uses your configured PostgreSQL database when available, then falls back to sample rows.
            The backend reads connection settings from <span class="mono">backend/.env</span>.
          </p>
        </div>
        <div class="d-flex ga-2 flex-wrap">
          <v-chip
            :color="dbStatus?.ok ? 'success' : 'warning'"
            variant="tonal"
          >
            DB: {{ dbStatus?.ok ? 'connected' : 'not connected' }}
          </v-chip>
          <v-btn :loading="loading" color="primary" @click="refreshAll">Refresh</v-btn>
        </div>
      </div>

      <v-alert v-if="dbError || dbStatus?.error" type="warning" variant="tonal" class="mt-4">
        {{ dbError || dbStatus.error }}
      </v-alert>
      <v-alert v-if="error" type="error" variant="tonal" class="mt-4">{{ error }}</v-alert>

      <v-row class="mt-3">
        <v-col cols="12" md="3">
          <v-select
            v-model="mode"
            :items="[
              { title: 'PostgreSQL', value: 'database' },
              { title: 'Sample data', value: 'sample' },
            ]"
            label="Data source"
            variant="outlined"
            @update:model-value="loadRows"
          />
        </v-col>
        <v-col cols="12" md="5">
          <v-select
            v-model="selectedTable"
            :items="tableItems"
            label="PostgreSQL table"
            variant="outlined"
            :disabled="mode !== 'database' || !dbTables.length"
            @update:model-value="loadRows"
          />
        </v-col>
        <v-col cols="12" md="4">
          <v-text-field v-model="search" label="Search ticker/name/sector" variant="outlined" clearable />
        </v-col>
      </v-row>

      <v-row>
        <v-col cols="12" md="4">
          <v-select v-model="sector" :items="sectors" label="Source/Sector" variant="outlined" />
        </v-col>
        <v-col cols="12" md="8">
          <v-slider
            v-model="minRs"
            label="Minimum relative strength"
            min="0"
            max="100"
            step="1"
            thumb-label
          />
        </v-col>
      </v-row>

      <v-expand-transition>
        <v-card v-if="mode === 'database' && selectedTableColumns.length" variant="tonal" class="mb-4 pa-3" rounded="lg">
          <div class="text-subtitle-2 mb-2">Detected columns in {{ selectedTable }}</div>
          <div class="d-flex flex-wrap ga-2">
            <v-chip
              v-for="column in selectedTableColumns"
              :key="column.column_name"
              size="small"
              variant="flat"
            >
              {{ column.column_name }} · {{ column.data_type }}
            </v-chip>
          </div>
        </v-card>
      </v-expand-transition>

      <v-data-table
        v-model:sort-by="sortBy"
        :headers="headers"
        :items="filteredRows"
        :loading="loading"
        item-value="ticker"
        density="comfortable"
        class="mt-2 rounded-lg"
      >
        <template #item.ticker="{ item }">
          <v-chip color="primary" variant="tonal" size="small">{{ item.ticker }}</v-chip>
        </template>
        <template #item.price="{ item }">
          {{ Number(item.price || 0).toFixed(2) }}
        </template>
        <template #item.changePct="{ item }">
          <span :class="Number(item.changePct || 0) >= 0 ? 'text-green' : 'text-red'">
            {{ Number(item.changePct || 0).toFixed(2) }}%
          </span>
        </template>
        <template #item.volume="{ item }">
          {{ item.volume === null || item.volume === undefined ? '—' : Number(item.volume).toLocaleString() }}
        </template>
      </v-data-table>
    </v-card>
  </div>
</template>
