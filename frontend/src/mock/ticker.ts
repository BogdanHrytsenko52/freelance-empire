import { getDB, save } from './db'
import { tick } from './engine'

let started = false

export function startMockTicker(intervalMs = 10000) {
  if (started) return
  started = true
  setInterval(() => {
    tick(getDB())
    save()
  }, intervalMs)
}
