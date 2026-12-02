import { FormEvent, useMemo, useState } from 'react'
import { toApiError } from '../api/client'
import Badge from '../components/Badge'
import Button from '../components/Button'
import { Card, StatCard } from '../components/Card'
import Input from '../components/Input'
import Loading from '../components/Loading'
import ProgressBar from '../components/ProgressBar'
import { ErrorState, PageHeader } from '../components/PageState'
import { useToast } from '../components/Toast'
import {
  applyForLoan,
  getLoanEligibility,
  getLoans,
  repayLoanEarly,
} from '../features/banking/bankingApi'
import { getMyCompany } from '../features/company/companyApi'
import { getGameState } from '../features/game/gameApi'
import { useResource } from '../hooks/useResource'
import { formatMoney } from '../utils/money'

interface CreditTariff {
  key: 'micro' | 'business' | 'investment'
  title: string
  requiredLevel: number
  amount: number
  termDays: number
}

const TARIFFS: CreditTariff[] = [
  { key: 'micro', title: 'Мікро', requiredLevel: 1, amount: 25000, termDays: 7 },
  { key: 'business', title: 'Бізнес', requiredLevel: 2, amount: 75000, termDays: 14 },
  { key: 'investment', title: 'Інвестиційний', requiredLevel: 3, amount: 150000, termDays: 21 },
]

function calcRateByReputation(reputation: number): number {
  const clamped = Math.max(0, Math.min(100, reputation))
  const rate = 12 - (clamped / 100) * 8
  return Number(rate.toFixed(2))
}

export default function BankingPage() {
  const toast = useToast()
  const [takingKey, setTakingKey] = useState<CreditTariff['key'] | null>(null)
  const [repayAmount, setRepayAmount] = useState('')
  const [repayError, setRepayError] = useState('')
  const [repaying, setRepaying] = useState(false)

  const dataRes = useResource(
    async () => {
      const [company, eligibility, loans, game] = await Promise.all([
        getMyCompany(),
        getLoanEligibility(),
        getLoans(),
        getGameState().catch(() => null),
      ])
      return { company, eligibility, loans, game }
    },
    { interval: 20000 },
  )

  const activeLoan = useMemo(() => {
    const list = dataRes.data?.loans ?? []
    return list.find((l) => l.status === 'active' || l.status === 'overdue') ?? null
  }, [dataRes.data?.loans])

  if (dataRes.loading && !dataRes.data) return <Loading />
  if (!dataRes.data) {
    return (
      <ErrorState
        message={dataRes.error || 'Не вдалося завантажити банкінг'}
        onRetry={() => void dataRes.reload()}
      />
    )
  }

  const { company, eligibility, game } = dataRes.data
  const today = game?.game_day ?? 1
  const rate = calcRateByReputation(Number(company.reputation ?? 0))

  async function handleTakeTariff(tariff: CreditTariff) {
    setTakingKey(tariff.key)
    try {
      await applyForLoan({
        amount: tariff.amount.toFixed(2),
        term_days: tariff.termDays,
        current_game_day: today,
      })
      toast.success(`Кредит «${tariff.title}» оформлено`)
      await dataRes.reload()
    } catch (err) {
      toast.error(toApiError(err).message)
    } finally {
      setTakingKey(null)
    }
  }

  async function handleCloseFull() {
    if (!activeLoan) return
    setRepaying(true)
    setRepayError('')
    try {
      await repayLoanEarly(activeLoan.id, today)
      toast.success('Кредит повністю погашено')
      setRepayAmount('')
      await dataRes.reload()
    } catch (err) {
      toast.error(toApiError(err).message)
    } finally {
      setRepaying(false)
    }
  }

  async function handleRepaySubmit(e: FormEvent) {
    e.preventDefault()
    if (!activeLoan) return
    const remaining = Number(activeLoan.remaining_balance)
    const num = Number(repayAmount)

    if (!repayAmount.trim() || Number.isNaN(num) || num <= 0) {
      setRepayError('Введіть коректну суму більше 0')
      return
    }
    if (num < remaining) {
      setRepayError('Поточний бекенд підтримує лише повне погашення залишку — натисніть «Закрити повністю» або введіть повну суму')
      return
    }
    await handleCloseFull()
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Банкінг і кредити"
        subtitle="Кредитна лінія компанії, умови тарифів та керування боргом"
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatCard
          label="Кредитний рейтинг"
          value={`${eligibility.credit_score}/100`}
          tone={eligibility.credit_score >= 40 ? 'success' : 'danger'}
        />
        <StatCard
          label="Доступний ліміт"
          value={formatMoney(eligibility.max_loan_amount)}
        />
        <StatCard
          label="Активний кредит"
          value={activeLoan ? `#${activeLoan.id}` : 'Немає'}
        />
      </div>

      {activeLoan ? (() => {
        const total = Number(activeLoan.total_payable) || 0
        const remaining = Number(activeLoan.remaining_balance) || 0
        const paid = Math.max(0, total - remaining)
        const pct = total > 0 ? Math.min(100, Math.round((100 * paid) / total)) : 0

        return (
          <Card className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-semibold">Кредитна лінія — Активний кредит #{activeLoan.id}</h2>
                <p className="text-xs text-muted">
                  Ставка: {Number(activeLoan.interest_rate)}% · Термін: {activeLoan.term_days} дн.
                </p>
              </div>
              <Badge tone="warning">Активний</Badge>
            </div>

            <dl className="grid gap-3 text-sm sm:grid-cols-3">
              <div>
                <dt className="text-muted">Залишок боргу</dt>
                <dd className="text-lg font-semibold text-danger">{formatMoney(remaining)}</dd>
              </div>
              <div>
                <dt className="text-muted">Щоденне автосписання</dt>
                <dd className="font-medium">{formatMoney(activeLoan.daily_payment)}</dd>
              </div>
              <div>
                <dt className="text-muted">Дедлайн (ігровий день)</dt>
                <dd className="font-medium">День {activeLoan.due_game_day}</dd>
              </div>
            </dl>

            <div>
              <div className="mb-1 flex justify-between text-xs text-muted">
                <span>Прогрес погашення</span>
                <span>{pct}% ({formatMoney(paid)} з {formatMoney(total)})</span>
              </div>
              <ProgressBar value={pct} label="Прогрес погашення кредиту" />
            </div>

            <form onSubmit={(e) => void handleRepaySubmit(e)} className="flex flex-wrap items-end gap-2">
              <div className="min-w-[220px] flex-1">
                <Input
                  label="Сума погашення"
                  type="number"
                  step="0.01"
                  min="0.01"
                  placeholder={remaining.toFixed(2)}
                  value={repayAmount}
                  onChange={(e) => setRepayAmount(e.target.value)}
                  error={repayError}
                />
              </div>
              <Button type="submit" loading={repaying}>Погасити</Button>
              <Button
                type="button"
                variant="ghost"
                disabled={repaying || remaining <= 0}
                onClick={() => void handleCloseFull()}
              >
                Закрити повністю ({formatMoney(remaining)})
              </Button>
            </form>
          </Card>
        )
      })() : (
        <section className="flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Кредитна лінія</h2>
            <span className="text-xs text-muted">
              Рівень компанії: {company.level} · Репутація: {company.reputation} (ставка {rate}%)
            </span>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            {TARIFFS.map((tariff) => {
              const levelOk = company.level >= tariff.requiredLevel
              const totalPayable = tariff.amount * (1 + rate / 100)
              const dailyPayment = totalPayable / tariff.termDays

              return (
                <Card key={tariff.key} className="flex flex-col gap-3">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-semibold">{tariff.title}</h3>
                    <Badge tone={levelOk ? 'success' : 'default'}>
                      Рівень {tariff.requiredLevel}+
                    </Badge>
                  </div>

                  <dl className="grid grid-cols-2 gap-y-1 text-sm">
                    <dt className="text-muted">Сума</dt>
                    <dd className="font-semibold">{formatMoney(tariff.amount)}</dd>
                    <dt className="text-muted">Термін</dt>
                    <dd>{tariff.termDays} дн.</dd>
                    <dt className="text-muted">Ставка</dt>
                    <dd>{rate}%</dd>
                    <dt className="text-muted">Щоденний платіж</dt>
                    <dd>{formatMoney(dailyPayment)}</dd>
                  </dl>

                  <Button
                    className="mt-auto"
                    disabled={!levelOk}
                    loading={takingKey === tariff.key}
                    onClick={() => void handleTakeTariff(tariff)}
                  >
                    {levelOk ? 'Взяти кредит' : `Потрібен ${tariff.requiredLevel} рівень`}
                  </Button>
                </Card>
              )
            })}
          </div>
        </section>
      )}
    </div>
  )
}