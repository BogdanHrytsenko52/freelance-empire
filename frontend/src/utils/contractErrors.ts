import { toApiError } from '../api/client'

// Зрозумілі повідомлення при прийнятті контракту. Текст бекенду (напр. про рівень чи ліміт проєктів)
// показуємо як є, а технічні статуси замінюємо поясненнями.
export function describeAcceptError(error: unknown): string {
  const err = toApiError(error)
  switch (err.status) {
    case 404:
      return 'Цей контракт уже недоступний: його могли прийняти або прибрати з біржі. Список оновлено.'
    case 401:
      return 'Сесія завершилась. Увійдіть знову й повторіть спробу.'
    case 403:
      return err.message && err.message !== 'Forbidden' && !/permission/i.test(err.message)
        ? err.message
        : 'Немає доступу до цієї дії. Перевірте, що компанію створено.'
    case 400:
    case 409:
      return err.message || 'Не вдалося прийняти контракт. Перевірте умови й спробуйте ще раз.'
    default:
      return err.message || 'Не вдалося прийняти контракт. Спробуйте пізніше.'
  }
}
