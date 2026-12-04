import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import EventsPage from './EventsPage'
import * as eventsApi from '../features/events/eventsApi'
import type { GameEvent } from '../types'

vi.mock('../features/events/eventsApi')

const resolved: GameEvent = {
  id: 7, title: 'Злам сервера', description: '', kind: 'negative', status: 'resolved',
  choices: [{ id: 11, text: 'Заплатити' }, { id: 12, text: 'Ігнорувати' }],
  created_at: '2026-01-01', resolved_at: '2026-01-02', chosen_option_id: 12,
}

describe('EventsPage: історія', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.mocked(eventsApi.getActiveEvents).mockResolvedValue([])
  })

  it('показує зроблений вибір за chosen_option_id', async () => {
    vi.mocked(eventsApi.getEventHistory).mockResolvedValue([resolved])
    render(<EventsPage />)
    expect(await screen.findByText('Рішення: Ігнорувати')).toBeInTheDocument()
  })

  it('без вибору (подія прострочена) пише про це', async () => {
    vi.mocked(eventsApi.getEventHistory).mockResolvedValue([{ ...resolved, status: 'expired', chosen_option_id: null }])
    render(<EventsPage />)
    expect(await screen.findByText('Подія завершилась без вибору')).toBeInTheDocument()
  })
})
