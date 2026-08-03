import apiClient from './client'

export type EmailAssistantMailbox = {
  id: string
  email: string
  label?: string
  note?: string
  created_at?: string
  updated_at?: string
  last_error?: string
  last_checked_at?: string
  has_password?: boolean
  client_id_mask?: string
  refresh_token_mask?: string
}

export type EmailAssistantLink = {
  url: string
  score?: number
  likely_verify?: boolean
}

export type EmailAssistantMessage = {
  message_id?: string
  subject?: string
  sender?: string
  to?: string[]
  preview?: string
  text_content?: string
  html_content?: string
  received_at?: string
  code?: string
  links?: EmailAssistantLink[]
  verify_links?: string[]
}

export type EmailAssistantImportReport = {
  raw_lines?: number
  non_empty?: number
  valid?: number
  duplicates?: number
  invalid?: number
  skipped?: number
  issues?: Array<{ line?: number; reason?: string; email?: string }>
}

const base = '/api/email-assistant'

export const emailAssistantApi = {
  listMailboxes(params: { page?: number; page_size?: number; search?: string } = {}) {
    return apiClient.get(`${base}/mailboxes`, {
      params: {
        page: params.page ?? 1,
        page_size: params.page_size ?? 20,
        search: params.search || undefined,
      },
    }) as Promise<{
      total: number
      page?: number
      page_size?: number
      total_pages?: number
      mailboxes: EmailAssistantMailbox[]
      updated_at?: string
    }>
  },

  importMailboxes(text: string, replace = false) {
    return apiClient.post(`${base}/mailboxes/import`, { text, replace }) as Promise<{
      imported: number
      updated: number
      total: number
      report?: EmailAssistantImportReport
      mailboxes: EmailAssistantMailbox[]
    }>
  },

  updateMailbox(mailboxId: string, payload: { label?: string; note?: string }) {
    return apiClient.patch(`${base}/mailboxes/${encodeURIComponent(mailboxId)}`, payload) as Promise<{
      mailbox: EmailAssistantMailbox
    }>
  },

  deleteMailbox(mailboxId: string) {
    return apiClient.delete(`${base}/mailboxes/${encodeURIComponent(mailboxId)}`) as Promise<{
      total: number
      mailboxes: EmailAssistantMailbox[]
      updated_at?: string
    }>
  },

  fetchMessages(mailboxId: string, limit = 20, proxy = '') {
    return apiClient.get(`${base}/mailboxes/${encodeURIComponent(mailboxId)}/messages`, {
      params: { limit, proxy: proxy || undefined },
    }) as Promise<{
      mailbox: EmailAssistantMailbox
      total: number
      messages: EmailAssistantMessage[]
    }>
  },
}
