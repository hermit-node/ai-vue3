<script setup>
import { computed, onMounted, ref } from 'vue'
import FileDropZone from '../components/FileDropZone.vue'
import { useAppStore } from '../stores/appStore'

const appStore = useAppStore()
const selectedId = ref('')
const selectedUpload = ref(null)
const previewError = ref('')

const uploads = computed(() => appStore.uploads)
const selectedPreview = computed(() => selectedUpload.value?.preview || '')

async function loadLibrary() {
  try {
    await appStore.loadUploads()
  } catch {
    // Store already exposes uploadError for the UI.
  }
}

async function selectUpload(upload) {
  previewError.value = ''
  selectedId.value = upload.id
  try {
    selectedUpload.value = await appStore.getUpload(upload.id)
  } catch (exc) {
    previewError.value = exc.message || String(exc)
  }
}

async function deleteSelected() {
  if (!selectedId.value) return
  await appStore.deleteUpload(selectedId.value)
  selectedId.value = ''
  selectedUpload.value = null
}

function onUploaded(results) {
  const last = results.at(-1)
  if (last) selectUpload(last)
}

onMounted(loadLibrary)
</script>

<template>
  <div>
    <v-card class="soft-card pa-5" rounded="xl">
      <div class="d-flex flex-column flex-md-row align-start align-md-center justify-space-between ga-4">
        <div>
          <div class="text-overline text-primary">Sample page</div>
          <h1 class="text-h4 font-weight-bold">Upload Lab</h1>
          <p class="text-body-2 text-medium-emphasis mt-2">
            Uploads are now persisted by Flask and loaded through Pinia, so clicking away and coming
            back will still show the saved file library.
          </p>
        </div>
        <v-btn variant="tonal" :loading="appStore.loadingUploads" @click="loadLibrary">Refresh library</v-btn>
      </div>
    </v-card>

    <FileDropZone class="mt-4" title="Drop upload files" @uploaded="onUploaded" />

    <v-row class="mt-2">
      <v-col cols="12" md="5">
        <v-card class="soft-card pa-4" rounded="xl">
          <div class="d-flex align-center justify-space-between mb-3">
            <div>
              <div class="text-h6">Uploaded files</div>
              <div class="text-caption text-medium-emphasis">Backed by backend/uploads/.upload_index.json</div>
            </div>
            <v-chip variant="tonal">{{ uploads.length }}</v-chip>
          </div>

          <v-alert v-if="appStore.uploadError" type="error" variant="tonal" class="mb-3">
            {{ appStore.uploadError }}
          </v-alert>

          <v-list v-if="uploads.length" class="bg-transparent" density="compact">
            <v-list-item
              v-for="upload in uploads"
              :key="upload.id"
              :title="upload.original_name"
              :subtitle="`${upload.extension} • ${upload.size_bytes} bytes • ${upload.uploaded_at_utc}`"
              :active="selectedId === upload.id"
              rounded="lg"
              @click="selectUpload(upload)"
            >
              <template #append>
                <v-btn size="small" variant="text" @click.stop="appStore.downloadUpload(upload)">Download</v-btn>
              </template>
            </v-list-item>
          </v-list>
          <v-alert v-else type="info" variant="tonal">No uploads yet.</v-alert>
        </v-card>
      </v-col>

      <v-col cols="12" md="7">
        <v-card class="soft-card pa-4" rounded="xl">
          <div class="d-flex align-center justify-space-between ga-2">
            <div>
              <div class="text-h6">Preview / actions</div>
              <div v-if="selectedUpload" class="text-caption text-medium-emphasis">
                {{ selectedUpload.original_name }} • {{ selectedUpload.id }}
              </div>
            </div>
            <div class="d-flex ga-2">
              <v-btn
                v-if="selectedUpload"
                size="small"
                variant="tonal"
                @click="appStore.downloadUpload(selectedUpload)"
              >
                Download
              </v-btn>
              <v-btn
                v-if="selectedUpload"
                size="small"
                color="error"
                variant="tonal"
                @click="deleteSelected"
              >
                Delete
              </v-btn>
            </div>
          </div>

          <v-alert v-if="previewError" type="error" variant="tonal" class="mt-3">{{ previewError }}</v-alert>
          <pre class="mono text-caption mt-3">{{ selectedPreview || 'Choose or drop a text-like file to preview it here.' }}</pre>
        </v-card>
      </v-col>
    </v-row>
  </div>
</template>
