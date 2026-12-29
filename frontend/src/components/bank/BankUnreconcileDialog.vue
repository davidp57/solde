<template>
  <Dialog
    :visible="visible"
    :header="t('bank.unreconcile_transaction')"
    modal
    class="app-dialog app-dialog--medium"
    @update:visible="emit('update:visible', $event)"
  >
    <div class="app-dialog-form" data-testid="unreconcile-body">
      <p v-if="previewLoading">{{ t('bank.unreconcile_loading') }}</p>
      <template v-else-if="preview && preview.can_unreconcile">
        <p v-if="preview.payments.length === 0">{{ t('bank.unreconcile_direct') }}</p>
        <div v-for="group in paymentGroups" :key="group.key" :data-testid="`unreconcile-${group.key}`">
          <p>{{ group.intro }}</p>
          <ul>
            <li v-for="payment in group.payments" :key="payment.payment_id">
              {{
                t('bank.unreconcile_payment_item', {
                  invoice: payment.invoice_number,
                  amount: formatAmount(payment.amount),
                })
              }}
            </li>
          </ul>
        </div>
        <p v-if="hasSupplierPayment">{{ t('bank.unreconcile_supplier_hint') }}</p>
        <p class="app-dialog-hint">{{ t('bank.unreconcile_back_to_pending') }}</p>
      </template>
      <Message v-else-if="preview" severity="warn">{{ refusalText }}</Message>
    </div>
    <template #footer>
      <Button :label="t('common.close')" text @click="emit('update:visible', false)" />
      <Button
        v-if="preview?.can_unreconcile"
        data-testid="unreconcile-confirm"
        :label="t('bank.unreconcile_transaction')"
        icon="pi pi-undo"
        severity="danger"
        :loading="saving"
        @click="confirm"
      />
    </template>
  </Dialog>
</template>

<script setup lang="ts">
/**
 * Undo the reconciliation of a bank line (accountant and admin, enforced by the API).
 *
 * The server decides what happens to the payments the line holds and whether the
 * operation is allowed; this dialog only shows its answer before anything is done.
 */
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import { useToast } from 'primevue/usetoast'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  getUnreconcilePreview,
  unreconcileTransaction,
  type BankTransaction,
  type BankUnreconcilePreview,
  type UnreconcileReason,
} from '@/api/bank'
import { getErrorDetail } from '@/utils/errorUtils'

const props = defineProps<{
  visible: boolean
  transaction: BankTransaction | null
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  unreconciled: [transaction: BankTransaction]
}>()

const { t } = useI18n()
const toast = useToast()

const preview = ref<BankUnreconcilePreview | null>(null)
const previewLoading = ref(false)
const saving = ref(false)

const refusalMessages: Record<UnreconcileReason, string> = {
  NOT_RECONCILED: 'bank.unreconcile_error_not_reconciled',
  RECONCILED_VIA_PAYMENT: 'bank.unreconcile_error_payment',
  RECONCILED_VIA_DEPOSIT: 'bank.unreconcile_error_deposit',
  FISCAL_YEAR_CLOSED: 'bank.unreconcile_error_fiscal_year_closed',
}

function formatAmount(value: string): string {
  return `${parseFloat(value).toFixed(2)} €`
}

const paymentGroups = computed(() => {
  const payments = preview.value?.payments ?? []
  const detached = payments.filter((p) => p.effect === 'detached')
  return [
    {
      key: 'deleted',
      intro: t('bank.unreconcile_deleted'),
      payments: payments.filter((p) => p.effect === 'deleted'),
    },
    {
      key: 'detached-client',
      intro: t('bank.unreconcile_detached_client'),
      payments: detached.filter((p) => p.invoice_type === 'client'),
    },
    {
      key: 'detached-supplier',
      intro: t('bank.unreconcile_detached_supplier'),
      payments: detached.filter((p) => p.invoice_type === 'fournisseur'),
    },
  ].filter((group) => group.payments.length > 0)
})

const hasSupplierPayment = computed(
  () => preview.value?.payments.some((p) => p.invoice_type === 'fournisseur') ?? false,
)

const refusalText = computed(() => {
  const code = preview.value?.reason_code
  return code ? t(refusalMessages[code]) : ''
})

async function loadPreview(transaction: BankTransaction): Promise<void> {
  preview.value = null
  previewLoading.value = true
  try {
    preview.value = await getUnreconcilePreview(transaction.id)
  } catch (err: unknown) {
    emit('update:visible', false)
    toast.add({ severity: 'error', summary: getErrorDetail(err, t('common.error.unknown')), life: 5000 })
  } finally {
    previewLoading.value = false
  }
}

watch(
  () => [props.visible, props.transaction] as const,
  ([visible, transaction]) => {
    if (visible && transaction) void loadPreview(transaction)
  },
  { immediate: true },
)

async function confirm(): Promise<void> {
  if (!props.transaction) return
  saving.value = true
  try {
    const updated = await unreconcileTransaction(props.transaction.id)
    emit('update:visible', false)
    toast.add({ severity: 'success', summary: t('bank.transaction_unreconciled'), life: 2500 })
    emit('unreconciled', updated)
  } catch (err: unknown) {
    toast.add({ severity: 'warn', summary: getErrorDetail(err, t('common.error.unknown')), life: 6000 })
  } finally {
    saving.value = false
  }
}
</script>
