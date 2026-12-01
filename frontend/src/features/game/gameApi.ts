import { api } from '../../api/client'
import { ENDPOINTS } from '../../api/endpoints'
import type { GameState } from '../../types'

const DEFAULT_GAME_STATE: GameState = { game_day: 1 }
let isMissing = false

export async function getGameState(): Promise<GameState> {
  if (isMissing) return DEFAULT_GAME_STATE

  try {
    const { data } = await api.get<GameState>(ENDPOINTS.game.state)
    return {
      game_day: typeof data?.game_day === 'number' ? data.game_day : DEFAULT_GAME_STATE.game_day,
    }
  } catch (err: any) {
    if (err?.response?.status === 404) {
      isMissing = true
      return DEFAULT_GAME_STATE
    }
    throw err
  }
}