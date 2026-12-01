import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import type { CompanyAnalytics } from '../../types'

export async function getCompanyAnalytics(forecast_days = 7): Promise<CompanyAnalytics> {
  const { data } = await api.get<CompanyAnalytics>(ENDPOINTS.analytics.company, {
    params: { forecast_days },
  })
  return data
}