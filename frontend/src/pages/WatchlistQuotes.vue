<script setup>
import { computed, onMounted, ref } from 'vue'
import { apiDelete, apiGet, apiPostJson } from '../lib/api'

const loading = ref(false)
const saving = ref(false)
const error = ref('')
const symbols = ref([])
const rows = ref([])
const quoteErrors = ref([])
const newSymbol = ref('')
const lastUpdated = ref('')
const sortBy = ref([{ key: 'symbol', order: 'asc' }])

const headers = [
  { title: 'Ticker', key: 'symbol', minWidth: '100px' },
  { title: 'RTH Date', key: 'date', minWidth: '120px' },
  { title: 'Open', key: 'open', align: 'end' },
  { title: 'High', key: 'high', align: 'end' },
  { title: 'Low', key: 'low', align: 'end' },
  { title: 'Last RTH Close', key: 'lastRthClose', align: 'end' },
  { title: 'Prev Close', key: 'previousClose', align: 'end' },
  { title: 'Change', key: 'change', align: 'end' },
  { title: 'Change %', key: 'changePct', align: 'end' },
  { title: 'Volume', key: 'volume', align: 'end' },
  { title: 'Actions', key: 'actions', sortable: false, align: 'end' },
]

const symbolsText = computed(() => symbols.value.join(', '))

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

function cleanSymbol(value) {
  return value.trim().toUpperCase().replace('/', '-')
}

async function loadWatchlist() {
  error.value = ''
  try {
    const data = await apiGet('/api/watchlist')
    symbols.value = data.symbols || []
  } catch (exc) {
    error.value = exc.message || String(exc)
    symbols.value = []
  }
}

async function loadQuotes() {
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet('/api/watchlist/quotes')
    rows.value = data.rows || []
    quoteErrors.value = data.errors || []
    lastUpdated.value = data.time_utc || ''
  } catch (exc) {
    error.value = exc.message || String(exc)
    rows.value = []
    quoteErrors.value = []
  } finally {
    loading.value = false
  }
}

async function addSymbol() {
  const symbol = cleanSymbol(newSymbol.value)
  if (!symbol) return

  saving.value = true
  error.value = ''
  try {
    const data = await apiPostJson('/api/watchlist', { symbol })
    symbols.value = data.symbols || []
    newSymbol.value = ''
    await loadQuotes()
  } catch (exc) {
    error.value = exc.message || String(exc)
  } finally {
    saving.value = false
  }
}

async function removeSymbol(symbol) {
  saving.value = true
  error.value = ''
  try {
    const data = await apiDelete(`/api/watchlist/${encodeURIComponent(symbol)}`)
    symbols.value = data.symbols || []
    rows.value = rows.value.filter(row => row.symbol !== symbol)
  } catch (exc) {
    error.value = exc.message || String(exc)
  } finally {
    saving.value = false
  }
}

async function refreshAll() {
  await loadWatchlist()
  await loadQuotes()
}

onMounted(refreshAll)
</script>

<template>
  <div>
    <v-card class="soft-card pa-5" rounded="xl">
      <div class="d-flex flex-column flex-lg-row align-start align-lg-center justify-space-between ga-4">
        <div>
          <div class="text-overline text-primary">yfinance watchlist</div>
          <h1 class="text-h4 font-weight-bold">Watchlist Quotes</h1>
          <p class="text-body-2 text-medium-emphasis mt-2">
            Maintains a small backend watchlist and uses yfinance daily history with pre/post disabled to show the latest regular-trading-hours OHLC row.
          </p>
        </div>
        <div class="d-flex ga-2 flex-wrap align-center">
          <v-chip variant="tonal">Symbols: {{ symbols.length }}</v-chip>
          <v-btn color="primary" :loading="loading" @click="refreshAll">Refresh quotes</v-btn>
        </div>
      </div>

      <v-alert v-if="error" type="error" variant="tonal" class="mt-4">
        {{ error }}
      </v-alert>

      <v-alert v-if="quoteErrors.length" type="warning" variant="tonal" class="mt-4">
        <div class="font-weight-medium mb-1">Some symbols failed:</div>
        <div v-for="item in quoteErrors" :key="item.symbol">
          {{ item.symbol }}: {{ item.error }}
        </div>
      </v-alert>

      <v-row class="mt-3">
        <v-col cols="12" md="4">
          <v-text-field
            v-model="newSymbol"
            label="Add ticker"
            placeholder="SPY, QQQ, AAPL"
            variant="outlined"
            clearable
            :disabled="saving"
            @keyup.enter="addSymbol"
          />
        </v-col>
        <v-col cols="12" md="2">
          <v-btn block color="primary" :loading="saving" class="mt-md-2" @click="addSymbol">
            Add
          </v-btn>
        </v-col>
        <v-col cols="12" md="6">
          <v-text-field
            :model-value="symbolsText"
            label="Current watchlist"
            variant="outlined"
            readonly
          />
        </v-col>
      </v-row>

      <div class="d-flex flex-wrap ga-3 align-center mb-4">
        <v-chip v-if="lastUpdated" variant="tonal">Updated: {{ lastUpdated }}</v-chip>
        <v-chip variant="tonal">Rows loaded: {{ rows.length }}</v-chip>
      </div>

      <v-data-table
        v-model:sort-by="sortBy"
        :headers="headers"
        :items="rows"
        :loading="loading"
        item-value="symbol"
        density="comfortable"
        class="rounded-lg"
      >
        <template #item.symbol="{ item }">
          <v-chip color="primary" variant="tonal" size="small">{{ item.symbol }}</v-chip>
        </template>
        <template #item.open="{ item }">{{ numberCell(item.open) }}</template>
        <template #item.high="{ item }">{{ numberCell(item.high) }}</template>
        <template #item.low="{ item }">{{ numberCell(item.low) }}</template>
        <template #item.lastRthClose="{ item }">{{ numberCell(item.lastRthClose) }}</template>
        <template #item.previousClose="{ item }">{{ numberCell(item.previousClose) }}</template>
        <template #item.change="{ item }">
          <span :class="Number(item.change || 0) >= 0 ? 'text-success' : 'text-error'">
            {{ numberCell(item.change) }}
          </span>
        </template>
        <template #item.changePct="{ item }">
          <span :class="Number(item.changePct || 0) >= 0 ? 'text-success' : 'text-error'">
            {{ numberCell(item.changePct) }}%
          </span>
        </template>
        <template #item.volume="{ item }">{{ wholeNumberCell(item.volume) }}</template>
        <template #item.actions="{ item }">
          <v-btn size="small" variant="text" color="error" @click="removeSymbol(item.symbol)">
            Remove
          </v-btn>
        </template>
      </v-data-table>
    </v-card>
  </div>
</template>
