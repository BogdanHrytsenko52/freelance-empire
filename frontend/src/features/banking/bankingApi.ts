import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import type { ActiveLoan, LoanOffer, LoansResponse } from '../../types'

export async function getLoansState(): Promise<LoansResponse> {
  const { data } = await api.get<LoansResponse>(ENDPOINTS.banking.loans)
  return data
}

export async function takeLoan(tier: 'micro' | 'business' | 'investment'): Promise<ActiveLoan | LoanOffer> {
  const { data } = await api.post<ActiveLoan | LoanOffer>(ENDPOINTS.banking.take, { tier })
  return data
}

export async function repayLoan(amount: string): Promise<ActiveLoan | null> {
  const { data } = await api.post<ActiveLoan | null>(ENDPOINTS.banking.repay, { amount })
  return data
}