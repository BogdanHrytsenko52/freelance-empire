import { useState } from 'react'
import { toApiError } from '../api/client'
import Badge from '../components/Badge'
import Button from '../components/Button'
import { Card, StatCard } from '../components/Card'
import Loading from '../components/Loading'
import { EmptyState, ErrorState, PageHeader } from '../components/PageState'
import Select from '../components/Select'
import { useToast } from '../components/Toast'
import { SPECIALIZATION_LABELS } from '../constants/labels'
import { useAuth } from '../features/auth/AuthContext'
import { getCompetitors, seedCompetitors } from '../features/competitors/competitorsApi'
import { evaluateContractCompetition, getCurrentMarket } from '../features/market/marketApi'
import { useResource } from '../hooks/useResource'
import type { ContractCompetitionResult, Specialization } from '../types'
import { formatMoney } from '../utils/money'

const SPEC_OPTIONS = (Object.entries(SPECIALIZATION_LABELS) as [Specialization, string][]).map(([value, label]) => ({
  value,
  label,
}))

export default function MarketPage() {
  const toast = useToast()
  const { user } = useAuth()
  const isAdmin = user?.role === 'admin' // POST /competitors/seed/ на бекенді лише для адміна
  const [category, setCategory] = useState<Specialization>('fullstack')
  const [simResult, setSimResult] = useState<ContractCompetitionResult | null>(null)
  const [simulating, setSimulating] = useState(false)
  const [seeding, setSeeding] = useState(false)

  const market = useResource(getCurrentMarket, { interval: 30000 })
  const competitors = useResource(() => getCompetitors({ ordering: '-reputation' }), { interval: 30000 })

  const COMPETITION_CATEGORY_MAP: Record<string, string> = {
        frontend: 'web_dev',
        backend: 'web_dev',
        fullstack: 'fullstack',
        designer: 'design',
        qa: 'web_dev',
        web_dev: 'web_dev',
        mobile_dev: 'mobile_dev',
        design: 'design',
        data_ai: 'data_ai',
        devops: 'devops',
        full_stack: 'full_stack',
}

    async function handleSimulate() {
    setSimulating(true)
    try {
        const mappedCategory = COMPETITION_CATEGORY_MAP[category] ?? 'web_dev'
        const res = await evaluateContractCompetition(mappedCategory)
        setSimResult(res)
    } catch (e) {
        toast.error(toApiError(e).message)
    } finally {
        setSimulating(false)
    }
}

  async function handleSeed() {
    setSeeding(true)
    try {
      const res = await seedCompetitors()
      toast.success(`Згенеровано ${res.created_count} NPC-конкурентів`)
      await competitors.reload()
    } catch (e) {
      toast.error(toApiError(e).message)
    } finally {
      setSeeding(false)
    }
  }

  if (market.loading && !market.data) return <Loading />
  if (!market.data) return <ErrorState message={market.error || 'Не вдалося завантажити ринок'} onRetry={() => void market.reload()} />

  const snap = market.data

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Ринок і конкуренти"
        subtitle={`Стан ринку на ігровий день ${snap.game_day}`}
        actions={
          isAdmin && competitors.data && competitors.data.length === 0 ? (
            <Button loading={seeding} onClick={() => void handleSeed()}>
              Згенерувати NPC-конкурентів
            </Button>
          ) : undefined
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatCard label="Фаза ринку" value={snap.condition_display} />
        <StatCard label="Індекс попиту" value={`×${snap.demand_index}`} tone={Number(snap.demand_index) >= 1 ? 'success' : 'danger'} />
        <StatCard label="Активних конкурентів" value={competitors.data?.length ?? '—'} />
      </div>

      <Card>
        <h2 className="mb-3 font-semibold">Попит за спеціалізаціями</h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          {Object.entries(snap.category_demand).map(([spec, mult]) => (
            <div key={spec} className="rounded-lg border border-border bg-elevated p-3">
              <p className="text-xs text-muted">{SPECIALIZATION_LABELS[spec as Specialization] ?? spec}</p>
              <p className="mt-1 text-lg font-semibold">×{mult}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h2 className="mb-3 font-semibold">Оцінка шансів виграти контракт</h2>
        <div className="flex flex-wrap items-end gap-3">
          <Select
            label="Категорія контракту"
            options={SPEC_OPTIONS}
            value={category}
            onChange={(e) => setCategory(e.target.value as Specialization)}
          />
          <Button loading={simulating} onClick={() => void handleSimulate()}>
            Розрахувати конкуренцію
          </Button>
        </div>

        {simResult && (
          <div className="mt-4 rounded-lg border border-border bg-elevated p-4 text-sm">
            <div className="flex flex-wrap items-center gap-4">
              <span>Ваш бал: <strong>{simResult.player_competitiveness}</strong></span>
              <span>Найкращий конкурент: <strong>{simResult.best_rival_competitiveness}</strong></span>
              <Badge tone="primary">Шанс перемоги: {simResult.estimated_win_probability_percent}%</Badge>
            </div>
            {simResult.top_rivals.length > 0 && (
              <div className="mt-3">
                <p className="mb-1 text-xs uppercase text-muted">Топ-5 конкурентів у категорії</p>
                <ul className="divide-y divide-border">
                  {simResult.top_rivals.map((r) => (
                    <li key={r.id} className="flex justify-between py-1">
                      <span>{r.name}</span>
                      <span className="text-muted">{r.score}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Card>

      <Card>
        <h2 className="mb-3 font-semibold">NPC-компанії на ринку</h2>
        {competitors.loading && !competitors.data ? (
          <Loading />
        ) : !competitors.data || competitors.data.length === 0 ? (
          <EmptyState
            title="Конкурентів ще немає"
            text={isAdmin ? 'Натисніть «Згенерувати NPC-конкурентів», щоб заповнити ринок.' : 'Адміністратор ще не згенерував NPC-конкурентів.'}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[580px] text-left text-sm">
              <thead className="text-xs uppercase text-muted">
                <tr>
                  <th className="py-2">Компанія</th>
                  <th>Спеціалізація</th>
                  <th>Рівень</th>
                  <th>Репутація</th>
                  <th>Контракти</th>
                  <th className="text-right">Баланс</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {competitors.data.map((npc) => (
                  <tr key={npc.id}>
                    <td className="py-2 font-medium">{npc.name}</td>
                    <td>{npc.specialization_display}</td>
                    <td>{npc.level}</td>
                    <td>{npc.reputation}/100</td>
                    <td>{npc.completed_contracts}</td>
                    <td className="text-right">{formatMoney(npc.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}