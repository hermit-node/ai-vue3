<script setup>
import { computed, ref } from 'vue'
import { useAppStore } from '../stores/appStore'

const props = defineProps({
  title: {
    type: String,
    default: 'Drop files here',
  },
  subtitle: {
    type: String,
    default: 'JSON, TXT, CSV, MD, and LOG files are accepted by the sample backend.',
  },
  autoUpload: {
    type: Boolean,
    default: true,
  },
})

const emit = defineEmits(['files', 'uploaded', 'error'])
const appStore = useAppStore()
const isOver = ref(false)
const localBusy = ref(false)
const lastUploads = ref([])
const error = ref('')
const inputRef = ref(null)

const busy = computed(() => localBusy.value || appStore.uploading)
const lastUpload = computed(() => lastUploads.value.at(-1))

function extractFiles(event) {
  return [...(event.dataTransfer?.files || event.target?.files || [])]
}

async function handleFiles(files) {
  error.value = ''
  if (!files.length) return
  emit('files', files)

  if (!props.autoUpload) return

  localBusy.value = true
  try {
    const results = await appStore.uploadFiles(files)
    lastUploads.value = results
    emit('uploaded', results)
  } catch (exc) {
    error.value = exc.message || String(exc)
    emit('error', error.value)
  } finally {
    localBusy.value = false
    if (inputRef.value) inputRef.value.value = ''
  }
}

function onDrop(event) {
  isOver.value = false
  handleFiles(extractFiles(event))
}
</script>

<template>
  <v-card
    class="drop-zone pa-5 soft-card"
    :class="{ 'is-over': isOver }"
    @dragover.prevent="isOver = true"
    @dragleave.prevent="isOver = false"
    @drop.prevent="onDrop"
  >
    <div class="d-flex flex-column flex-md-row align-start align-md-center justify-space-between ga-4">
      <div>
        <div class="text-h6">{{ title }}</div>
        <div class="text-body-2 text-medium-emphasis mt-1">{{ subtitle }}</div>
        <div class="text-caption text-medium-emphasis mt-2">
          Stored uploads: {{ appStore.uploadCount }}
        </div>
      </div>

      <div class="d-flex ga-2">
        <v-btn :loading="busy" variant="tonal" @click="inputRef?.click()">
          Choose files
        </v-btn>
        <input
          ref="inputRef"
          type="file"
          multiple
          hidden
          accept=".json,.txt,.csv,.md,.log"
          @change="handleFiles(extractFiles($event))"
        />
      </div>
    </div>

    <v-alert v-if="error || appStore.uploadError" type="error" variant="tonal" class="mt-4">
      {{ error || appStore.uploadError }}
    </v-alert>

    <v-expand-transition>
      <v-card v-if="lastUpload" variant="tonal" class="mt-4 pa-3">
        <div class="text-subtitle-2">Last upload saved</div>
        <div class="text-body-2 mono mt-1">
          {{ lastUpload.original_name }} → {{ lastUpload.stored_name }}
        </div>
        <div class="text-caption text-medium-emphasis">
          {{ lastUpload.size_bytes }} bytes • id {{ lastUpload.id }}
        </div>
      </v-card>
    </v-expand-transition>
  </v-card>
</template>
