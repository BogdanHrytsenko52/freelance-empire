import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import type { GameState } from '../../types'

const DEFAULT_GAME_STATE: GameState = { game_day: 1 }

export async function getGameState(): Promise<GameState> {

  try {
    const { data } = await api.get<GameState>(ENDPOINTS.game.state)
    return {
      game_day: typeof data?.game_day === 'number' ? data.game_day : DEFAULT_GAME_STATE.game_day,
      company_game_day: data.company_game_day,
      last_processed_day: data.last_processed_day,
      next_tick_at: data.next_tick_at,
    }
  } catch (err: any) {
    if (err?.response?.status === 404) {
      return DEFAULT_GAME_STATE
    }
    throw err
  }
}
