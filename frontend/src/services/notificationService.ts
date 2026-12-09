import { apiFetch } from './httpClient'
import type { NotificationEntry } from '../types/notification'

export interface NotificationPreferences {
  inAppEnabled: boolean
  taskRemindersEnabled: boolean
  obligationRemindersEnabled: boolean
  reminderDays: number
}

export const notificationService = {
  list: (params: { unreadOnly?: boolean } = {}) => {
    const query = new URLSearchParams()
    if (params.unreadOnly) query.set('unreadOnly', 'true')
    const qs = query.toString()
    return apiFetch<NotificationEntry[]>(`/notifications${qs ? `?${qs}` : ''}`)
  },
  markRead: (notificationId: string) =>
    apiFetch<NotificationEntry>(`/notifications/${notificationId}/read`, {
      method: 'POST',
    }),
  getPreferences: () => apiFetch<NotificationPreferences>('/notifications/preferences'),
  updatePreferences: (payload: NotificationPreferences) => apiFetch<NotificationPreferences>('/notifications/preferences', {
    method: 'PUT', body: JSON.stringify(payload),
  }),
}
