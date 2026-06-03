import { defineStore } from 'pinia'
import { apiBlob, apiDelete, apiGet, apiUpload } from '../lib/api'

export const useAppStore = defineStore('app', {
  state: () => ({
    apiToken: localStorage.getItem('app_api_token') || '',
    health: null,
    uploads: [],
    uploadDetails: {},
    loadingUploads: false,
    uploading: false,
    uploadError: '',
  }),
  getters: {
    uploadCount: state => state.uploads.length,
    jsonUploads: state => state.uploads.filter(upload => upload.extension === '.json'),
  },
  actions: {
    setApiToken(token) {
      this.apiToken = token.trim()
      if (this.apiToken) {
        localStorage.setItem('app_api_token', this.apiToken)
      } else {
        localStorage.removeItem('app_api_token')
      }
    },
    async loadHealth() {
      this.health = await apiGet('/api/health')
      return this.health
    },
    async loadUploads() {
      this.loadingUploads = true
      this.uploadError = ''
      try {
        const data = await apiGet('/api/uploads')
        this.uploads = data.uploads || []
        return this.uploads
      } catch (exc) {
        this.uploadError = exc.message || String(exc)
        throw exc
      } finally {
        this.loadingUploads = false
      }
    },
    async getUpload(uploadId, { refresh = false } = {}) {
      if (!refresh && this.uploadDetails[uploadId]) return this.uploadDetails[uploadId]
      const data = await apiGet(`/api/uploads/${uploadId}`)
      this.uploadDetails[uploadId] = data.upload
      return data.upload
    },
    async uploadFiles(files) {
      const fileList = [...files]
      if (!fileList.length) return []

      this.uploading = true
      this.uploadError = ''
      try {
        const results = []
        for (const file of fileList) {
          const data = await apiUpload('/api/upload', file)
          if (data.upload) {
            results.push(data.upload)
            this.uploadDetails[data.upload.id] = data.upload
          }
        }
        await this.loadUploads()
        return results
      } catch (exc) {
        this.uploadError = exc.message || String(exc)
        throw exc
      } finally {
        this.uploading = false
      }
    },
    async deleteUpload(uploadId) {
      await apiDelete(`/api/uploads/${uploadId}`)
      this.uploads = this.uploads.filter(upload => upload.id !== uploadId)
      delete this.uploadDetails[uploadId]
    },
    async downloadUpload(upload) {
      const blob = await apiBlob(`/api/uploads/${upload.id}/download`)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = upload.original_name || upload.stored_name || 'download'
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    },
  },
})
