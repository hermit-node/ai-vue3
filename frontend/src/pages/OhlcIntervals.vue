<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { apiGet } from '../lib/api'

const dbStatus = ref(null)
const dbError = ref('')
const loading = ref(false)
const rows = ref([])
const tables = ref([])
const timeframes = ref([])
const error = ref('')
const selectedTimeframe = ref('')
const selectedTable = ref('')
const search = ref('')
const startDate = ref('')
const endDate = ref('')
const intervalMinutes = ref(30)
const limit = ref(500)
const sortBy = ref([{ key: 'timestamp', order: 'desc' }])

const headers = [
  { title: 'Time', key: 'humanTime', minWidth: '185px' },
  { title: 'Ticker', key: 'ticker', minWidth: '90px' },
  { title: 'Source Table', key: 'table', minWidth: '150px' },
  { title: 'Open', key: 'open', align: 'end' },
  { title: 'High', key: 'high', align: 'end' },
  { title: 'Low', key: 'low', align: 'end' },
  { title: 'Close', key: 'close', align: 'end' },
  { title: 'Volume', key: 'volume', align: 'end' },
  { title: 'Trades', key: 'trades', align: 'end' },
  { title: 'VWAP', key: 'vwap', align: 'end' },
  { title: 'Rows', key: 'sourceRows', align: 'end' },
]

const timeframeItems = computed(() => timeframes.value.map(item => ({
  title: `${item.timeframe} (${item.count})`,
  value: item.timeframe,
})))

const filteredTables = computed(() => {
  const needle = search.value.trim().toLowerCase()
  return tables.value.filter(table => {
    const matchesTimeframe = !selectedTimeframe.value || table.timeframe === selectedTimeframe.value
    const matchesSearch = !needle || `${table.ticker} ${table.table_name}`.toLowerCase().includes(needle)
    return matchesTimeframe && matchesSearch
  })
})

const tableItems = computed(() => filteredTables.value.map(table => ({
  title: `${table.ticker} · ${table.table_name}`,
  subtitle: table.timeframe,
  value: table.table_name,
})))

const selectedMeta = computed(() => tables.value.find(table => table.table_name === selectedTable.value) || null)

function numberCell(value, decimals = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

function wholeNumberCell(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString()
}

async function loadDbStatus() {
  dbError.value = ''
  try {
    dbStatus.value = await apiGet('/api/db/health')
  } catch (exc) {
    dbError.value = exc.message || String(exc)
    dbStatus.value = { ok: false, error: dbError.value }
  }
}

function chooseDefaultTable() {
  if (!selectedTimeframe.value) {
    const preferred = timeframes.value.find(item => item.timeframe === '30min')
      || timeframes.value.find(item => item.timeframe === '1min')
      || timeframes.value.find(item => item.timeframe === '1day')
      || timeframes.value[0]
    selectedTimeframe.value = preferred?.timeframe || ''
  }

  const stillValid = filteredTables.value.some(table => table.table_name === selectedTable.value)
  if (!stillValid) {
    selectedTable.value = filteredTables.value[0]?.table_name || ''
  }
}

async function loadTableGroups() {
  error.value = ''
  try {
    const data = await apiGet('/api/ohlc/table-groups')
    tables.value = data.tables || []
    timeframes.value = data.timeframes || []
    chooseDefaultTable()
  } catch (exc) {
    error.value = exc.message || String(exc)
    tables.value = []
    timeframes.value = []
    selectedTable.value = ''
  }
}

async function loadIntervals() {
  if (!selectedTable.value) {
    rows.value = []
    return
  }

  loading.value = true
  error.value = ''
  try {
    const params = new URLSearchParams({
      table: selectedTable.value,
      interval_minutes: String(intervalMinutes.value || 30),
      limit: String(limit.value || 500),
    })
    if (startDate.value) params.set('start_date', startDate.value)
    if (endDate.value) params.set('end_date', endDate.value)

    const data = await apiGet(`/api/ohlc/intervals?${params.toString()}`)
    rows.value = data.rows || []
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
    await loadTableGroups()
    await loadIntervals()
  }
}

watch(selectedTimeframe, () => {
  chooseDefaultTable()
})

watch(selectedTable, () => {
  loadIntervals()
})

onMounted(refreshAll)
</script>

<template>
  <div>
    <v-card class="soft-card pa-5" rounded="xl">
      <div class="d-flex flex-column flex-lg-row align-start align-lg-center justify-space-between ga-4">
        <div>
          <div class="text-overline text-primary">OHLC table collection</div>
          <h1 class="text-h4 font-weight-bold">OHLC Interval Browser</h1>
          <p class="text-body-2 text-medium-emphasis mt-2">
            Lists your per-symbol PostgreSQL tables like <span class="mono">SPY_1min</span>,
            <span class="mono">EWI_30min</span>, or <span class="mono">QQQ_1day</span>, then displays the selected table as newest-first interval rows.
          </p>
        </div>

        <div class="d-flex ga-2 flex-wrap align-center">
          <v-chip :color="dbStatus?.ok ? 'success' : 'warning'" variant="tonal">
            DB: {{ dbStatus?.ok ? 'connected' : 'not connected' }}
          </v-chip>
          <v-btn :loading="loading" color="primary" @click="refreshAll">Refresh</v-btn>
        </div>
      </div>

      <v-alert v-if="dbError || dbStatus?.error" type="warning" variant="tonal" class="mt-4">
        {{ dbError || dbStatus.error }}
      </v-alert>
      <v-alert v-if="error" type="error" variant="tonal" class="mt-4">
        {{ error }}
      </v-alert>

      <v-row class="mt-3">
        <v-col cols="12" md="3">
          <v-select
            v-model="selectedTimeframe"
            :items="timeframeItems"
            label="Tables ending in"
            variant="outlined"
            :disabled="!timeframes.length"
          />
        </v-col>

        <v-col cols="12" md="5">
          <v-select
            v-model="selectedTable"
            :items="tableItems"
            item-title="title"
            item-value="value"
            label="Ticker table"
            variant="outlined"
            :disabled="!tableItems.length"
          />
        </v-col>

        <v-col cols="12" md="4">
          <v-text-field
            v-model="search"
            label="Filter table/ticker"
            variant="outlined"
            clearable
            @update:model-value="chooseDefaultTable"
          />
        </v-col>
      </v-row>

      <v-row>
        <v-col cols="12" md="3">
          <v-text-field v-model="startDate" type="date" label="Start date" variant="outlined" clearable />
        </v-col>
        <v-col cols="12" md="3">
          <v-text-field v-model="endDate" type="date" label="End date" variant="outlined" clearable />
        </v-col>
        <v-col cols="12" md="3">
          <v-select
            v-model="intervalMinutes"
            :items="[
              { title: '30 minutes', value: 30 },
              { title: '15 minutes', value: 15 },
              { title: '60 minutes', value: 60 },
              { title: '1 day buckets', value: 1440 },
            ]"
            label="Output interval"
            variant="outlined"
          />
        </v-col>
        <v-col cols="12" md="3">
          <v-select
            v-model="limit"
            :items="[100, 250, 500, 1000, 2500, 5000]"
            label="Max rows"
            variant="outlined"
          />
        </v-col>
      </v-row>

      <div class="d-flex flex-wrap ga-3 align-center mb-4">
        <v-btn color="primary" :loading="loading" :disabled="!selectedTable" @click="loadIntervals">
          Load intervals
        </v-btn>
        <v-chip v-if="selectedMeta" color="primary" variant="tonal">
          {{ selectedMeta.ticker }} · {{ selectedMeta.timeframe }} source
        </v-chip>
        <v-chip variant="tonal">
          Tables found: {{ tables.length }}
        </v-chip>
        <v-chip variant="tonal">
          Rows loaded: {{ rows.length }}
        </v-chip>
      </div>

      <v-alert
        v-if="selectedMeta?.timeframe === '1day' && Number(intervalMinutes) < 1440"
        type="info"
        variant="tonal"
        class="mb-4"
      >
        A daily table cannot create real intraday 30-minute candles. The backend will bucket each daily row by its existing timestamp.
      </v-alert>

      <v-data-table
        v-model:sort-by="sortBy"
        :headers="headers"
        :items="rows"
        :loading="loading"
        item-value="timestamp"
        density="comfortable"
        class="rounded-lg"
      >
        <template #item.ticker="{ item }">
          <v-chip color="primary" variant="tonal" size="small">{{ item.ticker }}</v-chip>
        </template>
        <template #item.open="{ item }">{{ numberCell(item.open) }}</template>
        <template #item.high="{ item }">{{ numberCell(item.high) }}</template>
        <template #item.low="{ item }">{{ numberCell(item.low) }}</template>
        <template #item.close="{ item }">{{ numberCell(item.close) }}</template>
        <template #item.volume="{ item }">{{ wholeNumberCell(item.volume) }}</template>
        <template #item.trades="{ item }">{{ wholeNumberCell(item.trades) }}</template>
        <template #item.vwap="{ item }">{{ numberCell(item.vwap, 4) }}</template>
      </v-data-table>
    </v-card>
  </div>
</template>
