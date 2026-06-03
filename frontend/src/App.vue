<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { navItems } from './router'
import { useAppStore } from './stores/appStore'

const drawer = ref(true)
const rail = ref(false)
const route = useRoute()
const appStore = useAppStore()

onMounted(() => {
  appStore.loadUploads().catch(() => {})
})
</script>

<template>
  <v-app>
    <v-navigation-drawer
      v-model="drawer"
      :rail="rail"
      class="soft-card"
      width="290"
      expand-on-hover
    >
      <v-list-item
        title="Starter Console"
        subtitle="Flask + Vue + Vuetify"
        class="py-4"
      />

      <v-divider />

      <v-list nav density="comfortable">
        <v-list-item
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          :title="item.title"
          :active="route.path === item.path"
          rounded="lg"
        />
      </v-list>

      <template #append>
        <v-divider />
        <div class="pa-3 d-flex flex-column ga-2">
          <v-chip variant="tonal" size="small">Uploads: {{ appStore.uploadCount }}</v-chip>
          <v-btn block variant="tonal" @click="rail = !rail">
            {{ rail ? 'Expand' : 'Collapse' }}
          </v-btn>
        </div>
      </template>
    </v-navigation-drawer>

    <v-app-bar elevation="0" class="soft-card">
      <v-app-bar-nav-icon @click="drawer = !drawer" />
      <v-app-bar-title>{{ route.name || 'Starter Console' }}</v-app-bar-title>
      <v-chip class="mr-3" variant="tonal" size="small">Tailscale-ready</v-chip>
    </v-app-bar>

    <v-main>
      <v-container fluid class="page-shell pa-4 pa-md-6">
        <router-view v-slot="{ Component }">
          <v-slide-x-transition mode="out-in">
            <component :is="Component" />
          </v-slide-x-transition>
        </router-view>
      </v-container>
    </v-main>
  </v-app>
</template>
