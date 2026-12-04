import { useCallback, useEffect, useRef, useState } from 'react'
import { toApiError } from '../api/client'

export const GAME_DAY_CHANGED_EVENT = 'game:day-changed'

interface Options {
  interval?: number
  deps?: unknown[]
  refreshOnDayChange?: boolean
}

export function useResource<T>(
  fetcher: () => Promise<T>,
  { interval, deps = [], refreshOnDayChange = true }: Options = {},
) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  const load = useCallback(async (silent: boolean) => {
    if (!silent) setLoading(true)
    try {
      setData(await fetcherRef.current())
      setError('')
    } catch (err) {
      setError(toApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load(false) }, [load, ...deps])

  useEffect(() => {
    const onFocus = () => {
      if (!document.hidden) void load(true)
    }
    const onVisibility = () => {
      if (!document.hidden) void load(true)
    }
    const onDayChanged = () => {
      if (!document.hidden) void load(true)
    }

    window.addEventListener('focus', onFocus)
    document.addEventListener('visibilitychange', onVisibility)
    if (refreshOnDayChange) {
      window.addEventListener(GAME_DAY_CHANGED_EVENT, onDayChanged)
    }

    const id = interval
      ? setInterval(() => {
          if (!document.hidden) void load(true)
        }, interval)
      : null

    return () => {
      if (id) clearInterval(id)
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('visibilitychange', onVisibility)
      if (refreshOnDayChange) {
        window.removeEventListener(GAME_DAY_CHANGED_EVENT, onDayChanged)
      }
    }
  }, [interval, load, refreshOnDayChange])

  const reload = useCallback(() => load(false), [load])
  const refresh = useCallback(() => load(true), [load])
  return { data, error, loading, reload, refresh, setData }
}