import { beforeEach, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { getGameState } from './gameApi'

vi.mock('../../api/client', () => ({ api: { get: vi.fn() } }))

beforeEach(() => vi.clearAllMocks())

it('preserves personal day separately from global deadline time', async () => {
  vi.mocked(api.get).mockResolvedValue({ data: { game_day: 36, company_game_day: 1, last_processed_day: 35 } })
  expect(await getGameState()).toEqual({ game_day: 36, company_game_day: 1, last_processed_day: 35 })
  vi.mocked(api.get).mockResolvedValue({ data: { game_day: 37, company_game_day: 2 } })
  expect((await getGameState()).company_game_day).toBe(2)
})

it('retries game state after a previous missing endpoint', async () => {
  vi.mocked(api.get).mockRejectedValueOnce({ response: { status: 404 } })
  await getGameState()
  vi.mocked(api.get).mockResolvedValue({ data: { game_day: 36, company_game_day: 1 } })
  expect((await getGameState()).company_game_day).toBe(1)
})
