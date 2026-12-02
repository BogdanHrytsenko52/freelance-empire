import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import type { Loan, LoanEligibility } from '../../types'

export interface ApplyLoanPayload {
  amount: string
  term_days: number
}

interface PaginatedResponse<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export async function getLoans(): Promise<Loan[]> {
  const { data } = await api.get<Loan[] | PaginatedResponse<Loan>>(ENDPOINTS.banking.loans)
  if (Array.isArray(data)) return data
  return Array.isArray(data?.results) ? data.results : []
}

export async function getLoanEligibility(): Promise<LoanEligibility> {
  const { data } = await api.get<LoanEligibility>(ENDPOINTS.banking.eligibility)
  return data
}

export async function applyForLoan(payload: ApplyLoanPayload): Promise<Loan> {
  const { data } = await api.post<Loan>(ENDPOINTS.banking.apply, payload)
  return data
}

export async function repayLoanEarly(loanId: number): Promise<Loan> {
  const { data } = await api.post<Loan>(ENDPOINTS.banking.repay(loanId))
  return data
}