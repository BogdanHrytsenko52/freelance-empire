import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import { unwrapList } from '../../api/pagination'
import type { Loan, LoanEligibility, Paginated } from '../../types'

export async function getLoans(): Promise<Loan[]> {
  const { data } = await api.get<Loan[] | Paginated<Loan>>(ENDPOINTS.banking.loans)
  return unwrapList(data)
}

export async function getLoanEligibility(): Promise<LoanEligibility> {
  const { data } = await api.get<LoanEligibility>(ENDPOINTS.banking.eligibility)
  return data
}

export async function applyForLoan(payload: { amount: string; term_days: number; current_game_day: number }): Promise<Loan> {
  const { data } = await api.post<Loan>(ENDPOINTS.banking.apply, payload)
  return data
}

export async function repayLoanEarly(loanId: number, current_game_day: number): Promise<Loan> {
  const { data } = await api.post<Loan>(ENDPOINTS.banking.repay(loanId), { current_game_day })
  return data
}