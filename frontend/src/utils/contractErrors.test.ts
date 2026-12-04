import { describe, expect, it } from 'vitest'
import { describeAcceptError } from './contractErrors'

const axiosErr = (status: number, data: unknown) => ({ isAxiosError: true, message: 'x', response: { status, data } })

describe('describeAcceptError', () => {
  it('показує текст валідації з бекенду для 400', () => {
    expect(describeAcceptError(axiosErr(400, ['Цей контракт уже недоступний для прийняття.']))).toBe(
      'Цей контракт уже недоступний для прийняття.',
    )
  })
  it('пояснює 404', () => {
    expect(describeAcceptError(axiosErr(404, { detail: 'Контракт не знайдено.' }))).toMatch(/уже недоступний/)
  })
  it('замінює англійський 403 DRF на зрозумілий текст', () => {
    expect(describeAcceptError(axiosErr(403, { detail: 'You do not have permission to perform this action.' }))).toMatch(/Немає доступу/)
  })
  it('залишає український 403 від бекенду', () => {
    expect(describeAcceptError(axiosErr(403, { detail: 'Спочатку створіть компанію' }))).toBe('Спочатку створіть компанію')
  })
  it('повідомляє про недоступний сервер', () => {
    expect(describeAcceptError({ isAxiosError: true, message: 'x', response: undefined })).toMatch(/Сервер недоступний/)
  })
})
