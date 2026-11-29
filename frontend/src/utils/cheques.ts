/**
 * Grouping of cheque payments into physical cheques.
 *
 * One cheque can settle several invoices: it is then recorded as several payments
 * sharing the same cheque number. This is the single place, client-side, that decides
 * which payments make up one cheque (mirrors backend/services/cheque_grouping.py):
 *  - payments whose `cheque_number` is equal after `trim()` are one cheque — the
 *    contact is ignored, a parent may pay two children's invoices with one cheque;
 *  - a payment without a number is a cheque on its own.
 */

export interface ChequePayment {
  id: number
  cheque_number: string | null
  amount: string
  invoice_id?: number
}

export interface ChequeGroup<T extends ChequePayment = ChequePayment> {
  /** Shared by every payment of the cheque — use it as the selection value. */
  key: string
  /** Trimmed cheque number, or null for a cheque recorded without one. */
  number: string | null
  payments: T[]
  paymentIds: number[]
  /** Sum of the payments, in euros. */
  total: number
  /** Distinct invoices the cheque settles. */
  invoiceCount: number
}

export function chequeKey(payment: Pick<ChequePayment, 'id' | 'cheque_number'>): string {
  const number = (payment.cheque_number ?? '').trim()
  return number ? `number:${number}` : `payment:${payment.id}`
}

/** Groups payments into cheques, in the order each cheque first appears. */
export function groupCheques<T extends ChequePayment>(payments: readonly T[]): ChequeGroup<T>[] {
  const groups = new Map<string, T[]>()
  for (const payment of payments) {
    const key = chequeKey(payment)
    const members = groups.get(key)
    if (members) members.push(payment)
    else groups.set(key, [payment])
  }
  return [...groups.entries()].map(([key, members]) => {
    // Summed in cents so 128.00 + 52.00 never drifts.
    const cents = members.reduce((sum, p) => sum + Math.round(Number.parseFloat(p.amount) * 100), 0)
    const invoices = new Set(members.map((p) => p.invoice_id ?? `payment:${p.id}`))
    return {
      key,
      number: (members[0]!.cheque_number ?? '').trim() || null,
      payments: members,
      paymentIds: members.map((p) => p.id),
      total: cents / 100,
      invoiceCount: invoices.size,
    }
  })
}

export function countCheques(payments: readonly Pick<ChequePayment, 'id' | 'cheque_number'>[]): number {
  return new Set(payments.map(chequeKey)).size
}

/** Every payment id of the cheques whose key is in `keys` — a cheque goes whole. */
export function paymentIdsOfCheques(groups: readonly ChequeGroup[], keys: readonly string[]): number[] {
  const wanted = new Set(keys)
  return groups.filter((g) => wanted.has(g.key)).flatMap((g) => g.paymentIds)
}

/** Cheques on a deposit slip, or null for a cash slip, which holds no cheques. */
export function depositChequeCount(deposit: {
  type: 'cheques' | 'especes'
  cheque_count: number
}): number | null {
  return deposit.type === 'cheques' ? deposit.cheque_count : null
}
