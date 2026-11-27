import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import Alert from '../components/Alert'
import Button from '../components/Button'
import EscrowFilters from '../components/escrow/EscrowFilters'
import EscrowRow from '../components/escrow/EscrowRow'
import Pagination from '../components/escrow/Pagination'
import { api } from '../api/client'
import { TABS } from '../config/escrow'
import { useAuth } from '../context/AuthContext'
import { trust } from '../config/site'

const PAGE_SIZE = 10
const SEARCH_DEBOUNCE_MS = 350

const EMPTY_RESULT = { items: [], total: 0, page: 1, pages: 1, page_size: PAGE_SIZE }

export default function Dashboard() {
  const { user } = useAuth()

  // The URL is the source of truth, so a filtered view can be shared or
  // survive a refresh.
  const [searchParams, setSearchParams] = useSearchParams()
  const tab = searchParams.get('tab') || 'all'
  const page = Number(searchParams.get('page')) || 1

  const filters = {
    q: searchParams.get('q') || '',
    status: searchParams.get('status') || '',
    currency: searchParams.get('currency') || '',
  }

  const [result, setResult] = useState(EMPTY_RESULT)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Typing in the search box updates instantly; the request waits.
  const [searchDraft, setSearchDraft] = useState(filters.q)
  const isFirstRender = useRef(true)

  const updateParams = useCallback(
    (changes, { resetPage = true } = {}) => {
      const next = new URLSearchParams(searchParams)
      for (const [key, value] of Object.entries(changes)) {
        if (value) next.set(key, value)
        else next.delete(key)
      }
      if (resetPage) next.delete('page')
      setSearchParams(next, { replace: true })
    },
    [searchParams, setSearchParams]
  )

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false
      return undefined
    }
    const timer = setTimeout(() => {
      if (searchDraft !== filters.q) updateParams({ q: searchDraft })
    }, SEARCH_DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [searchDraft, filters.q, updateParams])

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    setLoading(true)
    setError('')

    api
      .listEscrows(
        { tab, page, page_size: PAGE_SIZE, ...filters },
        controller.signal
      )
      .then((data) => {
        if (!cancelled) setResult(data)
      })
      .catch((loadError) => {
        if (cancelled || loadError.name === 'AbortError') return
        setError(loadError.message)
        setResult(EMPTY_RESULT)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, page, filters.q, filters.status, filters.currency])

  function resetFilters() {
    setSearchDraft('')
    setSearchParams(tab === 'all' ? {} : { tab }, { replace: true })
  }

  const hasFilters = Boolean(filters.q || filters.status || filters.currency)

  return (
    <div className="section">
      <div className="wrap">
        <div className="dashboard-head">
          <div>
            <h1>My Escrows</h1>
            <p className="muted">
              Signed in as {user?.username}
            </p>
          </div>
          <Button to="/escrows/new">Create Escrow</Button>
        </div>

        <div className="tabs" role="tablist">
          {TABS.map((option) => (
            <button
              key={option.value}
              type="button"
              role="tab"
              aria-selected={tab === option.value}
              className={`tab${tab === option.value ? ' is-active' : ''}`}
              onClick={() => updateParams({ tab: option.value === 'all' ? '' : option.value })}
            >
              {option.label}
            </button>
          ))}
        </div>

        <EscrowFilters
          filters={{ ...filters, q: searchDraft }}
          onChange={(next) => {
            setSearchDraft(next.q)
            updateParams({ status: next.status, currency: next.currency })
          }}
          onReset={resetFilters}
          resultCount={result.total}
        />

        <Alert variant="error">{error}</Alert>

        <div className="escrow-list">
          {loading && <div className="empty-state">Loading escrows&hellip;</div>}

          {!loading && result.items.length === 0 && (
            <div className="empty-state">
              {hasFilters || tab !== 'all' ? (
                <>
                  <p>No escrows match this view.</p>
                  <button type="button" className="link-btn" onClick={resetFilters}>
                    Clear filters
                  </button>
                </>
              ) : (
                <>
                  <p>You have no escrows yet.</p>
                  <p className="small">
                    Create one, then send the invitation link to the other party.
                  </p>
                  <Link to="/escrows/new" className="btn">
                    Create your first escrow
                  </Link>
                </>
              )}
            </div>
          )}

          {!loading &&
            result.items.map((escrow) => <EscrowRow key={escrow.id} escrow={escrow} />)}
        </div>

        <Pagination
          page={result.page}
          pages={result.pages}
          total={result.total}
          pageSize={result.page_size}
          onChange={(next) => updateParams({ page: String(next) }, { resetPage: false })}
        />
      </div>
    </div>
  )
}
