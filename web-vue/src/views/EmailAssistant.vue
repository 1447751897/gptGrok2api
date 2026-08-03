<template>
  <div class="space-y-6">
    <PagePanel class="space-y-5">
      <PanelHeader title="邮箱助手" align="start">
        <template #copy>
          <p class="mt-1 text-xs text-muted-foreground">
            导入 Outlook Token 邮箱，点选后查看收件箱，并自动提取验证码与验证链接。
          </p>
        </template>
        <template #actions>
          <Button size="sm" variant="outline" :disabled="loading" @click="refreshMailboxes">
            {{ loading ? '刷新中...' : '刷新邮箱' }}
          </Button>
          <Button size="sm" variant="primary" @click="showImport = !showImport">
            {{ showImport ? '收起导入' : '导入邮箱' }}
          </Button>
        </template>
      </PanelHeader>

      <div class="grid gap-3 sm:grid-cols-3">
        <div class="rounded-lg border border-border bg-muted/20 px-3 py-3">
          <p class="text-xs text-muted-foreground">已导入邮箱</p>
          <p class="mt-1 text-xl font-semibold tabular-nums text-foreground">{{ mailboxTotal }}</p>
        </div>
        <div class="rounded-lg border border-border bg-muted/20 px-3 py-3">
          <p class="text-xs text-muted-foreground">当前收件箱</p>
          <p class="mt-1 text-xl font-semibold tabular-nums text-foreground">{{ messages.length }}</p>
        </div>
        <div class="rounded-lg border border-border bg-muted/20 px-3 py-3">
          <p class="text-xs text-muted-foreground">含验证码/链接</p>
          <p class="mt-1 text-xl font-semibold tabular-nums text-foreground">{{ usefulMessageCount }}</p>
        </div>
      </div>

      <div v-if="showImport" class="space-y-3 rounded-xl border border-border bg-muted/10 p-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p class="text-sm font-medium text-foreground">导入 Outlook 邮箱</p>
            <p class="mt-1 text-xs text-muted-foreground">
              每行格式：email----password----client_id----refresh_token
            </p>
          </div>
          <label class="inline-flex items-center gap-2 text-xs text-muted-foreground">
            <input v-model="replaceOnImport" type="checkbox" class="h-4 w-4 accent-sky-600" />
            覆盖现有列表
          </label>
        </div>
        <textarea
          v-model="importText"
          rows="6"
          class="ui-textarea w-full font-mono text-xs"
          placeholder="name@outlook.com----password----client_id----refresh_token"
        />
        <div class="flex flex-wrap gap-2">
          <Button size="sm" variant="primary" :disabled="importing || !importText.trim()" @click="handleImport">
            {{ importing ? '导入中...' : '开始导入' }}
          </Button>
          <Button size="sm" variant="outline" :disabled="importing" @click="importText = ''">清空</Button>
        </div>
        <p v-if="importNotice" class="text-xs text-sky-700 dark:text-sky-300">{{ importNotice }}</p>
      </div>

      <StateBlock v-if="pageError" compact dashed title="邮箱助手出错" :description="pageError" />

      <div class="grid gap-5 xl:grid-cols-[minmax(18rem,0.9fr)_minmax(0,1.4fr)]">
        <FormSection title="我的邮箱" density="roomy">
          <template #actions>
            <span class="text-xs text-muted-foreground">共 {{ mailboxTotal }} 个</span>
          </template>

          <div class="mb-3 space-y-2">
            <input
              v-model="mailboxSearchInput"
              type="text"
              class="ui-input w-full text-xs"
              placeholder="搜索邮箱地址 / 备注"
              @input="onSearchInput"
            />
          </div>

          <div v-if="mailboxes.length" class="space-y-2">
            <button
              v-for="mailbox in mailboxes"
              :key="mailbox.id"
              type="button"
              class="w-full rounded-lg border px-3 py-2.5 text-left transition-colors"
              :class="selectedId === mailbox.id
                ? 'border-sky-400 bg-sky-50/70 dark:border-sky-700 dark:bg-sky-950/20'
                : 'border-border hover:bg-muted/30'"
              @click="selectMailbox(mailbox.id)"
            >
              <div class="flex items-start justify-between gap-2">
                <div class="min-w-0 flex-1">
                  <p class="truncate text-sm font-medium text-foreground">
                    {{ mailbox.label || mailbox.email }}
                  </p>
                  <p v-if="mailbox.label" class="mt-0.5 truncate text-xs text-muted-foreground">
                    {{ mailbox.email }}
                  </p>
                  <p v-if="mailbox.last_error" class="mt-1 line-clamp-2 text-[11px] text-rose-600">
                    {{ mailbox.last_error }}
                  </p>
                  <p v-else-if="mailbox.last_checked_at" class="mt-1 text-[11px] text-muted-foreground">
                    最近拉取：{{ formatTime(mailbox.last_checked_at) }}
                  </p>
                </div>
                <Button
                  size="xs"
                  variant="outline"
                  root-class="shrink-0 text-rose-600"
                  :disabled="deletingId === mailbox.id"
                  @click.stop="handleDelete(mailbox.id)"
                >
                  {{ deletingId === mailbox.id ? '删除中' : '删除' }}
                </Button>
              </div>
            </button>
          </div>
          <p v-else-if="!loading" class="rounded-lg border border-dashed border-border px-3 py-6 text-center text-xs text-muted-foreground">
            <template v-if="mailboxSearch.trim()">没有匹配的邮箱。</template>
            <template v-else>还没有邮箱，先点右上角「导入邮箱」。</template>
          </p>

          <div v-if="mailboxTotalPages > 1" class="mt-3 flex items-center justify-between gap-2">
            <Button
              size="xs"
              variant="outline"
              :disabled="mailboxPage <= 1 || loading"
              @click="changePage(mailboxPage - 1)"
            >
              上一页
            </Button>
            <span class="text-[11px] text-muted-foreground">
              第 {{ mailboxPage }} / {{ mailboxTotalPages }} 页
            </span>
            <Button
              size="xs"
              variant="outline"
              :disabled="mailboxPage >= mailboxTotalPages || loading"
              @click="changePage(mailboxPage + 1)"
            >
              下一页
            </Button>
          </div>
        </FormSection>

        <FormSection title="收件箱" density="roomy">
          <template #actions>
            <Button
              size="xs"
              variant="outline"
              :disabled="!selectedId || messagesLoading"
              @click="loadMessages(selectedId)"
            >
              {{ messagesLoading ? '拉取中...' : '拉取邮件' }}
            </Button>
          </template>

          <div v-if="!selectedId" class="rounded-lg border border-dashed border-border px-3 py-10 text-center text-xs text-muted-foreground">
            先在左侧选择一个邮箱。
          </div>

          <div v-else class="space-y-3">
            <div class="rounded-lg border border-border bg-muted/20 px-3 py-2 text-xs text-muted-foreground">
              当前：
              <span class="font-medium text-foreground">{{ selectedMailbox?.email }}</span>
              <span v-if="selectedMailbox?.last_error" class="ml-2 text-rose-600">{{ selectedMailbox.last_error }}</span>
            </div>

            <div v-if="messagesLoading" class="rounded-lg border border-dashed border-border px-3 py-8 text-center text-xs text-muted-foreground">
              正在拉取收件箱...
            </div>

            <div v-else-if="!messages.length" class="rounded-lg border border-dashed border-border px-3 py-8 text-center text-xs text-muted-foreground">
              暂无邮件，或 token 权限不足。可再点一次「拉取邮件」。
            </div>

            <div v-else class="space-y-2">
              <button
                v-for="(message, index) in messages"
                :key="message.message_id || `${index}-${message.subject}`"
                type="button"
                class="w-full rounded-lg border px-3 py-2.5 text-left transition-colors"
                :class="activeMessageKey === messageKey(message, index)
                  ? 'border-sky-400 bg-sky-50/70 dark:border-sky-700 dark:bg-sky-950/20'
                  : 'border-border hover:bg-muted/30'"
                @click="activeMessageKey = messageKey(message, index)"
              >
                <div class="flex flex-wrap items-center gap-1.5">
                  <p class="min-w-0 flex-1 truncate text-sm font-medium text-foreground">
                    {{ message.subject || '(无主题)' }}
                  </p>
                  <MetaChip v-if="message.code" size="xs" tone="success">验证码 {{ message.code }}</MetaChip>
                  <MetaChip v-if="(message.verify_links || []).length" size="xs" tone="info">
                    链接 {{ (message.verify_links || []).length }}
                  </MetaChip>
                </div>
                <p class="mt-1 text-[11px] text-muted-foreground">
                  {{ message.sender || '未知发件人' }} · {{ formatTime(message.received_at) }}
                </p>
                <p class="mt-1 line-clamp-2 text-xs text-muted-foreground">
                  {{ message.preview || '无预览' }}
                </p>
              </button>

              <div v-if="messages.length" class="pt-1 text-center">
                <p class="text-[11px] text-muted-foreground">
                  已显示 {{ messages.length }} 封（上限 {{ messageLimit }}）
                </p>
                <Button
                  v-if="messageLimit < 50"
                  size="xs"
                  variant="outline"
                  class="mt-2"
                  :disabled="messagesLoading"
                  @click="loadMoreMessages()"
                >
                  {{ messagesLoading ? '拉取中...' : '加载更多' }}
                </Button>
              </div>
            </div>
          </div>
        </FormSection>
      </div>

      <FormSection v-if="activeMessage" title="邮件详情" density="roomy">
        <div class="space-y-4">
          <div class="grid gap-2 sm:grid-cols-2">
            <div class="rounded-lg border border-border px-3 py-2 text-xs">
              <p class="text-muted-foreground">主题</p>
              <p class="mt-1 break-all text-foreground">{{ activeMessage.subject || '(无主题)' }}</p>
            </div>
            <div class="rounded-lg border border-border px-3 py-2 text-xs">
              <p class="text-muted-foreground">发件人</p>
              <p class="mt-1 break-all text-foreground">{{ activeMessage.sender || '-' }}</p>
            </div>
            <div class="rounded-lg border border-border px-3 py-2 text-xs">
              <p class="text-muted-foreground">时间</p>
              <p class="mt-1 text-foreground">{{ formatTime(activeMessage.received_at) }}</p>
            </div>
            <div class="rounded-lg border border-border px-3 py-2 text-xs">
              <p class="text-muted-foreground">收件人</p>
              <p class="mt-1 break-all text-foreground">{{ (activeMessage.to || []).join(', ') || '-' }}</p>
            </div>
          </div>

          <div class="rounded-lg border border-border px-3 py-3">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <p class="text-sm font-medium text-foreground">验证码</p>
              <Button
                v-if="activeMessage.code"
                size="xs"
                variant="outline"
                @click="copyText(activeMessage.code || '', '验证码已复制')"
              >
                复制验证码
              </Button>
            </div>
            <p class="mt-2 font-mono text-lg tracking-wider text-foreground">
              {{ activeMessage.code || '未识别到验证码' }}
            </p>
          </div>

          <div class="rounded-lg border border-border px-3 py-3">
            <p class="text-sm font-medium text-foreground">验证 / 相关链接</p>
            <div v-if="(activeMessage.links || []).length" class="mt-2 space-y-2">
              <div
                v-for="link in activeMessage.links"
                :key="link.url"
                class="rounded-lg border border-border/80 bg-muted/10 px-3 py-2"
              >
                <div class="flex flex-wrap items-center gap-2">
                  <MetaChip v-if="link.likely_verify" size="xs" tone="success">疑似验证链接</MetaChip>
                  <a
                    :href="link.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="min-w-0 flex-1 break-all text-xs text-sky-700 hover:underline dark:text-sky-300"
                  >
                    {{ link.url }}
                  </a>
                  <Button size="xs" variant="outline" @click="copyText(link.url, '链接已复制')">复制</Button>
                </div>
              </div>
            </div>
            <p v-else class="mt-2 text-xs text-muted-foreground">未识别到链接</p>
          </div>

          <div class="rounded-lg border border-border px-3 py-3">
            <p class="text-sm font-medium text-foreground">正文</p>
            <pre class="mt-2 max-h-[28rem] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-muted/20 p-3 text-xs text-foreground">{{ activeMessage.text_content || stripHtml(activeMessage.html_content || '') || '无正文' }}</pre>
          </div>
        </div>
      </FormSection>
    </PagePanel>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button } from 'nanocat-ui'
import {
  emailAssistantApi,
  type EmailAssistantMailbox,
  type EmailAssistantMessage,
} from '@/api/emailAssistant'
import FormSection from '@/components/ai/FormSection.vue'
import MetaChip from '@/components/ai/MetaChip.vue'
import PagePanel from '@/components/ai/PagePanel.vue'
import PanelHeader from '@/components/ai/PanelHeader.vue'
import StateBlock from '@/components/ai/StateBlock.vue'
import { useToast } from '@/composables/useToast'

defineOptions({ name: 'EmailAssistant' })

const toast = useToast()

const loading = ref(false)
const importing = ref(false)
const messagesLoading = ref(false)
const deletingId = ref('')
const pageError = ref('')
const importNotice = ref('')
const showImport = ref(false)
const replaceOnImport = ref(false)
const importText = ref('')
const mailboxes = ref<EmailAssistantMailbox[]>([])
const mailboxTotal = ref(0)
const mailboxPage = ref(1)
const mailboxPageSize = ref(20)
const mailboxTotalPages = ref(1)
const mailboxSearch = ref('')
const mailboxSearchInput = ref('')
let searchTimer: ReturnType<typeof setTimeout> | null = null
const selectedId = ref('')
const messages = ref<EmailAssistantMessage[]>([])
const messageLimit = ref(20)
const activeMessageKey = ref('')

const selectedMailbox = computed(() => mailboxes.value.find((item) => item.id === selectedId.value) || null)
const usefulMessageCount = computed(
  () => messages.value.filter((item) => item.code || (item.verify_links || []).length > 0).length,
)
const activeMessage = computed(() => {
  const index = messages.value.findIndex((item, idx) => messageKey(item, idx) === activeMessageKey.value)
  return index >= 0 ? messages.value[index] : null
})

function messageKey(message: EmailAssistantMessage, index: number) {
  return String(message.message_id || `${index}:${message.subject || ''}:${message.received_at || ''}`)
}

function formatTime(value?: string) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString()
}

function stripHtml(value: string) {
  return value.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
}

async function copyText(value: string, successMessage: string) {
  try {
    await navigator.clipboard.writeText(value)
    toast.success(successMessage)
  } catch {
    toast.error('复制失败')
  }
}

async function refreshMailboxes() {
  loading.value = true
  pageError.value = ''
  try {
    const response = await emailAssistantApi.listMailboxes({
      page: mailboxPage.value,
      page_size: mailboxPageSize.value,
      search: mailboxSearch.value || undefined,
    })
    mailboxes.value = response.mailboxes || []
    mailboxTotal.value = response.total ?? mailboxes.value.length
    mailboxTotalPages.value = response.total_pages ?? 1
    mailboxPage.value = response.page ?? mailboxPage.value
    if (selectedId.value && !mailboxes.value.some((item) => item.id === selectedId.value)) {
      // 选中的邮箱可能在别的页：若仍然在 store 中只是不在当前页，保留选中态与收件箱
      const stillExists = mailboxTotal.value > 0
      if (!stillExists) {
        selectedId.value = ''
        messages.value = []
        activeMessageKey.value = ''
      }
    }
  } catch (error: any) {
    pageError.value = error?.message || '加载邮箱列表失败'
  } finally {
    loading.value = false
  }
}

function onSearchInput() {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    if (mailboxSearch.value !== mailboxSearchInput.value) {
      mailboxSearch.value = mailboxSearchInput.value
      mailboxPage.value = 1
      void refreshMailboxes()
    }
  }, 350)
}

async function changePage(page: number) {
  if (page < 1 || page > mailboxTotalPages.value || page === mailboxPage.value) return
  mailboxPage.value = page
  await refreshMailboxes()
}

async function handleImport() {
  importing.value = true
  importNotice.value = ''
  pageError.value = ''
  try {
    const response = await emailAssistantApi.importMailboxes(importText.value, replaceOnImport.value)
    importNotice.value = `导入完成：新增 ${response.imported}，更新 ${response.updated}，当前共 ${response.total}`
    toast.success(importNotice.value)
    importText.value = ''
    showImport.value = false
    // 切回第一页并刷新，让新导入的邮箱显示出来
    mailboxPage.value = 1
    mailboxSearch.value = ''
    mailboxSearchInput.value = ''
    await refreshMailboxes()
    if (!selectedId.value && mailboxes.value.length) {
      await selectMailbox(mailboxes.value[0].id)
    }
  } catch (error: any) {
    pageError.value = error?.message || '导入失败'
    toast.error(pageError.value)
  } finally {
    importing.value = false
  }
}

async function handleDelete(mailboxId: string) {
  if (!window.confirm('确认删除这个邮箱？不会删除 Outlook 账号本身，只删除本地导入记录。')) return
  deletingId.value = mailboxId
  pageError.value = ''
  try {
    await emailAssistantApi.deleteMailbox(mailboxId)
    if (selectedId.value === mailboxId) {
      selectedId.value = ''
      messages.value = []
      activeMessageKey.value = ''
    }
    toast.success('邮箱已删除')
    // 删除后若当前页变空，回退一页
    const remaining = mailboxTotal.value - 1
    const maxPage = Math.max(1, Math.ceil(remaining / mailboxPageSize.value))
    if (mailboxPage.value > maxPage) mailboxPage.value = maxPage
    await refreshMailboxes()
  } catch (error: any) {
    pageError.value = error?.message || '删除失败'
    toast.error(pageError.value)
  } finally {
    deletingId.value = ''
  }
}

async function selectMailbox(mailboxId: string) {
  selectedId.value = mailboxId
  activeMessageKey.value = ''
  messageLimit.value = 20
  await loadMessages(mailboxId)
}

async function loadMessages(mailboxId: string | null | undefined) {
  if (!mailboxId) return
  messagesLoading.value = true
  pageError.value = ''
  try {
    const response = await emailAssistantApi.fetchMessages(mailboxId, messageLimit.value)
    messages.value = response.messages || []
    if (response.mailbox) {
      mailboxes.value = mailboxes.value.map((item) => (item.id === response.mailbox.id ? response.mailbox : item))
    }
    if (messages.value.length) {
      activeMessageKey.value = messageKey(messages.value[0], 0)
    } else {
      activeMessageKey.value = ''
    }
  } catch (error: any) {
    messages.value = []
    activeMessageKey.value = ''
    pageError.value = error?.message || '拉取邮件失败'
    toast.error(pageError.value)
    await refreshMailboxes()
  } finally {
    messagesLoading.value = false
  }
}

async function loadMoreMessages() {
  if (!selectedId.value) return
  const next = Math.min(50, messageLimit.value + 20)
  if (next === messageLimit.value) return
  messageLimit.value = next
  await loadMessages(selectedId.value)
}

onMounted(() => {
  void refreshMailboxes()
})
</script>
