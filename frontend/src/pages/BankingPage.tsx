import { FormEvent, useState } from 'react'
import { toApiError } from '../api/client'
import Badge from '../components/Badge'
import Button from '../components/Button'
import { Card, StatCard } from '../components/Card'
import Input from '../components/Input'
import Loading from '../components/Loading'
import { EmptyState, ErrorState, PageHeader } from '../components/PageState'
import { useToast } from '../components/Toast'
import { applyForLoan, getLoanEligibility, getLoans, repayLoanEarly } from '../features/banking/bankingApi'
import { getGameState } from '../features/game/gameApi'
import { useResource } from '../hooks/useResource'
import type { LoanStatus } from '../types'
import { formatMoney } from '../utils/money'

const LOAN_STATUS_META: Record<LoanStatus, { label: string; tone: 'primary' | 'success' | 'danger' | 'warning' }> = {
  active: { label: 'Активний', tone: 'primary' },
  paid_off: { label: 'Погашено', tone: 'success' },
  overdue: { label: 'Прострочено', tone: 'warning' },
  defaulted: { label: 'Дефолт', tone: 'danger' },
}

export default function BankingPage() {
  const toast = useToast()
  const [amount, setAmount] = useState('10000')
  const [termDays, setTermDays] = useState('7')
  const [submitting, setSubmitting] = useState(false)
  const [repayingId, setRepayingId] = useState<number | null>(null)

  const eligibility = useResource(getLoanEligibility, { interval: 20000 })
  const loans = useResource(getLoans, { interval: 20000 })
  const game = useResource(() => getGameState().catch(() => null))
  const today = game.data?.game_day ?? 1

  async function handleApply(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    try {
      await applyForLoan({
        amount: Number(amount).toFixed(2),
        term_days: Number(termDays),
        current_game_day: today,
      })
      toast.success('Кредит оформлено, кошти зараховано на баланс')
      await Promise.all([eligibility.reload(), loans.reload()])
    } catch (err) {
      toast.error(toApiError(err).message)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRepay(loanId: number) {
    setRepayingId(loanId)
    try {
      await repayLoanEarly(loanId, today)
      toast.success('Кредит достроково погашено')
      await Promise.all([eligibility.reload(), loans.reload()])
    } catch (err) {
      toast.error(toApiError(err).message)
    } finally {
      setRepayingId(null)
    }
  }

  if (eligibility.loading && !eligibility.data) return <Loading />
  if (!eligibility.data) return <ErrorState message={eligibility.error || 'Не вдалося завантажити банкінг'} onRetry={() => void eligibility.reload()} />

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Банкінг і кредити" subtitle="Кредитний рейтинг, ліміт фінансування та графік виплат" />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatCard
          label="Кредитний рейтинг"
          value={`${eligibility.data.credit_score}/100`}
          tone={eligibility.data.credit_score >= 40 ? 'success' : 'danger'}
        />
        <StatCard label="Доступний ліміт" value={formatMoney(eligibility.data.max_loan_amount)} />
        <StatCard label="Активні кредити" value={loans.data?.filter((l) => l.status === 'active' || l.status === 'overdue').length ?? 0} />
      </div>

      <Card>
        <h2 className="mb-3 font-semibold">Оформити новий кредит</h2>
        <form onSubmit={(e) => void handleApply(e)} className="grid gap-3 sm:grid-cols-3 sm:items-end">
          <Input
            label="Сума кредиту (₴)"
            type="number"
            min={1000}
            step="100"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            required
          />
          <Input
            label="Термін (3–30 днів)"
            type="number"
            min={3}
            max={30}
            value={termDays}
            onChange={(e) => setTermDays(e.target.value)}
            required
          />
          <Button type="submit" loading={submitting}>
            Подати заявку
          </Button>
        </form>
      </Card>

      <Card>
        <h2 className="mb-3 font-semibold">Ваші кредити</h2>
        {loans.loading && !loans.data ? (
          <Loading />
        ) : !loans.data || loans.data.length === 0 ? (
          <EmptyState title="Кредитів немає" text="Ви ще не брали кредитів у банку." />
        ) : (
          <div className="flex flex-col gap-4">
            {loans.data.map((loan) => {
              const meta = LOAN_STATUS_META[loan.status]
              const canRepay = loan.status === 'active' || loan.status === 'overdue'
              return (
                <div key={loan.id} className="rounded-lg border border-border bg-elevated p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">Кредит #{loan.id}</span>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                    </div>
                    {canRepay && (
                      <Button
                        variant="ghost"
                        loading={repayingId === loan.id}
                        onClick={() => void handleRepay(loan.id)}
                      >
                        Погасити достроково
                      </Button>
                    )}
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                    <div><span className="text-muted">Тіло:</span> {formatMoney(loan.principal_amount)}</div>
                    <div><span className="text-muted">Ставка:</span> {loan.interest_rate}%</div>
                    <div><span className="text-muted">Залишок:</span> {formatMoney(loan.remaining_balance)}</div>
                    <div><span className="text-muted">Щодня:</span> {formatMoney(loan.daily_payment)}</div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}