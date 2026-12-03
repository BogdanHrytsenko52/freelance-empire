import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import { unwrapList } from '../../api/pagination'
import type { CompetitorCompany, Paginated } from '../../types'

export async function getCompetitors(params?: { specialization?: string; ordering?: string }): Promise<CompetitorCompany[]> {
  const { data } = await api.get<CompetitorCompany[] | Paginated<CompetitorCompany>>(ENDPOINTS.competitors.list, { params })
  return unwrapList(data)
}

export async function seedCompetitors(): Promise<{ created_count: number }> {
  const { data } = await api.post<{ created_count: number }>(ENDPOINTS.competitors.seed)
  return data
}