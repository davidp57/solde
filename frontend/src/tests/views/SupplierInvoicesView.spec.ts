import { mount } from '@vue/test-utils'
import { defineComponent, h, inject, nextTick, provide, reactive } from 'vue'
import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('vue-i18n', () => ({
  useI18n: () => ({
    t: (key: string) => key,
  }),
}))

const toastAdd = vi.fn()

vi.mock('primevue/usetoast', () => ({
  useToast: () => ({
    add: toastAdd,
  }),
}))

let confirmAccept: (() => Promise<void> | void) | null = null
vi.mock('primevue/useconfirm', () => ({
  useConfirm: () => ({
    require: (options: { accept: () => Promise<void> | void }) => {
      confirmAccept = options.accept
    },
  }),
}))

const fiscalYearStoreMock = reactive({
  selectedFiscalYearId: 2 as number | undefined,
  selectedFiscalYear: {
    id: 2,
    name: 'Exercice 2025',
    start_date: '2025-01-01',
    end_date: '2025-12-31',
  } as { id: number; name: string; start_date: string; end_date: string } | undefined,
  initialized: true,
  initialize: vi.fn().mockResolvedValue(undefined),
})

// The row menu now offers an admin-only entry regeneration action.
vi.mock('../../stores/auth', () => ({
  useAuthStore: () => ({ isAdmin: true }),
}))

vi.mock('../../stores/fiscalYear', () => ({
  useFiscalYearStore: () => fiscalYearStoreMock,
}))

const limitStoreMock = {
  systemLimit: 500,
  init: vi.fn().mockResolvedValue(undefined),
  effectiveLimit: vi.fn().mockReturnValue(500),
  requestLimit: vi.fn().mockReturnValue(500),
  setTotalCount: vi.fn(),
  isDisabled: vi.fn().mockReturnValue(false),
  hasMore: vi.fn().mockReturnValue(false),
}

vi.mock('../../stores/listLimit', () => ({
  useListLimitStore: () => limitStoreMock,
}))

const routeMock: { query: Record<string, string | undefined> } = { query: {} }
const routerReplace = vi.fn()

vi.mock('vue-router', () => ({
  useRoute: () => routeMock,
  useRouter: () => ({ replace: routerReplace }),
}))

vi.mock('../../api/contacts', () => ({
  listContactsApi: vi.fn(),
}))

vi.mock('../../api/invoices', () => ({
  listInvoicesWithCountApi: vi.fn(),
  getInvoiceApi: vi.fn(),
  deleteInvoiceApi: vi.fn(),
  downloadInvoiceFileApi: vi.fn(() =>
    Promise.resolve(new Blob(['%PDF'], { type: 'application/pdf' })),
  ),
  uploadInvoiceFileApi: vi.fn(),
}))

vi.mock('../../api/payments', () => ({
  listPayments: vi.fn(),
  createPayment: vi.fn(),
  getPaymentCancelPreview: vi.fn(),
  cancelPayment: vi.fn(),
  suggestChequeNumber: vi.fn().mockResolvedValue('20250101.01'),
}))

import SupplierInvoicesView from '../../views/SupplierInvoicesView.vue'
import { listContactsApi } from '../../api/contacts'
import { deleteInvoiceApi, getInvoiceApi, listInvoicesWithCountApi } from '../../api/invoices'
import {
  createPayment,
  getPaymentCancelPreview,
  listPayments,
  suggestChequeNumber,
} from '../../api/payments'
import PaymentCancelDialog from '../../components/payments/PaymentCancelDialog.vue'

const mockListContactsApi = vi.mocked(listContactsApi)
const mockDeleteInvoiceApi = vi.mocked(deleteInvoiceApi)
const mockListInvoicesWithCountApi = vi.mocked(listInvoicesWithCountApi)
const mockGetInvoiceApi = vi.mocked(getInvoiceApi)
const mockListPayments = vi.mocked(listPayments)
const mockCreatePayment = vi.mocked(createPayment)
const mockSuggestChequeNumber = vi.mocked(suggestChequeNumber)

const invoiceFixture = {
  id: 1,
  number: 'FF-2025-001',
  type: 'fournisseur' as const,
  contact_id: 10,
  date: '2025-02-10',
  due_date: '2025-03-10',
  label: null,
  description: 'Fournitures',
  reference: 'REF-001',
  total_amount: '200.00',
  paid_amount: '50.00',
  status: 'partial' as const,
  pdf_path: null,
  file_path: null,
  created_at: '2025-02-10T00:00:00',
  updated_at: '2025-02-10T00:00:00',
  lines: [],
}

const paidInvoiceFixture = {
  ...invoiceFixture,
  id: 2,
  number: 'FF-2025-002',
  total_amount: '100.00',
  paid_amount: '100.00',
  status: 'paid' as const,
}

const draftInvoiceFixture = {
  ...invoiceFixture,
  id: 3,
  number: 'FF-2025-003',
  total_amount: '80.00',
  paid_amount: '0.00',
  status: 'draft' as const,
}

// ---------------------------------------------------------------------------
// Stubs
// ---------------------------------------------------------------------------

const ContainerStub = defineComponent({
  template: '<div><slot /><slot name="actions" /></div>',
})

const AppStatCardStub = defineComponent({
  props: {
    label: { type: String, default: '' },
    value: { type: [String, Number], default: '' },
    caption: { type: String, default: '' },
  },
  template: '<div>{{ label }} {{ value }}</div>',
})

const ButtonStub = defineComponent({
  props: {
    label: { type: String, default: '' },
    disabled: { type: Boolean, default: false },
    loading: { type: Boolean, default: false },
    icon: { type: String, default: '' },
    title: { type: String, default: '' },
  },
  emits: ['click'],
  setup(props, { emit, slots }) {
    return () =>
      h(
        'button',
        {
          disabled: props.disabled || props.loading,
          title: props.title,
          onClick: () => emit('click'),
        },
        slots.default ? slots.default() : props.label || props.icon,
      )
  },
})

const InputTextStub = defineComponent({
  props: { modelValue: { type: String, default: '' } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h('input', {
        value: props.modelValue,
        onInput: (e: Event) => emit('update:modelValue', (e.target as HTMLInputElement).value),
      })
  },
})

const TextareaStub = defineComponent({
  props: { modelValue: { type: String, default: '' } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h('textarea', {
        value: props.modelValue,
        onInput: (e: Event) => emit('update:modelValue', (e.target as HTMLTextAreaElement).value),
      })
  },
})

const InputNumberStub = defineComponent({
  props: { modelValue: { type: [String, Number], default: 0 } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h('input', {
        type: 'number',
        value: props.modelValue,
        onInput: (e: Event) =>
          emit('update:modelValue', Number((e.target as HTMLInputElement).value)),
      })
  },
})

const DatePickerStub = defineComponent({
  props: { modelValue: { type: [String, Date], default: '' } },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h('input', {
        type: 'date',
        value:
          props.modelValue instanceof Date
            ? props.modelValue.toISOString().slice(0, 10)
            : props.modelValue,
        onInput: (e: Event) => emit('update:modelValue', (e.target as HTMLInputElement).value),
      })
  },
})

const SelectStub = defineComponent({
  props: {
    modelValue: { type: [String, Number], default: undefined },
    options: { type: Array, default: () => [] },
    optionLabel: { type: String, default: 'label' },
    optionValue: { type: String, default: 'value' },
  },
  emits: ['update:modelValue'],
  setup(props, { emit }) {
    return () =>
      h(
        'select',
        {
          value: props.modelValue ?? '',
          onChange: (e: Event) =>
            emit('update:modelValue', (e.target as HTMLSelectElement).value),
        },
        (props.options as Array<Record<string, string>>).map((opt) =>
          h('option', { key: opt[props.optionValue], value: opt[props.optionValue] }, opt[props.optionLabel]),
        ),
      )
  },
})

const DialogStub = defineComponent({
  props: {
    visible: { type: Boolean, default: false },
    modelValue: { type: Boolean, default: false },
    header: { type: String, default: '' },
  },
  template: '<div v-if="visible || modelValue"><h2>{{ header }}</h2><slot /></div>',
})

const TagStub = defineComponent({
  props: { value: { type: String, default: '' } },
  template: '<span>{{ value }}</span>',
})

const CurrentRowKey = Symbol('supplier-invoices-row')

const DataTableRowStub = defineComponent({
  props: { row: { type: Object, required: true } },
  setup(props, { slots }) {
    provide(CurrentRowKey, props.row)
    return () => h('div', { class: 'data-row' }, slots.default ? slots.default() : [])
  },
})

const DataTableStub = defineComponent({
  props: { value: { type: Array, default: () => [] } },
  components: { DataTableRowStub },
  template:
    '<div><slot /><DataTableRowStub v-for="row in value" :key="row.id" :row="row"><slot /></DataTableRowStub></div>',
})

const ColumnStub = defineComponent({
  props: {
    field: { type: String, default: '' },
    header: { type: String, default: '' },
  },
  setup(props, { slots }) {
    const row = inject<Record<string, unknown> | null>(CurrentRowKey, null)
    return () =>
      h('div', [
        props.header ? h('div', props.header) : null,
        row
          ? slots.body
            ? slots.body({ data: row })
            : h('div', String(row[props.field] ?? ''))
          : null,
      ])
  },
})

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

// Renders the contextual primary action and every overflow item as a button
// (title = label) so existing "find by title" interactions keep working.
const InvoiceRowActionsStub = defineComponent({
  props: ['primary', 'menuItems', 'menuAriaLabel'],
  setup(props) {
    return () =>
      h('div', { class: 'invoice-row-actions-stub' }, [
        h(
          'button',
          { title: props.primary.label, onClick: () => props.primary.command() },
          props.primary.label,
        ),
        ...(props.menuItems ?? [])
          .filter((item: { separator?: boolean }) => !item.separator)
          .map((item: { label?: string; class?: string; command?: () => void }) =>
            h('button', { title: item.label, class: item.class, onClick: () => item.command?.() }, item.label),
          ),
      ])
  },
})

async function flushView() {
  await Promise.resolve()
  await Promise.resolve()
  await nextTick()
}

function mountView() {
  return mount(SupplierInvoicesView, {
    global: {
      stubs: {
        AppPage: ContainerStub,
        AppPageHeader: ContainerStub,
        AppPanel: ContainerStub,
        AppStatCard: AppStatCardStub,
        AppRowActions: InvoiceRowActionsStub,
        InvoiceTypeToggle: ContainerStub,
        AppListState: ContainerStub,
        AppDateRangeFilter: ContainerStub,
        AppFilterMultiSelect: ContainerStub,
        AppNumberRangeFilter: ContainerStub,
        AppTableSkeleton: ContainerStub,
        SupplierInvoiceForm: ContainerStub,
        AppListLimitBanner: ContainerStub,
        Button: ButtonStub,
        Column: ColumnStub,
        ConfirmDialog: ContainerStub,
        DataTable: DataTableStub,
        AppDatePicker: DatePickerStub,
        Dialog: DialogStub,
        FileUpload: ContainerStub,
        InputNumber: InputNumberStub,
        InputText: InputTextStub,
        Select: SelectStub,
        Tag: TagStub,
        Textarea: TextareaStub,
      },
    },
  })
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('SupplierInvoicesView — payment dialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockListContactsApi.mockResolvedValue([
      { id: 10, type: 'fournisseur', nom: 'Martin', prenom: 'Bob', email: null, telephone: null },
    ] as never)
    mockListInvoicesWithCountApi.mockResolvedValue({ items: [invoiceFixture, paidInvoiceFixture, draftInvoiceFixture], total: 3 } as never)
    mockListPayments.mockResolvedValue([])
    mockCreatePayment.mockResolvedValue({
      id: 5,
      invoice_id: 1,
      invoice_number: 'FF-2025-001',
      invoice_type: 'fournisseur',
      contact_id: 10,
      amount: '150.00',
      date: '2025-03-01',
      method: 'especes',
      cheque_number: null,
      reference: null,
      notes: null,
      deposited: true,
      in_deposit: false,
      deposit_date: '2025-03-01',
      created_at: '2025-03-01T00:00:00',
    })
  })

  it('shows the payment button only for invoices with remaining balance and not draft', async () => {
    const wrapper = mountView()
    await flushView()

    const paymentButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'invoices.record_payment')

    // Only invoiceFixture (partial, remaining=150) should show the button
    // paidInvoiceFixture (remaining=0) and draftInvoiceFixture (draft) must not
    expect(paymentButtons).toHaveLength(1)
  })

  it('pre-fills amount with remaining balance when opening the dialog', async () => {
    const wrapper = mountView()
    await flushView()

    const paymentButton = wrapper
      .findAll('button')
      .find((btn) => btn.attributes('title') === 'invoices.record_payment')
    expect(paymentButton).toBeTruthy()

    await paymentButton!.trigger('click')
    await flushView()

    const amountInput = wrapper.find('input[type="number"]')
    // remaining = 200 - 50 = 150
    expect(Number((amountInput.element as HTMLInputElement).value)).toBe(150)
  })

  it('records a cash payment and calls createPayment with correct payload', async () => {
    const wrapper = mountView()
    await flushView()

    const paymentButton = wrapper
      .findAll('button')
      .find((btn) => btn.attributes('title') === 'invoices.record_payment')
    await paymentButton!.trigger('click')
    await flushView()

    // Switch method to especes. The amount is cleared on purpose (BIZ-250): a
    // cash sum has to be typed, so the balance is reported explicitly here.
    const selects = wrapper.findAll('select')
    const methodSelect = selects.at(-1)!
    await methodSelect.setValue('especes')
    await flushView()

    expect((wrapper.find('input[type="number"]').element as HTMLInputElement).value).toBe('')

    const applyButton = wrapper
      .findAll('button')
      .find((btn) => btn.text() === 'payments.apply_remaining')
    await applyButton!.trigger('click')
    await flushView()

    const paymentForm = wrapper.findAll('form').at(-1)!
    await paymentForm.trigger('submit')
    await flushView()

    expect(mockCreatePayment).toHaveBeenCalledWith(
      expect.objectContaining({
        invoice_id: 1,
        contact_id: 10,
        amount: '150.00',
        method: 'especes',
        cheque_number: null,
      }),
    )
  })

  it('requires a cheque number when method is cheque', async () => {
    // override: suggestion returns empty so the field stays empty
    mockSuggestChequeNumber.mockResolvedValueOnce('')

    const wrapper = mountView()
    await flushView()

    const paymentButton = wrapper
      .findAll('button')
      .find((btn) => btn.attributes('title') === 'invoices.record_payment')
    await paymentButton!.trigger('click')
    await flushView()

    // method is 'cheque', cheque_number is empty — submit should be blocked
    const paymentForm = wrapper.findAll('form').at(-1)!
    await paymentForm.trigger('submit')
    await flushView()

    expect(mockCreatePayment).not.toHaveBeenCalled()
    expect(toastAdd).toHaveBeenCalledWith(
      expect.objectContaining({ severity: 'warn' }),
    )
  })
})

// ---------------------------------------------------------------------------
// Preview dialog bottom navigation (BIZ-168)
// ---------------------------------------------------------------------------

describe('SupplierInvoicesView — preview dialog bottom navigation', () => {
  // Variants with file_path so the preview button (v-if="data.file_path") is rendered
  const invoiceWithFile = { ...invoiceFixture, file_path: 'uploads/FF-2025-001.pdf' }
  const paidInvoiceWithFile = { ...paidInvoiceFixture, file_path: 'uploads/FF-2025-002.pdf' }

  beforeEach(() => {
    vi.clearAllMocks()
    mockListContactsApi.mockResolvedValue([
      { id: 10, type: 'fournisseur', nom: 'Martin', prenom: 'Bob', email: null, telephone: null },
    ] as never)
    // Two invoices with file_path so the preview button is rendered for each
    mockListInvoicesWithCountApi.mockResolvedValue({ items: [invoiceWithFile, paidInvoiceWithFile], total: 2 } as never)
    mockListPayments.mockResolvedValue([])
  })

  it('shows navigation counter and advances via bottom bar Next button', async () => {
    const wrapper = mountView()
    await flushView()

    const previewButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'invoices.supplier.preview_file')
    expect(previewButtons.length).toBeGreaterThanOrEqual(1)

    await previewButtons[0].trigger('click')
    await flushView()

    // Counter shows "1 / 2"
    expect(wrapper.text()).toContain('1 / 2')

    // Click the last enabled Next button (bottom bar is last in the DOM)
    const nextButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'common.next' && !btn.element.disabled)
    expect(nextButtons.length).toBeGreaterThanOrEqual(1)
    await nextButtons[nextButtons.length - 1].trigger('click')
    await flushView()

    // Counter now shows "2 / 2"
    expect(wrapper.text()).toContain('2 / 2')
  })

  it('disables Previous at the first invoice in both nav bars', async () => {
    const wrapper = mountView()
    await flushView()

    const previewButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'invoices.supplier.preview_file')
    await previewButtons[0].trigger('click')
    await flushView()

    const prevButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'common.previous')
    expect(prevButtons.length).toBeGreaterThanOrEqual(1)
    // All Previous buttons must be disabled at index 0
    expect(prevButtons.every((btn) => btn.element.disabled)).toBe(true)
  })

  it('lets an admin cancel a supplier payment from the invoice detail', async () => {
    // Supplier payments are listed nowhere else: the Payments screen shows client ones.
    const transfer = {
      id: 42,
      invoice_id: invoiceWithFile.id,
      invoice_number: invoiceWithFile.number,
      invoice_type: 'fournisseur',
      contact_id: 10,
      amount: '50.00',
      date: '2025-02-20',
      method: 'virement',
      cheque_number: null,
      reference: null,
      notes: null,
      deposited: false,
      in_deposit: false,
      deposit_date: null,
      created_at: '2025-02-20T00:00:00',
    }
    mockListPayments.mockResolvedValue([transfer] as never)
    vi.mocked(getPaymentCancelPreview).mockResolvedValue({
      payment_id: 42,
      can_cancel: false,
      reason_code: 'PAYMENT_RECONCILED',
      amount: '50.00',
      date: '2025-02-20',
      deposit_id: null,
      deposit_date: null,
      deposit_total_before: null,
      deposit_total_after: null,
      deposit_will_be_deleted: false,
    })
    const wrapper = mountView()
    await flushView()
    const previewButtons = wrapper
      .findAll('button')
      .filter((btn) => btn.attributes('title') === 'invoices.supplier.preview_file')
    await previewButtons[0].trigger('click')
    await flushView()

    await wrapper.find('[data-testid="supplier-payment-cancel"]').trigger('click')
    await flushView()

    expect(getPaymentCancelPreview).toHaveBeenCalledWith(42)
    expect(wrapper.text()).toContain('payments.cancel_refused.PAYMENT_RECONCILED')

    // Once cancelled, the detail shows the payments left on the invoice.
    mockListPayments.mockClear()
    mockListPayments.mockResolvedValue([])
    wrapper.findComponent(PaymentCancelDialog).vm.$emit('cancelled', transfer)
    await flushView()
    await flushView()
    expect(mockListPayments).toHaveBeenCalledWith({ invoice_id: invoiceWithFile.id })
  })

  it('drops a deleted invoice even when the list would answer stale', async () => {
    confirmAccept = null
    mockDeleteInvoiceApi.mockResolvedValue(undefined as never)
    const wrapper = mountView()
    await flushView()
    expect(wrapper.text()).toContain(invoiceFixture.number)
    mockListInvoicesWithCountApi.mockResolvedValue({ items: [invoiceFixture], total: 1 } as never)

    const vm = wrapper.vm as unknown as { confirmDelete: (invoice: typeof invoiceFixture) => void }
    vm.confirmDelete(invoiceFixture)
    await confirmAccept?.()
    await flushView()

    expect(mockDeleteInvoiceApi).toHaveBeenCalledWith(invoiceFixture.id)
    expect(wrapper.text()).not.toContain(invoiceFixture.number)
  })

  it('shows a saved invoice without asking for the list again', async () => {
    const wrapper = mountView()
    await flushView()
    mockListInvoicesWithCountApi.mockClear()

    const created = { ...invoiceFixture, id: 999, number: 'FF-2026-0999' }
    const vm = wrapper.vm as unknown as { onSaved: (invoice: typeof invoiceFixture) => void }
    vm.onSaved(created)
    await flushView()

    expect(wrapper.text()).toContain('FF-2026-0999')
    expect(mockListInvoicesWithCountApi).not.toHaveBeenCalled()
  })
})

describe('SupplierInvoicesView — ?invoiceId= deep link', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    routeMock.query = {}
    mockListContactsApi.mockResolvedValue([])
    mockListInvoicesWithCountApi.mockResolvedValue({ items: [invoiceFixture], total: 1 } as never)
  })

  it('opens the invoice named by ?invoiceId= and drops the parameter', async () => {
    routeMock.query = { invoiceId: '1', other: 'x' }

    const wrapper = mountView()
    await flushView()
    await flushView()

    expect(wrapper.text()).toContain(`invoices.edit — ${invoiceFixture.number}`)
    expect(routerReplace).toHaveBeenCalledWith({ name: 'invoices-supplier', query: { other: 'x' } })
    expect(mockGetInvoiceApi).not.toHaveBeenCalled()
  })

  it('fetches and opens an invoice that is not in the loaded list', async () => {
    // A payment of the next fiscal year can settle an invoice of the previous one.
    const outside = { ...invoiceFixture, id: 77, number: 'FF-2024-077', date: '2024-12-20' }
    mockGetInvoiceApi.mockResolvedValue(outside as never)
    routeMock.query = { invoiceId: '77' }

    const wrapper = mountView()
    await flushView()
    await flushView()

    expect(mockGetInvoiceApi).toHaveBeenCalledWith(77)
    expect(wrapper.text()).toContain('invoices.edit — FF-2024-077')
    expect(routerReplace).toHaveBeenCalledWith({ name: 'invoices-supplier', query: {} })
  })

  it('does not open a client invoice in the supplier view', async () => {
    mockGetInvoiceApi.mockResolvedValue({ ...invoiceFixture, id: 78, number: 'F-2025-078', type: 'client' } as never)
    routeMock.query = { invoiceId: '78' }

    const wrapper = mountView()
    await flushView()
    await flushView()

    expect(wrapper.text()).not.toContain('invoices.edit — F-2025-078')
  })
})
