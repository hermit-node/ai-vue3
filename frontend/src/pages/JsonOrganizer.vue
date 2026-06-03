<script setup>
import { computed, onMounted, ref } from 'vue'
import FileDropZone from '../components/FileDropZone.vue'
import { apiPostJson } from '../lib/api'
import { useAppStore } from '../stores/appStore'

const appStore = useAppStore()
const rawJson = ref(JSON.stringify([
  { id: 1, label: 'Fetch price data', group: 'Backend' },
  { id: 2, label: 'Clean malformed rows', group: 'Pipeline' },
  { id: 3, label: 'Compute indicators', group: 'Analysis' },
  { id: 4, label: 'Render screener table', group: 'Frontend' },
], null, 2))

const items = ref([])
const parseError = ref('')
const draggingIndex = ref(null)
const selectedUploadId = ref('')

const outputJson = computed(() => JSON.stringify(items.value, null, 2))

async function parseLocally() {
  parseError.value = ''
  try {
    const parsed = JSON.parse(rawJson.value)
    if (Array.isArray(parsed)) {
      items.value = parsed.map((item, index) => normalizeItem(item, index))
      return
    }
    if (parsed && typeof parsed === 'object') {
      items.value = Object.entries(parsed).map(([key, value], index) => normalizeItem({ key, value }, index))
      return
    }
    items.value = [normalizeItem({ value: parsed }, 0)]
  } catch (exc) {
    parseError.value = exc.message || String(exc)
  }
}

async function parseViaApi() {
  parseError.value = ''
  try {
    const data = await apiPostJson('/api/json/normalize', JSON.parse(rawJson.value))
    items.value = (data.items || []).map((item, index) => normalizeItem(item, index))
  } catch (exc) {
    parseError.value = exc.message || String(exc)
  }
}

function normalizeItem(item, index) {
  if (item && typeof item === 'object' && !Array.isArray(item)) {
    return {
      ...item,
      id: item.id ?? crypto.randomUUID?.() ?? `${Date.now()}-${index}`,
      label: item.label || item.name || item.title || item.key || `Item ${index + 1}`,
    }
  }
  return {
    id: crypto.randomUUID?.() ?? `${Date.now()}-${index}`,
    label: String(item),
    value: item,
  }
}

function dragStart(index) {
  draggingIndex.value = index
}

function dropOn(targetIndex) {
  const sourceIndex = draggingIndex.value
  draggingIndex.value = null
  if (sourceIndex === null || sourceIndex === targetIndex) return

  const next = [...items.value]
  const [moved] = next.splice(sourceIndex, 1)
  next.splice(targetIndex, 0, moved)
  items.value = next
}

function removeItem(index) {
  items.value = items.value.filter((_, i) => i !== index)
}

function clearItems() {
  items.value = []
}

async function useUploadedJson(results) {
  const last = results.at(-1)
  if (!last) return
  selectedUploadId.value = last.id
  await loadUploadIntoOrganizer(last.id)
}

async function loadUploadIntoOrganizer(uploadId = selectedUploadId.value) {
  if (!uploadId) return
  parseError.value = ''
  try {
    const upload = await appStore.getUpload(uploadId)
    if (upload?.parsed_json?.items) {
      items.value = upload.parsed_json.items.map((item, index) => normalizeItem(item, index))
      rawJson.value = JSON.stringify(items.value, null, 2)
      return
    }
    rawJson.value = upload.preview || ''
    await parseLocally()
  } catch (exc) {
    parseError.value = exc.message || String(exc)
  }
}

async function copyOutput() {
  await navigator.clipboard.writeText(outputJson.value)
}

onMounted(async () => {
  await parseLocally()
  try {
    await appStore.loadUploads()
  } catch {
    // Upload page will show details; organizer can still work locally.
  }
})
</script>

<template>
  <div>
    <v-card class="soft-card pa-5" rounded="xl">
      <div class="text-overline text-primary">Sample page</div>
      <h1 class="text-h4 font-weight-bold">List / JSON Reorganizer</h1>
      <p class="text-body-2 text-medium-emphasis mt-2">
        Paste JSON, drop a JSON file, or load a saved upload. Drag rows to reorder; the output stays
        clean JSON you can copy into another tool.
      </p>
    </v-card>

    <v-row class="mt-2">
      <v-col cols="12" lg="5">
        <v-card class="soft-card pa-4" rounded="xl">
          <v-textarea
            v-model="rawJson"
            label="Input JSON"
            rows="18"
            auto-grow
            variant="outlined"
            class="mono"
          />
          <div class="d-flex flex-wrap ga-2">
            <v-btn color="primary" @click="parseLocally">Parse locally</v-btn>
            <v-btn variant="tonal" @click="parseViaApi">Normalize through Flask API</v-btn>
            <v-btn variant="text" @click="clearItems">Clear output</v-btn>
          </div>
          <v-alert v-if="parseError" type="error" variant="tonal" class="mt-4">{{ parseError }}</v-alert>
        </v-card>

        <FileDropZone
          class="mt-4"
          title="Drop JSON here"
          subtitle="Uploaded JSON is saved by Flask, then loaded into the draggable list."
          @uploaded="useUploadedJson"
        />

        <v-card class="soft-card pa-4 mt-4" rounded="xl">
          <div class="text-h6">Load saved JSON upload</div>
          <div class="text-caption text-medium-emphasis mb-3">
            This comes from the Pinia-backed upload library.
          </div>
          <v-select
            v-model="selectedUploadId"
            :items="appStore.jsonUploads"
            item-title="original_name"
            item-value="id"
            label="Saved JSON files"
            variant="outlined"
            :loading="appStore.loadingUploads"
            clearable
          />
          <div class="d-flex ga-2">
            <v-btn variant="tonal" @click="appStore.loadUploads">Refresh uploads</v-btn>
            <v-btn color="primary" :disabled="!selectedUploadId" @click="loadUploadIntoOrganizer()">Load selected</v-btn>
          </div>
        </v-card>
      </v-col>

      <v-col cols="12" lg="7">
        <v-card class="soft-card pa-4" rounded="xl">
          <div class="d-flex align-center justify-space-between ga-3 mb-3">
            <div>
              <div class="text-h6">Draggable output</div>
              <div class="text-caption text-medium-emphasis">Drag cards up/down to reorder.</div>
            </div>
            <v-chip variant="tonal">{{ items.length }} items</v-chip>
          </div>

          <TransitionGroup name="organizer" tag="div" class="position-relative d-flex flex-column ga-2">
            <v-card
              v-for="(item, index) in items"
              :key="item.id"
              class="drag-card pa-3"
              :class="{ 'is-dragging': draggingIndex === index }"
              rounded="lg"
              variant="tonal"
              draggable="true"
              @dragstart="dragStart(index)"
              @dragover.prevent
              @drop.prevent="dropOn(index)"
              @dragend="draggingIndex = null"
            >
              <div class="d-flex align-start justify-space-between ga-3">
                <div>
                  <div class="text-subtitle-1 font-weight-medium">{{ index + 1 }}. {{ item.label }}</div>
                  <pre class="mono text-caption mt-2 mb-0">{{ JSON.stringify(item, null, 2) }}</pre>
                </div>
                <v-btn size="small" variant="text" @click="removeItem(index)">Remove</v-btn>
              </div>
            </v-card>
          </TransitionGroup>
        </v-card>

        <v-card class="soft-card pa-4 mt-4" rounded="xl">
          <div class="d-flex align-center justify-space-between">
            <div class="text-h6">Reordered JSON</div>
            <v-btn size="small" variant="tonal" @click="copyOutput">Copy</v-btn>
          </div>
          <pre class="mono text-caption mt-3">{{ outputJson }}</pre>
        </v-card>
      </v-col>
    </v-row>
  </div>
</template>
