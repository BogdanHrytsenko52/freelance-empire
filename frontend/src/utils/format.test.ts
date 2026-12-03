import { describe, expect, it } from 'vitest'
import { contractTerm, describeDeadline } from './format'
import type { Contract } from '../types'

const contract: Contract = {
  id: 1, client: { name: 'Клієнт' }, title: 'Сайт', description: '', budget: '1000.00', difficulty: 1,
  deadline: 10, requirements: '', status: 'available', created_at: '2026-01-01', accepted_at: null, duration_days: 12,
}

describe('contractTerm', () => {
  it('для відкритого контракту показує тривалість і не говорить про прострочення', () => {
    expect(contractTerm(contract, 99)).toBe('12 дн. на виконання')
  })
  it('враховує дні, додані в переговорах', () => {
    expect(contractTerm(contract, 99, 13)).toBe('15 дн. на виконання')
  })
  it('для прийнятого контракту рахує дедлайн від поточного дня', () => {
    expect(contractTerm({ ...contract, status: 'accepted' }, 8)).toBe('залишилось 2 дн.')
    expect(contractTerm({ ...contract, status: 'accepted' }, 12)).toBe('прострочено на 2 дн.')
  })
  it('без тривалості повертається до дедлайну', () => {
    expect(contractTerm({ ...contract, duration_days: undefined }, 5)).toBe(describeDeadline(10, 5))
  })
})
