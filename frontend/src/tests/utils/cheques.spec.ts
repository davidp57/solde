import { describe, expect, it } from 'vitest'
import {
  chequeKey,
  countCheques,
  depositChequeCount,
  groupCheques,
  paymentIdsOfCheques,
} from '@/utils/cheques'

// The real case: cheque 20261107.01 of 180 € settles two invoices (128 € + 52 €).
const half1 = { id: 1, cheque_number: '20261107.01', amount: '128.00', invoice_id: 11 }
const half2 = { id: 2, cheque_number: ' 20261107.01 ', amount: '52.00', invoice_id: 12 }
const other = { id: 3, cheque_number: 'X-9', amount: '40.00', invoice_id: 13 }

describe('cheque grouping', () => {
  it('counts two payments of the same cheque as one cheque', () => {
    expect(countCheques([half1, half2])).toBe(1)
    expect(countCheques([half1, half2, other])).toBe(2)
  })

  it('compares numbers after trimming', () => {
    expect(chequeKey(half1)).toBe(chequeKey(half2))
  })

  it('counts each payment without number as its own cheque', () => {
    const blanks = [
      { id: 4, cheque_number: null },
      { id: 5, cheque_number: '' },
      { id: 6, cheque_number: '   ' },
    ]
    expect(countCheques(blanks)).toBe(3)
  })

  it('groups payments into one row per cheque with its total and invoices', () => {
    const groups = groupCheques([half1, other, half2])

    expect(groups).toHaveLength(2)
    expect(groups[0]).toMatchObject({
      number: '20261107.01',
      paymentIds: [1, 2],
      total: 180,
      invoiceCount: 2,
    })
    expect(groups[1]).toMatchObject({ number: 'X-9', paymentIds: [3], total: 40, invoiceCount: 1 })
  })

  it('gives a cheque without number a null number', () => {
    const [group] = groupCheques([{ id: 7, cheque_number: null, amount: '10.00' }])
    expect(group!.number).toBeNull()
  })

  it('selects every payment of a selected cheque', () => {
    const groups = groupCheques([half1, half2, other])
    expect(paymentIdsOfCheques(groups, [chequeKey(half1)])).toEqual([1, 2])
    expect(paymentIdsOfCheques(groups, [])).toEqual([])
  })

  it('gives a cheques slip its cheque count and a cash slip none', () => {
    expect(depositChequeCount({ type: 'cheques', cheque_count: 1 })).toBe(1)
    expect(depositChequeCount({ type: 'especes', cheque_count: 0 })).toBeNull()
  })
})
