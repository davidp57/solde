import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'

import fr from '@/i18n/fr'
import type { BankTransaction } from '@/api/bank'

const toastAdd = vi.fn()
vi.mock('primevue/usetoast', () => ({ useToast: () => ({ add: toastAdd }) }))

const getUnreconcilePreview = vi.fn()
const unreconcileTransaction = vi.fn()
vi.mock('@/api/bank', () => ({
  getUnreconcilePreview: (...args: unknown[]) => getUnreconcilePreview(...args),
  unreconcileTransaction: (...args: unknown[]) => unreconcileTransaction(...args),
}))

import BankUnreconcileDialog from '../../components/bank/BankUnreconcileDialog.vue'

const stubs = {
  Dialog: defineComponent({
    setup(_props, { slots }) {
      return () => h('div', [slots.default?.(), slots.footer?.()])
    },
  }),
  Button: defineComponent({
    props: ['label'],
    setup(props) {
      return () => h('button', props.label)
    },
  }),
  Message: defineComponent({
    setup(_props, { slots }) {
      return () => h('p', { class: 'message' }, slots.default?.())
    },
  }),
}

const line = { id: 7, reconciled: true } as BankTransaction
const CONFIRM = '[data-testid="unreconcile-confirm"]'

function preview(overrides: Record<string, unknown> = {}) {
  return {
    transaction_id: 7,
    can_unreconcile: true,
    reason_code: null,
    payments: [],
    entries_deleted: 0,
    ...overrides,
  }
}

function payment(id: number, number: string, type: string, effect: string) {
  return { payment_id: id, invoice_number: number, invoice_type: type, amount: '50', effect }
}

// Mounted with the real messages: what matters here is what the user reads.
async function openDialog() {
  const i18n = createI18n({ legacy: false, locale: 'fr', messages: { fr } })
  const wrapper = mount(BankUnreconcileDialog, {
    props: { visible: true, transaction: line },
    global: { stubs, plugins: [i18n] },
  })
  await flushPromises()
  return wrapper
}

describe('BankUnreconcileDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('names every invoice of a line that settles several', async () => {
    getUnreconcilePreview.mockResolvedValue(
      preview({
        payments: [payment(1, 'F-A', 'client', 'deleted'), payment(2, 'F-B', 'client', 'deleted')],
      }),
    )
    const wrapper = await openDialog()

    const group = wrapper.get('[data-testid="unreconcile-deleted"]').text()
    expect(group).toContain('seront supprimés')
    expect(group).toContain('Facture F-A : 50.00 €')
    expect(group).toContain('Facture F-B : 50.00 €')
    expect(wrapper.text()).not.toContain('restent enregistrés')
  })

  it('separates deleted payments from imported ones that are only detached', async () => {
    getUnreconcilePreview.mockResolvedValue(
      preview({
        payments: [payment(1, 'F-A', 'client', 'deleted'), payment(2, 'F-B', 'client', 'detached')],
      }),
    )
    const wrapper = await openDialog()

    expect(wrapper.get('[data-testid="unreconcile-deleted"]').text()).not.toContain('F-B')
    expect(wrapper.get('[data-testid="unreconcile-detached-client"]').text()).toContain('F-B')
  })

  it('says a supplier payment stays, and where to cancel it', async () => {
    getUnreconcilePreview.mockResolvedValue(
      preview({ payments: [payment(3, 'A-1', 'fournisseur', 'detached')] }),
    )
    const wrapper = await openDialog()

    expect(wrapper.get('[data-testid="unreconcile-detached-supplier"]').text()).toContain('A-1')
    expect(wrapper.text()).toContain(fr.bank.unreconcile_supplier_hint)
  })

  it('explains a direct reconciliation without any payment', async () => {
    getUnreconcilePreview.mockResolvedValue(preview())
    const wrapper = await openDialog()

    expect(wrapper.text()).toContain(fr.bank.unreconcile_direct)
  })

  it('shows a refusal in French and offers no confirmation', async () => {
    getUnreconcilePreview.mockResolvedValue(
      preview({ can_unreconcile: false, reason_code: 'RECONCILED_VIA_PAYMENT' }),
    )
    const wrapper = await openDialog()

    expect(wrapper.get('.message').text()).toBe(fr.bank.unreconcile_error_payment)
    expect(wrapper.find(CONFIRM).exists()).toBe(false)
  })

  it('hands the updated line back once confirmed', async () => {
    const updated = { ...line, reconciled: false }
    getUnreconcilePreview.mockResolvedValue(preview())
    unreconcileTransaction.mockResolvedValue(updated)
    const wrapper = await openDialog()

    await wrapper.get(CONFIRM).trigger('click')
    await flushPromises()

    expect(unreconcileTransaction).toHaveBeenCalledWith(7)
    expect(wrapper.emitted('unreconciled')).toEqual([[updated]])
    expect(wrapper.emitted('update:visible')).toEqual([[false]])
  })

  it('stays open and reports the reason when the server refuses at the last moment', async () => {
    getUnreconcilePreview.mockResolvedValue(preview())
    unreconcileTransaction.mockRejectedValue({
      response: { status: 409, data: { detail: { code: 'NOT_RECONCILED' } } },
    })
    const wrapper = await openDialog()

    await wrapper.get(CONFIRM).trigger('click')
    await flushPromises()

    expect(wrapper.emitted('unreconciled')).toBeUndefined()
    expect(toastAdd).toHaveBeenCalledWith(
      expect.objectContaining({ summary: fr.api_errors.NOT_RECONCILED }),
    )
  })

  it('closes with a message when the preview is forbidden', async () => {
    getUnreconcilePreview.mockRejectedValue({ response: { status: 403, data: {} } })
    const wrapper = await openDialog()

    expect(wrapper.emitted('update:visible')).toEqual([[false]])
    expect(toastAdd).toHaveBeenCalledOnce()
  })
})
