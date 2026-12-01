import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import { unwrapList } from '../../api/pagination'
import type { ContractCompetitionResult, MarketSnapshot, Paginated } from '../../types'

export async function getCurrentMarket(): Promise<MarketSnapshot> {
  const { data } = await api.get<MarketSnapshot>(ENDPOINTS.market.current)
  return data
}

export async function getMarketHistory(): Promise<MarketSnapshot[]> {
  const { data } = await api.get<MarketSnapshot[] | Paginated<MarketSnapshot>>(ENDPOINTS.market.history)
  return unwrapList(data)
}

export async function evaluateContractCompetition(contract_category: string, game_day = 1): Promise<ContractCompetitionResult> {
  const { data } = await api.post<ContractCompetitionResult>(ENDPOINTS.market.competition, {
    contract_category,
    game_day,
  })
  return data
}