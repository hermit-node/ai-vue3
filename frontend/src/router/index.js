import { createRouter, createWebHistory } from 'vue-router'
import Home from '../pages/Home.vue'
import StockScreener from '../pages/StockScreener.vue'
import OhlcIntervals from '../pages/OhlcIntervals.vue'
import WatchlistQuotes from '../pages/WatchlistQuotes.vue'
import JsonOrganizer from '../pages/JsonOrganizer.vue'
import UploadLab from '../pages/UploadLab.vue'

export const navItems = [
  { title: 'Home', path: '/', component: Home },
  { title: 'Stock Screener', path: '/stocks', component: StockScreener },
  { title: 'OHLC Intervals', path: '/ohlc-intervals', component: OhlcIntervals },
  { title: 'Watchlist Quotes', path: '/watchlist', component: WatchlistQuotes },
  { title: 'JSON Organizer', path: '/json-organizer', component: JsonOrganizer },
  { title: 'Upload Lab', path: '/upload-lab', component: UploadLab },
]

const routes = navItems.map(({ title, path, component }) => ({
  path,
  name: title,
  component,
}))

export default createRouter({
  history: createWebHistory(),
  routes,
})
