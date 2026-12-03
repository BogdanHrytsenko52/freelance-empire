import type { ContractStatus, EventKind, Level, NotificationType, Specialization, TaskStatus, TransactionType } from '../types'

export const SPECIALIZATION_LABELS: Record<Specialization, string> = {
  frontend: 'Фронтенд',
  backend: 'Бекенд',
  fullstack: 'Фулстек',
  designer: 'Дизайн',
  qa: 'QA',
}
export const LEVEL_LABELS: Record<Level, string> = {
  junior: 'Джуніор',
  middle: 'Мідл',
  senior: 'Сеньйор',
}
export const CONTRACT_STATUS_LABELS: Record<ContractStatus, string> = {
  available: 'Доступний',
  negotiating: 'Переговори',
  accepted: 'Прийнято',
  completed: 'Завершено',
  failed: 'Провалено',
}
export const TASK_STATUS_LABELS: Record<TaskStatus, string> = {
  todo: 'До виконання',
  in_progress: 'У роботі',
  done: 'Виконано',
}

export const EVENT_KIND_LABELS: Record<EventKind, string> = { positive: 'Позитивна', negative: 'Негативна', neutral: 'Нейтральна' }
export const TRANSACTION_TYPE_LABELS: Record<TransactionType, string> = {
  contract_payment: 'Виплата за контракт',
  salary: 'Зарплата',
  operating_expense: 'Операційні витрати',
  penalty: 'Штраф',
  event_reward: 'Винагорода за івент',
  event_cost: 'Витрата через івент',
  loan_disbursement: 'Видача кредиту',
  loan_repayment: 'Погашення кредиту',
  loan_interest: 'Відсотки за кредитом',
}
export const NOTIFICATION_TYPE_LABELS: Record<NotificationType, string> = {
  new_event: 'Новий івент',
  project_completed: 'Проєкт завершено',
  deadline_soon: 'Наближається дедлайн',
  payout: 'Виплата',
  penalty: 'Штраф',
  new_contract: 'Новий контракт',
}

export const PROJECT_STATUS_LABELS: Record<string, string> = {
  in_progress: 'У роботі',
  active: 'У роботі',
  rework: 'На доопрацюванні',
  completed: 'Завершено',
  failed: 'Провалено',
}
export const ROLE_LABELS: Record<string, string> = {
  player: 'Гравець',
  moderator: 'Модератор',
  admin: 'Адміністратор',
}