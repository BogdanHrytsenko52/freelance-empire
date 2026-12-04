import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import MarketPage from './MarketPage'
import * as competitorsApi from '../features/competitors/competitorsApi'
import * as marketApi from '../features/market/marketApi'
import * as auth from '../features/auth/AuthContext'
import type { Role } from '../types'

vi.mock('../features/competitors/competitorsApi')
vi.mock('../features/market/marketApi')
vi.mock('../features/auth/AuthContext')
vi.mock('../components/Toast', () => ({ useToast: () => ({ success: vi.fn(), error: vi.fn() }) }))

function asRole(role: Role) {
  vi.mocked(auth.useAuth).mockReturnValue({
    isAuthenticated: true, login: vi.fn(), logout: vi.fn(),
    user: { id: 1, username: 'u', email: 'u@e.com', role, date_joined: '', is_active: true },
  })
}

describe('MarketPage: генерація конкурентів', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.mocked(marketApi.getCurrentMarket).mockResolvedValue({
      id: 1, game_day: 3, condition: 'stable', condition_display: 'Стабільний', demand_index: '1.00', category_demand: {}, created_at: '',
    })
    vi.mocked(competitorsApi.getCompetitors).mockResolvedValue([])
  })

  it('адмін бачить кнопку', async () => {
    asRole('admin')
    render(<MarketPage />)
    expect(await screen.findByRole('button', { name: 'Згенерувати NPC-конкурентів' })).toBeInTheDocument()
  })

  it('звичайний гравець кнопки не бачить', async () => {
    asRole('player')
    render(<MarketPage />)
    expect(await screen.findByText('Адміністратор ще не згенерував NPC-конкурентів.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Згенерувати NPC-конкурентів' })).not.toBeInTheDocument()
  })
})
