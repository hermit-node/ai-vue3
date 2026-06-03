<script setup>
import { computed, onMounted, ref } from 'vue'
import { useAppStore } from '../stores/appStore'

const appStore = useAppStore()
const error = ref('')
const tokenDraft = ref(appStore.apiToken)
const browserHost = computed(() => window.location.hostname || 'YOUR_TAILSCALE_IP')
const viteUrl = computed(() => `http://${browserHost.value}:5173`)
const flaskUrl = computed(() => `http://${browserHost.value}:5050`)

async function loadHealth() {
  error.value = ''
  try {
    await appStore.loadHealth()
  } catch (exc) {
    error.value = exc.message || String(exc)
  }
}

function saveToken() {
  appStore.setApiToken(tokenDraft.value)
  loadHealth()
}

onMounted(loadHealth)
</script>

<template>
  <div>
    <v-row>
      <v-col cols="12" md="8">
        <v-card class="soft-card pa-5" rounded="xl">
          <div class="text-overline text-primary">Full-stack starter</div>
          <h1 class="text-h3 text-md-h2 font-weight-bold mt-2">Flask + Vue 3 + Vuetify + Pinia</h1>
          <p class="text-body-1 text-medium-emphasis mt-4">
            This app is set up for local development and private network access through Tailscale.
            Uploads, API token state, and shared UI state now live in a Pinia store instead of page-only refs.
          </p>

          <div class="d-flex flex-wrap ga-3 mt-6">
            <v-btn color="primary" to="/stocks">Open Stock Screener</v-btn>
            <v-btn variant="tonal" to="/json-organizer">Open JSON Organizer</v-btn>
            <v-btn variant="tonal" to="/upload-lab">Open Upload Lab</v-btn>
            <v-btn variant="text" @click="loadHealth">Refresh API Health</v-btn>
          </div>
        </v-card>
      </v-col>

      <v-col cols="12" md="4">
        <v-card class="soft-card pa-5" rounded="xl">
          <div class="text-h6">API health</div>
          <v-alert v-if="error" type="error" variant="tonal" class="mt-3">{{ error }}</v-alert>
          <v-alert v-else-if="appStore.health?.ok" type="success" variant="tonal" class="mt-3">
            Flask API is reachable.
          </v-alert>
          <v-skeleton-loader v-else type="paragraph" class="mt-3" />

          <pre v-if="appStore.health" class="mono text-caption mt-4">{{ JSON.stringify(appStore.health, null, 2) }}</pre>
        </v-card>
      </v-col>
    </v-row>

    <v-row class="mt-2">
      <v-col cols="12" md="6">
        <v-card class="soft-card pa-5" rounded="xl">
          <div class="text-h6">Private API token</div>
          <p class="text-body-2 text-medium-emphasis mt-2">
            If you set APP_API_TOKEN in backend/.env, paste the same token here. It is saved in this browser's localStorage
            and sent as X-API-Token on API calls.
          </p>
          <div class="d-flex flex-column flex-sm-row ga-2 mt-3">
            <v-text-field
              v-model="tokenDraft"
              label="API token"
              type="password"
              variant="outlined"
              hide-details
              clearable
            />
            <v-btn color="primary" @click="saveToken">Save</v-btn>
          </div>
        </v-card>
      </v-col>

      <v-col cols="12" md="6">
        <v-card class="soft-card pa-5" rounded="xl">
          <div class="text-h6">Dev URLs</div>
          <p class="text-body-2 text-medium-emphasis mt-2">
            From another Tailscale device, replace the host with this machine's Tailscale IP or MagicDNS name.
          </p>
          <v-list density="compact" class="bg-transparent mt-2">
            <v-list-item title="Vite frontend" :subtitle="viteUrl" />
            <v-list-item title="Flask backend / built frontend" :subtitle="flaskUrl" />
            <v-list-item title="Stored uploads" :subtitle="`${appStore.uploadCount} file(s) in Pinia/backend library`" />
          </v-list>
        </v-card>
      </v-col>
    </v-row>
  </div>
</template>
