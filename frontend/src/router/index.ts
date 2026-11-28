import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import QualificationPanel from '@/views/QualificationPanel.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/training-gaps', name: 'training-gaps', component: QualificationPanel, props: { mode: 'gaps' } },
    { path: '/retake_booking', name: 'retake-booking-panel', component: QualificationPanel, props: { mode: 'bookings' } },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
