import { useCallback, useEffect, useState } from 'react'

const EMPTY = { items: [], total: 0, page: 1, pages: 1, page_size: 25 }

/**
 * Shared fetch/paginate/filter behaviour for the admin list screens.
 *
 * `params` must be a stable value — pass a memoised object or primitives, or
 * the effect will refetch on every render.
 */
export function useAdminList(fetcher, params, deps = []) {
  const [result, setResult] = useState(EMPTY)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [nonce, setNonce] = useState(0)

  const reload = useCallback(() => setNonce((value) => value + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    setLoading(true)
    setError('')

    Promise.resolve(fetcher(params, controller.signal))
      .then((data) => {
        if (!cancelled) setResult(data)
      })
      .catch((fetchError) => {
        if (cancelled || fetchError.name === 'AbortError') return
        setError(fetchError.message)
        setResult(EMPTY)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])

  return { result, loading, error, reload }
}
