<template>
  <span class="app-dialog-list__meta">
    <span class="app-dialog-list__title">
      {{
        group.number
          ? t('bank.cheque_group_title', { n: group.number, amount: formatCurrency(group.total) })
          : t('bank.cheque_group_title_no_number', { amount: formatCurrency(group.total) })
      }}
      <template v-if="group.invoiceCount > 1">
        {{ t('bank.cheque_group_invoices', { count: group.invoiceCount }) }}
      </template>
    </span>
    <span v-for="p in group.payments" :key="p.id" class="app-dialog-list__caption">
      {{ paymentLine(p) }}
    </span>
  </span>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import type { Payment } from '@/api/payments'
import type { ChequeGroup } from '@/utils/cheques'
import { formatCurrency, formatDisplayDate } from '@/utils/format'

defineProps<{ group: ChequeGroup<Payment> }>()

const { t } = useI18n()

/** One payment of the cheque: date · invoice · contact — amount. */
function paymentLine(p: Payment): string {
  const parts = [
    formatDisplayDate(p.date),
    p.invoice_number ? t('bank.cheque_group_invoice', { n: p.invoice_number }) : null,
    p.contact_name,
  ].filter(Boolean)
  return `${parts.join(' · ')} — ${formatCurrency(p.amount)}`
}
</script>
