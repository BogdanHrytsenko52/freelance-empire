import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ProjectsPage from './ProjectsPage'
import * as projectsApi from '../features/projects/projectsApi'
import * as gameApi from '../features/game/gameApi'
import type { Contract, Project } from '../types'

vi.mock('../features/projects/projectsApi')
vi.mock('../features/game/gameApi')

const contract: Contract = {
  id: 1, client: { name: 'Клієнт' }, title: 'Сайт', description: '', budget: '1000.00', difficulty: 1,
  deadline: 10, requirements: '', status: 'accepted', created_at: '2026-01-01', accepted_at: null,
}
const project = (over: Partial<Project>): Project => ({
  id: 1, contract, status: 'active', progress: '45.6789', quality: '88.4567', deadline: 10, tasks: [], ...over,
})

describe('ProjectsPage', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.mocked(gameApi.getGameState).mockResolvedValue({ game_day: 8 })
  })

  it('округлює прогрес і якість до 2 знаків', async () => {
    vi.mocked(projectsApi.getProjects).mockResolvedValue([project({})])
    render(<MemoryRouter><ProjectsPage /></MemoryRouter>)
    expect(await screen.findByText('45.68%')).toBeInTheDocument()
    expect(screen.getByText('88.46/100')).toBeInTheDocument()
  })

  it('для активного проєкту показує залишок часу, для завершеного — ні', async () => {
    vi.mocked(projectsApi.getProjects).mockResolvedValue([
      project({ id: 1, status: 'active' }),
      project({ id: 2, status: 'completed', contract: { ...contract, id: 2, title: 'Готовий сайт' } }),
    ])
    render(<MemoryRouter><ProjectsPage /></MemoryRouter>)
    expect(await screen.findByText('залишилось 2 дн.')).toBeInTheDocument()
    expect(screen.getAllByText(/залишилось|прострочено/)).toHaveLength(1)
    expect(screen.getByText('день 10')).toBeInTheDocument()
  })

  it('проєкт на доопрацюванні рахується активним', async () => {
    vi.mocked(projectsApi.getProjects).mockResolvedValue([project({ status: 'rework' })])
    render(<MemoryRouter><ProjectsPage /></MemoryRouter>)
    expect(await screen.findByText('Активні (1)')).toBeInTheDocument()
  })
})
