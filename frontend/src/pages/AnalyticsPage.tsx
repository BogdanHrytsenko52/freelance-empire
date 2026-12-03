import { useState } from 'react'
import Badge from '../components/Badge'
import { Card, StatCard } from '../components/Card'
import Loading from '../components/Loading'
import { ErrorState, PageHeader } from '../components/PageState'
import Select from '../components/Select'
import { getCompanyAnalytics } from '../features/analytics/analyticsApi'
import { useResource } from '../hooks/useResource'
import type { StabilityRating } from '../types'
import { formatMoney } from '../utils/money'

const FORECAST_OPTIONS = [
  { value: '7', label: '7 днів' },
  { value: '14', label: '14 днів' },
  { value: '30', label: '30 днів' },
]

const STABILITY_META: Record<StabilityRating, { label: string; tone: 'success' | 'warning' | 'danger' }> = {
  stable: { label: 'Стабільна', tone: 'success' },
  moderate: { label: 'Помірний ризик', tone: 'warning' },
  critical: { label: 'Критична', tone: 'danger' },
}

export default function AnalyticsPage() {
  const [days, setDays] = useState(7)
  const { data, error, loading, reload } = useResource(() => getCompanyAnalytics(days), {
    interval: 30000,
    deps: [days],
  })

  if (loading && !data) return <Loading />
  if (!data) return <ErrorState message={error || 'Не вдалося завантажити аналітику'} onRetry={() => void reload()} />

  const { financial_summary, forecast, stability, competitor_benchmark } = data
  const st = STABILITY_META[stability.rating]

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Аналітика та прогноз"
        subtitle="Оцінка стабільності компанії та бенчмарк проти NPC-ринку"
        actions={
          <Select
            label="Горизонт прогнозу"
            options={FORECAST_OPTIONS}
            value={String(days)}
            onChange={(e) => setDays(Number(e.target.value))}
          />
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Чистий прибуток" value={formatMoney(financial_summary.net_profit)} tone={Number(financial_summary.net_profit) >= 0 ? 'success' : 'danger'} />
        <StatCard label="Маржинальність" value={`${financial_summary.profit_margin_percent}%`} />
        <StatCard label="Загальний борг" value={formatMoney(financial_summary.total_debt)} tone={Number(financial_summary.total_debt) > 0 ? 'danger' : 'default'} />
        <StatCard label="Прогноз балансу" value={formatMoney(forecast.projected_end_balance)} hint={`Через ${forecast.forecast_days} дн.`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Фінансова стабільність</h2>
            <Badge tone={st.tone}>{st.label}</Badge>
          </div>
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">Кредитний скоринг</dt>
            <dd className="font-medium">{stability.credit_score} / 100</dd>
            <dt className="text-muted">Борг до балансу</dt>
            <dd className="font-medium">{stability.debt_to_balance_ratio}</dd>
            <dt className="text-muted">Очікуваний прибуток/день</dt>
            <dd className="font-medium">{formatMoney(forecast.projected_daily_profit)}</dd>
            <dt className="text-muted">Очікуваний прибуток за період</dt>
            <dd className="font-medium">{formatMoney(forecast.projected_total_profit)}</dd>
          </dl>
        </Card>

        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Порівняння з конкурентами</h2>
            <Badge tone="primary">Місце на ринку: #{competitor_benchmark.market_rank_by_reputation}</Badge>
          </div>
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-muted">Ваш баланс / середній NPC</dt>
            <dd className="font-medium">
              {formatMoney(competitor_benchmark.player_balance)} / {formatMoney(competitor_benchmark.npc_avg_balance)}
            </dd>
            <dt className="text-muted">Ваша репутація / середня NPC</dt>
            <dd className="font-medium">
              {competitor_benchmark.player_reputation} / {competitor_benchmark.npc_avg_reputation}
            </dd>
            <dt className="text-muted">Ваші контракти / середні NPC</dt>
            <dd className="font-medium">
              {competitor_benchmark.player_completed_contracts} / {competitor_benchmark.npc_avg_completed_contracts}
            </dd>
          </dl>
        </Card>
      </div>
    </div>
  )
}