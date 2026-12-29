import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string, params?: Record<string, unknown>) =>
      params ? `${key} ${JSON.stringify(params)}` : key,
  }),
}))

vi.mock('primevue/usetoast', () => ({
  useToast: () => ({ add: vi.fn() }),
}))

vi.mock('primevue/useconfirm', () => ({
  useConfirm: () => ({ require: vi.fn() }),
}))

const createDeposit = vi.fn().mockResolvedValue({})
const updateDeposit = vi.fn().mockResolvedValue({})

vi.mock('@/api/bank', () => ({
  createDeposit: (...args: unknown[]) => createDeposit(...args),
  confirmDeposit: vi.fn(),
  deleteDeposit: vi.fn(),
  updateDeposit: (...args: unknown[]) => updateDeposit(...args),
}))

const listPayments = vi.fn()

vi.mock('@/api/payments', () => ({
  listPayments: (...args: unknown[]) => listPayments(...args),
}))

import BankNewDepositDialog from '../../components/bank/BankNewDepositDialog.vue'
import BankDepositActionsDialog from '../../components/bank/BankDepositActionsDialog.vue'
import BankPendingDepositsPanel from '../../components/bank/BankPendingDepositsPanel.vue'

const passthrough = defineComponent({
  setup(_props, { slots }) {
    return () => h('div', slots.default?.())
  },
})

// A checkbox bound to an array, as PrimeVue's: clicking toggles its value in the model.
const CheckboxStub = defineComponent({
  props: { modelValue: { type: Array, default: () => [] }, value: { type: String, default: '' } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h('input', {
        type: 'checkbox',
        class: 'cheque-checkbox',
        checked: props.modelValue.includes(props.value),
        onClick: () => {
          const current = props.modelValue as string[]
          emit(
            'update:modelValue',
            current.includes(props.value)
              ? current.filter((v) => v !== props.value)
              : [...current, props.value],
          )
        },
      })
  },
})

const ButtonStub = defineComponent({
  props: ['label', 'disabled'],
  emits: ['click'],
  setup(props, { emit }) {
    return () =>
      h('button', { disabled: props.disabled, onClick: () => emit('click') }, props.label)
  },
})

const stubs = {
  Dialog: passthrough,
  Message: passthrough,
  Button: ButtonStub,
  Checkbox: CheckboxStub,
  InputNumber: true,
  InputText: true,
  Select: true,
  AppDatePicker: true,
  AppPanel: passthrough,
  Tag: true,
}

// The real case: cheque 20261107.01 of 180 € settles two invoices, on two contacts.
function payment(id: number, amount: string, cheque: string | null, invoice: string) {
  return {
    id,
    invoice_id: id * 10,
    invoice_number: invoice,
    invoice_type: 'client' as 'client' | 'fournisseur',
    contact_id: id,
    contact_name: `Contact ${id}`,
    amount,
    date: '2026-11-07',
    method: 'cheque' as const,
    cheque_number: cheque,
    reference: null,
    notes: null,
    deposited: false,
    in_deposit: false,
    deposit_date: null,
    created_at: '2026-11-07T10:00:00',
  }
}

const half1 = payment(1, '128.00', '20261107.01', 'F-2026-901')
const half2 = payment(2, '52.00', '20261107.01', 'F-2026-902')
const other = payment(3, '40.00', 'OTHER-1', 'F-2026-903')
const supplier = { ...payment(4, '75.00', 'SUPP-1', 'FF-2026-904'), invoice_type: 'fournisseur' as const }

function findButton(wrapper: ReturnType<typeof mount>, label: string) {
  const button = wrapper.findAll('button').find((b) => b.text() === label)
  if (!button) throw new Error(`button ${label} not found`)
  return button
}

beforeEach(() => {
  createDeposit.mockClear()
  updateDeposit.mockClear()
  listPayments.mockReset()
})

describe('BankNewDepositDialog', () => {
  it('shows one row and one checkbox per cheque', () => {
    const wrapper = mount(BankNewDepositDialog, {
      props: { visible: true, payments: [half1, half2, other] },
      global: { stubs },
    })

    expect(wrapper.findAll('.cheque-checkbox')).toHaveLength(2)
    expect(wrapper.text()).toContain('"n":"20261107.01"')
    expect(wrapper.text()).toContain('bank.cheque_group_invoices {"count":2}')
    expect(wrapper.text()).toContain('F-2026-901')
    expect(wrapper.text()).toContain('F-2026-902')
  })

  it('sends every payment of a ticked cheque', async () => {
    const wrapper = mount(BankNewDepositDialog, {
      props: { visible: true, payments: [half1, half2, other] },
      global: { stubs },
    })

    await wrapper.findAll('.cheque-checkbox')[0]!.trigger('click')
    await findButton(wrapper, 'common.save').trigger('click')
    await flushPromises()

    expect(createDeposit).toHaveBeenCalledWith(
      expect.objectContaining({ type: 'cheques', payment_ids: [1, 2] }),
    )
  })
})

describe('BankDepositActionsDialog', () => {
  const deposit = {
    id: 8,
    date: '2026-11-10',
    type: 'cheques' as const,
    total_amount: '220.00',
    bank_reference: null,
    notes: null,
    denomination_details: null,
    confirmed: false,
    confirmed_date: null,
    payment_ids: [1, 2, 3],
    cheque_count: 2,
  }

  it('unticking a cheque removes all its payments', async () => {
    listPayments.mockResolvedValue([
      { ...half1, in_deposit: true },
      { ...half2, in_deposit: true },
      { ...other, in_deposit: true },
    ])
    const wrapper = mount(BankDepositActionsDialog, {
      props: { visible: true, deposit },
      global: { stubs },
    })
    await flushPromises()

    const boxes = wrapper.findAll('.cheque-checkbox')
    expect(boxes).toHaveLength(2)
    await boxes[0]!.trigger('click')
    await findButton(wrapper, 'bank.deposit_actions_save_changes').trigger('click')
    await flushPromises()

    expect(updateDeposit).toHaveBeenCalledWith(8, { payment_ids: [3] })
  })

  it('keeps a payment of the slip that the loaded list does not show', async () => {
    // listPayments is capped: a payment of the slip beyond the cap must not be dropped.
    listPayments.mockResolvedValue([
      { ...half1, in_deposit: true },
      { ...half2, in_deposit: true },
    ])
    const wrapper = mount(BankDepositActionsDialog, {
      props: { visible: true, deposit: { ...deposit, payment_ids: [1, 2, 9] } },
      global: { stubs },
    })
    await flushPromises()

    await findButton(wrapper, 'bank.deposit_actions_save_changes').trigger('click')
    await flushPromises()

    expect(updateDeposit).toHaveBeenCalledWith(8, { payment_ids: [1, 2, 9] })
  })

  it('completes a cheque the slip only holds in part', async () => {
    // Older data: only half of the cheque is on the slip, the other half is still free.
    listPayments.mockResolvedValue([{ ...half1, in_deposit: true }, half2])
    const wrapper = mount(BankDepositActionsDialog, {
      props: { visible: true, deposit: { ...deposit, payment_ids: [1], cheque_count: 1 } },
      global: { stubs },
    })
    await flushPromises()

    expect(wrapper.findAll('.cheque-checkbox')).toHaveLength(1)
    await findButton(wrapper, 'bank.deposit_actions_save_changes').trigger('click')
    await flushPromises()

    expect(updateDeposit).toHaveBeenCalledWith(8, { payment_ids: [1, 2] })
  })

  it('does not offer a supplier cheque', async () => {
    // Same rule as « Nouveau bordereau »: only cheques received from clients.
    listPayments.mockResolvedValue([{ ...other, in_deposit: true }, supplier])
    const wrapper = mount(BankDepositActionsDialog, {
      props: { visible: true, deposit: { ...deposit, payment_ids: [3], cheque_count: 1 } },
      global: { stubs },
    })
    await flushPromises()

    expect(wrapper.findAll('.cheque-checkbox')).toHaveLength(1)
    expect(wrapper.text()).not.toContain('FF-2026-904')
  })

  it('drops a supplier cheque an older slip still holds', async () => {
    listPayments.mockResolvedValue([
      { ...other, in_deposit: true },
      { ...supplier, in_deposit: true },
    ])
    const wrapper = mount(BankDepositActionsDialog, {
      props: { visible: true, deposit: { ...deposit, payment_ids: [3, 4], cheque_count: 2 } },
      global: { stubs },
    })
    await flushPromises()

    await findButton(wrapper, 'bank.deposit_actions_save_changes').trigger('click')
    await flushPromises()

    expect(updateDeposit).toHaveBeenCalledWith(8, { payment_ids: [3] })
  })
})

describe('BankPendingDepositsPanel', () => {
  it('counts the cheques of a slip, not its payments', () => {
    const wrapper = mount(BankPendingDepositsPanel, {
      props: {
        deposits: [
          {
            id: 8,
            date: '2026-11-10',
            type: 'cheques' as const,
            total_amount: '180.00',
            bank_reference: null,
            notes: null,
            denomination_details: null,
            confirmed: false,
            confirmed_date: null,
            payment_ids: [1, 2],
            cheque_count: 1,
          },
        ],
      },
      global: { stubs: { ...stubs, BankDepositActionsDialog: true } },
    })

    expect(wrapper.text()).toContain('bank.deposit_cheques_summary {"count":1}')
  })
})
