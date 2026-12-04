import { describe, expect, it } from 'vitest'
import { contractTerm, describeDeadline, formatFixed2, isActiveProject, describeTransaction } from './format'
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
  it('для завершеного й проваленого контракту не показує залишок часу', () => {
    expect(contractTerm({ ...contract, status: 'completed', duration_days: undefined }, 11)).toBe('день 10')
    expect(contractTerm({ ...contract, status: 'failed', duration_days: undefined }, 99)).toBe('день 10')
  })
  it('відкритий контракт без duration_days: deadline — це тривалість', () => {
    expect(contractTerm({ ...contract, duration_days: undefined }, 99)).toBe('10 дн. на виконання')
    expect(contractTerm({ ...contract, duration_days: undefined }, 99, 13)).toBe('13 дн. на виконання')
  })
  it('прийнятий контракт без duration_days рахує дедлайн від поточного дня', () => {
    expect(contractTerm({ ...contract, status: 'accepted', duration_days: undefined }, 5)).toBe(describeDeadline(10, 5))
  })
})

describe('formatFixed2', () => {
  it('округлює до 2 знаків', () => {
    expect(formatFixed2('87.456')).toBe('87.46')
    expect(formatFixed2(12)).toBe('12.00')
    expect(formatFixed2('33.3333')).toBe('33.33')
  })
  it('повертає тире для порожніх значень', () => {
    expect(formatFixed2(null)).toBe('—')
    expect(formatFixed2(undefined)).toBe('—')
    expect(formatFixed2('abc')).toBe('—')
  })
})

describe('isActiveProject', () => {
  it('рахує active і rework, але не завершені', () => {
    expect(isActiveProject({ status: 'active' })).toBe(true)
    expect(isActiveProject({ status: 'rework' })).toBe(true)
    expect(isActiveProject({ status: 'completed' })).toBe(false)
  })
})

describe('describeTransaction', () => {
  const employees = [{ id: 1, name: 'Олена Коваль' }, { id: 2, name: 'Іван Шевченко' }]
  it('підставляє ім\'я працівника в опис зарплати', () => {
    expect(describeTransaction({ description: 'Daily salary: employee #2' }, employees)).toBe('Зарплата: Іван Шевченко')
  })
  it('для невідомого (звільненого) працівника лишає номер українською', () => {
    expect(describeTransaction({ description: 'Daily salary: employee #9' }, employees)).toBe('Зарплата: працівник #9')
  })
  it('інші описи не змінює', () => {
    expect(describeTransaction({ description: 'Оплата за контракт «Сайт»' }, employees)).toBe('Оплата за контракт «Сайт»')
  })
})
