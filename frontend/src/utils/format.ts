import type { Contract, Employee, Project, Transaction } from '../types'

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('uk-UA', { day: '2-digit', month: '2-digit', year: 'numeric' })

export function describeDeadline(deadline: number, today?: number): string {
  if (today === undefined) return `до дня ${deadline}`
  const left = deadline - today
  if (left < 0) return `прострочено на ${-left} дн.`
  if (left === 0) return 'сьогодні'
  return `залишилось ${left} дн.`
}

export const difficultyStars = (n: number) => '★'.repeat(n) + '☆'.repeat(Math.max(0, 5 - n))
export function contractTerm(c: Contract, today?: number, proposedDeadline?: number): string {
  const open = c.status === 'available' || c.status === 'negotiating'
  if (open) {
    // Поки контракт на біржі, бек віддає в `deadline` кількість днів на виконання (абсолютним днем він стає після прийняття).
    const base = c.duration_days ?? c.deadline
    const extra = proposedDeadline !== undefined ? proposedDeadline - c.deadline : 0
    return `${base + extra} дн. на виконання`
  }
  // Завершений або провалений контракт: залишок часу не має сенсу, показуємо лише день дедлайну.
  if (c.status === 'completed' || c.status === 'failed') return `день ${c.deadline}`
  return describeDeadline(proposedDeadline ?? c.deadline, today)
}

/** Число з рівно 2 знаками після коми (прогрес, якість). Для порожніх/некоректних значень — «—». */
export function formatFixed2(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—'
  const n = Number(value)
  return Number.isFinite(n) ? n.toFixed(2) : '—'
}

/** Активний проєкт = ProjectStatus.ACTIVE або REWORK на беку (так само рахує ліміт активних проєктів). */
export const isActiveProject = (p: Pick<Project, 'status'>) => p.status === 'active' || p.status === 'rework'

// Бекенд пише в опис зарплати «Daily salary: employee #<id>». Підставляємо ім'я працівника зі списку;
// якщо його вже звільнено й у списку немає, лишаємо зрозумілий запасний варіант.
const SALARY_DESCRIPTION = /^Daily salary:\s*employee\s*#(\d+)$/i

export function describeTransaction(
  t: Pick<Transaction, 'description'>,
  employees: Pick<Employee, 'id' | 'name'>[],
): string {
  const match = SALARY_DESCRIPTION.exec(t.description.trim())
  if (!match) return t.description
  const name = employees.find((e) => e.id === Number(match[1]))?.name
  return name ? `Зарплата: ${name}` : `Зарплата: працівник #${match[1]}`
}
