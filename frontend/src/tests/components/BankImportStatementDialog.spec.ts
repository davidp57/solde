import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params ? `${key}:${JSON.stringify(params)}` : key,
  }),
}))

const toastAdd = vi.fn()
vi.mock('primevue/usetoast', () => ({
  useToast: () => ({ add: toastAdd }),
}))

const importBankStatement = vi.fn()
vi.mock('@/api/bank', () => ({
  importBankStatement: (...args: unknown[]) => importBankStatement(...args),
  deleteTransaction: vi.fn(),
  canDeleteTransaction: () => true,
}))

vi.mock('@/api/settings', () => ({
  getSettingsApi: vi.fn().mockResolvedValue({}),
}))

import BankImportStatementDialog from '../../components/bank/BankImportStatementDialog.vue'

const stubs = {
  Dialog: defineComponent({
    props: ['visible'],
    setup(_props, { slots }) {
      return () => h('div', slots.default?.())
    },
  }),
  Button: defineComponent({
    props: ['label', 'loading', 'disabled'],
    emits: ['click'],
    setup(props, { emit }) {
      return () =>
        h(
          'button',
          { class: 'btn', disabled: props.disabled, onClick: () => emit('click') },
          props.label,
        )
    },
  }),
  Select: true,
}

const row = {
  date: '2026-11-18',
  amount: '76.00',
  reference: 'N1483110',
  balance_after: '0',
  bank_account: 'courant',
  reconciled: false,
  reconciled_with: null,
  detected_category: 'cheque_deposit',
  payment_id: null,
  payment_ids: [],
  category_locked: false,
}
const statementRow = {
  ...row,
  id: 42,
  description: 'REM CHQ N1483110',
  source: 'import_ofx',
  provisional_deposit: false,
}
const slipLine = {
  ...row,
  id: 471,
  date: '2026-10-26',
  description: 'Remise de chèques (bordereau #14)',
  source: 'manual',
  provisional_deposit: true,
}

async function importFile(wrapper: ReturnType<typeof mount>) {
  const input = wrapper.find('input[type="file"]')
  const file = new File(['<OFX></OFX>'], 'releve.ofx')
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  await flushPromises()
  const submit = wrapper.findAll('button').find((b) => b.text() === 'bank.import_statement')
  await submit!.trigger('click')
  await flushPromises()
}

describe('BankImportStatementDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('lists a deposit the import could not attach to its slip and stays open', async () => {
    importBankStatement.mockResolvedValue({
      created: [statementRow],
      skipped: 0,
      merged: 0,
      duplicates: [],
      pending_deposits: [{ imported: statementRow, candidates: [slipLine] }],
    })
    const wrapper = mount(BankImportStatementDialog, {
      props: { visible: true },
      global: { stubs },
    })

    await importFile(wrapper)

    expect(wrapper.text()).toContain('bank.import_pending_deposits_title:{"n":1}')
    expect(wrapper.text()).toContain('Remise de chèques (bordereau #14)')
    expect(wrapper.text()).toContain('REM CHQ N1483110')
    expect(wrapper.emitted('update:visible')).toBeUndefined()
    expect(toastAdd).toHaveBeenCalledWith(
      expect.objectContaining({
        severity: 'warn',
        summary: expect.stringContaining('bank.import_pending_deposits_suffix'),
      }),
    )
  })

  it('closes on a clean import', async () => {
    importBankStatement.mockResolvedValue({
      created: [statementRow],
      skipped: 0,
      merged: 0,
      duplicates: [],
      pending_deposits: [],
    })
    const wrapper = mount(BankImportStatementDialog, {
      props: { visible: true },
      global: { stubs },
    })

    await importFile(wrapper)

    expect(wrapper.emitted('update:visible')).toEqual([[false]])
    expect(wrapper.text()).not.toContain('bank.import_pending_deposits_title')
  })
})
