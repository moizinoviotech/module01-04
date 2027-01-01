import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Header from './components/Header'
import Sidebar from './components/Sidebar'
import { moduleSidebars } from './data'
import './module01.css'

const NAV = [
  ['explorer', 'Keywords Explorer'],
  ['rank', 'Rank Tracker'],
  ['gsc', 'GSC Insights'],
  ['analytics', 'Web Analytics'],
  ['pkd', 'Personal Keyword Difficulty'],
  ['cannibal', 'Cannibalization Report'],
  ['map', 'Map Rank Tracker'],
  ['strategy', 'Keyword Strategy Builder'],
  ['ai', 'AI Search Visibility'],
]

const MODULES = {
  m1: {
    name: 'Keyword Research',
    eyebrow: 'Module 01',
    description: 'Explore keywords, track rankings, and measure search performance.',
    defaultView: 'explorer',
    views: NAV,
  },
  m2: {
    name: 'Backlinks',
    eyebrow: 'Module 02',
    description: 'Review backlink strength, risks, prospects, and link-building reports.',
    defaultView: 'dr-ur',
    views: [
      ['dr-ur', 'DR & UR'],
      ['unlinked', 'Unlinked Mentions & Prospects'],
      ['backlink-gap', 'Backlink Intelligence & Content Gap'],
      ['authority', 'Authority Score & Network Graph'],
      ['risk-outreach', 'Backlink Risk & Outreach'],
      ['link-reports', 'Backlink & Link Building Reports'],
    ],
  },
  m3: {
    name: 'Technical Audit',
    eyebrow: 'Module 03',
    description: 'Audit crawlability, technical health, bot activity, and indexing actions.',
    defaultView: 'site-audit',
    views: [
      ['crawler-source', 'Public Crawler & Data Source'],
      ['crawlers-sources', 'Crawlers & Data Sources'],
      ['site-audit', 'Site Audit'],
      ['technical-audit', 'Technical SEO Site Audit'],
      ['seo-toolbar', 'SEO Toolbar & Free Checkers'],
      ['bot-analytics', 'Bot Analytics & Spoofed Bots'],
      ['sensor-seoquake', 'Sensor & SEOquake'],
      ['indexnow', 'IndexNow'],
      ['seo-patches', 'SEO Patches'],
      ['ai-page-scan', 'Public AI Page Scan'],
    ],
  },
}

function sessionId() {
  let value = localStorage.getItem('kr_session')
  if (!value) {
    value = `s-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    localStorage.setItem('kr_session', value)
  }
  return value
}

const inflightGets = new Map()

async function apiRequest(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) }
  const response = await fetch(path, { ...options, headers })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = data.detail
    const message = typeof detail === 'string'
      ? detail
      : Array.isArray(detail)
        ? detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
        : `Request failed (${response.status})`
    throw new Error(message)
  }
  return data
}

async function api(path, options = {}) {
  const method = String(options.method || 'GET').toUpperCase()
  if (method !== 'GET') return apiRequest(path, options)
  const pending = inflightGets.get(path)
  if (pending) return pending
  const request = apiRequest(path, options).finally(() => inflightGets.delete(path))
  inflightGets.set(path, request)
  return request
}

function useDebouncedValue(value, delay = 300) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

function Status({ loading, error, empty, children }) {
  if (loading) return <p className="kr-muted">Loading…</p>
  if (error) return <p className="kr-error">{error}</p>
  if (empty) return <p className="kr-muted">{empty}</p>
  return children
}

function tavilyPerfLine(block) {
  const perf = block?.performance || block?.compare || block?.tavily?.compare || block
  if (!perf || (perf.crawler_ms == null && perf.tavily_ms == null)) return ''
  const parts = []
  if (perf.crawler_ms != null) parts.push(`local ${perf.crawler_ms} ms`)
  if (perf.tavily_ms != null) parts.push(`Tavily ${perf.tavily_ms} ms`)
  if (perf.faster === 'tavily') parts.push('Tavily faster')
  if (perf.faster === 'crawler') parts.push('local crawler faster')
  return parts.join(' · ')
}

function Metric({ label, value }) {
  const missing = value === null || value === undefined || value === 'unavailable' || value === 'unavailable%'
  return (
    <div className="kr-metric">
      <span>{label}</span>
      <strong className={missing ? 'is-unavailable' : ''}>{missing ? 'unavailable' : value}</strong>
    </div>
  )
}

const MODULE_03_VIEW_ALIASES = {
  bots: 'bot-analytics',
  patches: 'seo-patches',
  toolbar: 'seo-toolbar',
}

function parseLocation() {
  const raw = window.location.hash.replace('#', '')
  const next = MODULE_03_VIEW_ALIASES[raw] || raw
  if (MODULES.m3.views.some(([id]) => id === next)) return { moduleId: 'm3', view: next }
  if (MODULES.m2.views.some(([id]) => id === next)) return { moduleId: 'm2', view: next }
  if (MODULES.m1.views.some(([id]) => id === next)) return { moduleId: 'm1', view: next }
  return { moduleId: 'm1', view: 'explorer' }
}

function ModulePlaceholder({ title, items }) {
  return (
    <section className="kr-card">
      <h2>{title}</h2>
      <p className="kr-muted">This module page is added. It will be connected next.</p>
      <ul className="kr-list">
        {items.map((item) => <li key={item}>{item}</li>)}
      </ul>
    </section>
  )
}

export default function App() {
  const [moduleId, setModuleId] = useState(() => parseLocation().moduleId)
  const moduleDef = MODULES[moduleId]
  const [view, setView] = useState(() => parseLocation().view)
  const [seen, setSeen] = useState(() => new Set([parseLocation().view]))
  const [integrations, setIntegrations] = useState(null)
  const [error, setError] = useState('')

  const loadIntegrations = useCallback(() => {
    api('/api/module-01/integrations').then(setIntegrations).catch((err) => setError(err.message))
  }, [])

  useEffect(() => {
    loadIntegrations()
    window.addEventListener('focus', loadIntegrations)
    return () => window.removeEventListener('focus', loadIntegrations)
  }, [loadIntegrations])

  useEffect(() => {
    if (moduleId === 'm1') loadIntegrations()
  }, [view, moduleId, loadIntegrations])

  useEffect(() => {
    const label = moduleDef.views.find(([id]) => id === view)?.[1] || moduleDef.name
    document.title = `${label} - ${moduleDef.name}`
  }, [view, moduleDef])

  useEffect(() => {
    const onHash = () => {
      const next = parseLocation()
      setModuleId(next.moduleId)
      setView(next.view)
      setSeen((current) => new Set(current).add(next.view))
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const selectView = useCallback((id) => {
    setView(id)
    setSeen((current) => {
      if (current.has(id)) return current
      const next = new Set(current)
      next.add(id)
      return next
    })
    if (window.location.hash.replace('#', '') !== id) window.location.hash = id
  }, [])

  const selectModule = useCallback((nextModule) => {
    const next = MODULES[nextModule]
    if (!next) return
    setModuleId(nextModule)
    setView(next.defaultView)
    setSeen(new Set([next.defaultView]))
    setError('')
    if (window.location.hash.replace('#', '') !== next.defaultView) {
      window.location.hash = next.defaultView
    }
  }, [])

  const activeViews = moduleDef.views
  const ActiveComponent = VIEW_COMPONENTS[view] || (() => null)

  return (
    <div className="app">
      <Header activeModule={moduleId} onModuleChange={selectModule} />
      <div className="shell">
        <Sidebar sections={moduleSidebars[moduleId]} activeView={view} onSelect={selectView} />
        <main className="kr-main">
          <div className="kr-page-head">
            <div>
              <p className="kr-eyebrow">{moduleDef.eyebrow}</p>
              <h1 className="kr-page-title">{moduleDef.name}</h1>
              <p className="kr-muted">{moduleDef.description}</p>
            </div>
          </div>
          {moduleId === 'm1' && (
            <div className="kr-card">
              {error && <p className="kr-error">{error}</p>}
              {integrations && (
                <p className="kr-muted">
                  External sources: GSC {integrations.providers.google_search_console.status}, GA {integrations.providers.google_analytics.status}, SERP {integrations.providers.serp_rankings.status}, Maps {integrations.providers.google_maps_rankings.status}, Keyword Planner {integrations.providers.google_keyword_planner.status}, DataForSEO {integrations.providers.dataforseo_keyword_volume?.status || 'disconnected'}, AI {integrations.providers.ai_search_monitoring.status}, Tavily {integrations.providers.tavily_web_search?.status || 'disconnected'}. Unavailable metrics stay empty. Tavily is a temporary crawl/search experiment, not Google ranks.
                </p>
              )}
            </div>
          )}
          {activeViews.map(([id]) => {
            if (!seen.has(id)) return null
            const View = VIEW_COMPONENTS[id] || (() => null)
            return (
              <div key={id} hidden={view !== id}>
                <View integrations={integrations} />
              </div>
            )
          })}
        </main>
      </div>
    </div>
  )
}

function parseOptionalNumber(value) {
  if (value === '' || value == null) return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

function rangeError(minValue, maxValue, label) {
  const minimum = parseOptionalNumber(minValue)
  const maximum = parseOptionalNumber(maxValue)
  if (minimum != null && maximum != null && minimum > maximum) {
    return `Minimum ${label} cannot be greater than maximum ${label}`
  }
  return ''
}

function metricValue(row, field) {
  if (row[field] != null) return row[field]
  if (row.metrics && row.metrics[field] != null) return row.metrics[field]
  return null
}

function numericMatch(value, minimum, maximum, treatNullAsZero) {
  if (minimum == null && maximum == null) return true
  if (value == null) {
    if (!treatNullAsZero) return false
    value = 0
  }
  const number = Number(value)
  if (minimum != null && number < minimum) return false
  if (maximum != null && number > maximum) return false
  return true
}

const KEYWORD_IDEA_TABS = [
  ['matching', 'Matching terms'],
  ['questions', 'Questions'],
  ['also_rank', 'Also rank for'],
  ['people_also_talk', 'People also talk about'],
]

function csvCell(value) {
  const text = value == null ? '' : String(value)
  if (/[",\n]/.test(text)) return `"${text.replaceAll('"', '""')}"`
  return text
}

function filterAndSortRows(rows, filters) {
  const filtered = (rows || []).filter((row) => {
    if (filters.intent && row.intent !== filters.intent) return false
    if (filters.market && row.market && row.market !== filters.market) return false
    if (!numericMatch(metricValue(row, 'difficulty'), filters.minKd, filters.maxKd, false)) return false
    if (!numericMatch(metricValue(row, 'search_volume'), filters.minVolume, filters.maxVolume, filters.treatNullAsZero)) return false
    if (!numericMatch(metricValue(row, 'cpc'), filters.minCpc, filters.maxCpc, filters.treatNullAsZero)) return false
    return true
  })
  const sort = filters.sort || 'keyword'
  const reverse = sort.startsWith('-')
  const field = reverse ? sort.slice(1) : sort
  const keyMap = {
    keyword: 'normalized_keyword',
    difficulty: 'difficulty',
    volume: 'search_volume',
    search_volume: 'search_volume',
    cpc: 'cpc',
    relevance: 'relevance_score',
  }
  const key = keyMap[field] || 'normalized_keyword'
  const numeric = ['difficulty', 'search_volume', 'cpc', 'relevance_score'].includes(key)
  const present = filtered.filter((row) => row[key] != null)
  const missing = filtered.filter((row) => row[key] == null)
  present.sort((left, right) => {
    if (numeric) {
      const delta = Number(left[key]) - Number(right[key])
      return reverse ? -delta : delta
    }
    const delta = String(left[key] || left.keyword || '').localeCompare(String(right[key] || right.keyword || ''))
    return reverse ? -delta : delta
  })
  return present.concat(missing)
}

const Explorer = memo(function Explorer({ integrations }) {
  const plannerConnected = integrations?.providers?.google_keyword_planner?.status === 'connected'
  const dataforseoConnected = integrations?.providers?.dataforseo_keyword_volume?.status === 'connected'
  const volumeConnected = plannerConnected || dataforseoConnected
  const [domain, setDomain] = useState('')
  const [seed, setSeed] = useState('')
  const [market, setMarket] = useState('US')
  const [intent, setIntent] = useState('')
  const [minKd, setMinKd] = useState('')
  const [maxKd, setMaxKd] = useState('')
  const [minVolume, setMinVolume] = useState('')
  const [maxVolume, setMaxVolume] = useState('')
  const [minCpc, setMinCpc] = useState('')
  const [maxCpc, setMaxCpc] = useState('')
  const [device, setDevice] = useState('')
  const [treatNullAsZero, setTreatNullAsZero] = useState(false)
  const [rows, setRows] = useState([])
  const [discoveryRows, setDiscoveryRows] = useState([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [resultMode, setResultMode] = useState('idle')
  const [magicMode, setMagicMode] = useState('matching')
  const [sort, setSort] = useState('keyword')
  const [overview, setOverview] = useState(null)
  const [message, setMessage] = useState('')
  const [diagnostics, setDiagnostics] = useState(null)
  const [discoveryBuckets, setDiscoveryBuckets] = useState(null)
  const [bucket, setBucket] = useState('all')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const requestId = useRef(0)
  const pageSize = 50
  const debouncedSeed = useDebouncedValue(seed)
  const debouncedMinKd = useDebouncedValue(minKd)
  const debouncedMaxKd = useDebouncedValue(maxKd)
  const debouncedMinVolume = useDebouncedValue(minVolume)
  const debouncedMaxVolume = useDebouncedValue(maxVolume)
  const debouncedMinCpc = useDebouncedValue(minCpc)
  const debouncedMaxCpc = useDebouncedValue(maxCpc)

  const explorerParams = useCallback((nextOffset = offset) => {
    const params = new URLSearchParams({ market, language: 'en', limit: String(pageSize), offset: String(nextOffset), sort })
    if (intent) params.set('intent', intent)
    if (debouncedMinKd) params.set('min_difficulty', debouncedMinKd)
    if (debouncedMaxKd) params.set('max_difficulty', debouncedMaxKd)
    if (debouncedMinVolume) params.set('min_volume', debouncedMinVolume)
    if (debouncedMaxVolume) params.set('max_volume', debouncedMaxVolume)
    if (debouncedMinCpc) params.set('min_cpc', debouncedMinCpc)
    if (debouncedMaxCpc) params.set('max_cpc', debouncedMaxCpc)
    if (device) params.set('device', device)
    if (treatNullAsZero) params.set('treat_null_as_zero', 'true')
    return params
  }, [market, offset, intent, debouncedMinKd, debouncedMaxKd, debouncedMinVolume, debouncedMaxVolume, debouncedMinCpc, debouncedMaxCpc, device, treatNullAsZero, sort])

  const currentFilters = useCallback(() => ({
    intent,
    market,
    minKd: parseOptionalNumber(debouncedMinKd),
    maxKd: parseOptionalNumber(debouncedMaxKd),
    minVolume: parseOptionalNumber(debouncedMinVolume),
    maxVolume: parseOptionalNumber(debouncedMaxVolume),
    minCpc: parseOptionalNumber(debouncedMinCpc),
    maxCpc: parseOptionalNumber(debouncedMaxCpc),
    treatNullAsZero,
    sort,
  }), [intent, market, debouncedMinKd, debouncedMaxKd, debouncedMinVolume, debouncedMaxVolume, debouncedMinCpc, debouncedMaxCpc, treatNullAsZero, sort])

  const validateRanges = useCallback(() => (
    rangeError(minKd, maxKd, 'KD')
    || rangeError(minVolume, maxVolume, 'volume')
    || rangeError(minCpc, maxCpc, 'CPC')
  ), [minKd, maxKd, minVolume, maxVolume, minCpc, maxCpc])

  const loadSaved = useCallback(async (nextOffset = offset) => {
    const current = ++requestId.current
    const invalid = validateRanges()
    if (invalid) {
      setError(invalid)
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await api(`/api/module-01/keywords?${explorerParams(nextOffset)}`)
      if (current !== requestId.current) return
      setRows(data.items || [])
      setTotal(data.total || 0)
      setOffset(nextOffset)
      setResultMode('saved')
      setMessage(data.disclaimer || '')
    } catch (err) {
      if (current !== requestId.current) return
      setError(err.message)
    } finally {
      if (current === requestId.current) setLoading(false)
    }
  }, [explorerParams, offset, validateRanges])

  async function refreshSaved() {
    const invalid = validateRanges()
    if (invalid) {
      setError(invalid)
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await api(`/api/module-01/keywords/refresh?market=${encodeURIComponent(market)}&language=en`, {
        method: 'POST',
      })
      setDiscoveryRows([])
      setDiscoveryBuckets(null)
      setDiagnostics(null)
      await loadSaved(0)
      setMessage(data.disclaimer || 'Saved keywords refreshed from available crawler signals.')
    } catch (err) {
      setError(err.message)
      setLoading(false)
    }
  }

  const [fetchingVolume, setFetchingVolume] = useState(false)
  const [fetchingDataForSeo, setFetchingDataForSeo] = useState(false)
  async function fetchVolume() {
    setFetchingVolume(true)
    setError('')
    try {
      const data = await api('/api/module-01/keywords/metrics/refresh', {
        method: 'POST',
        body: JSON.stringify({ limit: 100 }),
      })
      await loadSaved(0)
      setMessage(data.message || data.disclaimer || '')
    } catch (err) {
      setError(err.message)
    } finally {
      setFetchingVolume(false)
    }
  }
  async function fetchDataForSeoVolume() {
    const keyword = seed.trim()
    if (!keyword) {
      setError('Type one keyword in Explorer first, then fetch DataForSEO volume.')
      return
    }
    setFetchingDataForSeo(true)
    setError('')
    try {
      const saved = await api('/api/module-01/keywords', {
        method: 'POST',
        body: JSON.stringify({ keyword, market, language: 'en' }),
      })
      const data = await api('/api/module-01/keywords/metrics/refresh-dataforseo', {
        method: 'POST',
        body: JSON.stringify({ keyword_ids: saved.id ? [saved.id] : undefined, limit: 1 }),
      })
      if (data.status !== 'ok') {
        setError(data.message || 'DataForSEO volume is unavailable. Values are not invented.')
      }
      await loadSaved(0)
      setMessage(data.message || data.disclaimer || '')
      if (saved.id) openOverview(saved.id)
    } catch (err) {
      setError(err.message)
    } finally {
      setFetchingDataForSeo(false)
    }
  }
  useEffect(() => {
    if (!plannerConnected) return
    fetchVolume()
  }, [plannerConnected])

  async function discoverDomain(event) {
    event.preventDefault()
    const invalid = validateRanges()
    if (invalid) {
      setError(invalid)
      return
    }
    setLoading(true)
    setError('')
    setMessage('Searching indexed crawler pages. If this domain is missing, queuing a crawl and waiting for indexed pages, then verifying keywords...')
    try {
      const data = await api('/api/module-01/keywords/discover/domain', {
        method: 'POST',
        body: JSON.stringify({ domain, market, keyword: seed || undefined }),
      })
      const discovered = data.discovered_keywords || data.keywords || data.suggestions || []
      const nextSort = sort === 'keyword' ? '-relevance' : sort
      if (sort === 'keyword') setSort('-relevance')
      const visible = filterAndSortRows(discovered, { ...currentFilters(), sort: nextSort })
      setDiscoveryRows(discovered)
      setDiscoveryBuckets(data.matching || data.questions || data.related ? {
        matching: data.matching || [],
        questions: data.questions || [],
        long_tail: data.long_tail || [],
        related: data.related || [],
      } : null)
      setBucket('all')
      setRows(visible)
      setTotal(visible.length)
      setOffset(0)
      setResultMode('discovery')
      setDiagnostics({
        status: data.status,
        pages: data.pages_matched ?? data.pages_examined,
        indexed: data.pages_indexed,
        hosts: data.indexed_hosts,
        inspection: data.crawler_inspection,
        pageKeywords: data.page_keywords || [],
        pipeline: data.pipeline || [],
        crawl: data.crawl,
        verified: data.verified,
      })
      setMessage(data.message || data.disclaimer || '')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function discoverSeed(event) {
    event.preventDefault()
    const invalid = validateRanges()
    if (invalid) {
      setError(invalid)
      return
    }
    setLoading(true)
    setError('')
    setMessage('Searching indexed crawler pages. If this keyword or domain is missing, queuing a crawl and waiting for indexed pages, then verifying keywords...')
    try {
      const data = await api('/api/module-01/keywords/discover/seed', {
        method: 'POST',
        body: JSON.stringify({ keyword: seed, market, domain: domain || undefined }),
      })
      const suggestions = data.discovered_keywords || data.suggestions || []
      const nextSort = sort === 'keyword' ? '-relevance' : sort
      if (sort === 'keyword') setSort('-relevance')
      const visible = filterAndSortRows(suggestions, { ...currentFilters(), sort: nextSort })
      setDiscoveryRows(suggestions)
      setDiscoveryBuckets({
        matching: data.matching || [],
        questions: data.questions || [],
        long_tail: data.long_tail || [],
        related: data.related || [],
      })
      setBucket('all')
      setRows(visible)
      setTotal(visible.length)
      setOffset(0)
      setResultMode('discovery')
      setDiagnostics({
        status: data.status,
        pages: data.pages_matched ?? data.pages_examined,
        indexed: data.pages_indexed,
        hosts: data.indexed_hosts,
        inspection: data.crawler_inspection,
        pipeline: data.pipeline || [],
        crawl: data.crawl,
        verified: data.verified,
      })
      setMessage(data.message || data.disclaimer || '')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function magic(mode, nextOffset = 0) {
    const invalid = validateRanges()
    if (invalid) {
      setError(invalid)
      return
    }
    if (!seed.trim()) {
      setError('Enter a keyword, for example iPhone 17.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const params = explorerParams(nextOffset)
      params.set('q', seed.trim())
      params.set('mode', mode)
      params.set('sort', sort)
      const data = await api(`/api/module-01/magic-tool?${params}`)
      const items = data.items || []
      setDiscoveryRows([])
      setDiscoveryBuckets(null)
      setBucket('all')
      setRows(items)
      setTotal(data.total || items.length)
      setOffset(nextOffset)
      setMagicMode(mode)
      setResultMode('magic')
      setDiagnostics({
        status: data.crawler_data_available ? 'ok' : data.seed ? 'ok' : 'no_crawler_data',
        pages: data.pages_matched,
        indexed: data.pages_indexed,
      })
      setMessage(data.message || data.disclaimer || '')
      if (mode === 'matching' && nextOffset === 0) {
        const seedRow = data.seed_keyword || items.find((item) => item.normalized_keyword === seed.trim().toLowerCase())
        if (seedRow?.id) openOverview(seedRow.id)
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function explore(event) {
    event?.preventDefault()
    await magic('matching', 0)
  }

  function exportResults() {
    if (!rows.length) {
      setError('Explore a keyword first, then export the idea list.')
      return
    }
    const csv = [
      ['Keyword', 'Intent', 'KD', 'Volume', 'CPC'].join(','),
      ...rows.map((row) => [
        csvCell(row.keyword),
        csvCell(row.intent || ''),
        csvCell(row.difficulty ?? ''),
        csvCell(row.search_volume ?? ''),
        csvCell(row.cpc ?? ''),
      ].join(',')),
    ].join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${(seed || 'keywords').replace(/\s+/g, '-')}-keyword-ideas.csv`
    link.click()
    URL.revokeObjectURL(url)
    setMessage(
      volumeConnected
        ? `Exported ${rows.length} keyword idea(s). Volume and CPC come from DataForSEO or Keyword Planner when measured.`
        : `Exported ${rows.length} keyword idea(s). Volume and CPC stay blank until DataForSEO or Keyword Planner is connected.`
    )
  }

  function showFilteredResults() {
    if (resultMode === 'magic') {
      magic(magicMode, 0)
      return
    }
    if (resultMode === 'discovery') {
      const source = bucket !== 'all' && discoveryBuckets ? (discoveryBuckets[bucket] || []) : discoveryRows
      const visible = filterAndSortRows(source, currentFilters())
      setRows(visible)
      setTotal(visible.length)
      setOffset(0)
      return
    }
    loadSaved(0)
  }

  async function openOverview(id) {
    if (!id) return
    try {
      setOverview(await api(`/api/module-01/keywords/${id}/overview`))
    } catch (err) {
      setError(err.message)
    }
  }

  const filterKey = [
    intent, market, device, treatNullAsZero, sort,
    debouncedMinKd, debouncedMaxKd, debouncedMinVolume, debouncedMaxVolume, debouncedMinCpc, debouncedMaxCpc,
  ].join('|')
  const previousFilterKey = useRef(filterKey)

  useEffect(() => {
    if (previousFilterKey.current !== filterKey) {
      previousFilterKey.current = filterKey
      if (offset !== 0) {
        setOffset(0)
        return
      }
    }
    if (resultMode === 'idle' || resultMode === 'magic') return
    if (resultMode === 'discovery') {
      const source = bucket !== 'all' && discoveryBuckets ? (discoveryBuckets[bucket] || []) : discoveryRows
      const visible = filterAndSortRows(source, currentFilters())
      setRows(visible)
      setTotal(visible.length)
      return
    }
    loadSaved(offset)
  }, [filterKey, offset, loadSaved, resultMode, magicMode, sort, discoveryRows, discoveryBuckets, bucket, currentFilters])

  return (
    <section className="kr-card">
      <h2>Keywords Explorer</h2>
      <p className="kr-lead">Type a seed keyword, open its overview, then filter Matching terms, Questions, Also rank for, and People also talk about. Click a keyword to inspect SERP. Explore pulls keyword ideas, volume, and CPC from DataForSEO when it is connected.</p>
      <form className="kr-simple" onSubmit={explore}>
        <label className="kr-field">
          <span>Keyword</span>
          <input value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="iPhone 17" />
        </label>
        <label className="kr-field">
          <span>Country</span>
          <select value={market} onChange={(e) => setMarket(e.target.value)}>
            <option value="default">Default market</option>
            <option value="US">United States</option>
            <option value="GB">United Kingdom</option>
          </select>
        </label>
        <button className="btn pri" type="submit" disabled={loading}>{loading ? 'Exploring…' : 'Explore'}</button>
      </form>
      <p className="kr-muted" style={{ marginTop: -8 }}>Same flow as Ahrefs Keyword Explorer: seed first, then keyword ideas.</p>
      {error && <p className="kr-error">{error}</p>}
      {message && <div className="kr-banner">{message}</div>}
      {overview && (
        <div className="kr-overview">
          <div className="kr-overview-head">
            <h3>{overview.keyword}</h3>
            <StatusPill value={overview.intent || 'unavailable'} />
          </div>
          <div className="kr-metrics">
            <Metric label="Volume" value={overview.search_volume ?? '—'} />
            <Metric label="Keyword difficulty" value={overview.difficulty ?? '—'} />
            <Metric label="CPC" value={overview.cpc ?? '—'} />
            <Metric label="Clicks" value={overview.clicks ?? '—'} />
          </div>
          <p className="kr-muted">{overview.disclaimer}</p>
          <p className="kr-muted">
            Volume trend: {(overview.search_volume_trend || []).length
              ? `${overview.search_volume_trend.length} stored observation(s). Forecast stays empty without monthly history from DataForSEO or Keyword Planner.`
              : 'no historical observations. Forecast stays empty until DataForSEO or Keyword Planner returns history.'}
          </p>
          <div className="kr-serp">
            <h4>SERP overview</h4>
            <p className="kr-muted">
              Status: {overview.serp?.status || 'unavailable'}
              {(overview.serp?.features || []).length ? ` · Features: ${overview.serp.features.join(', ')}` : ''}
            </p>
            {(overview.serp?.results || []).length ? (
              <ol className="kr-serp-list">
                {overview.serp.results.slice(0, 10).map((result) => (
                  <li key={`${result.position}-${result.url}`}>
                    <strong>{result.position}. {result.title || result.domain || 'Untitled'}</strong>
                    <div className="kr-muted">{result.domain || result.displayed_link || result.url}</div>
                    {result.snippet && <div className="kr-muted">{result.snippet}</div>}
                  </li>
                ))}
              </ol>
            ) : (
              <p className="kr-muted">{overview.serp?.disclaimer || overview.serp?.message || 'No live ranking pages yet. SERP stays empty until the ranking source is connected.'}</p>
            )}
            {(overview.serp?.related_questions || []).length > 0 && (
              <p className="kr-muted">People also ask: {overview.serp.related_questions.map((item) => item.question).filter(Boolean).join(' · ')}</p>
            )}
          </div>
        </div>
      )}
      <h3>Keyword ideas</h3>
      <div className="kr-row">
        {KEYWORD_IDEA_TABS.map(([id, label]) => (
          <button key={id} className={`btn${magicMode === id && resultMode === 'magic' ? ' pri' : ''}`} type="button" onClick={() => magic(id)} disabled={loading}>
            {label}
          </button>
        ))}
        <button className="btn" type="button" onClick={exportResults} disabled={!rows.length}>Export</button>
        <button className="btn" type="button" onClick={() => loadSaved(0)}>Saved keywords</button>
      </div>
      <form className="kr-row" onSubmit={(event) => { event.preventDefault(); showFilteredResults() }}>
        <select value={intent} onChange={(e) => setIntent(e.target.value)}>
          <option value="">Any intent</option>
          <option value="informational">Informational</option>
          <option value="commercial">Commercial</option>
          <option value="transactional">Transactional</option>
          <option value="navigational">Navigational</option>
        </select>
        <input value={minKd} onChange={(e) => setMinKd(e.target.value)} placeholder="Min KD" />
        <input value={maxKd} onChange={(e) => setMaxKd(e.target.value)} placeholder="Max KD" />
        <input value={minVolume} onChange={(e) => setMinVolume(e.target.value)} placeholder="Min volume" />
        <input value={maxVolume} onChange={(e) => setMaxVolume(e.target.value)} placeholder="Max volume" />
        <input value={minCpc} onChange={(e) => setMinCpc(e.target.value)} placeholder="Min CPC" />
        <input value={maxCpc} onChange={(e) => setMaxCpc(e.target.value)} placeholder="Max CPC" />
        <select value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="keyword">Sort A-Z</option>
          <option value="-keyword">Sort Z-A</option>
          <option value="-difficulty">Highest KD</option>
          <option value="difficulty">Lowest KD</option>
          <option value="-search_volume">Highest volume</option>
          <option value="search_volume">Lowest volume</option>
          <option value="-cpc">Highest CPC</option>
          <option value="cpc">Lowest CPC</option>
          <option value="-relevance">Highest relevance</option>
        </select>
        <button className="btn pri" type="submit" disabled={loading}>Show results</button>
      </form>
      {device && <div className="kr-banner">Device-specific volume and CPC stay unavailable. The {device} filter does not invent device metrics.</div>}
      {diagnostics && resultMode === 'discovery' && (
        <div className="kr-banner">
          Status: {diagnostics.status || 'unknown'}
          {diagnostics.pages != null ? ` · Pages: ${diagnostics.pages}` : ''}
          {diagnostics.indexed != null ? ` · Indexed pages read: ${diagnostics.indexed}` : ''}
          {diagnostics.inspection ? ` · Crawler URLs: ${diagnostics.inspection.url_count ?? 0} · Indexed pages: ${diagnostics.inspection.page_count ?? 0}` : ''}
          {diagnostics.inspection?.hosts?.length ? ` · Hosts: ${diagnostics.inspection.hosts.join(', ')}` : ''}
          {!diagnostics.inspection?.hosts?.length && diagnostics.hosts?.length ? ` · Indexed domains: ${diagnostics.hosts.join(', ')}` : ''}
          {diagnostics.pipeline?.length ? ` · Pipeline: ${diagnostics.pipeline.join(' → ')}` : ''}
          {diagnostics.verified ? ' · Verified against page content' : ''}
          {diagnostics.crawl?.message ? ` · ${diagnostics.crawl.message}` : ''}
          {tavilyPerfLine(diagnostics.crawl) ? ` · Speed: ${tavilyPerfLine(diagnostics.crawl)}` : ''}
        </div>
      )}
      {discoveryBuckets && (
        <div className="kr-row">
          {[
            ['all', 'All discovered'],
            ['matching', 'Matching terms'],
            ['questions', 'Questions'],
            ['long_tail', 'Long-tail'],
            ['related', 'Related'],
          ].map(([id, label]) => (
            <button key={id} className={`btn ${bucket === id ? 'pri' : ''}`} type="button" onClick={() => setBucket(id)}>
              {label} ({id === 'all' ? discoveryRows.length : (discoveryBuckets[id] || []).length})
            </button>
          ))}
        </div>
      )}
      <div className="kr-banner">
        Intent comes from indexed crawler content.
        {dataforseoConnected
          ? ' Keyword ideas, volume, CPC, and Keyword Difficulty come from DataForSEO when you click Explore.'
          : plannerConnected
            ? ' Volume and CPC come from Google Ads Keyword Planner. KD stays internal until DataForSEO is connected.'
            : ' Volume, CPC, and KD stay unavailable until DataForSEO is connected.'}
        {' '}Click a keyword to open its overview and SERP. People also talk about uses Google People Also Ask when SERP is connected.
      </div>
      <Status loading={loading} error="" empty={!rows.length ? (message || 'Enter a seed keyword and click Explore.') : ''}>
        <div className="kr-table-wrap">
        <table className="kr-table">
          <thead>
            <tr>
              <th>Keyword</th><th>Intent</th><th>KD</th><th>Volume</th><th>CPC</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id || row.normalized_keyword}>
                <td>
                  {row.id
                    ? <button className="kr-link" type="button" onClick={() => openOverview(row.id)}><strong>{row.keyword}</strong></button>
                    : <strong>{row.keyword}</strong>}
                </td>
                <td><StatusPill value={row.intent || 'unavailable'} /></td>
                <td>{row.difficulty ?? '—'}</td>
                <td title={volumeConnected ? 'Measured volume' : 'Requires DataForSEO or Keyword Planner'}>{row.search_volume ?? '—'}</td>
                <td title={volumeConnected ? 'Measured CPC' : 'Requires DataForSEO or Keyword Planner'}>{row.cpc ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
        {total > pageSize && (
          <div className="kr-row">
            <button
              className="btn"
              type="button"
              disabled={offset <= 0}
              onClick={() => (resultMode === 'magic' ? magic(magicMode, Math.max(0, offset - pageSize)) : setOffset(Math.max(0, offset - pageSize)))}
            >
              Previous
            </button>
            <span className="kr-muted">{offset + 1}-{Math.min(offset + rows.length, total)} of {total}</span>
            <button
              className="btn"
              type="button"
              disabled={offset + pageSize >= total}
              onClick={() => (resultMode === 'magic' ? magic(magicMode, offset + pageSize) : setOffset(offset + pageSize))}
            >
              Next
            </button>
          </div>
        )}
      </Status>
      <details className="kr-details">
        <summary>More sources: domain crawl, saved keywords, Ads volume</summary>
        <form className="kr-row" onSubmit={discoverDomain}>
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain" />
          <select value={device} onChange={(e) => setDevice(e.target.value)}>
            <option value="">Any device</option>
            <option value="desktop">Desktop</option>
            <option value="mobile">Mobile</option>
          </select>
          <label>
            <input type="checkbox" checked={treatNullAsZero} onChange={(e) => setTreatNullAsZero(e.target.checked)} />
            Treat unavailable volume/CPC as zero
          </label>
          <button className="btn pri" type="submit">Discover from domain</button>
          <button className="btn" type="button" onClick={discoverSeed}>Discover from seed</button>
          <button className="btn" type="button" onClick={refreshSaved}>Refresh saved keywords</button>
          <button className="btn" type="button" onClick={fetchVolume} disabled={fetchingVolume}>{fetchingVolume ? 'Fetching volume/CPC…' : 'Fetch volume & CPC (Google Ads)'}</button>
          <button className="btn" type="button" onClick={fetchDataForSeoVolume} disabled={fetchingDataForSeo}>{fetchingDataForSeo ? 'Fetching DataForSEO…' : 'Fetch volume & CPC (DataForSEO)'}</button>
        </form>
        {diagnostics?.pageKeywords?.length > 0 && (
          <div className="kr-muted">
            {diagnostics.pageKeywords.slice(0, 5).map((page) => (
              <div key={page.url}>{page.url}: {(page.keywords || []).join(', ')}</div>
            ))}
          </div>
        )}
      </details>
    </section>
  )
})

function KvList({ data, empty = 'none' }) {
  const entries = Object.entries(data || {})
  if (!entries.length) return <p className="kr-muted">{empty}</p>
  return (
    <div className="kr-kv">
      {entries.map(([key, value]) => (
        <span key={key}><b>{key}:</b> {typeof value === 'object' ? JSON.stringify(value) : (value ?? 'unavailable')}</span>
      ))}
    </div>
  )
}

function StatusPill({ value }) {
  const raw = value || 'unavailable'
  const labels = {
    not_in_top_results: 'Not in top 100',
    no_crawler_data: 'No crawler data',
    ranking_source_unavailable: 'Source unavailable',
    unavailable: 'Unavailable',
    pending: 'Pending',
  }
  const text = labels[raw] || raw
  const tone = ['ranked', 'available', 'ok', 'measured', 'connected'].includes(String(raw).toLowerCase())
    ? 'ranked'
    : ['unavailable', 'pending', 'no_crawler_data', 'ranking_source_unavailable', 'disconnected'].includes(String(raw).toLowerCase())
      ? 'unavailable'
      : 'warn'
  return <span className={`kr-pill ${tone}`}>{text}</span>
}

function ImportForm({ label, buildPath, buildBody, onDone, rowsPlaceholder = '[{}]' }) {
  const [source, setSource] = useState('authorized_export')
  const [rowsText, setRowsText] = useState(rowsPlaceholder)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event) {
    event.preventDefault()
    setError(''); setMessage(''); setBusy(true)
    try {
      const rows = JSON.parse(rowsText)
      if (!Array.isArray(rows)) throw new Error('Rows must be a JSON array')
      const data = await api(buildPath(), { method: 'POST', body: JSON.stringify(buildBody({ source, rows })) })
      setMessage(`Imported ${data.imported ?? rows.length} row(s).`)
      if (onDone) await onDone()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <details className="kr-details">
      <summary>{label}</summary>
      <p className="kr-muted" style={{ margin: '8px 0' }}>Provide an explicit authorized source label and a JSON array of rows.</p>
      <form className="kr-row" onSubmit={submit}>
        <input value={source} onChange={(e) => setSource(e.target.value)} placeholder="Non-fabricated source label" />
        <button className="btn pri" type="submit" disabled={busy}>{busy ? 'Importing...' : 'Import rows'}</button>
      </form>
      <textarea className="kr-textarea" rows="3" style={{ width: '100%' }} value={rowsText} onChange={(e) => setRowsText(e.target.value)} placeholder="JSON array of rows" />
      {message && <p className="kr-banner ok">{message}</p>}
      {error && <p className="kr-error">{error}</p>}
    </details>
  )
}

function websiteHost(value) {
  const raw = String(value || '').trim()
  if (!raw) return ''
  try {
    const candidate = raw.includes('://') ? raw : `https://${raw}`
    return new URL(candidate).hostname.toLowerCase().replace(/^www\./, '')
  } catch {
    return raw.toLowerCase().replace(/^www\./, '')
  }
}

function rankCell(position, status) {
  if (position != null) return <strong>#{position}</strong>
  if (status === 'not_in_top_results') return '—'
  return '—'
}

function changeCell(change) {
  if (change == null) return '—'
  if (change > 0) return <span className="kr-ok">+{change}</span>
  if (change < 0) return <span className="kr-error-inline">{change}</span>
  return '0'
}

function tagsCell(tags, groupName) {
  const list = Array.isArray(tags) ? tags.filter(Boolean) : []
  const parts = [...list]
  if (groupName) parts.push(`group:${groupName}`)
  return parts.join(', ') || '—'
}

const SERP_FEATURE_LABELS = {
  featured_snippet: 'Featured snippet',
  knowledge_graph: 'Knowledge graph',
  people_also_ask: 'People also ask',
  local_pack: 'Local pack',
  ads: 'Ads',
  shopping: 'Shopping',
  video: 'Video',
  top_stories: 'Top stories',
  twitter: 'Twitter',
}

function serpFeatureLabel(value) {
  const raw = String(value || '').trim()
  if (!raw) return ''
  if (SERP_FEATURE_LABELS[raw]) return SERP_FEATURE_LABELS[raw]
  return raw.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function yesNoCell(value) {
  if (value == null || value === '') return 'unavailable'
  if (value === true || value === 'true' || value === 'True' || value === 1 || value === '1') return 'Yes'
  if (value === false || value === 'false' || value === 'False' || value === 0 || value === '0') return 'No'
  return String(value)
}

const RankTracker = memo(function RankTracker({ integrations }) {
  const [form, setForm] = useState({ domain: '', device: 'desktop', country: 'US', city: '', language: 'en', search_engine: 'google' })
  const [keyword, setKeyword] = useState('')
  const [bulkKeywords, setBulkKeywords] = useState('')
  const [tags, setTags] = useState('core')
  const [groupName, setGroupName] = useState('')
  const [competitor, setCompetitor] = useState('')
  const [threshold, setThreshold] = useState(10)
  const [project, setProject] = useState(null)
  const [projects, setProjects] = useState([])
  const [tracked, setTracked] = useState({ items: [], competitors: [] })
  const [reports, setReports] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [aiData, setAiData] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [loading, setLoading] = useState(false)
  const serpConnected = Boolean(integrations?.providers?.serp_rankings?.connected)

  function applyProject(next) {
    setProject(next)
    setError('')
    sessionStorage.setItem('kr_rank_project', next.id)
    setForm((current) => ({
      ...current,
      domain: next.domain || current.domain,
      country: next.country || current.country,
      city: next.city || '',
      language: next.language || current.language,
      device: next.device || current.device,
    }))
  }

  async function loadProjects({ restore = false } = {}) {
    try {
      const data = await api('/api/module-01/rank-tracker/projects')
      const items = data.items || []
      setProjects(items)
      if (!restore) return items
      const savedId = sessionStorage.getItem('kr_rank_project')
      const restored = items.find((item) => item.id === savedId) || items[0]
      if (restored) {
        applyProject(restored)
        await refresh(restored)
      }
      return items
    } catch (err) {
      setError(err.message)
      return []
    }
  }

  async function ensureProject() {
    const website = form.domain.trim()
    const host = websiteHost(website)
    const existing = projects.find((item) => websiteHost(item.domain) === host && (item.device || 'desktop') === form.device)
    if (existing) {
      const updated = await api(`/api/module-01/rank-tracker/projects/${existing.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          country: form.country,
          city: form.city || null,
          language: form.language,
          device: form.device,
        }),
      })
      applyProject(updated)
      return updated
    }
    const created = await api('/api/module-01/rank-tracker/projects', {
      method: 'POST',
      body: JSON.stringify({ ...form, name: website }),
    })
    applyProject(created)
    await loadProjects()
    return created
  }

  async function createProject(event) {
    event.preventDefault()
    if (!form.domain.trim()) {
      setError('Enter your website first.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const created = await ensureProject()
      await refresh(created)
      setNotice(created.city ? `Saved location: ${created.city}, ${created.country || 'US'}.` : `Saved location: ${created.country || 'US'}.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function addKeyword(event) {
    event.preventDefault()
    if (!keyword.trim()) {
      setError('Enter a keyword first.')
      return
    }
    setError('')
    try {
      const target = project || await ensureProject()
      await api(`/api/module-01/rank-tracker/projects/${target.id}/keywords`, {
        method: 'POST',
        body: JSON.stringify({ keyword, tags: tags.split(',').map((item) => item.trim()).filter(Boolean), group_name: groupName || null }),
      })
      setKeyword('')
      await refresh(target)
    } catch (err) {
      setError(err.message)
    }
  }

  async function checkRank(event) {
    event.preventDefault()
    if (!form.domain.trim()) {
      setError('Enter your website. Rank Tracker uses this domain to find your site in Google results.')
      return
    }
    if (!keyword.trim()) {
      setError('Enter the keyword you want to check.')
      return
    }
    setLoading(true)
    setError('')
    setNotice('')
    try {
      const target = await ensureProject()
      await api(`/api/module-01/rank-tracker/projects/${target.id}/keywords`, {
        method: 'POST',
        body: JSON.stringify({ keyword, tags: tags.split(',').map((item) => item.trim()).filter(Boolean), group_name: groupName || null }),
      })
      if (competitor.trim()) {
        await api(`/api/module-01/rank-tracker/projects/${target.id}/competitors`, {
          method: 'POST',
          body: JSON.stringify({ domain: competitor }),
        })
        setCompetitor('')
      }
      const data = await api(`/api/module-01/rank-tracker/projects/${target.id}/check`, { method: 'POST' })
      setKeyword('')
      await refresh(target)
      if (data.status === 'unavailable' || data.status === 'empty') setError(data.message)
      else if (data.location_warning) setNotice(data.location_warning)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function addCompetitor(event) {
    event.preventDefault()
    if (!competitor.trim()) {
      setError('Enter a competitor website first.')
      return
    }
    try {
      const target = project || await ensureProject()
      await api(`/api/module-01/rank-tracker/projects/${target.id}/competitors`, {
        method: 'POST',
        body: JSON.stringify({ domain: competitor }),
      })
      setCompetitor('')
      await refresh(target)
      setNotice('Competitor saved. Click Recheck saved keywords to collect its Google position from the same searches.')
    } catch (err) {
      setError(err.message)
    }
  }

  async function addBulkKeywords(event) {
    event.preventDefault()
    const keywords = bulkKeywords.split(/\n|,/).map((item) => item.trim()).filter(Boolean)
    if (!keywords.length) {
      setError('Enter one or more keywords, one per line.')
      return
    }
    setLoading(true)
    setError('')
    try {
      const target = project || await ensureProject()
      await api(`/api/module-01/rank-tracker/projects/${target.id}/keywords/bulk`, {
        method: 'POST',
        body: JSON.stringify({
          keywords,
          tags: tags.split(',').map((item) => item.trim()).filter(Boolean),
          group_name: groupName || null,
        }),
      })
      setBulkKeywords('')
      await refresh(target)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function deleteKeyword(keywordId) {
    if (!project) return
    const removed = (tracked.items || []).find((item) => String(item.id) === String(keywordId))
    try {
      await api(`/api/module-01/rank-tracker/projects/${project.id}/keywords/${keywordId}`, { method: 'DELETE' })
      await refresh()
      setNotice(removed?.keyword
        ? `Removed "${removed.keyword}". The next search will skip this keyword unless you enter it again.`
        : 'Keyword removed. The next search will skip it unless you enter it again.')
    } catch (err) {
      setError(err.message)
    }
  }

  async function deleteCompetitor(competitorId) {
    if (!project) return
    const removed = (tracked.competitors || []).find((item) => String(item.id) === String(competitorId))
    try {
      await api(`/api/module-01/rank-tracker/projects/${project.id}/competitors/${competitorId}`, { method: 'DELETE' })
      if (removed?.domain && websiteHost(competitor) === websiteHost(removed.domain)) setCompetitor('')
      await refresh()
      setNotice(removed?.domain
        ? `Removed competitor "${removed.domain}". The next search will skip this competitor unless you enter it again.`
        : 'Competitor removed. The next search will skip it unless you enter it again.')
    } catch (err) {
      setError(err.message)
    }
  }

  async function deleteWebsite(projectId) {
    const removed = projects.find((item) => String(item.id) === String(projectId))
    try {
      await api(`/api/module-01/rank-tracker/projects/${projectId}`, { method: 'DELETE' })
      const remaining = await loadProjects()
      const removedWasActive = project?.id === projectId
      if (removedWasActive) {
        const next = remaining[0]
        if (next) {
          applyProject(next)
          await refresh(next)
        } else {
          setProject(null)
          setReports(null)
          setAlerts(null)
          setTracked({ items: [], competitors: [] })
          sessionStorage.removeItem('kr_rank_project')
        }
      }
      if (removed?.domain && websiteHost(form.domain) === websiteHost(removed.domain)) {
        const stillSaved = remaining.some((item) => websiteHost(item.domain) === websiteHost(removed.domain))
        if (!stillSaved) {
          setForm((current) => ({
            ...current,
            domain: removedWasActive ? (remaining[0]?.domain || '') : '',
          }))
        }
      }
      setNotice(removed?.domain
        ? `Removed saved website "${removed.domain}". Save the website again if you want to track it.`
        : 'Saved website removed.')
    } catch (err) {
      setError(err.message)
    }
  }

  async function check() {
    if (!project) {
      setError('Enter your website and a keyword, then click Check rank.')
      return
    }
    setError('')
    setLoading(true)
    try {
      const target = await ensureProject()
      const data = await api(`/api/module-01/rank-tracker/projects/${target.id}/check`, { method: 'POST' })
      await refresh(target)
      if (data.status === 'unavailable' || data.status === 'empty') setError(data.message)
      else if (data.location_warning) setNotice(data.location_warning)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  async function createAlert(event) {
    event.preventDefault()
    if (!project) return
    try {
      await api(`/api/module-01/rank-tracker/projects/${project.id}/alerts`, {
        method: 'POST',
        body: JSON.stringify({ threshold: Number(threshold) }),
      })
      setAlerts(await api(`/api/module-01/rank-tracker/projects/${project.id}/alerts`))
    } catch (err) {
      setError(err.message)
    }
  }

  async function refresh(target = project) {
    if (!target) return
    const [data, alertData, keywordData, ai] = await Promise.all([
      api(`/api/module-01/rank-tracker/projects/${target.id}/reports`),
      api(`/api/module-01/rank-tracker/projects/${target.id}/alerts`),
      api(`/api/module-01/rank-tracker/projects/${target.id}/keywords`),
      api('/api/module-01/ai-visibility').catch(() => null),
    ])
    setReports(data)
    setAlerts(alertData)
    setTracked({ items: keywordData.items || [], competitors: keywordData.competitors || [] })
    setAiData(ai)
  }

  useEffect(() => { loadProjects({ restore: true }) }, [])

  return (
    <section className="kr-card">
      <h2>Rank Tracker</h2>
      <p className="kr-lead">Track Google positions for your website and competitors. Enter a website and keyword, then click Check rank. One Google search is used per keyword, and every tracked domain is looked up in those same results. Positions come from SerpAPI first, then DataForSEO Google organic when it is connected.</p>
      <div className="kr-banner">
        Your website is saved so Rank Tracker knows which domain to look for in Google top 100. Competitor websites are matched in the same search results. Positions are never invented.
      </div>
      <form className="kr-simple kr-rank-form" onSubmit={checkRank}>
        <label className="kr-field">
          <span>Your website</span>
          <input value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} placeholder="apple.com" />
          <small>This saved domain is the site whose Google rank you want to track.</small>
        </label>
        <label className="kr-field">
          <span>Keyword</span>
          <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="iphone" />
          <small>The Google search you want to check, for example iphone or macbook air.</small>
        </label>
        <label className="kr-field">
          <span>Competitor website</span>
          <input value={competitor} onChange={(e) => setCompetitor(e.target.value)} placeholder="samsung.com, optional" />
          <small>Optional. Check rank also finds this domain in the same Google results.</small>
        </label>
        <button className="btn pri" type="submit" disabled={loading}>{loading ? 'Checking…' : 'Check rank'}</button>
      </form>
      {error && !reports && <p className="kr-error">{error}</p>}
      {notice && <p className="kr-banner ok">{notice}</p>}
      {projects.length > 0 && (
        <div className="kr-saved">
          <span>Saved websites</span>
          <div className="kr-row">
            {projects.map((item) => (
              <span key={item.id} className={`kr-chip${project?.id === item.id ? ' on' : ''}`}>
                <button
                  className="kr-link"
                  type="button"
                  onClick={() => { applyProject(item); setNotice(''); refresh(item) }}
                >
                  {item.domain}
                </button>
                <button className="kr-link" type="button" onClick={() => deleteWebsite(item.id)}>Remove</button>
              </span>
            ))}
          </div>
          <small className="kr-muted">Remove a saved website here before searching. Click a website name to track it.</small>
        </div>
      )}
      {project && (
        <div className="kr-row">
          <p className="kr-muted">Now tracking <strong>{project.domain}</strong>{project.device ? ` · ${project.device}` : ''}{project.country ? ` · ${project.country}` : ''}{project.city ? ` · ${project.city}` : ''}. Recheck uses every saved keyword for this website.</p>
          <button className="btn" type="button" onClick={check} disabled={loading}>Recheck saved keywords</button>
        </div>
      )}
      {tracked.items.length > 0 && (
        <div className="kr-saved">
          <span>Saved keywords</span>
          <div className="kr-row">
            {tracked.items.map((item) => (
              <span key={item.id} className="kr-chip">
                {item.keyword}
                <button className="kr-link" type="button" onClick={() => deleteKeyword(item.id)}>Remove</button>
              </span>
            ))}
          </div>
          <small className="kr-muted">Remove a keyword here before searching. Check rank and Recheck search every keyword that is still saved.</small>
        </div>
      )}
      {tracked.competitors.length > 0 && (
        <div className="kr-saved">
          <span>Competitors</span>
          <div className="kr-row">
            {tracked.competitors.map((item) => (
              <span key={item.id} className="kr-chip">
                {item.domain}
                <button className="kr-link" type="button" onClick={() => deleteCompetitor(item.id)}>Remove</button>
              </span>
            ))}
          </div>
          <small className="kr-muted">Remove a competitor here before searching. Recheck looks up every competitor that is still saved.</small>
        </div>
      )}
      <details className="kr-details">
        <summary>More options</summary>
        <form className="kr-row" onSubmit={createProject}>
          <select value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })}>
            <option value="US">United States</option>
            <option value="GB">United Kingdom</option>
          </select>
          <input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} placeholder="City, optional" />
          <select value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
            <option value="en">English</option>
            <option value="de">German</option>
          </select>
          <select value={form.device} onChange={(e) => setForm({ ...form, device: e.target.value })}>
            <option value="desktop">Desktop</option>
            <option value="mobile">Mobile</option>
          </select>
          <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="Tags" />
          <input value={groupName} onChange={(e) => setGroupName(e.target.value)} placeholder="Group" />
          <button className="btn" type="submit">Save website</button>
          <button className="btn" type="button" onClick={addKeyword}>Add keyword only</button>
        </form>
        <form className="kr-row" onSubmit={addBulkKeywords}>
          <textarea className="kr-textarea" rows="3" style={{ width: '100%', minWidth: '100%' }} value={bulkKeywords} onChange={(e) => setBulkKeywords(e.target.value)} placeholder="Add several keywords, one per line" />
          <button className="btn" type="submit" disabled={loading}>Add keywords</button>
        </form>
        <form className="kr-row" onSubmit={addCompetitor}>
          <input value={competitor} onChange={(e) => setCompetitor(e.target.value)} placeholder="Competitor website" />
          <button className="btn" type="submit">Add competitor</button>
        </form>
        {project && (
          <>
            <form className="kr-row" onSubmit={createAlert}>
              <input type="number" value={threshold} onChange={(e) => setThreshold(e.target.value)} />
              <button className="btn" type="submit">Create ranking alert</button>
            </form>
            <ImportForm
              label="Import ranking observations"
              buildPath={() => `/api/module-01/rank-tracker/projects/${project.id}/rankings/import`}
              buildBody={(payload) => payload}
              onDone={() => refresh()}
              rowsPlaceholder='[{"keyword":"coffee beans","position":3,"checked_at":"2026-12-29T00:00:00+00:00"}]'
            />
          </>
        )}
      </details>
      <Status loading={loading && !reports} error="" empty={!reports ? 'Enter your website and a keyword, then click Check rank.' : ''}>
        {reports && (
          <>
            {error && <p className="kr-error">{error}</p>}
            {(reports.empty || !(reports.current_ranking_report || []).length) && (
              <div className="kr-banner">
                No keyword checked yet. Enter a keyword above and click Check rank.
                {serpConnected ? ' Live Google positions are available from SerpAPI or DataForSEO.' : ' Positions stay empty until SerpAPI or DataForSEO is connected.'}
              </div>
            )}
            <div className="kr-metrics">
              <Metric label="Top-ten coverage" value={`${reports.top_ten_coverage?.top_ten_coverage ?? 'unavailable'}%`} />
              <Metric label="Weighted visibility" value={reports.visibility_report?.weighted_visibility} />
              <Metric label="Tracked keywords" value={reports.tracked_keyword_count ?? 0} />
            </div>
            <p className="kr-muted">{reports.disclaimer}</p>
            <h3>Results for {project?.domain || form.domain || 'your website'}</h3>
            {(reports.current_ranking_report || []).length ? (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead>
                <tr>
                  <th>Keyword</th>
                  <th>Tags</th>
                  <th>Position</th>
                  <th>Change</th>
                  <th>Status</th>
                  <th>Ranking page</th>
                  {(reports.competitors || tracked.competitors || []).map((item) => (
                    <th key={item.domain}>{item.domain}</th>
                  ))}
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {reports.current_ranking_report.map((row) => (
                  <tr key={row.id || row.keyword}>
                    <td><strong>{row.keyword}</strong></td>
                    <td>{tagsCell(row.tags, row.group_name)}</td>
                    <td>{rankCell(row.position, row.position_status)}</td>
                    <td>{changeCell(row.change)}</td>
                    <td title={row.position_status === 'not_in_top_results' ? 'This website was not found in Google top 100 for this keyword.' : undefined}><StatusPill value={row.position_status} /></td>
                    <td>{row.ranking_url ? <a className="kr-link" href={row.ranking_url} target="_blank" rel="noreferrer">{row.ranking_url}</a> : '—'}</td>
                    {(row.competitors || []).map((item) => (
                      <td key={`${row.keyword}-${item.domain}`} title={item.ranking_url || item.position_status}>
                        {rankCell(item.position, item.position_status)}
                        {item.position == null && item.position_status ? <div className="kr-muted">{item.position_status === 'not_in_top_results' ? 'Not in top 100' : item.position_status}</div> : null}
                      </td>
                    ))}
                    <td>{row.id ? <button className="kr-link" type="button" onClick={() => deleteKeyword(row.id)}>Remove</button> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
            ) : (
              <p className="kr-muted">No results yet. Enter a keyword and click Check rank.</p>
            )}
            <h3>Competitor comparison</h3>
            {(reports.competitor_comparison_report || []).length ? (
              <div className="kr-table-wrap"><table className="kr-table">
                <thead><tr><th>Domain</th><th>Top-ten coverage</th><th>Weighted visibility</th></tr></thead>
                <tbody>
                  {reports.competitor_comparison_report.map((row) => (
                    <tr key={row.domain}>
                      <td>{row.domain}{row.domain === project?.domain ? ' (you)' : ''}</td>
                      <td>{row.top_ten_coverage ?? 'unavailable'}%</td>
                      <td>{row.weighted_visibility ?? 'unavailable'}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            ) : <p className="kr-muted">Add a competitor and recheck to compare coverage and visibility.</p>}
            <h3>Share of Voice</h3>
            <p>{Object.entries(reports.share_of_voice_report?.share_of_voice || {}).map(([key, value]) => `${key}: ${value ?? 'unavailable'}%`).join(' · ') || 'unavailable'}</p>
            <h3>SERP features &amp; featured snippets</h3>
            {reports.serp_features_report.length ? (
              <div className="kr-table-wrap"><table className="kr-table">
                <thead><tr><th>Keyword</th><th>SERP features</th><th>Featured snippet</th><th>Local pack</th></tr></thead>
                <tbody>
                  {reports.serp_features_report.map((row) => (
                    <tr key={row.keyword}>
                      <td>{row.keyword}</td>
                      <td>{(row.serp_features || []).map(serpFeatureLabel).filter(Boolean).join(', ') || 'none'}</td>
                      <td>{yesNoCell(row.featured_snippet)}</td>
                      <td>{yesNoCell(row.local_pack)}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            ) : (
              <p className="kr-muted">No SERP features stored yet. Check a keyword to collect them.</p>
            )}
            <h3>Tagged groups</h3>
            {Object.keys(reports.tagged_keyword_group_report || {}).length ? (
              <div className="kr-table-wrap"><table className="kr-table">
                <thead><tr><th>Tag or group</th><th>Keywords</th></tr></thead>
                <tbody>
                  {Object.entries(reports.tagged_keyword_group_report).map(([key, rows]) => (
                    <tr key={key}>
                      <td>{key}</td>
                      <td>{(rows || []).map((item) => `${item.keyword}${item.position != null ? ` #${item.position}` : ''}`).join(', ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
            ) : <p className="kr-muted">No tags or groups yet.</p>}
            <details className="kr-details">
              <summary>History, distribution, alerts, and formulas</summary>
              <h3>Position changes</h3>
              <p>{reports.position_changes_report.length ? reports.position_changes_report.map((row) => `${row.keyword}: ${row.change ?? 'unavailable'}`).join(' · ') : 'No comparable dated history yet.'}</p>
              <h3>Ranking distribution</h3>
              <p>{Object.entries(reports.ranking_distribution_report || {}).map(([key, value]) => `${key}: ${value}`).join(' · ')}</p>
              <h3>History</h3>
              {(reports.ranking_history_report || []).length ? (
                <div className="kr-table-wrap"><table className="kr-table">
                  <thead><tr><th>Checked at</th><th>Domain</th><th>Position</th><th>Status</th><th>Source</th></tr></thead>
                  <tbody>
                    {reports.ranking_history_report.slice(0, 40).map((row) => (
                      <tr key={row.id}>
                        <td>{row.checked_at}</td>
                        <td>{row.domain}</td>
                        <td>{row.position ?? '—'}</td>
                        <td>{row.position_status}</td>
                        <td>{row.source}</td>
                      </tr>
                    ))}
                  </tbody>
                </table></div>
              ) : <p className="kr-muted">No dated ranking observations stored.</p>}
              <h3>Alerts &amp; threshold crossings</h3>
              {alerts ? (
                <>
                  <p>Rules: {alerts.alerts.length}. Threshold-crossing events: {alerts.events.length}.</p>
                  {alerts.events.length > 0 ? (
                    <div className="kr-table-wrap"><table className="kr-table">
                      <thead><tr><th>Crossed at</th><th>Threshold</th><th>Current position</th><th>Message</th></tr></thead>
                      <tbody>
                        {alerts.events.map((event) => (
                          <tr key={event.id}>
                            <td>{event.created_at}</td>
                            <td>{event.threshold}</td>
                            <td>{event.current_position ?? 'unavailable'}</td>
                            <td>{event.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table></div>
                  ) : <p className="kr-muted">No threshold-crossing events yet.</p>}
                </>
              ) : <p className="kr-muted">Alerts unavailable.</p>}
              <h3>AI search mentions</h3>
              <p className="kr-muted">Stored mentions: {aiData ? (aiData.mention_count ?? (aiData.mentions || []).length) : 'unavailable'}. These are separate from Google ranking positions.</p>
              <ul>
                <li>{reports.top_ten_coverage.formula}</li>
                <li>{reports.visibility_report.formula} (ranking 1 = 1.00 down to 20 = 0.01; unranked/unavailable = 0).</li>
                <li>{reports.share_of_voice_report.formula}</li>
                <li>Ranking distribution buckets: 1-3, 4-10, 11-20, 21-50, 51-100, unranked_or_unavailable.</li>
                <li>Position change = previous_position - current_position (positive = improvement).</li>
              </ul>
            </details>
          </>
        )}
      </Status>
    </section>
  )
})

function Gsc() {
  const [propertyUrl, setPropertyUrl] = useState('https://example.com/')
  const [brand, setBrand] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [compareStart, setCompareStart] = useState('')
  const [compareEnd, setCompareEnd] = useState('')
  const [clicks, setClicks] = useState(20)
  const [impressions, setImpressions] = useState(1000)
  const [result, setResult] = useState(null)
  const [status, setStatus] = useState(null)
  const [report, setReport] = useState(null)
  const [propertyId, setPropertyId] = useState('')
  const [error, setError] = useState('')
  const [fetchingGsc, setFetchingGsc] = useState(false)

  async function loadStatus() {
    try { setStatus(await api('/api/module-01/gsc/status')) } catch (err) { setError(err.message) }
  }
  async function calc(event) {
    event.preventDefault()
    try { setResult(await api('/api/module-01/gsc/ctr', { method: 'POST', body: JSON.stringify({ clicks: Number(clicks), impressions: Number(impressions) }) })) } catch (err) { setError(err.message) }
  }
  async function addProperty(event) {
    event.preventDefault()
    try {
      const saved = await api('/api/module-01/gsc/properties', { method: 'POST', body: JSON.stringify({ property_url: propertyUrl }) })
      if (saved?.id) setPropertyId(saved.id)
      await loadStatus()
    } catch (err) { setError(err.message) }
  }
  async function loadReport(id) {
    setPropertyId(id)
    try {
      const params = new URLSearchParams()
      if (start) params.set('start', start)
      if (end) params.set('end', end)
      if (compareStart) params.set('compare_start', compareStart)
      if (compareEnd) params.set('compare_end', compareEnd)
      if (brand) params.set('brand', brand)
      setReport(await api(`/api/module-01/gsc/properties/${id}/reports?${params}`))
    } catch (err) { setError(err.message) }
  }
  async function fetchGsc(id = propertyId) {
    if (!id) { setError('Save a Search Console property first.'); return }
    setFetchingGsc(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (start) params.set('start', start)
      if (end) params.set('end', end)
      const result = await api(`/api/module-01/gsc/properties/${id}/refresh?${params}`, { method: 'POST' })
      if (result.status !== 'available') setError(result.message || 'Search Console data is unavailable.')
      if (result.report) setReport(result.report)
      await loadStatus()
    } catch (err) { setError(err.message) } finally { setFetchingGsc(false) }
  }
  useEffect(() => { loadStatus() }, [])
  return (
    <section className="kr-card">
      <h2>GSC Insights</h2>
      {status && <div className="kr-banner">Connection: {status.connected ? 'connected' : 'disconnected'}. {status.integration?.detail}</div>}
      <form className="kr-row" onSubmit={addProperty}>
        <input value={propertyUrl} onChange={(e) => setPropertyUrl(e.target.value)} placeholder="GSC property URL" />
        <button className="btn" type="submit">Save property</button>
      </form>
      <form className="kr-row" onSubmit={calc}>
        <input type="number" value={clicks} onChange={(e) => setClicks(e.target.value)} />
        <input type="number" value={impressions} onChange={(e) => setImpressions(e.target.value)} />
        <button className="btn pri" type="submit">Calculate CTR</button>
      </form>
      <div className="kr-row">
        <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        <input type="date" value={compareStart} onChange={(e) => setCompareStart(e.target.value)} />
        <input type="date" value={compareEnd} onChange={(e) => setCompareEnd(e.target.value)} />
        <input value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="Brand terms" />
      </div>
      {status?.properties?.map((item) => (
        <button key={item.id} className="btn" type="button" onClick={() => loadReport(item.id)}>{item.property_url}</button>
      ))}
      {propertyId && (
        <div className="kr-row">
          <button className="btn pri" type="button" onClick={() => fetchGsc()} disabled={fetchingGsc}>
            {fetchingGsc ? 'Fetching GSC…' : 'Fetch live Search Console'}
          </button>
        </div>
      )}
      {propertyId && (
        <ImportForm
          label="Import Search Console rows"
          buildPath={() => `/api/module-01/gsc/properties/${propertyId}/import`}
          buildBody={(payload) => payload}
          onDone={() => loadReport(propertyId)}
          rowsPlaceholder='[{"observed_date":"2026-12-29","query":"coffee beans","clicks":20,"impressions":1000}]'
        />
      )}
      {error && <p className="kr-error">{error}</p>}
      {result && <p>CTR: {result.ctr}% using {result.formula}</p>}
      {!report && <p className="kr-muted">No Search Console rows yet. Fetch live GSC when credentials are in backend/.env, or import an authorized export. Rows are never invented.</p>}
      {report && (
        <>
          <div className="kr-banner">{report.hidden_queries.note}</div>
          <p>Visible query clicks: {report.hidden_queries.visible_query_clicks}. Hidden/anonymized clicks: {report.hidden_queries.hidden_or_anonymized_clicks ?? 'totals not supplied'}.</p>
          <p>Average position: {report.search_performance_report?.average_position ?? 'unavailable'}.</p>
          <p>Top queries: {(report.top_queries || []).map((row) => `${row.query} (${row.clicks})`).join(', ') || 'none'}</p>
          <p>Top pages: {(report.top_pages || []).map((row) => `${row.page} (${row.clicks})`).join(', ') || 'none'}</p>
          <p>Devices: {Object.keys(report.device_report || {}).join(', ') || 'none'}</p>
          <p>Countries: {Object.keys(report.country_report || {}).join(', ') || 'none'}</p>
          <p>Search appearance: {Object.keys(report.search_appearance_report || {}).join(', ') || 'none'}</p>
          <p>Date trends: {Object.keys(report.date_trends || {}).join(', ') || 'none'}</p>
          <p>Branded queries: {(report.branded_queries || []).length}. Non-branded: {(report.non_branded_queries || []).length}.</p>
          {report.comparison && (
            <>
              <p>Declining queries: {(report.comparison.declining_queries || []).map((row) => row.query).join(', ') || 'none'}</p>
              <p>Declining pages: {(report.comparison.declining_pages || []).map((row) => row.page).join(', ') || 'none'}</p>
              <p>New queries: {(report.comparison.new_queries || []).join(', ') || 'none'}</p>
              <p>Lost queries: {(report.comparison.lost_queries || []).join(', ') || 'none'}</p>
            </>
          )}
        </>
      )}
    </section>
  )
}

function Analytics({ integrations }) {
  const gaConnected = integrations?.providers?.google_analytics?.status === 'connected'
  const [name, setName] = useState('My site')
  const [domain, setDomain] = useState('')
  const [site, setSite] = useState(null)
  const [sites, setSites] = useState([])
  const [dashboard, setDashboard] = useState(null)
  const [funnelName, setFunnelName] = useState('Signup')
  const [funnelSteps, setFunnelSteps] = useState('/,/pricing,/signup')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [error, setError] = useState('')
  const [fetchingGa, setFetchingGa] = useState(false)

  async function loadSites() {
    try {
      const items = (await api('/api/module-01/analytics/sites')).items || []
      setSites(items)
      if (!site && items.length) {
        setSite(items[0])
        await loadDashboard(items[0])
      }
    } catch (err) { setError(err.message) }
  }
  async function createSite(event) {
    event.preventDefault()
    try {
      const created = await api('/api/module-01/analytics/sites', { method: 'POST', body: JSON.stringify({ name, domain }) })
      setSite(created)
      await loadSites()
      await loadDashboard(created)
    } catch (err) { setError(err.message) }
  }
  async function collect(eventName = 'page_view') {
    if (!site) { setError('Create or select a site first before recording events.'); return }
    try {
      await api(`/api/module-01/analytics/sites/${site.id}/collect`, {
        method: 'POST',
        body: JSON.stringify({
          event_name: eventName,
          visitor_id: 'local',
          session_id: sessionId(),
          page_url: eventName === 'page_view' ? '/' : eventName,
          source: 'direct',
          device: 'desktop',
          browser: navigator.userAgent.includes('Chrome') ? 'chrome' : 'other',
          is_conversion: eventName === 'conversion',
        }),
      })
      await loadDashboard(site)
    } catch (err) { setError(err.message) }
  }
  async function loadDashboard(target = site) {
    if (!target) return
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    try { setDashboard(await api(`/api/module-01/analytics/sites/${target.id}/dashboard?${params}`)) }
    catch (err) { setError(err.message) }
  }
  async function fetchGa(target = site) {
    if (!target) { setError('Create or select a site first before fetching Google Analytics.'); return }
    setFetchingGa(true)
    setError('')
    const params = new URLSearchParams()
    if (start) params.set('start', start)
    if (end) params.set('end', end)
    try {
      const result = await api(`/api/module-01/analytics/sites/${target.id}/ga-refresh?${params}`, { method: 'POST' })
      if (result.status !== 'available') setError(result.message || 'Google Analytics data is unavailable.')
      await loadDashboard(target)
    } catch (err) { setError(err.message) } finally { setFetchingGa(false) }
  }
  async function createFunnel(event) {
    event.preventDefault()
    if (!site) return
    try {
      await api(`/api/module-01/analytics/sites/${site.id}/funnels`, {
        method: 'POST',
        body: JSON.stringify({ name: funnelName, steps: funnelSteps.split(',').map((item) => item.trim()).filter(Boolean) }),
      })
      await loadDashboard()
    } catch (err) { setError(err.message) }
  }
  useEffect(() => { loadSites() }, [])
  useEffect(() => {
    if (gaConnected && site) fetchGa(site)
  }, [gaConnected, site?.id])
  return (
    <section className="kr-card">
      <h2>Web Analytics</h2>
      <p className="kr-muted">First-party analytics, Search Console, and Google Analytics imports stay in separate sections.</p>
      <form className="kr-row" onSubmit={createSite}>
        <input value={name} onChange={(e) => setName(e.target.value)} />
        <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain" />
        <button className="btn pri" type="submit">Create site</button>
        <button className="btn" type="button" onClick={() => collect('page_view')}>Record page view</button>
        <button className="btn" type="button" onClick={() => collect('outbound_click')}>Record outbound click</button>
        <button className="btn" type="button" onClick={() => collect('conversion')}>Record conversion</button>
      </form>
      <div className="kr-row">
        <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        <button className="btn" type="button" onClick={() => loadDashboard()}>Apply date range</button>
        <button className="btn pri" type="button" onClick={() => fetchGa()} disabled={!site || fetchingGa}>{fetchingGa ? 'Fetching GA…' : 'Fetch live Google Analytics'}</button>
      </div>
      <div className="kr-banner">
        {gaConnected
          ? 'Google Analytics is connected. Live GA4 reports stay separate from first-party events.'
          : (integrations?.providers?.google_analytics?.detail || 'Google Analytics is disconnected. Add GA credentials in backend/.env. A single API key cannot read GA4 reports.')}
      </div>
      {sites.map((item) => (
        <button key={item.id} className="btn" type="button" onClick={() => { setSite(item); loadDashboard(item) }}>{item.domain}</button>
      ))}
      {site && (
        <ImportForm
          label="Import Google Analytics rows (separate from first-party events)"
          buildPath={() => `/api/module-01/analytics/sites/${site.id}/ga-import`}
          buildBody={(payload) => payload}
          onDone={() => loadDashboard(site)}
          rowsPlaceholder='[{"observed_date":"2026-12-29","metric_name":"sessions","dimension":"device","dimension_value":"mobile","metric_value":5}]'
        />
      )}
      {site && (
        <form className="kr-row" onSubmit={createFunnel}>
          <input value={funnelName} onChange={(e) => setFunnelName(e.target.value)} />
          <input value={funnelSteps} onChange={(e) => setFunnelSteps(e.target.value)} />
          <button className="btn" type="submit">Save funnel</button>
        </form>
      )}
      {error && <p className="kr-error">{error}</p>}
      {!dashboard && <p className="kr-muted">No first-party events yet.</p>}
      {dashboard && (
        <>
          <div className="kr-metrics">
            <Metric label="Page views" value={dashboard.page_views} />
            <Metric label="Unique visitors" value={dashboard.unique_visitors} />
            <Metric label="Sessions" value={dashboard.sessions} />
            <Metric label="Conversions" value={dashboard.conversions} />
            <Metric label="Outbound clicks" value={dashboard.outbound_clicks} />
          </div>
          <h4>Traffic sources</h4><KvList data={dashboard.traffic_sources} />
          <h4>Referrers</h4><KvList data={dashboard.referrers} />
          <h4>Landing pages</h4><KvList data={dashboard.landing_pages} />
          <h4>Exit pages</h4><KvList data={dashboard.exit_pages} />
          <h4>Devices</h4><KvList data={dashboard.devices} />
          <h4>Browsers</h4><KvList data={dashboard.browsers} />
          <h4>Countries</h4><KvList data={dashboard.countries} />
          <h4>Custom events</h4><KvList data={dashboard.custom_events} />
          <p>Funnels: {(dashboard.funnels || []).map((item) => `${item.name}: ${item.steps.map((step) => `${step.step}=${step.sessions}`).join(' → ')}`).join(' | ') || 'none'}</p>
          <div className="kr-banner">GA import: {dashboard.ga_import.status}. {dashboard.ga_import.detail}</div>
          {dashboard.ga_import?.totals && Object.keys(dashboard.ga_import.totals).length > 0 && (
            <div className="kr-metrics">
              <Metric label="GA users" value={dashboard.ga_import.totals.activeUsers} />
              <Metric label="GA sessions" value={dashboard.ga_import.totals.sessions} />
              <Metric label="GA page views" value={dashboard.ga_import.totals.screenPageViews} />
              <Metric label="GA conversions" value={dashboard.ga_import.totals.keyEvents ?? dashboard.ga_import.totals.conversions} />
            </div>
          )}
          {dashboard.ga_import?.breakdowns?.sessionDefaultChannelGroup && (
            <><h4>GA channels</h4><KvList data={dashboard.ga_import.breakdowns.sessionDefaultChannelGroup} /></>
          )}
          {dashboard.ga_import?.breakdowns?.landingPage && (
            <><h4>GA landing pages</h4><KvList data={dashboard.ga_import.breakdowns.landingPage} /></>
          )}
          {dashboard.ga_import?.breakdowns?.deviceCategory && (
            <><h4>GA devices</h4><KvList data={dashboard.ga_import.breakdowns.deviceCategory} /></>
          )}
          {dashboard.ga_import?.breakdowns?.country && (
            <><h4>GA countries</h4><KvList data={dashboard.ga_import.breakdowns.country} /></>
          )}
        </>
      )}
    </section>
  )
}

function PersonalKd() {
  const [domain, setDomain] = useState('')
  const [keyword, setKeyword] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [history, setHistory] = useState([])
  async function loadHistory() {
    try { setHistory((await api('/api/module-01/personal-kd/history')).items || []) } catch { setHistory([]) }
  }
  useEffect(() => { loadHistory() }, [])
  async function run(event) {
    event.preventDefault()
    setLoading(true)
    try {
      setResult(await api('/api/module-01/personal-kd', { method: 'POST', body: JSON.stringify({ domain, keyword }) }))
      setError('')
      await loadHistory()
    } catch (err) { setError(err.message) }
    setLoading(false)
  }
  return (
    <section className="kr-card">
      <h2>Personal Keyword Difficulty &amp; Topical Authority</h2>
      <p className="kr-muted">Enter a domain and one query to compare the general difficulty estimate with site-specific inputs and ranking strength. Ranking strength uses a stored Rank Tracker check first, then a live Google position from SerpAPI or DataForSEO. Missing domain or query pages are crawled first.</p>
      <form className="kr-row" onSubmit={run}>
        <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain" />
        <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="Keyword" />
        <button className="btn pri" type="submit" disabled={loading}>{loading ? 'Crawling and calculating…' : 'Calculate'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {result?.crawl?.message && <div className="kr-banner">{result.crawl.message}</div>}
      {result?.link_harvest?.stored_links > 0 && <div className="kr-banner">{result.link_harvest.message}</div>}
      {result && (
        <>
          <div className="kr-metrics">
            <Metric label="General KD" value={result.general_kd} />
            <Metric label="Personal KD (this domain)" value={result.personal_kd} />
            <Metric label="Topical authority" value={result.topical_authority?.score} />
            <Metric label="Ranking strength" value={result.factors.ranking_strength?.value} />
          </div>
          <div className="kr-banner">
            <strong>General KD:</strong> {result.general_kd ?? 'unavailable'} ({result.general_kd_detail?.difficulty_status || 'unavailable'}{result.general_kd_method?.startsWith?.('dataforseo') ? ', DataForSEO' : ', internal estimate'})
            {' | '}<strong>Personal KD for {result.domain}:</strong> {result.personal_kd ?? 'unavailable'}
            {' | '}<strong>Topical authority:</strong> {result.topical_authority?.score ?? 'unavailable'} ({result.topical_authority?.status || 'unavailable'})
          </div>
          <p>{result.recommendation}</p>
          <h3>Site-specific inputs</h3>
          <table className="kr-table">
            <thead><tr><th>Input</th><th>Value</th><th>Status</th></tr></thead>
            <tbody>
              {Object.entries(result.factors).map(([name, factor]) => (
                <tr key={name}><td>{name}</td><td>{factor.value ?? 'unavailable'}</td><td>{factor.status}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="kr-muted">
            Raw inputs: indexed domain pages = {result.site_inputs?.indexed_domain_pages ?? 0},
            matched keyword tokens = {result.site_inputs?.matched_keyword_tokens ?? 0}/{result.site_inputs?.keyword_tokens ?? 0},
            internal links = {result.site_inputs?.internal_links ?? 0},
            referring domains = {result.site_inputs?.referring_domains ?? 'unavailable'},
            latest rank position = {result.site_inputs?.latest_rank_position ?? (result.site_inputs?.ranking_status === 'not_in_top_results' ? 'not in top 100' : 'unavailable')}{result.site_inputs?.ranking_source ? ` (${result.site_inputs.ranking_source})` : ''}.
          </p>
          <p className="kr-muted">Missing signals: {(result.missing_signals || []).join(', ') || 'none'}</p>
          <p className="kr-muted">{result.disclaimer} {result.topical_authority?.disclaimer}</p>
        </>
      )}
      {history.length > 0 && (
        <>
          <h3>Saved queries — realistic terms first</h3>
          <table className="kr-table">
            <thead>
              <tr><th>Keyword</th><th>Domain</th><th>General KD</th><th>Personal KD</th><th>Easier by</th><th>Topical relevance</th><th>Ranking strength</th><th>Missing signals</th></tr>
            </thead>
            <tbody>
              {history.map((item) => (
                <tr key={item.id}>
                  <td>{item.keyword}</td>
                  <td>{item.domain}</td>
                  <td>{item.general_kd ?? 'unavailable'}</td>
                  <td>{item.personal_kd ?? 'unavailable'}</td>
                  <td>{item.personal_delta ?? 'unavailable'}</td>
                  <td>{item.topical_relevance ?? 'unavailable'}</td>
                  <td>{item.ranking_strength ?? 'unavailable'}</td>
                  <td>{(item.missing_signals || []).join(', ') || 'none'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}

function cannibalDomainKey(value) {
  const raw = String(value || '').trim().toLowerCase()
  if (!raw) return ''
  try {
    const host = raw.includes('://') ? new URL(raw).hostname : raw.split('/')[0]
    return host.replace(/^www\./, '')
  } catch {
    return raw.replace(/^www\./, '')
  }
}

function Cannibal() {
  const [domain, setDomain] = useState('')
  const [crawlUrls, setCrawlUrls] = useState('')
  const [cases, setCases] = useState([])
  const [indexedUrls, setIndexedUrls] = useState([])
  const [message, setMessage] = useState('')
  const [crawlMessage, setCrawlMessage] = useState('')
  const [error, setError] = useState('')
  const [crawling, setCrawling] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const loadSeq = useRef(0)
  async function loadCases(filterDomain) {
    const seq = ++loadSeq.current
    const query = filterDomain ? `?domain=${encodeURIComponent(filterDomain)}` : ''
    const data = await api(`/api/module-01/cannibalization${query}`)
    if (seq !== loadSeq.current) return
    setCases(data.cases || [])
  }
  useEffect(() => {
    loadCases('').catch(() => setCases([]))
  }, [])
  async function crawlPages(event) {
    event.preventDefault()
    setError(''); setCrawlMessage(''); setMessage(''); setCrawling(true)
    try {
      const urls = crawlUrls.split(/[\n,]/).map((item) => item.trim()).filter(Boolean)
      const data = await api('/api/module-01/cannibalization/crawl', {
        method: 'POST',
        body: JSON.stringify({ domain, urls }),
      })
      setCrawlMessage(data.message || '')
      setIndexedUrls(data.indexed_urls || [])
    } catch (err) { setError(err.message) }
    finally { setCrawling(false) }
  }
  async function run(event) {
    event.preventDefault()
    setAnalyzing(true)
    try {
      const data = await api('/api/module-01/cannibalization/run', { method: 'POST', body: JSON.stringify({ domain }) })
      setMessage(data.message || (
        data.status === 'ok'
          ? `Found ${data.count || 0} cannibalization case(s) for ${data.domain}. Shared brand titles and footer headings are ignored.`
          : ''
      ))
      setIndexedUrls(data.indexed_urls || [])
      setError('')
      await loadCases(data.domain || domain)
    } catch (err) { setError(err.message) }
    finally { setAnalyzing(false) }
  }
  async function review(id, review_status) {
    await api(`/api/module-01/cannibalization/${id}`, { method: 'PATCH', body: JSON.stringify({ review_status, notes: 'Reviewed in UI' }) })
    await loadCases(domain)
  }
  const severityRank = { high: 0, medium: 1, low: 2 }
  const statusRank = { open: 0, reviewed: 1, dismissed: 2 }
  const domainKey = cannibalDomainKey(domain)
  const visibleCases = cases.filter((item) => {
    if (item.review_status === 'dismissed') return false
    if (!domainKey) return true
    return cannibalDomainKey(item.domain) === domainKey
  })
  const visibleIndexedUrls = indexedUrls.filter((url) => !domainKey || cannibalDomainKey(url) === domainKey)
  const sorted = [...visibleCases].sort(
    (a, b) =>
      (statusRank[a.review_status] ?? 3) - (statusRank[b.review_status] ?? 3)
      || (severityRank[a.severity] ?? 3) - (severityRank[b.severity] ?? 3)
      || (b.similarity || 0) - (a.similarity || 0)
  )
  const openCases = visibleCases.filter((item) => item.review_status === 'open')
  const summary = {
    high: openCases.filter((item) => item.severity === 'high').length,
    medium: openCases.filter((item) => item.severity === 'medium').length,
    low: openCases.filter((item) => item.severity === 'low').length,
    reviewed: visibleCases.filter((item) => item.review_status === 'reviewed').length,
    dismissed: cases.filter((item) => item.review_status === 'dismissed').length,
  }
  return (
    <section className="kr-card">
      <h2>Cannibalization Report</h2>
      <p className="kr-muted">Enter a website, save its pages, then check those saved pages. The report needs at least 2 saved pages to compare URLs. Competing URL positions come from Rank Tracker history, then live Google results from SerpAPI or DataForSEO when a ranking source is connected.</p>
      <form className="kr-row" onSubmit={run}>
        <input
          value={domain}
          onChange={(e) => {
            setDomain(e.target.value)
            setCrawlMessage('')
            setMessage('')
            setIndexedUrls([])
            setError('')
          }}
          placeholder="Website, for example https://www.sap.com/"
        />
        <button className="btn pri" type="submit" disabled={crawling || analyzing}>{analyzing ? 'Checking saved pages…' : 'Check saved pages'}</button>
      </form>
      <form className="kr-row" onSubmit={crawlPages}>
        <textarea className="kr-textarea" rows="2" style={{ width: '100%' }} value={crawlUrls} onChange={(e) => setCrawlUrls(e.target.value)} placeholder="Optional: paste 1 to 5 page URLs from this website" />
        <button className="btn" type="submit" disabled={crawling || analyzing}>{crawling ? 'Saving pages… this can take a few minutes' : 'Save pages from this website'}</button>
      </form>
      {crawlMessage && <div className={`kr-banner${/needs at least 2|Could not save/.test(crawlMessage) ? ' warn' : ' ok'}`}>{crawlMessage}</div>}
      {message && <div className={`kr-banner${/needs at least 2|No pages are saved/.test(message) ? ' warn' : ''}`}>{message}</div>}
      {error && <p className="kr-error">{error}</p>}
      {cases.length > 0 && (
        <div className="kr-banner">
          <strong>{openCases.length} open case{openCases.length === 1 ? '' : 's'}</strong>
          {' · '}high {summary.high}, medium {summary.medium}, low {summary.low}
          {' · '}reviewed {summary.reviewed}, dismissed {summary.dismissed}
          {domain && <>{' · '}filtered to {domain}</>}
        </div>
      )}
      {!visibleCases.length && <p className="kr-muted">No competing pages to show yet. A shared keyword alone is not treated as cannibalization.</p>}
      {visibleIndexedUrls.length > 0 && (
        <div>
          <p className="kr-muted">Saved pages for this website:</p>
          <ul>{visibleIndexedUrls.map((url) => <li key={url}>{url}</li>)}</ul>
        </div>
      )}
      {sorted.map((item) => (
        <div key={item.id} className="kr-card">
          <strong>{item.keyword}</strong> · {item.domain} · {item.severity} · {item.review_status}
          <p>Similarity: {item.similarity}. First detected: {item.first_detected_at}. Last detected: {item.last_detected_at}.</p>
          <p>Evidence: {item.evidence?.reason || JSON.stringify(item.evidence)}</p>
          <ul>{(item.competing_urls || []).map((url) => <li key={url.url}>{url.url} · {url.title} · rank {url.ranking_position ?? url.ranking_status} · first {url.first_detected_at} · last {url.last_detected_at}</li>)}</ul>
          <p>History snapshots: {(item.history || []).length}</p>
          <button className="btn" type="button" onClick={() => review(item.id, 'reviewed')}>Mark reviewed</button>
          <button className="btn" type="button" onClick={() => review(item.id, 'dismissed')}>Dismiss</button>
        </div>
      ))}
    </section>
  )
}

function MapRank({ integrations }) {
  const [form, setForm] = useState({
    keyword: '',
    extraKeywords: '',
    latitude: 40.7128,
    longitude: -74.006,
    radius_km: 3,
    grid_size: 5,
    domain: '',
    business_name: '',
    location_label: 'New York',
  })
  const [project, setProject] = useState(null)
  const [projects, setProjects] = useState([])
  const [dateA, setDateA] = useState('')
  const [dateB, setDateB] = useState('')
  const [comparison, setComparison] = useState(null)
  const [error, setError] = useState('')
  const [checkMessage, setCheckMessage] = useState('')
  const [checking, setChecking] = useState(false)
  async function loadProjects() {
    try { setProjects((await api('/api/module-01/map-rank/projects')).items || []) } catch (err) { setError(err.message) }
  }
  async function create(event) {
    event.preventDefault()
    try {
      const created = await api('/api/module-01/map-rank/projects', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          keywords: form.extraKeywords.split(',').map((item) => item.trim()).filter(Boolean),
        }),
      })
      setProject(await api(`/api/module-01/map-rank/projects/${created.id}`))
      setCheckMessage(created.message || '')
      await loadProjects()
    } catch (err) { setError(err.message) }
  }
  async function openProject(id, keyword) {
    const params = new URLSearchParams()
    if (keyword) params.set('keyword', keyword)
    setCheckMessage('')
    setProject(await api(`/api/module-01/map-rank/projects/${id}?${params}`))
  }
  async function checkRankings() {
    if (!project) return
    setError(''); setCheckMessage(''); setChecking(true)
    try {
      const checked = await api(`/api/module-01/map-rank/projects/${project.id}/check`, {
        method: 'POST',
        body: JSON.stringify({ keyword: project.keyword }),
      })
      setProject(checked)
      setCheckMessage(checked.message || `Checked ${checked.checked || 0} map points.`)
    } catch (err) {
      setError(err.message)
    } finally {
      setChecking(false)
    }
  }
  async function compare(event) {
    event.preventDefault()
    if (!project) return
    try {
      setComparison(await api(`/api/module-01/map-rank/projects/${project.id}/compare?date_a=${dateA}&date_b=${dateB}`))
    } catch (err) { setError(err.message) }
  }
  useEffect(() => { loadProjects() }, [])
  const cells = project?.cells || []
  const size = Number(project?.grid_size || form.grid_size)
  return (
    <section className="kr-card">
      <h2>Map Rank Tracker</h2>
      <p className="kr-lead">Check Google Maps rank for a business across a local grid. Live ranks come from SerpAPI Google Maps first, then DataForSEO Google Maps when it is connected. Missing cells stay empty and are not invented.</p>
      <p className="kr-muted">{integrations?.providers?.google_maps_rankings?.connected ? 'A Maps ranking source is connected.' : 'Map ranks stay empty until SERP_API_KEY or DATAFORSEO_API_KEY is connected.'}</p>
      <form className="kr-row" onSubmit={create}>
        <input value={form.keyword} onChange={(e) => setForm({ ...form, keyword: e.target.value })} placeholder="Local keyword" required />
        <input value={form.extraKeywords} onChange={(e) => setForm({ ...form, extraKeywords: e.target.value })} placeholder="More keywords" />
        <input value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} placeholder="Business domain" />
        <input value={form.business_name} onChange={(e) => setForm({ ...form, business_name: e.target.value })} placeholder="Business name" />
        <input value={form.location_label} onChange={(e) => setForm({ ...form, location_label: e.target.value })} placeholder="Location" />
        <input type="number" step="0.0001" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: Number(e.target.value) })} />
        <input type="number" step="0.0001" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: Number(e.target.value) })} />
        <input type="number" value={form.radius_km} onChange={(e) => setForm({ ...form, radius_km: Number(e.target.value) })} />
        <input type="number" value={form.grid_size} onChange={(e) => setForm({ ...form, grid_size: Number(e.target.value) })} />
        <button className="btn pri" type="submit">Create grid</button>
      </form>
      {projects.map((item) => (
        <button key={item.id} className="btn" type="button" onClick={() => openProject(item.id)}>{item.keyword} · {item.radius_km} km</button>
      ))}
      {error && <p className="kr-error">{error}</p>}
      {project && (
        <>
          <p>{project.keyword} · {project.domain || project.business_name || 'business'} · {project.location_label || `${project.latitude}, ${project.longitude}`} · radius {project.radius_km} km · grid {project.grid_size}x{project.grid_size}</p>
          <p className="kr-muted">{project.disclaimer}</p>
          <div className="kr-row">
            {(project.keywords || []).map((item) => (
              <button key={item} className="btn" type="button" onClick={() => openProject(project.id, item)}>{item}</button>
            ))}
            <button className="btn pri" type="button" onClick={checkRankings} disabled={checking}>
              {checking ? 'Checking Google Maps…' : 'Check map rankings'}
            </button>
          </div>
          {checkMessage && <p className="kr-muted">{checkMessage}</p>}
          <form className="kr-row" onSubmit={compare}>
            <input type="date" value={dateA} onChange={(e) => setDateA(e.target.value)} />
            <input type="date" value={dateB} onChange={(e) => setDateB(e.target.value)} />
            <button className="btn" type="submit">Compare dates</button>
          </form>
          <ImportForm
            label="Import map ranking results"
            buildPath={() => `/api/module-01/map-rank/projects/${project.id}/import`}
            buildBody={(payload) => payload}
            onDone={() => openProject(project.id, project.keyword)}
            rowsPlaceholder='[{"row_index":1,"col_index":1,"keyword":"coffee shop","position":4,"tracked_at":"2026-12-29T10:00:00+00:00"}]'
          />
        </>
      )}
      <div className="kr-grid" style={{ gridTemplateColumns: `repeat(${size}, minmax(48px, 1fr))` }}>
        {cells.map((cell) => (
          <div key={`${cell.id}-${cell.keyword}`} className="kr-cell" title={`${cell.latitude}, ${cell.longitude} · ${cell.tracked_at || ''}`}>
            {cell.position ?? cell.position_status}
          </div>
        ))}
      </div>
      {comparison && <p>Compared {comparison.cells.length} cells. Missing rankings stay unavailable.</p>}
    </section>
  )
}

function metricDash(value) {
  return value === null || value === undefined || value === '' ? '—' : value
}

function Strategy() {
  const [name, setName] = useState('')
  const [listName, setListName] = useState('Saved keywords')
  const [keyword, setKeyword] = useState('')
  const [search, setSearch] = useState('')
  const [lists, setLists] = useState([])
  const [listDetail, setListDetail] = useState(null)
  const [importText, setImportText] = useState('')
  const [strategies, setStrategies] = useState([])
  const [strategyDetail, setStrategyDetail] = useState(null)
  const [moveTarget, setMoveTarget] = useState('')
  const [clusterKeywords, setClusterKeywords] = useState({})
  const [magicSeed, setMagicSeed] = useState('')
  const [magicMode, setMagicMode] = useState('matching')
  const [magicRows, setMagicRows] = useState([])
  const [magicMessage, setMagicMessage] = useState('')
  const [magicLoading, setMagicLoading] = useState(false)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const debouncedSearch = useDebouncedValue(search)

  async function refresh() {
    const [listData, strategyData] = await Promise.all([
      api('/api/module-01/lists'),
      api('/api/module-01/strategies'),
    ])
    const nextLists = listData.items || []
    const nextStrategies = strategyData.items || []
    setLists(nextLists)
    setStrategies(nextStrategies)
    return { lists: nextLists, strategies: nextStrategies }
  }

  async function runMagic(mode = magicMode) {
    const seed = magicSeed.trim()
    if (!seed) {
      setError('Enter a seed keyword for Magic Tool, for example laptop.')
      setMessage('')
      return
    }
    setMagicMode(mode)
    setMagicLoading(true)
    setError('')
    setMagicMessage('Finding matching keywords from saved records and indexed crawler pages...')
    try {
      const params = new URLSearchParams({
        q: seed,
        mode,
        market: 'default',
        language: 'en',
        limit: '50',
        sort: 'keyword',
      })
      const data = await api(`/api/module-01/magic-tool?${params}`)
      setMagicRows(data.items || [])
      setMagicMessage(
        data.message
        || `${(data.items || []).length} keyword(s) found. Volume and CPC come from DataForSEO when it is connected.`,
      )
    } catch (err) {
      setMagicRows([])
      setError(err.message)
      setMagicMessage('')
    } finally {
      setMagicLoading(false)
    }
  }

  async function saveMagicKeyword(row, addToStrategy = false) {
    const value = String(row?.keyword || '').trim()
    if (!value) return
    setError('')
    setMessage('')
    try {
      const target = await ensureList()
      await api(`/api/module-01/lists/${target.id}/items`, { method: 'POST', body: JSON.stringify({ keyword: value, keyword_id: row.id }) })
      await refresh()
      await openList(target.id)
      if (addToStrategy) {
        let plan = strategyDetail
        if (!plan) {
          const created = await api('/api/module-01/strategies', { method: 'POST', body: JSON.stringify({ name: `${magicSeed.trim() || value} plan` }) })
          await api(`/api/module-01/strategies/${created.id}/clusters`, { method: 'POST', body: JSON.stringify({ name: 'Pillar topic', suggested_pillar_page: `/${(magicSeed.trim() || value).toLowerCase().replace(/\s+/g, '-')}` }) })
          await api(`/api/module-01/strategies/${created.id}/clusters`, { method: 'POST', body: JSON.stringify({ name: 'Supporting topics' }) })
          await refresh()
          plan = await openStrategy(created.id)
        }
        const cluster = plan.clusters?.[0]
        if (cluster) {
          const saved = row.id ? row : await api('/api/module-01/keywords', { method: 'POST', body: JSON.stringify({ keyword: value }) })
          await api(`/api/module-01/strategies/clusters/${cluster.id}/items`, {
            method: 'POST',
            body: JSON.stringify({
              keyword_id: saved.id,
              role: (cluster.items || []).length ? 'supporting' : 'pillar',
              suggested_page: `/${value.replace(/\s+/g, '-')}`,
            }),
          })
          await openStrategy(plan.id)
        }
      }
      setMessage(addToStrategy ? `Saved "${value}" to the list and strategy.` : `Saved "${value}" to ${target.name}.`)
    } catch (err) { setError(err.message) }
  }

  async function saveAllMagicKeywords() {
    if (!magicRows.length) {
      setError('Run Magic Tool first.')
      return
    }
    setError('')
    try {
      const target = await ensureList()
      for (const row of magicRows) {
        await api(`/api/module-01/lists/${target.id}/items`, {
          method: 'POST',
          body: JSON.stringify({ keyword: row.keyword, keyword_id: row.id }),
        })
      }
      await refresh()
      await openList(target.id)
      setMessage(`Saved ${magicRows.length} Magic Tool keyword(s) to ${target.name}.`)
    } catch (err) { setError(err.message) }
  }

  async function buildStrategyFromList() {
    if (!listDetail) {
      setError('Open a list with keywords first.')
      return
    }
    if (!(listDetail.items || []).length) {
      setError('Add keywords to this list before building a strategy.')
      return
    }
    setBuilding(true)
    setError('')
    setMessage('')
    try {
      const created = await api('/api/module-01/strategies/from-list', {
        method: 'POST',
        body: JSON.stringify({ list_id: listDetail.id, name: name.trim() || `${listDetail.name} strategy` }),
      })
      await refresh()
      await openStrategy(created.id)
      setMessage(created.message || `Strategy "${created.name}" built from ${listDetail.name}.`)
    } catch (err) { setError(err.message) }
    finally { setBuilding(false) }
  }

  async function openList(id) {
    const detail = await api(`/api/module-01/lists/${id}`)
    setListDetail(detail)
    setListName(detail.name || 'Saved keywords')
    sessionStorage.setItem('kr_strategy_list', id)
    return detail
  }

  async function openStrategy(id) {
    const detail = await api(`/api/module-01/strategies/${id}`)
    setStrategyDetail(detail)
    sessionStorage.setItem('kr_strategy_plan', id)
    return detail
  }

  async function ensureList() {
    if (listDetail) return listDetail
    const existing = lists.find((item) => item.name === (listName.trim() || 'Saved keywords')) || lists[0]
    if (existing) return openList(existing.id)
    const created = await api('/api/module-01/lists', { method: 'POST', body: JSON.stringify({ name: listName.trim() || 'Saved keywords' }) })
    await refresh()
    return openList(created.id)
  }

  async function createList(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const created = await api('/api/module-01/lists', { method: 'POST', body: JSON.stringify({ name: listName.trim() || 'Saved keywords' }) })
      await refresh()
      await openList(created.id)
      setMessage(`List "${created.name}" is ready.`)
    } catch (err) { setError(err.message) }
  }

  async function renameList() {
    if (!listDetail) {
      setError('Open a list first.')
      return
    }
    setError('')
    try {
      await api(`/api/module-01/lists/${listDetail.id}`, { method: 'PATCH', body: JSON.stringify({ name: listName.trim() || listDetail.name }) })
      await refresh()
      await openList(listDetail.id)
      setMessage('List renamed.')
    } catch (err) { setError(err.message) }
  }

  async function saveKeyword(event) {
    event?.preventDefault()
    const value = keyword.trim()
    if (!value) {
      setError('Enter a keyword to save.')
      setMessage('')
      return
    }
    setError('')
    setMessage('')
    try {
      const target = await ensureList()
      await api(`/api/module-01/lists/${target.id}/items`, { method: 'POST', body: JSON.stringify({ keyword: value }) })
      setKeyword('')
      await openList(target.id)
      setMessage(`Saved "${value}" to ${target.name}.`)
    } catch (err) { setError(err.message) }
  }

  async function removeFromList(keywordId) {
    if (!listDetail) return
    setError('')
    try {
      await api(`/api/module-01/lists/${listDetail.id}/items/${keywordId}`, { method: 'DELETE' })
      await openList(listDetail.id)
      setMessage('Keyword removed from the list.')
    } catch (err) { setError(err.message) }
  }

  async function deleteOpenList() {
    if (!listDetail) {
      setError('Open a list first.')
      return
    }
    setError('')
    setMessage('')
    try {
      const listNameToDelete = listDetail.name
      await api(`/api/module-01/lists/${listDetail.id}`, { method: 'DELETE' })
      sessionStorage.removeItem('kr_strategy_list')
      setListDetail(null)
      const next = await refresh()
      if (next.lists[0]) await openList(next.lists[0].id)
      setMessage(`List "${listNameToDelete}" deleted.`)
    } catch (err) { setError(err.message) }
  }

  async function importList(event) {
    event.preventDefault()
    if (!importText.trim()) {
      setError('Paste keywords to import, one per line.')
      return
    }
    setError('')
    try {
      const target = await ensureList()
      const data = await api(`/api/module-01/lists/${target.id}/import`, {
        method: 'POST',
        body: JSON.stringify({ csv: importText }),
      })
      setImportText('')
      await openList(target.id)
      setMessage(`Imported ${data.imported ?? 0} keyword(s).`)
    } catch (err) { setError(err.message) }
  }

  async function exportList() {
    if (!listDetail) {
      setError('Open a list first.')
      return
    }
    setError('')
    try {
      const data = await api(`/api/module-01/lists/${listDetail.id}/export`)
      const blob = new Blob([data.csv], { type: 'text/csv' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = data.filename
      link.click()
      URL.revokeObjectURL(url)
      setMessage(`Exported ${data.filename}.`)
    } catch (err) { setError(err.message) }
  }

  async function moveListItem(keywordId) {
    if (!listDetail || !moveTarget) {
      setError('Choose a destination list first.')
      return
    }
    setError('')
    try {
      await api(`/api/module-01/lists/${listDetail.id}/items/move`, {
        method: 'POST',
        body: JSON.stringify({ keyword_id: keywordId, target_list_id: moveTarget }),
      })
      await openList(listDetail.id)
    } catch (err) { setError(err.message) }
  }

  async function createStrategy(event) {
    event.preventDefault()
    const planName = name.trim()
    if (!planName) {
      setError('Enter a strategy name, for example MacBook pages.')
      return
    }
    setError('')
    setMessage('')
    try {
      const created = await api('/api/module-01/strategies', { method: 'POST', body: JSON.stringify({ name: planName }) })
      await api(`/api/module-01/strategies/${created.id}/clusters`, { method: 'POST', body: JSON.stringify({ name: 'Pillar topic', suggested_pillar_page: `/${planName.toLowerCase().replace(/\s+/g, '-')}` }) })
      await api(`/api/module-01/strategies/${created.id}/clusters`, { method: 'POST', body: JSON.stringify({ name: 'Supporting topics' }) })
      await refresh()
      await openStrategy(created.id)
      setName('')
      setMessage(`Strategy "${planName}" created with a pillar topic and supporting topics.`)
    } catch (err) { setError(err.message) }
  }

  async function addClusterKeyword(clusterId, role = 'supporting', rawKeyword = keyword) {
    const value = String(rawKeyword || '').trim()
    if (!value) {
      setError('Type a keyword in this topic, then click Add.')
      return
    }
    if (!strategyDetail) {
      setError('Create or open a strategy first.')
      return
    }
    setError('')
    setMessage('')
    try {
      const saved = await api('/api/module-01/keywords', { method: 'POST', body: JSON.stringify({ keyword: value }) })
      await api(`/api/module-01/strategies/clusters/${clusterId}/items`, {
        method: 'POST',
        body: JSON.stringify({ keyword_id: saved.id, role, suggested_page: `/${value.replace(/\s+/g, '-')}` }),
      })
      const target = await ensureList()
      await api(`/api/module-01/lists/${target.id}/items`, { method: 'POST', body: JSON.stringify({ keyword: value }) })
      setKeyword('')
      setClusterKeywords((current) => ({ ...current, [clusterId]: '' }))
      await openList(target.id)
      await openStrategy(strategyDetail.id)
      setMessage(`Added "${value}" to the strategy.`)
    } catch (err) { setError(err.message) }
  }

  async function moveCluster(keywordId, fromCluster, toCluster) {
    setError('')
    try {
      await api('/api/module-01/strategies/items/move', {
        method: 'POST',
        body: JSON.stringify({ keyword_id: keywordId, from_cluster_id: fromCluster, to_cluster_id: toCluster }),
      })
      await openStrategy(strategyDetail.id)
    } catch (err) { setError(err.message) }
  }

  async function removeClusterKeyword(clusterId, keywordId, keywordLabel) {
    if (!strategyDetail) return
    setError('')
    setMessage('')
    try {
      await api(`/api/module-01/strategies/clusters/${clusterId}/items/${keywordId}`, { method: 'DELETE' })
      await openStrategy(strategyDetail.id)
      setMessage(`Removed "${keywordLabel}" from this topic.`)
    } catch (err) { setError(err.message) }
  }

  async function deleteOpenStrategy() {
    if (!strategyDetail) {
      setError('Open a strategy first.')
      return
    }
    setError('')
    setMessage('')
    try {
      const strategyName = strategyDetail.name
      await api(`/api/module-01/strategies/${strategyDetail.id}`, { method: 'DELETE' })
      sessionStorage.removeItem('kr_strategy_plan')
      setStrategyDetail(null)
      const next = await refresh()
      if (next.strategies[0]) await openStrategy(next.strategies[0].id)
      setMessage(`Strategy "${strategyName}" deleted.`)
    } catch (err) { setError(err.message) }
  }

  useEffect(() => {
    refresh()
      .then(async ({ lists: nextLists, strategies: nextStrategies }) => {
        const savedList = sessionStorage.getItem('kr_strategy_list')
        const savedPlan = sessionStorage.getItem('kr_strategy_plan')
        const listId = nextLists.find((item) => item.id === savedList)?.id
          || nextLists.find((item) => Number(item.item_count) > 0)?.id
          || nextLists[0]?.id
        const planId = nextStrategies.find((item) => item.id === savedPlan)?.id || nextStrategies[0]?.id
        if (listId) await openList(listId)
        if (planId) await openStrategy(planId)
      })
      .catch((err) => setError(err.message))
  }, [])

  const filteredItems = useMemo(
    () => (listDetail?.items || []).filter((item) => !debouncedSearch || item.keyword.toLowerCase().includes(debouncedSearch.toLowerCase())),
    [listDetail, debouncedSearch],
  )

  return (
    <section className="kr-card">
      <h2>Keyword Strategy Builder</h2>
      <p className="kr-lead">Find keywords with Magic Tool, save them in a list, then group them into a content plan. This page organizes keywords. It does not check Google rankings. Magic Tool uses DataForSEO keyword ideas, volume, CPC, and Keyword Difficulty when the API key is connected.</p>
      <div className="kr-banner">
        Magic Tool uses DataForSEO keyword ideas, volume, CPC, and Keyword Difficulty when connected, plus saved keywords and indexed crawler pages. Missing volume, CPC, or KD stay empty and are not invented. Build strategy from list groups related saved keywords into topics.
      </div>
      {error && <p className="kr-error">{error}</p>}
      {message && <p className="kr-banner ok">{message}</p>}

      <h3>Magic Tool</h3>
      <form
        className="kr-simple two"
        onSubmit={(event) => {
          event.preventDefault()
          runMagic(magicMode)
        }}
      >
        <label className="kr-field">
          <span>Seed keyword</span>
          <input value={magicSeed} onChange={(e) => setMagicSeed(e.target.value)} placeholder="laptop" />
          <small>Search Matching terms, Questions, Also rank for, or People also talk about.</small>
        </label>
        <button className="btn pri" type="submit" disabled={magicLoading}>{magicLoading ? 'Searching…' : 'Find keywords'}</button>
      </form>
      <div className="kr-row">
        {KEYWORD_IDEA_TABS.map(([mode, label]) => (
          <button key={mode} className={`btn${magicMode === mode ? ' pri' : ''}`} type="button" onClick={() => runMagic(mode)} disabled={magicLoading}>
            {label}
          </button>
        ))}
        <button className="btn" type="button" onClick={saveAllMagicKeywords} disabled={!magicRows.length}>Save all to list</button>
      </div>
      {magicMessage && <p className="kr-muted">{magicMessage}</p>}
      {magicRows.length > 0 && (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead><tr><th>Keyword</th><th>Intent</th><th>KD</th><th>Volume</th><th>CPC</th><th></th></tr></thead>
            <tbody>
              {magicRows.map((item) => (
                <tr key={item.id || item.normalized_keyword}>
                  <td><strong>{item.keyword}</strong></td>
                  <td>{item.intent || '—'}</td>
                  <td>{metricDash(item.difficulty)}</td>
                  <td>{metricDash(item.search_volume)}</td>
                  <td>{metricDash(item.cpc)}</td>
                  <td>
                    <button className="btn" type="button" onClick={() => saveMagicKeyword(item, false)}>Save to list</button>
                    <button className="btn" type="button" onClick={() => saveMagicKeyword(item, true)}>Add to strategy</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <form className="kr-simple two" onSubmit={saveKeyword}>
        <label className="kr-field">
          <span>Keyword</span>
          <input value={keyword} onChange={(e) => setKeyword(e.target.value)} placeholder="macbook air" />
          <small>Save this keyword to your list, then add it to a strategy topic.</small>
        </label>
        <button className="btn pri" type="submit">Save keyword</button>
      </form>

      <h3>Saved keywords</h3>
      {lists.length > 0 && (
        <div className="kr-saved">
          <span>Your lists</span>
          <div className="kr-row">
            {lists.map((item) => (
              <button key={item.id} className={`btn${listDetail?.id === item.id ? ' on' : ''}`} type="button" onClick={() => openList(item.id)}>
                {item.name} ({item.item_count ?? 0})
              </button>
            ))}
          </div>
        </div>
      )}
      {listDetail ? (
        <>
          <div className="kr-row">
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter saved keywords" />
            <button className="btn pri" type="button" onClick={buildStrategyFromList} disabled={building}>
              {building ? 'Building…' : 'Build strategy from list'}
            </button>
            <button className="btn" type="button" onClick={exportList}>Export list</button>
            <button className="btn" type="button" onClick={deleteOpenList}>Delete list</button>
          </div>
          {filteredItems.length ? (
            <div className="kr-table-wrap">
              <table className="kr-table">
                <thead><tr><th>Keyword</th><th>Intent</th><th>Volume</th><th>CPC</th><th>KD</th><th></th></tr></thead>
                <tbody>
                  {filteredItems.map((item) => (
                    <tr key={item.id}>
                      <td><strong>{item.keyword}</strong></td>
                      <td>{item.intent || '—'}</td>
                      <td>{metricDash(item.search_volume)}</td>
                      <td>{metricDash(item.cpc)}</td>
                      <td>{metricDash(item.difficulty)}</td>
                      <td>
                        {(strategyDetail?.clusters || []).map((cluster, index) => (
                          <button
                            key={cluster.id}
                            className="btn"
                            type="button"
                            onClick={() => addClusterKeyword(cluster.id, index === 0 ? 'pillar' : 'supporting', item.keyword)}
                          >
                            Add to {cluster.name}
                          </button>
                        ))}
                        <button className="btn" type="button" onClick={() => removeFromList(item.id)}>Remove</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="kr-muted">{(listDetail.items || []).length ? 'No keywords match this filter.' : 'No keywords in this list yet. Use Magic Tool or Save keyword.'}</p>
          )}
        </>
      ) : (
        <p className="kr-muted">No list yet. Saving a keyword will create a Saved keywords list for you.</p>
      )}

      <h3>Content strategy</h3>
      <form className="kr-simple two" onSubmit={createStrategy}>
        <label className="kr-field">
          <span>Strategy name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="MacBook pages" />
          <small>Create an empty plan, or use Build strategy from list to group saved keywords automatically.</small>
        </label>
        <button className="btn pri" type="submit">Create strategy</button>
      </form>
      {strategies.length > 0 && (
        <div className="kr-saved">
          <span>Your strategies</span>
          <div className="kr-row">
            {strategies.map((item) => (
              <button key={item.id} className={`btn${strategyDetail?.id === item.id ? ' on' : ''}`} type="button" onClick={() => openStrategy(item.id)}>
                {item.name}
              </button>
            ))}
          </div>
        </div>
      )}
      {strategyDetail && (
        <div className="kr-row">
          <strong>Open strategy: {strategyDetail.name}</strong>
          <button className="btn" type="button" onClick={deleteOpenStrategy}>Delete strategy</button>
        </div>
      )}
      {strategyDetail ? strategyDetail.clusters.map((cluster, index) => (
        <div key={cluster.id} className="kr-cluster">
          <strong>{cluster.name}</strong>
          <p className="kr-muted">
            {index === 0
              ? 'Main keyword for this plan. Example: laptop. Suggested page: '
              : 'Related keywords that support the pillar. Example: gaming laptop, laptop price. Suggested page: '}
            {cluster.suggested_pillar_page || 'set after you add a keyword'}
          </p>
          <form
            className="kr-row"
            onSubmit={(event) => {
              event.preventDefault()
              addClusterKeyword(cluster.id, index === 0 ? 'pillar' : 'supporting', clusterKeywords[cluster.id] || '')
            }}
          >
            <input
              value={clusterKeywords[cluster.id] || ''}
              onChange={(e) => setClusterKeywords((current) => ({ ...current, [cluster.id]: e.target.value }))}
              placeholder={index === 0 ? 'laptop' : 'gaming laptop'}
            />
            <button className="btn pri" type="submit">Add to {cluster.name}</button>
          </form>
          {(cluster.items || []).length ? (
            <ul>
              {(cluster.items || []).map((item) => (
                <li key={item.id}>
                  {item.keyword?.keyword || item.keyword_id} · {item.role} · {item.suggested_page || 'no page suggestion'}
                  {strategyDetail.clusters[index + 1] && (
                    <button className="btn" type="button" onClick={() => moveCluster(item.keyword_id, cluster.id, strategyDetail.clusters[index + 1].id)}>Move to next topic</button>
                  )}
                  <button className="btn" type="button" onClick={() => removeClusterKeyword(cluster.id, item.keyword_id, item.keyword?.keyword || item.keyword_id)}>Remove</button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="kr-muted">No keywords in this topic yet. Type a keyword above and click Add.</p>
          )}
        </div>
      )) : (
        <p className="kr-muted">No strategy open yet. Create one to plan pillar and supporting pages.</p>
      )}

      <details className="kr-details">
        <summary>More options</summary>
        <form className="kr-row" onSubmit={createList}>
          <input value={listName} onChange={(e) => setListName(e.target.value)} placeholder="List name" />
          <button className="btn" type="submit">Create list</button>
          <button className="btn" type="button" onClick={renameList}>Rename open list</button>
        </form>
        <form className="kr-row" onSubmit={importList}>
          <input value={importText} onChange={(e) => setImportText(e.target.value)} placeholder="Import keywords, one per line or CSV" />
          <button className="btn" type="submit">Import list</button>
        </form>
        {listDetail && lists.length > 1 && (
          <div className="kr-row">
            <select value={moveTarget} onChange={(e) => setMoveTarget(e.target.value)}>
              <option value="">Move keyword to list</option>
              {lists.filter((item) => item.id !== listDetail.id).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
            {(listDetail.items || []).map((item) => (
              <button key={item.id} className="btn" type="button" onClick={() => moveListItem(item.id)}>Move {item.keyword}</button>
            ))}
          </div>
        )}
      </details>
    </section>
  )
}

function AiVisibility() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [checkForm, setCheckForm] = useState({ prompt: '', brand: '', domain: '' })
  const [checkResult, setCheckResult] = useState(null)
  const [checking, setChecking] = useState(false)
  useEffect(() => {
    api('/api/module-01/ai-visibility').then(setData).catch((err) => setError(err.message))
  }, [])
  async function runCheck(event) {
    event.preventDefault()
    setChecking(true)
    setError('')
    try {
      const result = await api('/api/module-01/ai-visibility/check', {
        method: 'POST',
        body: JSON.stringify({
          prompt: checkForm.prompt,
          brand: checkForm.brand || undefined,
          domain: checkForm.domain || undefined,
        }),
      })
      setCheckResult(result)
      setData(await api('/api/module-01/ai-visibility'))
    } catch (err) { setError(err.message) } finally { setChecking(false) }
  }
  return (
    <section className="kr-card">
      <h2>AI Search Visibility</h2>
      {error && <p className="kr-error">{error}</p>}
      {data && (
        <>
          <div className="kr-banner">{data.disclaimer}</div>
          <p>Status: {data.status}</p>
          <h3>Check AI answer</h3>
          <form className="kr-row" onSubmit={runCheck}>
            <input value={checkForm.prompt} onChange={(e) => setCheckForm({ ...checkForm, prompt: e.target.value })} placeholder="Prompt, e.g. best espresso machine for home" />
            <input value={checkForm.brand} onChange={(e) => setCheckForm({ ...checkForm, brand: e.target.value })} placeholder="Brand name (optional)" />
            <input value={checkForm.domain} onChange={(e) => setCheckForm({ ...checkForm, domain: e.target.value })} placeholder="Domain (optional)" />
            <button className="btn pri" type="submit" disabled={checking || !checkForm.prompt.trim()}>{checking ? 'Checking…' : 'Check'}</button>
          </form>
          {checkResult && (
            <div className="kr-banner">
              {checkResult.status !== 'available' ? (
                <span>{checkResult.message || 'AI answer unavailable.'}</span>
              ) : (
                <>
                  <strong>Mention: {checkResult.mentioned ? checkResult.mention_type : 'none'}</strong>
                  {checkResult.cited_url && <>{' · '}Cited: {checkResult.cited_url}</>}
                  {checkResult.competitor && <>{' · '}Competitors cited: {checkResult.competitor}</>}
                  {' · '}Source: {checkResult.provider || 'unavailable'}
                  {checkResult.model && <>{' · '}Model: {checkResult.model}</>}
                  {' · '}Citations: {checkResult.citation_status || (checkResult.sources?.length ? 'available' : 'unavailable')}
                  {checkResult.message && <p className="kr-muted" style={{ margin: '8px 0 0' }}>{checkResult.message}</p>}
                  {checkResult.grounding_note && <p className="kr-muted" style={{ margin: '8px 0 0' }}>{checkResult.grounding_note}</p>}
                  <pre style={{ whiteSpace: 'pre-wrap', maxHeight: 320, overflowY: 'auto', margin: '8px 0 0', fontFamily: 'inherit' }}>{checkResult.answer}</pre>
                  {checkResult.sources?.length > 0 && (
                    <p className="kr-muted" style={{ margin: '8px 0 0' }}>Sources: {checkResult.sources.map((item) => item.url).filter(Boolean).join(' · ')}</p>
                  )}
                </>
              )}
            </div>
          )}
          <p>Mentions: {data.mention_count ?? data.mentions.length}. Brand mentions: {data.brand_mentions ?? 'unavailable'}.</p>
          {data.history?.length > 0 && (
            <p>History: {data.history.map((item) => `${item.date}: ${item.mentions}`).join(' · ')}</p>
          )}
          {!data.mentions.length && <p className="kr-muted">No AI mentions stored. This metric is separate from Google rankings.</p>}
          <ImportForm
            label="Import AI answer mentions"
            buildPath={() => '/api/module-01/ai-visibility/import'}
            buildBody={(payload) => payload}
            onDone={() => api('/api/module-01/ai-visibility').then(setData)}
            rowsPlaceholder='[{"platform":"example-ai","prompt":"best coffee","mention_type":"brand","brand":"Coffee","cited_url":"https://coffee.example/"}]'
          />
          <table className="kr-table">
            <thead><tr><th>Platform</th><th>Prompt</th><th>Type</th><th>Brand</th><th>Cited URL</th><th>Competitor</th><th>Date</th></tr></thead>
            <tbody>
              {data.mentions.map((item) => (
                <tr key={item.id}>
                  <td>{item.platform}</td>
                  <td>
                    {item.prompt}
                    {item.citation?.answer && (
                      <details>
                        <summary>Answer</summary>
                        <pre style={{ whiteSpace: 'pre-wrap', maxHeight: 180, overflowY: 'auto', margin: '6px 0 0', fontFamily: 'inherit' }}>{item.citation.answer}</pre>
                      </details>
                    )}
                  </td>
                  <td>{item.mention_type}</td>
                  <td>{item.brand || '—'}</td>
                  <td>{item.cited_url || '—'}</td>
                  <td>{item.competitor || '—'}</td>
                  <td>{item.tracked_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  )
}

function formatObservedAt(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? String(value) : date.toISOString().slice(0, 10)
}

function RatingCard({ title, rating, note }) {
  const withheld = rating?.score == null
  const score = withheld ? '—' : rating.score
  const signals = rating?.signals
  return (
    <div className="kr-metric">
      <span>{title}</span>
      <strong className={withheld ? 'is-unavailable' : ''}>{score}</strong>
      <small>
        Provider: {rating?.provider || '—'}
        <br />
        Scale: {rating?.scale || '0-100'}
        <br />
        Observed: {formatObservedAt(rating?.observed_at)}
        <br />
        Status: {rating?.status || 'unlicensed'}
        {rating?.message && (
          <>
            <br />
            {rating.message}
          </>
        )}
        {signals && (
          <>
            {signals.referring_domains != null && (
              <>
                <br />
                Referring domains: {signals.referring_domains}
              </>
            )}
            {signals.inbound_links != null && (
              <>
                <br />
                Inbound links: {signals.inbound_links}
              </>
            )}
            {signals.dofollow_links != null && (
              <>
                <br />
                Dofollow: {signals.dofollow_links}
              </>
            )}
            {signals.internal_inbound_links != null && (
              <>
                <br />
                Internal inbound: {signals.internal_inbound_links}
              </>
            )}
            {signals.internal_source_hosts != null && (
              <>
                <br />
                Internal sources: {signals.internal_source_hosts}
              </>
            )}
            {signals.total_results != null && (
              <>
                <br />
                Google mention results: {signals.total_results}
              </>
            )}
            {signals.organic_count != null && (
              <>
                <br />
                Organic rows: {signals.organic_count}
              </>
            )}
            {signals.verified_links != null && (
              <>
                <br />
                Verified hrefs: {signals.verified_links}
              </>
            )}
            {signals.position != null && (
              <>
                <br />
                SERP position: {signals.position}
              </>
            )}
          </>
        )}
      </small>
      {note && <small>{note}</small>}
    </div>
  )
}

function EmptyTable({ message }) {
  return <p className="kr-muted">{message}</p>
}

function AhrefsLiveReport({ data }) {
  if (!data) return null
  const metrics = data.stats?.metrics || {}
  const backlinks = data.backlinks?.items || []
  const refs = data.refs?.items || []
  return (
    <div>
      <h3>Ahrefs Site Explorer</h3>
      <p className="kr-muted">
        Public Ahrefs keys fill Domain Rating only. URL Rating and backlinks stay empty
        unless the key has Site Explorer access. Scores are not invented.
      </p>
      {data.rating?.domain_rating != null && (
        <p className="kr-muted">
          <a href={data.rating.attribution_url || 'https://ahrefs.com/'} target="_blank" rel="noreferrer">
            {data.rating.attribution || 'Domain Rating by Ahrefs'}
          </a>
        </p>
      )}
      {(data.rating?.message || data.urlRating?.message || data.backlinks?.message) && (
        <p className="kr-muted">
          {data.rating?.message || data.urlRating?.message || data.backlinks?.message}
        </p>
      )}
      <div className="kr-metrics">
        <p>DR: {data.rating?.domain_rating ?? '—'}</p>
        <p>UR: {data.urlRating?.url_rating ?? '—'}</p>
        <p>Live backlinks: {metrics.live ?? '—'}</p>
        <p>Live referring domains: {metrics.live_refdomains ?? '—'}</p>
      </div>
      {backlinks.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>From</th>
                <th>To</th>
                <th>Anchor</th>
                <th>Nofollow</th>
              </tr>
            </thead>
            <tbody>
              {backlinks.map((row) => (
                <tr key={`${row.source_url}-${row.target_url}`}>
                  <td>{row.source_url}</td>
                  <td>{row.target_url}</td>
                  <td>{row.anchor_text || '—'}</td>
                  <td>{row.nofollow ? 'nofollow' : 'dofollow'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No Ahrefs backlinks yet." />
      )}
      {refs.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Referring domain</th>
                <th>DR</th>
                <th>Backlinks</th>
              </tr>
            </thead>
            <tbody>
              {refs.map((row) => (
                <tr key={row.referring_domain}>
                  <td>{row.referring_domain}</td>
                  <td>{row.domain_rating ?? '—'}</td>
                  <td>{row.backlinks ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  )
}

function CrawlerBacklinkReport({ profile, crawl, discovery, ahrefs }) {
  if (!profile) return null
  const found = discovery || crawl?.backlink_discovery
  return (
    <>
      {crawl?.message && <p className="kr-banner">{crawl.message}</p>}
      {tavilyPerfLine(crawl) && (
        <p className="kr-muted">Tavily experiment (not production): {tavilyPerfLine(crawl)}. Extra URLs are fetched by the local crawler for real HTML links.</p>
      )}
      {tavilyPerfLine(found) && (
        <p className="kr-muted">Mention search speed: {tavilyPerfLine(found)}.</p>
      )}
      {crawl?.results?.length > 0 && crawl.pages_indexed === 0 && (
        <p className="kr-muted">
          {crawl.results.map((row) => `${row.url}: ${row.ok ? 'saved' : (row.reason || 'failed')}`).join(' · ')}
        </p>
      )}
      {ahrefs && (
        <>
          <h3>Ahrefs backlinks</h3>
          <p className="kr-muted">
            {ahrefs.message || 'Ahrefs rows are stored in the same inbound index as the crawler.'}
          </p>
          <p className="kr-muted">
            Stored: {ahrefs.stored_links ?? ahrefs.count ?? 0}
            {' · '}Referring domains: {ahrefs.referring_domains?.count ?? ahrefs.referring_domains?.items?.length ?? 0}
          </p>
          {ahrefs.domain_rating?.domain_rating != null && (
            <p className="kr-muted">
              <a href={ahrefs.attribution_url || 'https://ahrefs.com/'} target="_blank" rel="noreferrer">
                {ahrefs.attribution || 'Domain Rating by Ahrefs'}
              </a>
              {': '}{ahrefs.domain_rating.domain_rating}
            </p>
          )}
        </>
      )}
      {found && (
        <>
          <h3>Discovered backlinks</h3>
          <p className="kr-muted">
            {found.message || 'Measured backlinks only. Mentions without an href are not stored as links.'}
            {found.cached ? ' Showing cached discovery from this process.' : ''}
          </p>
          <p className="kr-muted">
            Query: {found.query || '—'}
            {' · '}SERP: {found.serp?.provider || '—'} ({found.serp?.candidates ?? 0} candidates)
            {' · '}Live-verified hrefs: {found.verified_links ?? 0}
            {' · '}Mentions without href: {found.mention_only ?? 0}
            {' · '}DataForSEO index: {found.index?.stored_links ?? 0} ({found.index?.status || 'skipped'})
          </p>
        </>
      )}
      <h3>Indexed pages</h3>
      {profile.indexed_pages?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Page</th>
                <th>Title</th>
                <th>Status</th>
                <th>Crawl</th>
                <th>Inlinks</th>
              </tr>
            </thead>
            <tbody>
              {profile.indexed_pages.map((row) => (
                <tr key={row.url}>
                  <td>{row.url}</td>
                  <td>{row.title || '—'}</td>
                  <td>{row.http_status ?? '—'}</td>
                  <td>{row.crawl_status || '—'}</td>
                  <td>{row.inlink_count ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No crawled pages for this domain yet." />
      )}

      <h3>Strong pages</h3>
      <p className="kr-muted">Ranked from crawler inbound links, including same-domain links.</p>
      {profile.strong_pages?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Page</th>
                <th>Strength</th>
                <th>External inbound</th>
                <th>Internal inbound</th>
                <th>Referring domains</th>
              </tr>
            </thead>
            <tbody>
              {profile.strong_pages.map((page) => (
                <tr key={page.url}>
                  <td><strong>{page.url}</strong></td>
                  <td>{page.internal_page_strength ?? '—'}</td>
                  <td>{page.inbound_links ?? '—'}</td>
                  <td>{page.internal_inbound_links ?? '—'}</td>
                  <td>{page.referring_domains ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message={profile.empty_message || 'No crawled pages with inbound links.'} />
      )}

      <h3>Referring domains</h3>
      {profile.referring_domains?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Referring domain</th>
                <th>Inbound links</th>
                <th>Dofollow</th>
              </tr>
            </thead>
            <tbody>
              {profile.referring_domains.map((row) => (
                <tr key={row.referring_domain}>
                  <td>{row.referring_domain}</td>
                  <td>{row.inbound_links}</td>
                  <td>{row.dofollow_links}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No external referring domains yet. Ahrefs Site Explorer rows appear here on crawl when the key allows it. Mentions without a link are not backlinks." />
      )}

      <h3>Inbound links</h3>
      {profile.inbound_links?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Source domain</th>
                <th>Target</th>
                <th>Follow</th>
                <th>Anchor</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {profile.inbound_links.map((row, index) => (
                <tr key={`${row.source_url}-${row.target_url}-${index}`}>
                  <td>{row.source_url}</td>
                  <td>{row.source_domain || '—'}</td>
                  <td>{row.target_url}</td>
                  <td>{row.nofollow ? 'nofollow' : 'dofollow'}</td>
                  <td>{row.anchor_text || '—'}</td>
                  <td>{row.discovery_source || 'crawler'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No external inbound links yet. Show ratings stores Ahrefs backlinks here when the key has Site Explorer access. Public keys cannot list backlinks." />
      )}

      <h3>Internal links</h3>
      {profile.internal_links?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Target</th>
                <th>Follow</th>
                <th>Anchor</th>
              </tr>
            </thead>
            <tbody>
              {profile.internal_links.map((row, index) => (
                <tr key={`${row.source_url}-${row.target_url}-${index}`}>
                  <td>{row.source_url}</td>
                  <td>{row.target_url}</td>
                  <td>{row.nofollow ? 'nofollow' : 'dofollow'}</td>
                  <td>{row.anchor_text || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No same-domain links yet. Crawl the site to build its internal graph." />
      )}

      <h3>Outbound links</h3>
      {profile.outbound_domains?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Outbound domain</th>
                <th>Links</th>
                <th>Nofollow</th>
              </tr>
            </thead>
            <tbody>
              {profile.outbound_domains.map((row) => (
                <tr key={row.domain}>
                  <td>{row.domain}</td>
                  <td>{row.outbound_links}</td>
                  <td>{row.nofollow_links}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No outbound links stored for this domain." />
      )}
      {profile.outbound_links?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Target</th>
                <th>Follow</th>
                <th>Anchor</th>
              </tr>
            </thead>
            <tbody>
              {profile.outbound_links.map((row, index) => (
                <tr key={`${row.source_url}-${row.target_url}-${index}`}>
                  <td>{row.source_url}</td>
                  <td>{row.target_url}</td>
                  <td>{row.nofollow ? 'nofollow' : 'dofollow'}</td>
                  <td>{row.anchor_text || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <h3>Crawler risk signals</h3>
      {profile.risk_signals?.length ? (
        <div className="kr-table-wrap">
          <table className="kr-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Target</th>
                <th>Reasons</th>
              </tr>
            </thead>
            <tbody>
              {profile.risk_signals.map((row, index) => (
                <tr key={`${row.source_url}-${row.target_url}-${index}`}>
                  <td>{row.source_url}</td>
                  <td>{row.target_url}</td>
                  <td>{(row.reasons || []).join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyTable message="No crawler-evident risks yet (nofollow inbound or broken crawled targets)." />
      )}
    </>
  )
}

function formatDelta(delta) {
  if (!delta) return '—'
  const value = delta.delta
  if (value == null) return '—'
  return value > 0 ? `+${value}` : String(value)
}

function DrUr() {
  const [domain, setDomain] = useState('coffee.example')
  const [url, setUrl] = useState('')
  const [left, setLeft] = useState('coffee.example')
  const [right, setRight] = useState('tea.example')
  const [leftUrl, setLeftUrl] = useState('')
  const [rightUrl, setRightUrl] = useState('')
  const [result, setResult] = useState(null)
  const [comparison, setComparison] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [importMetric, setImportMetric] = useState('dr')
  const [importTarget, setImportTarget] = useState('coffee.example')
  const [importScore, setImportScore] = useState('')
  const [importProvider, setImportProvider] = useState('')
  const [importSource, setImportSource] = useState('authorized_import')
  const [importDate, setImportDate] = useState('')
  const [importMessage, setImportMessage] = useState('')
  const [ahrefsStatus, setAhrefsStatus] = useState(null)
  const [ahrefsLive, setAhrefsLive] = useState(null)

  const profile = result?.crawler_profile
  const history = result?.observation_history

  useEffect(() => {
    api('/api/module-02/ahrefs/status').then(setAhrefsStatus).catch(() => setAhrefsStatus(null))
  }, [])

  async function lookup(event) {
    event?.preventDefault()
    await crawlSite()
  }

  async function crawlSite(event) {
    event?.preventDefault()
    setBusy(true)
    setError('')
    setComparison(null)
    try {
      const target = domain.trim()
      const page = url.trim()
      setResult(await api('/api/module-02/dr-ur/crawl', {
        method: 'POST',
        body: JSON.stringify({
          domain: target,
          url: page || (target.includes('/') || target.includes('://') ? target : undefined),
        }),
      }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function compare(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const params = new URLSearchParams({ left: left.trim(), right: right.trim() })
      if (leftUrl.trim()) params.set('left_url', leftUrl.trim())
      if (rightUrl.trim()) params.set('right_url', rightUrl.trim())
      setComparison(await api(`/api/module-02/dr-ur/compare?${params}`))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function loadAhrefsApi(event) {
    event?.preventDefault()
    const target = domain.trim()
    if (!target) return
    setBusy(true)
    setError('')
    try {
      const params = new URLSearchParams({ target, limit: '20' })
      const page = url.trim()
      const [rating, stats, backlinks, refs] = await Promise.all([
        api(`/api/module-02/ahrefs/domain-rating?target=${encodeURIComponent(target)}`),
        api(`/api/module-02/ahrefs/backlinks-stats?target=${encodeURIComponent(target)}`),
        api(`/api/module-02/ahrefs/backlinks?${params}`),
        api(`/api/module-02/ahrefs/referring-domains?${params}`),
      ])
      const urlRating = page
        ? await api(`/api/module-02/ahrefs/url-rating?target=${encodeURIComponent(page)}`)
        : null
      setAhrefsLive({ rating, urlRating, stats, backlinks, refs })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function importLicensed(event) {
    event.preventDefault()
    setImportMessage('')
    setError('')
    try {
      const payload = {
        metric: importMetric,
        target: importTarget.trim(),
        score: Number(importScore),
        provider: importProvider.trim(),
        scale: '0-100',
        licensed: true,
        source: importSource.trim(),
      }
      if (importDate) payload.observed_at = importDate
      const saved = await api('/api/module-02/dr-ur/observations', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setImportMessage(`Saved licensed ${saved.metric.toUpperCase()} ${saved.score} from ${saved.provider}.`)
      await lookup()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section className="kr-card">
      <h2>DR & UR</h2>
      <p className="kr-muted">
        Domain Rating scores a domain's backlink profile. URL Rating scores a page's link strength.
        They are not Google metrics. Unlicensed third-party scores stay empty.
        Internal crawler strength uses indexed inbound links only and is not Ahrefs DR/UR.
        Show ratings crawls the site, then pulls Ahrefs Domain Rating and stores Ahrefs
        backlinks in the same inbound table. A public Ahrefs key fills DR only. Backlinks
        need a paid Site Explorer key. Rows are not invented.
      </p>
      {ahrefsStatus && (
        <p className={ahrefsStatus.connected ? 'kr-banner ok' : 'kr-muted'}>
          Ahrefs: {ahrefsStatus.detail}
        </p>
      )}
      <form className="kr-row" onSubmit={lookup}>
        <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain, for example coffee.example" />
        <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="Optional page URL" />
        <button className="btn pri" type="submit" disabled={busy}>{busy ? 'Loading…' : 'Show ratings'}</button>
        <button className="btn" type="button" disabled={busy} onClick={crawlSite}>{busy ? 'Crawling…' : 'Crawl site links'}</button>
        <button className="btn" type="button" disabled={busy} onClick={loadAhrefsApi}>Load Ahrefs API</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {ahrefsLive && <AhrefsLiveReport data={ahrefsLive} />}
      {result && (
        <>
          <p className="kr-banner">{result.disclaimer}</p>
          {result.ahrefs?.message && <p className="kr-muted">{result.ahrefs.message}</p>}
          <div className="kr-metrics">
            <RatingCard
              title="Domain Rating (DR)"
              rating={result.domain_rating}
              note={(
                <a href="https://ahrefs.com/" target="_blank" rel="noreferrer">
                  Domain Rating by Ahrefs
                </a>
              )}
            />
            <RatingCard
              title="URL Rating (UR)"
              rating={result.url_rating}
              note="Licensed Ahrefs UR. Public API keys cannot fetch this. Not internal page strength."
            />
            <RatingCard
              title="Internal domain strength"
              rating={result.internal_domain_strength}
              note="Crawler link strength. Not Ahrefs DR and not a Google metric."
            />
            {result.internal_page_strength && (
              <RatingCard
                title="Internal page strength"
                rating={result.internal_page_strength}
                note="Crawler inlinks to this page (homepage if you only entered a domain). Not Ahrefs UR."
              />
            )}
            <RatingCard
              title="Internal site graph"
              rating={result.internal_graph_strength}
              note="Same-domain links from a bounded crawl. Not Ahrefs DR/UR."
            />
            {result.serp_domain_presence && (
              <RatingCard
                title="SERP domain presence"
                rating={result.serp_domain_presence}
                note="SerpAPI mention search + live-verified hrefs. Not Ahrefs DR."
              />
            )}
            {result.serp_url_presence && (
              <RatingCard
                title="SERP URL position"
                rating={result.serp_url_presence}
                note="Google organic position for the page URL (tracking params stripped). Not Ahrefs UR."
              />
            )}
          </div>

          <CrawlerBacklinkReport
            profile={profile}
            crawl={result.crawl}
            discovery={result.backlink_discovery}
            ahrefs={result.ahrefs}
          />

          <h3>Licensed observation history</h3>
          {(history?.dr?.length || history?.ur?.length) ? (
            <div className="kr-table-wrap">
              <table className="kr-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Score</th>
                    <th>Provider</th>
                    <th>Scale</th>
                    <th>Observed</th>
                    <th>Source</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {[...(history.dr || []), ...(history.ur || [])].map((row) => (
                    <tr key={row.id || `${row.metric}-${row.observed_at}`}>
                      <td>{(row.metric || '').toUpperCase()}</td>
                      <td>{row.score ?? '—'}</td>
                      <td>{row.provider || '—'}</td>
                      <td>{row.scale || '0-100'}</td>
                      <td>{formatObservedAt(row.observed_at)}</td>
                      <td>{row.source || '—'}</td>
                      <td>{row.status || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyTable message="No licensed DR/UR observations yet. Import an authorized score to record history." />
          )}
        </>
      )}
      <h3>Compare domains</h3>
      <form className="kr-row" onSubmit={compare}>
        <input value={left} onChange={(e) => setLeft(e.target.value)} placeholder="Left domain" />
        <input value={leftUrl} onChange={(e) => setLeftUrl(e.target.value)} placeholder="Optional left page URL" />
        <input value={right} onChange={(e) => setRight(e.target.value)} placeholder="Right domain" />
        <input value={rightUrl} onChange={(e) => setRightUrl(e.target.value)} placeholder="Optional right page URL" />
        <button className="btn" type="submit" disabled={busy}>Compare</button>
      </form>
      {comparison && (
        <>
          <div className="kr-metrics">
            <RatingCard title={`${comparison.left.domain} DR`} rating={comparison.left.domain_rating} />
            <RatingCard title={`${comparison.right.domain} DR`} rating={comparison.right.domain_rating} />
            <RatingCard title={`${comparison.left.domain} internal`} rating={comparison.left.internal_domain_strength} />
            <RatingCard title={`${comparison.right.domain} internal`} rating={comparison.right.internal_domain_strength} />
            {comparison.left.url_rating && comparison.right.url_rating && (leftUrl || rightUrl) && (
              <>
                <RatingCard title={`${comparison.left.domain} UR`} rating={comparison.left.url_rating} />
                <RatingCard title={`${comparison.right.domain} UR`} rating={comparison.right.url_rating} />
              </>
            )}
          </div>
          <p className="kr-muted">
            Licensed DR delta: {formatDelta(comparison.delta?.licensed_dr)}.
            Internal domain delta: {formatDelta(comparison.delta?.internal_domain_strength)}.
            Licensed UR delta: {formatDelta(comparison.delta?.licensed_ur)}.
            {comparison.winner?.side === 'tie' && ' Licensed DR is tied.'}
            {comparison.winner?.side && comparison.winner.side !== 'tie' && ` Licensed DR lead: ${comparison.winner.domain}.`}
            {!comparison.winner && ' Licensed DR winner stays empty until both sides have licensed scores.'}
          </p>
        </>
      )}
      <details className="kr-details">
        <summary>Import a licensed observation</summary>
        <p className="kr-muted">Licensed DR/UR only. Unlicensed scores are withheld and cannot be stored.</p>
        <form className="kr-row" onSubmit={importLicensed}>
          <select value={importMetric} onChange={(e) => setImportMetric(e.target.value)}>
            <option value="dr">DR</option>
            <option value="ur">UR</option>
          </select>
          <input value={importTarget} onChange={(e) => setImportTarget(e.target.value)} placeholder="Domain or URL" />
          <input value={importScore} onChange={(e) => setImportScore(e.target.value)} placeholder="Score 0-100" />
          <input value={importProvider} onChange={(e) => setImportProvider(e.target.value)} placeholder="Provider" />
          <input value={importSource} onChange={(e) => setImportSource(e.target.value)} placeholder="authorized_import" />
          <input type="date" value={importDate} onChange={(e) => setImportDate(e.target.value)} />
          <button className="btn pri" type="submit">Save licensed score</button>
        </form>
        {importMessage && <p className="kr-banner ok">{importMessage}</p>}
      </details>
    </section>
  )
}

function UnlinkedMentions() {
  const [form, setForm] = useState({ brand: '', domain: '', competitors: '' })
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function loadReport(domain) {
    const query = domain ? `?domain=${encodeURIComponent(domain)}` : ''
    setReport(await api(`/api/module-02/unlinked-mentions${query}`))
  }
  useEffect(() => {
    loadReport('').catch(() => setReport(null))
  }, [])
  async function run(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api('/api/module-02/unlinked-mentions/run', {
        method: 'POST',
        body: JSON.stringify({
          brand: form.brand,
          domain: form.domain,
          competitors: form.competitors.split(',').map((item) => item.trim()).filter(Boolean),
        }),
      })
      setReport(data)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function review(path, id, status) {
    await api(`/api/module-02/unlinked-mentions/${path}/${id}`, { method: 'PATCH', body: JSON.stringify({ status }) })
    await loadReport(form.domain)
  }
  const summary = report?.summary
  const mentionStrength = (domain) => report?.mention_strengths?.[domain]?.score
  const prospectStrength = (domain) => report?.prospect_strengths?.[domain]?.score
  return (
    <section className="kr-card">
      <h2>Unlinked Mentions &amp; Prospects</h2>
      <p className="kr-muted">
        Find prospects uses Ahrefs Content Explorer when AHREFS_API_KEY allows it, then Google
        mention search. A mention is kept only if the fetched page contains your brand and does not
        link to you. Competitor prospects come from those pages plus Ahrefs or DataForSEO competitor
        backlinks. A public Ahrefs key cannot list mentions. Rows are not invented.
      </p>
      <p className="kr-muted">
        Brand is the name written on other websites, not the URL. Example: brand <strong>HP</strong>,
        domain <strong>hp.com</strong>. Optional competitors: dell.com, lenovo.com.
      </p>
      <form className="kr-simple" onSubmit={run}>
        <label className="kr-field">
          <span>Brand name</span>
          <input value={form.brand} onChange={(e) => setForm({ ...form, brand: e.target.value })} placeholder="HP" />
        </label>
        <label className="kr-field">
          <span>Your domain</span>
          <input value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} placeholder="hp.com" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !form.brand.trim() || !form.domain.trim()}>
          {busy ? 'Searching…' : 'Find prospects'}
        </button>
      </form>
      <p className="kr-muted" style={{ marginTop: -8 }}>
        Competitors (optional): <input value={form.competitors} onChange={(e) => setForm({ ...form, competitors: e.target.value })} placeholder="tea.example, juice.example" style={{ width: 320 }} />
      </p>
      {error && <p className="kr-error">{error}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          {report.live?.message && (
            <p className="kr-muted">
              {report.live.message}
              {report.live.cached ? ' Showing cached live results from this process.' : ''}
              {report.live.ahrefs?.message ? ` Ahrefs: ${report.live.ahrefs.message}` : ''}
              {report.live.searches?.length ? (
                <>
                  {' '}
                  {report.live.searches.map((row) => `${row.kind}: ${row.provider || 'none'} (${row.candidates || 0})`).join(' · ')}
                </>
              ) : null}
            </p>
          )}
          {summary && (
            <div className="kr-banner">
              <strong>{summary.mentions_open} open unlinked mention{summary.mentions_open === 1 ? '' : 's'}</strong>
              {' · '}linked {summary.mentions_linked}, dismissed {summary.mentions_dismissed}
              {(report.auto_linked?.length ?? 0) > 0 && <>{' · '}Auto-removed {report.auto_linked.length} (link found on re-check)</>}
              <br />
              <strong>{summary.prospects_open} open prospect{summary.prospects_open === 1 ? '' : 's'}</strong>
              {' · '}contacted {summary.prospects_contacted}
              {' · '}deduplicated by domain: {summary.prospects_deduped_by_domain} website{summary.prospects_deduped_by_domain === 1 ? '' : 's'}
            </div>
          )}
          <h3>Unlinked mentions</h3>
          {!report.mentions.length && <p className="kr-muted">No unlinked mentions yet. Run a search or import rows.</p>}
          {report.mentions.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Page</th><th>Mention in</th><th>Snippet</th><th>Source</th><th>Strength</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {report.mentions.map((item) => (
                  <tr key={item.id}>
                    <td><a href={item.page_url} target="_blank" rel="noreferrer">{item.page_domain}</a><div className="kr-muted">{item.page_title || item.page_url}</div></td>
                    <td>{(item.mention_in || []).join(', ') || 'body'}</td>
                    <td className="kr-muted">{item.snippet || '—'}</td>
                    <td>{item.source || '—'}</td>
                    <td>{mentionStrength(item.page_domain) ?? '—'}</td>
                    <td>{item.status}</td>
                    <td>
                      {item.status === 'open' && (
                        <>
                          <button className="btn" type="button" onClick={() => review('mentions', item.id, 'linked')}>Mark linked</button>
                          {' '}
                          <button className="btn" type="button" onClick={() => review('mentions', item.id, 'dismissed')}>Dismiss</button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Link prospects</h3>
          <p className="kr-muted">Websites linking to your competitors. One prospect per website per competitor.</p>
          {!report.prospects.length && <p className="kr-muted">No prospects yet. Add competitors and run a search.</p>}
          {report.prospects.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Website</th><th>Links to</th><th>Anchor</th><th>Rel</th><th>Strength</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {report.prospects.map((item) => (
                  <tr key={item.id}>
                    <td><a href={item.source_url} target="_blank" rel="noreferrer">{item.source_domain}</a><div className="kr-muted">{item.source_title || item.source_url}</div></td>
                    <td>{item.competitor_domain}<div className="kr-muted">{item.competitor_url}</div></td>
                    <td>{item.anchor_text || '—'}</td>
                    <td>{item.rel || (item.nofollow ? 'nofollow' : 'follow')}</td>
                    <td>{prospectStrength(item.source_domain) ?? '—'}</td>
                    <td>{item.status}</td>
                    <td>
                      {item.status === 'open' && (
                        <>
                          <button className="btn" type="button" onClick={() => review('prospects', item.id, 'contacted')}>Contacted</button>
                          {' '}
                          <button className="btn" type="button" onClick={() => review('prospects', item.id, 'linked')}>Linked</button>
                          {' '}
                          <button className="btn" type="button" onClick={() => review('prospects', item.id, 'dismissed')}>Dismiss</button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <details className="kr-details">
            <summary>Import mentions (authorized sources only)</summary>
            <ImportForm
              label="Import unlinked mentions"
              buildPath={() => '/api/module-02/unlinked-mentions/import'}
              buildBody={(payload) => payload}
              onDone={() => loadReport(form.domain)}
              rowsPlaceholder='[{"page_url":"https://news.example/coffee-story","tracked_domain":"coffeeco.example","brand":"CoffeeCo","page_title":"Coffee story","mention_in":["body"],"snippet":"...brand mention text..."}]'
            />
          </details>
        </>
      )}
    </section>
  )
}

function BacklinkGap() {
  const [form, setForm] = useState({ domain: '', competitors: '' })
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [linkFilter, setLinkFilter] = useState('new')
  async function loadReport(domain) {
    setReport(await api(`/api/module-02/backlink-gap?domain=${encodeURIComponent(domain)}`))
  }
  async function recheck(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api('/api/module-02/backlink-gap/recheck', {
        method: 'POST',
        body: JSON.stringify({
          domain: form.domain,
          competitors: form.competitors.split(',').map((item) => item.trim()).filter(Boolean),
        }),
      })
      setReport(data)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function review(path, id, status) {
    await api(`/api/module-02/backlink-gap/${path}/${id}`, { method: 'PATCH', body: JSON.stringify({ status }) })
    await loadReport(form.domain)
  }
  const summary = report?.summary
  const groups = report?.groups || {}
  const rows = linkFilter === 'all' ? (report?.links || []) : (groups[linkFilter] || [])
  return (
    <section className="kr-card">
      <h2>Backlink Intelligence &amp; Content Gap</h2>
      <p className="kr-muted">
        Recheck crawls your domain and up to two competitors (two pages each), then diffs new, lost,
        and broken links. Internal, outgoing, and inbound types plus content gaps come from that
        crawler index and imported rankings. Nothing is invented.
      </p>
      <form className="kr-simple" onSubmit={recheck}>
        <label className="kr-field">
          <span>Your domain</span>
          <input value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} placeholder="rust-lang.org" />
        </label>
        <label className="kr-field">
          <span>Competitors</span>
          <input value={form.competitors} onChange={(e) => setForm({ ...form, competitors: e.target.value })} placeholder="python.org, djangoproject.com" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !form.domain.trim()}>{busy ? 'Checking…' : 'Recheck'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          {report.harvest && (
            <p className="kr-muted">
              {report.harvest.harvested
                ? `Crawled ${report.harvest.pages_indexed ?? 0} page(s) and stored ${report.harvest.stored_links ?? 0} link(s) before this recheck.`
                : 'Used the existing crawler index (live crawl skipped in this environment).'}
              {tavilyPerfLine(report.harvest) ? ` Tavily experiment: ${tavilyPerfLine(report.harvest)}.` : ''}
            </p>
          )}
          {summary && (
            <div className="kr-banner">
              <strong>new {summary.new} · lost {summary.lost} · broken {summary.broken}</strong>
              {' · '}active {summary.active}, dismissed {summary.dismissed}
              {' · '}internal {report.scopes.internal}, outgoing {report.scopes.outgoing}, inbound {report.scopes.inbound}
              <br />
              <strong>{summary.gaps_open} open gap keyword{summary.gaps_open === 1 ? '' : 's'}</strong>
              {' · '}one row per competitor per keyword
            </div>
          )}
          {report.history?.length > 0 && (
            <p className="kr-muted">
              Recheck history: {report.history.slice(0, 5).map((run) => `${run.created_at?.slice(0, 16).replace('T', ' ')} — new ${run.new_count}, lost ${run.lost_count}, broken ${run.broken_count}, gaps ${run.gap_count}`).join(' | ')}
            </p>
          )}
          <h3>Link intelligence</h3>
          <div className="kr-row">
            {[['new', 'New'], ['lost', 'Lost'], ['broken', 'Broken'], ['active', 'Active'], ['all', 'All']].map(([id, label]) => (
              <button key={id} className={`btn${linkFilter === id ? ' pri' : ''}`} type="button" onClick={() => setLinkFilter(id)}>
                {label} ({id === 'all' ? (report.links || []).length : (groups[id] || []).length})
              </button>
            ))}
          </div>
          {!rows.length && <p className="kr-muted">No {linkFilter} links. Run a recheck after crawling.</p>}
          {rows.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Source</th><th>Target</th><th>Scope</th><th>Type</th><th>Anchor</th><th>Reasons</th><th>Status</th><th>Seen</th><th>Actions</th></tr></thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td className="kr-muted">{row.source_url}</td>
                    <td className="kr-muted">{row.target_url}</td>
                    <td>{row.scope}</td>
                    <td>{row.link_type}</td>
                    <td>{row.anchor_text || '—'}</td>
                    <td>{(row.broken_reasons || []).join(', ') || '—'}{row.target_status ? ` (${row.target_status})` : ''}</td>
                    <td>{row.status}</td>
                    <td className="kr-muted">{String(row.first_seen_at || '').slice(0, 10)} → {String(row.last_seen_at || '').slice(0, 10)}</td>
                    <td>
                      {row.status !== 'dismissed' && (
                        <button className="btn" type="button" onClick={() => review('links', row.id, 'dismissed')}>Dismiss</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Linked domains</h3>
          <div className="kr-metrics">
            <div className="kr-metric">
              <span>Outgoing (you link to)</span>
              <strong>{(report.linked_domains.outgoing || []).length}</strong>
            </div>
            <div className="kr-metric">
              <span>Inbound (link to you)</span>
              <strong>{(report.linked_domains.inbound || []).length}</strong>
            </div>
          </div>
          <p className="kr-muted">
            Outgoing: {(report.linked_domains.outgoing || []).slice(0, 10).map((item) => `${item.domain} (${item.links})`).join(', ') || 'none'}
          </p>
          <p className="kr-muted">
            Inbound: {(report.linked_domains.inbound || []).slice(0, 10).map((item) => `${item.domain} (${item.links})`).join(', ') || 'none'}
          </p>
          <h3>Content gap</h3>
          <p className="kr-muted">Keywords competitors target that your pages do not. Sources: crawled page topics and imported ranking rows.</p>
          {!report.gaps.length && <p className="kr-muted">No gap keywords yet. Add competitors and run a recheck.</p>}
          {report.gaps.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Competitor</th><th>Keyword</th><th>Occurrences</th><th>Sources</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {report.gaps.map((gap) => (
                  <tr key={gap.id}>
                    <td>{gap.competitor_domain}</td>
                    <td><strong>{gap.keyword}</strong></td>
                    <td>{gap.occurrences}</td>
                    <td>{(gap.sources || []).join(', ')}</td>
                    <td>{gap.status}</td>
                    <td>
                      {gap.status === 'open' && (
                        <button className="btn" type="button" onClick={() => review('gaps', gap.id, 'dismissed')}>Dismiss</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function networkFill(kind) {
  if (kind === 'tracked') return '#1d4ed8'
  if (kind === 'referring') return '#067647'
  if (kind === 'outbound') return '#b54708'
  if (kind === 'both') return '#7c3aed'
  return '#475569'
}

function NetworkGraph({ nodes, edges }) {
  if (!nodes?.length) {
    return <p className="kr-muted">No indexed links to draw yet. Crawl the site to build the graph.</p>
  }
  return (
    <svg className="kr-network" viewBox="0 0 560 440" role="img" aria-label="Crawler link network">
      {(edges || []).map((edge) => {
        const from = nodes.find((node) => node.id === edge.from)
        const to = nodes.find((node) => node.id === edge.to)
        if (!from || !to) return null
        return (
          <line
            key={`${edge.kind}:${edge.from}->${edge.to}`}
            x1={from.x}
            y1={from.y}
            x2={to.x}
            y2={to.y}
            stroke={edge.kind === 'inbound' ? '#067647' : edge.kind === 'outbound' ? '#b54708' : '#94a3b8'}
            strokeWidth={edge.kind === 'internal' ? 1 : 1.6}
            strokeOpacity="0.7"
          />
        )
      })}
      {nodes.map((node) => (
        <g key={node.id}>
          <circle
            cx={node.x}
            cy={node.y}
            r={node.kind === 'tracked' ? 22 : 13}
            fill={networkFill(node.kind)}
          />
          <text x={node.x} y={node.y + (node.kind === 'tracked' ? 36 : 26)} textAnchor="middle">
            {node.label}
          </text>
        </g>
      ))}
    </svg>
  )
}

function AuthorityNetwork() {
  const [domain, setDomain] = useState('example.com')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function load(event) {
    event?.preventDefault()
    setBusy(true)
    setError('')
    try {
      setResult(await api(`/api/module-02/authority?domain=${encodeURIComponent(domain.trim())}`))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function crawl(event) {
    event?.preventDefault()
    setBusy(true)
    setError('')
    try {
      setResult(await api('/api/module-02/authority/crawl', {
        method: 'POST',
        body: JSON.stringify({ domain: domain.trim() }),
      }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const network = result?.network
  const profile = result?.profile
  return (
    <section className="kr-card">
      <h2>Authority Score &amp; Network Graph</h2>
      <p className="kr-muted">
        Crawler authority is a 0–100 blend of indexed inbound links and the internal site graph.
        It is not Ahrefs Authority Score, not Domain Rating, and not Google PageRank. Referring IPs
        stay empty because fetched-page host IPs are not backlink referring IPs.
      </p>
      <form className="kr-row" onSubmit={load}>
        <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain, for example example.com" />
        <button className="btn" type="submit" disabled={busy}>{busy ? 'Loading…' : 'Show network'}</button>
        <button className="btn pri" type="button" disabled={busy} onClick={crawl}>{busy ? 'Crawling…' : 'Crawl site graph'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {result && (
        <>
          <p className="kr-banner">{result.disclaimer}</p>
          {result.crawl?.message && <p className="kr-muted">{result.crawl.message}</p>}
          {tavilyPerfLine(result.crawl) && (
            <p className="kr-muted">Tavily experiment: {tavilyPerfLine(result.crawl)}.</p>
          )}
          <div className="kr-metrics">
            <RatingCard title="Crawler authority" rating={result.crawler_authority} />
            <RatingCard title="Internal site graph" rating={result.internal_graph_strength} />
            <RatingCard title="Ahrefs Authority Score" rating={result.ahrefs_authority_score} />
          </div>
          <p className="kr-muted">{result.referring_ips?.message}</p>
          <h3>Network</h3>
          <p className="kr-network-legend">
            <span className="kr-dot tracked" /> Tracked
            <span className="kr-dot referring" /> Referring
            <span className="kr-dot outbound" /> Outbound
            <span className="kr-dot page" /> Internal page
          </p>
          <NetworkGraph nodes={network?.nodes} edges={network?.edges} />
          <p className="kr-muted">
            Nodes: {network?.counts?.nodes ?? 0}
            {' · '}Edges: {network?.counts?.edges ?? 0}
            {' · '}Referring domains: {network?.counts?.referring_domains ?? 0}
            {' · '}Outbound domains: {network?.counts?.outbound_domains ?? 0}
          </p>
          <h3>Referring domains</h3>
          {profile?.referring_domains?.length ? (
            <div className="kr-table-wrap">
              <table className="kr-table">
                <thead>
                  <tr>
                    <th>Domain</th>
                    <th>Inbound</th>
                    <th>Dofollow</th>
                  </tr>
                </thead>
                <tbody>
                  {profile.referring_domains.map((row) => (
                    <tr key={row.referring_domain}>
                      <td>{row.referring_domain}</td>
                      <td>{row.inbound_links}</td>
                      <td>{row.dofollow_links}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyTable message="No referring domains in the crawler index yet." />
          )}
          <h3>Outbound domains</h3>
          {profile?.outbound_domains?.length ? (
            <div className="kr-table-wrap">
              <table className="kr-table">
                <thead>
                  <tr>
                    <th>Domain</th>
                    <th>Outbound</th>
                    <th>Nofollow</th>
                  </tr>
                </thead>
                <tbody>
                  {profile.outbound_domains.map((row) => (
                    <tr key={row.domain}>
                      <td>{row.domain}</td>
                      <td>{row.outbound_links}</td>
                      <td>{row.nofollow_links}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyTable message="No outbound domains in the crawler index yet." />
          )}
        </>
      )}
    </section>
  )
}

function RiskOutreach() {
  const [domain, setDomain] = useState('')
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [manual, setManual] = useState({ source_url: '', target_url: '', notes: '' })
  const [approveChoice, setApproveChoice] = useState({})
  async function loadReport(value) {
    setReport(await api(`/api/module-02/risk-outreach?domain=${encodeURIComponent(value)}`))
  }
  async function scan(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try { setReport(await api('/api/module-02/risk-outreach/scan', { method: 'POST', body: JSON.stringify({ domain }) })) }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function flagManual(event) {
    event.preventDefault()
    setError('')
    try {
      await api('/api/module-02/risk-outreach/flags', {
        method: 'POST',
        body: JSON.stringify({ domain, ...manual }),
      })
      setManual({ source_url: '', target_url: '', notes: '' })
      await loadReport(domain)
    } catch (err) { setError(err.message) }
  }
  async function decide(flag, decision) {
    setError('')
    try {
      await api(`/api/module-02/risk-outreach/flags/${flag.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          decision,
          action_type: decision === 'approved' ? (approveChoice[flag.id] || 'removal_review') : undefined,
        }),
      })
      await loadReport(domain)
    } catch (err) { setError(err.message) }
  }
  async function move(kind, row, stage) {
    await api(`/api/module-02/risk-outreach/outreach/${kind}/${row.id}`, { method: 'PATCH', body: JSON.stringify({ stage }) })
    await loadReport(domain)
  }
  async function closeAction(action) {
    await api(`/api/module-02/risk-outreach/actions/${action.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'done' }) })
    await loadReport(domain)
  }
  const summary = report?.summary
  const pipelines = report?.pipelines || {}
  const mentionStages = ['open', 'contacted', 'replied', 'linked', 'dismissed']
  const prospectStages = ['open', 'contacted', 'replied', 'placed', 'linked', 'dismissed']
  const nextStage = (kind, status) => {
    const stages = kind === 'mentions' ? mentionStages : prospectStages
    const finalStages = ['linked', 'placed', 'dismissed']
    if (finalStages.includes(status)) return null
    return stages[stages.indexOf(status) + 1] || null
  }
  const renderPipeline = (kind, rows, stages) => (
    <>
      <p className="kr-muted">
        {stages.map((stage) => `${stage}: ${(pipelines[kind] || {})[stage] || 0}`).join(' · ')}
      </p>
      {!rows.length && <p className="kr-muted">No rows yet. Find prospects in Unlinked Mentions first.</p>}
      {rows.length > 0 && (
        <div className="kr-table-wrap">
        <table className="kr-table">
          <thead><tr><th>Website</th><th>URL</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            {rows.map((row) => {
              const stage = nextStage(kind, row.status)
              return (
                <tr key={row.id}>
                  <td>{kind === 'mentions' ? row.page_domain : row.source_domain}</td>
                  <td className="kr-muted">{kind === 'mentions' ? row.page_url : row.source_url}</td>
                  <td>{row.status}</td>
                  <td>
                    {stage && <button className="btn" type="button" onClick={() => move(kind, row, stage)}>Move to {stage}</button>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        </div>
      )}
    </>
  )
  return (
    <section className="kr-card">
      <h2>Backlink Risk &amp; Outreach</h2>
      <p className="kr-muted">
        Risk signals flag links for human review. A flagged link is not automatically harmful, and it
        cannot trigger removal or outreach without approval.
      </p>
      <form className="kr-simple" onSubmit={scan}>
        <label className="kr-field">
          <span>Your domain</span>
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="python.org" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !domain.trim()}>{busy ? 'Scanning…' : 'Scan risk signals'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          {summary && (
            <div className="kr-banner">
              <strong>{summary.flags_pending} pending review{summary.flags_pending === 1 ? '' : 's'}</strong>
              {' · '}approved {summary.flags_approved}, dismissed {summary.flags_dismissed}
              {' · '}suggestions open {summary.actions_open}, done {summary.actions_done}
            </div>
          )}
          <details className="kr-details">
            <summary>Manually flag a link for review</summary>
            <form className="kr-row" onSubmit={flagManual}>
              <input value={manual.source_url} onChange={(e) => setManual({ ...manual, source_url: e.target.value })} placeholder="Source URL" />
              <input value={manual.target_url} onChange={(e) => setManual({ ...manual, target_url: e.target.value })} placeholder="Target URL" />
              <input value={manual.notes} onChange={(e) => setManual({ ...manual, notes: e.target.value })} placeholder="Why flag it? (optional)" />
              <button className="btn" type="submit">Flag for review</button>
            </form>
          </details>
          <h3>Review queue</h3>
          {!report.flags.length && <p className="kr-muted">No flags yet. Run a risk scan or flag a link manually.</p>}
          {report.flags.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Link</th><th>Signal</th><th>Detail</th><th>Status</th><th>Decision</th></tr></thead>
              <tbody>
                {report.flags.map((flag) => (
                  <tr key={flag.id}>
                    <td className="kr-muted">{flag.source_url} → {flag.target_url}</td>
                    <td>{flag.flag_type}</td>
                    <td className="kr-muted">{(report.flag_types || {})[flag.flag_type] || ''} {flag.notes ? `Notes: ${flag.notes}` : ''}</td>
                    <td>{flag.status}</td>
                    <td>
                      {flag.status === 'pending' ? (
                        <>
                          <select value={approveChoice[flag.id] || 'removal_review'} onChange={(e) => setApproveChoice({ ...approveChoice, [flag.id]: e.target.value })}>
                            <option value="removal_review">Removal review</option>
                            <option value="outreach_opportunity">Outreach opportunity</option>
                          </select>
                          {' '}
                          <button className="btn pri" type="button" onClick={() => decide(flag, 'approved')}>Approve</button>
                          {' '}
                          <button className="btn" type="button" onClick={() => decide(flag, 'dismissed')}>Dismiss</button>
                        </>
                      ) : (
                        <span className="kr-muted">{flag.decided_at ? String(flag.decided_at).slice(0, 10) : ''}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Approved actions (suggestions)</h3>
          <p className="kr-muted">Approving a review only creates a tracked suggestion. Nothing is sent or removed automatically.</p>
          {!report.actions.length && <p className="kr-muted">No suggestions yet. Approve a flagged review to create one.</p>}
          {report.actions.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Type</th><th>Link</th><th>Notes</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>
                {report.actions.map((action) => (
                  <tr key={action.id}>
                    <td>{action.action_type}</td>
                    <td className="kr-muted">{action.source_url} → {action.target_url}</td>
                    <td className="kr-muted">{action.notes || '—'}</td>
                    <td>{action.status}</td>
                    <td>{action.status === 'open' && <button className="btn" type="button" onClick={() => closeAction(action)}>Mark done</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Outreach — unlinked mentions</h3>
          {renderPipeline('mentions', report.mentions || [], mentionStages)}
          <h3>Outreach — link prospects</h3>
          {renderPipeline('prospects', report.prospects || [], prospectStages)}
        </>
      )}
    </section>
  )
}

function LinkReports() {
  const [domain, setDomain] = useState('')
  const [report, setReport] = useState(null)
  const [bulkText, setBulkText] = useState('')
  const [bulk, setBulk] = useState(null)
  const [compare, setCompare] = useState(null)
  const [pair, setPair] = useState({ left: '', right: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function loadProfile(event) {
    event?.preventDefault()
    setBusy(true)
    setError('')
    try { setReport(await api(`/api/module-02/reports/profile?domain=${encodeURIComponent(domain.trim())}`)) }
    catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function runBulk(event) {
    event.preventDefault()
    setError('')
    try { setBulk(await api('/api/module-02/reports/bulk', { method: 'POST', body: JSON.stringify({ domains: bulkText }) })) }
    catch (err) { setError(err.message) }
  }
  async function runCompare(event) {
    event.preventDefault()
    setError('')
    try {
      setCompare(await api(
        `/api/module-02/reports/compare?left=${encodeURIComponent(pair.left.trim())}&right=${encodeURIComponent(pair.right.trim())}`,
      ))
    } catch (err) { setError(err.message) }
  }
  function onCsvFile(event) {
    const file = event.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => setBulkText(String(reader.result || ''))
    reader.readAsText(file)
  }
  const quality = report?.quality
  return (
    <section className="kr-card">
      <h2>Backlink &amp; Link Building Reports</h2>
      <p className="kr-muted">
        Backlink trends, indexed pages, outbound links, bulk analysis, comparisons, and link data
        quality. Single-domain and bulk reports always reconcile. If no Backlink Intelligence recheck
        exists, both use the crawler index from a DR/UR or Authority crawl.
      </p>
      <form className="kr-simple" onSubmit={loadProfile}>
        <label className="kr-field">
          <span>Domain profile</span>
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="python.org" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !domain.trim()}>{busy ? 'Loading…' : 'Show profile'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          <div className="kr-metrics">
            <Metric label="Live links" value={report.profile.links_total} />
            <Metric label="Internal" value={report.profile.scopes.internal} />
            <Metric label="Outgoing" value={report.profile.scopes.outgoing} />
            <Metric label="Inbound" value={report.profile.scopes.inbound} />
            <Metric label="Dofollow" value={report.profile.link_types.dofollow} />
            <Metric label="Nofollow" value={report.profile.link_types.nofollow} />
            <Metric label="Broken" value={report.profile.broken} />
            <Metric label="Linked domains (out)" value={report.profile.linked_domains.outgoing} />
          </div>
          <h3>Recheck trend (from stored snapshots)</h3>
          {!report.trend.length && <p className="kr-muted">No rechecks yet. Run a Backlink Intelligence recheck to start the trend.</p>}
          {report.trend.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Date</th><th>New</th><th>Lost</th><th>Broken</th><th>Gap keywords</th></tr></thead>
              <tbody>
                {report.trend.map((row) => (
                  <tr key={row.date}><td>{row.date}</td><td>{row.new}</td><td>{row.lost}</td><td>{row.broken}</td><td>{row.gaps}</td></tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          {quality && (
            <>
              <h3>Link data quality</h3>
              <div className="kr-banner">
                Index pages: {quality.index_pages ?? 'unavailable'} · Index links: {quality.index_links ?? 'unavailable'} ·
                {' '}Indexed domains: {quality.index_domains ?? 'unavailable'} · Stored rows for {quality.domain}: {quality.stored_rows}
                {' · '}Rechecks: {quality.rechecks}{quality.last_rec ? ` · Last recheck: ${String(quality.last_rec).slice(0, 16).replace('T', ' ')} (${quality.freshness})` : ' · never rechecked'}
              </div>
              <p className="kr-muted">{quality.limitations}</p>
            </>
          )}
        </>
      )}
      <h3>Bulk analysis</h3>
      <p className="kr-muted">Comma/newline separated domains or CSV (with or without a header). Each row reconciles with the single-domain report.</p>
      <form onSubmit={runBulk}>
        <textarea className="kr-textarea" rows="3" style={{ width: '100%' }} value={bulkText} onChange={(e) => setBulkText(e.target.value)} placeholder={'python.org\ndjangoproject.com\nrust-lang.org'} />
        <div className="kr-row">
          <input type="file" accept=".csv,text/csv" onChange={onCsvFile} />
          <button className="btn pri" type="submit" disabled={!bulkText.trim()}>Run bulk report</button>
        </div>
      </form>
      {bulk && (
        <>
          <p className="kr-banner">{bulk.disclaimer}</p>
          <div className="kr-table-wrap">
          <table className="kr-table">
            <thead><tr><th>Domain</th><th>Links</th><th>Internal</th><th>Outgoing</th><th>Inbound</th><th>Dofollow</th><th>Nofollow</th><th>Broken</th><th>Lost</th><th>Rechecks</th></tr></thead>
            <tbody>
              {bulk.profiles.map((row) => (
                <tr key={row.domain}>
                  <td><strong>{row.domain}</strong></td>
                  <td>{row.links_total}</td>
                  <td>{row.scopes.internal}</td>
                  <td>{row.scopes.outgoing}</td>
                  <td>{row.scopes.inbound}</td>
                  <td>{row.link_types.dofollow}</td>
                  <td>{row.link_types.nofollow}</td>
                  <td>{row.broken}</td>
                  <td>{row.lost}</td>
                  <td>{row.rechecks}{row.last_rec ? ` (${String(row.last_rec).slice(0, 10)})` : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        </>
      )}
      <h3>Compare domains</h3>
      <form className="kr-row" onSubmit={runCompare}>
        <input value={pair.left} onChange={(e) => setPair({ ...pair, left: e.target.value })} placeholder="Left domain" />
        <input value={pair.right} onChange={(e) => setPair({ ...pair, right: e.target.value })} placeholder="Right domain" />
        <button className="btn" type="submit" disabled={!pair.left.trim() || !pair.right.trim()}>Compare</button>
      </form>
      {compare && (
        <div className="kr-table-wrap">
        <table className="kr-table">
          <thead><tr><th>Metric</th><th>{compare.left.domain}</th><th>{compare.right.domain}</th></tr></thead>
          <tbody>
            <tr><td>Live links</td><td>{compare.left.links_total}</td><td>{compare.right.links_total}</td></tr>
            <tr><td>Internal</td><td>{compare.left.scopes.internal}</td><td>{compare.right.scopes.internal}</td></tr>
            <tr><td>Outgoing</td><td>{compare.left.scopes.outgoing}</td><td>{compare.right.scopes.outgoing}</td></tr>
            <tr><td>Inbound</td><td>{compare.left.scopes.inbound}</td><td>{compare.right.scopes.inbound}</td></tr>
            <tr><td>Dofollow / Nofollow</td><td>{compare.left.link_types.dofollow} / {compare.left.link_types.nofollow}</td><td>{compare.right.link_types.dofollow} / {compare.right.link_types.nofollow}</td></tr>
            <tr><td>Broken</td><td>{compare.left.broken}</td><td>{compare.right.broken}</td></tr>
            <tr><td>Lost</td><td>{compare.left.lost}</td><td>{compare.right.lost}</td></tr>
          </tbody>
        </table>
        </div>
      )}
    </section>
  )
}

function CrawlerSource() {
  return (
    <section className="kr-card">
      <h2>Public Crawler &amp; Data Source</h2>
      <p className="kr-muted">See crawl scope, freshness, source coverage, and timestamps for licensed/public crawl data. Own-site crawl is separate from a global index.</p>
      <div className="kr-metrics">
        <Metric label="Crawler" value="AhrefsBot-compatible" />
        <Metric label="Scope" value="Public URLs" />
        <Metric label="Refresh" value="Scheduled revisits" />
        <Metric label="Last fetch" value="unavailable" />
      </div>
      <div className="kr-banner">Show separate crawl scope, refresh schedule, and timestamps for licensed links and verified-site audits.</div>
      <table className="kr-table"><thead><tr><th>Source</th><th>Coverage</th><th>Revisit</th><th>Status</th></tr></thead>
        <tbody>
          <tr><td>Public crawler</td><td>Discovered URLs / backlinks</td><td>Priority-based</td><td><StatusPill value="unavailable" /></td></tr>
          <tr><td>Own-site audit crawl</td><td>Verified site only</td><td>On demand / scheduled</td><td><StatusPill value="unavailable" /></td></tr>
        </tbody>
      </table>
    </section>
  )
}

function CrawlersSources() {
  return (
    <section className="kr-card">
      <h2>Crawlers &amp; Data Sources</h2>
      <p className="kr-muted">Track each crawler purpose, revisit interval, last fetch, and exclusion rules.</p>
      <div className="kr-table-wrap"><table className="kr-table"><thead><tr><th>Crawler</th><th>Purpose</th><th>Revisit interval</th><th>Last fetch</th><th>Robots/exclusions</th></tr></thead>
        <tbody>
          <tr><td>Public crawler</td><td>URL discovery / backlink graph</td><td>Policy-based</td><td>unavailable</td><td>Honor robots &amp; exclusions</td></tr>
          <tr><td>Project crawler</td><td>Site audit / optimization</td><td>Project schedule</td><td>unavailable</td><td>Honor robots &amp; exclusions</td></tr>
          <tr><td>Specialist crawler</td><td>JS/render/log/AI checks</td><td>On demand</td><td>unavailable</td><td>Honor robots &amp; exclusions</td></tr>
        </tbody>
      </table></div>
      <p className="kr-banner">Vendor-specific bot names need not be copied. Show purpose, revisit interval, and last fetch.</p>
    </section>
  )
}

function SiteAuditView() {
  return (
    <section className="kr-card">
      <h2>Site Audit</h2>
      <p className="kr-muted">Crawl a site for broken links, duplicates, orphan pages, hreflang/schema issues, depth/speed, and health score.</p>
      <div className="kr-row">
        <input placeholder="Domain to audit (e.g. example.com)" />
        <button className="btn pri" type="button">Run audit</button>
        <button className="btn" type="button">Rescan</button>
      </div>
      <div className="kr-metrics">
        <Metric label="Health score" value="unavailable" />
        <Metric label="Crawlability issues" value="unavailable" />
        <Metric label="Broken links" value="unavailable" />
        <Metric label="Orphan pages" value="unavailable" />
      </div>
      <h3>Issues</h3>
      <div className="kr-table-wrap"><table className="kr-table"><thead><tr><th>Severity</th><th>Issue</th><th>Affected URLs</th><th>Status</th></tr></thead>
        <tbody><tr><td colSpan="4" className="kr-muted">No audit run yet. Run an audit to see findings and rescan history.</td></tr></tbody>
      </table></div>
    </section>
  )
}

function TechnicalSeoAudit() {
  return (
    <section className="kr-card">
      <h2>Technical SEO Site Audit</h2>
      <p className="kr-muted">Check crawlability, robots/sitemaps, HTTPS, duplicates, CWV, international SEO, schema, JS impact, and AI search health.</p>
      <div className="kr-metrics">
        <Metric label="Site health" value="unavailable" />
        <Metric label="HTTPS" value="unavailable" />
        <Metric label="CWV" value="unavailable" />
        <Metric label="JS rendering" value="unavailable" />
      </div>
      <div className="kr-banner">Identify a rendering issue, show affected URLs, and clear the issue only after a successful recrawl.</div>
      <div className="kr-table-wrap"><table className="kr-table"><thead><tr><th>Category</th><th>Check</th><th>Result</th><th>Notes</th></tr></thead>
        <tbody>
          <tr><td>Crawlability</td><td>Robots / Sitemaps</td><td><StatusPill value="unavailable" /></td><td>Awaiting crawl</td></tr>
          <tr><td>Security</td><td>HTTPS</td><td><StatusPill value="unavailable" /></td><td>Awaiting crawl</td></tr>
          <tr><td>Performance</td><td>Core Web Vitals</td><td><StatusPill value="unavailable" /></td><td>Awaiting crawl</td></tr>
          <tr><td>AI search</td><td>llms.txt / AI health</td><td><StatusPill value="unavailable" /></td><td>Awaiting crawl</td></tr>
        </tbody>
      </table></div>
    </section>
  )
}

function BotAnalytics() {
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [quick, setQuick] = useState({ ip: '', user_agent: '', url: '' })
  const [rowsText, setRowsText] = useState('')
  const [importSource, setImportSource] = useState('server_logs')
  const [message, setMessage] = useState('')
  async function loadReport() {
    setReport(await api('/api/module-03/bot-analytics/report'))
  }
  useEffect(() => {
    loadReport().catch(() => setReport(null))
    const timer = setInterval(() => { loadReport().catch(() => {}) }, 8000)
    return () => clearInterval(timer)
  }, [])
  async function ingestQuick(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await api('/api/module-03/bot-analytics/ingest', {
        method: 'POST',
        body: JSON.stringify({ rows: [{ ip: quick.ip, user_agent: quick.user_agent, url: quick.url }] }),
      })
      setMessage(`Stored 1 request — verified: ${result.verified}, unverified: ${result.unverified}, spoofed: ${result.spoofed || 0}`)
      setQuick({ ip: '', user_agent: '', url: '' })
      await loadReport()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function importRows(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const text = rowsText.trim()
      const payload = text.startsWith('[')
        ? { source: importSource, rows: JSON.parse(text) }
        : { source: importSource, rows: [], log_text: text }
      if (payload.rows && !Array.isArray(payload.rows)) throw new Error('Rows must be a JSON array')
      const result = await api('/api/module-03/bot-analytics/import', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setMessage(`Imported ${result.stored} request(s) — verified: ${result.verified}, unverified: ${result.unverified}, spoofed: ${result.spoofed || 0}`)
      setRowsText('')
      await loadReport()
    } catch (err) { setError(err.message.startsWith('[') ? `Invalid JSON: ${err.message}` : err.message) }
  }
  const summary = report?.summary
  return (
    <section className="kr-card">
      <h2>Bot Analytics &amp; Spoofed Bots</h2>
      <p className="kr-muted">
        Connected server/request data shows which search and AI bots visit your pages, how often,
        and their URL activity. Identity uses reverse DNS, forward confirmation, and official IP ranges — a name alone is never trusted.
      </p>
      {report?.connected?.live_capture && (
        <p className="kr-banner">Live capture is on. Requests that hit this server are stored and checked automatically.</p>
      )}
      <form className="kr-simple" onSubmit={ingestQuick}>
        <label className="kr-field">
          <span>IP</span>
          <input value={quick.ip} onChange={(e) => setQuick({ ...quick, ip: e.target.value })} placeholder="66.249.66.1" />
        </label>
        <label className="kr-field">
          <span>User-Agent</span>
          <input value={quick.user_agent} onChange={(e) => setQuick({ ...quick, user_agent: e.target.value })} placeholder="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)" />
        </label>
        <label className="kr-field">
          <span>URL</span>
          <input value={quick.url} onChange={(e) => setQuick({ ...quick, url: e.target.value })} placeholder="/pricing" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !quick.ip.trim()}>{busy ? 'Verifying…' : 'Add request'}</button>
        <button className="btn" type="button" onClick={() => loadReport().catch((err) => setError(err.message))}>Refresh report</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {message && <p className="kr-banner ok">{message}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          {summary && (
            <div className="kr-banner">
              <strong>{summary.verified_requests} verified bot request{summary.verified_requests === 1 ? '' : 's'}</strong>
              {' · '}{summary.verified_bots} known crawler{summary.verified_bots === 1 ? '' : 's'}
              {summary.search_bots != null ? ` · ${summary.search_bots} search` : ''}
              {summary.ai_bots != null ? ` · ${summary.ai_bots} AI` : ''}
              {' · '}<strong>{summary.unverified_requests} unverified request{summary.unverified_requests === 1 ? '' : 's'}</strong>
              {' · '}<strong>{summary.spoofed_requests || 0} spoofed request{(summary.spoofed_requests || 0) === 1 ? '' : 's'}</strong>
              {' · '}{summary.unverified_groups} group{summary.unverified_groups === 1 ? '' : 's'} · total {report.total_requests}
            </div>
          )}
          {!!(report.ip_ranges || []).length && (
            <>
              <h3>Official IP-range cache</h3>
              <div className="kr-table-wrap">
              <table className="kr-table">
                <thead><tr><th>Provider</th><th>Crawler</th><th>Prefixes</th><th>Last refresh</th><th>Status</th><th>Source</th></tr></thead>
                <tbody>
                  {report.ip_ranges.map((item) => (
                    <tr key={`${item.crawler_name}-${item.source_url}`}>
                      <td>{item.provider}</td>
                      <td>{item.crawler_name}</td>
                      <td>{item.available ? item.prefix_count : '—'}</td>
                      <td className="kr-muted">{item.refreshed_at ? String(item.refreshed_at).slice(0, 16).replace('T', ' ') : '—'}</td>
                      <td className="kr-muted">{item.available ? (item.stale ? 'stale cache' : 'cached') : 'unavailable'}</td>
                      <td className="kr-muted">{item.source_url}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </>
          )}
          <h3>Verified known crawlers</h3>
          {!report.verified_group.length && <p className="kr-muted">No verified bot visits yet. A bot appears here only when DNS or an official IP range confirms the claim.</p>}
          {report.verified_group.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Bot</th><th>Provider</th><th>Kind</th><th>Visits</th><th>Unique URLs</th><th>IPs</th><th>Last seen</th><th>URL activity</th><th>Method</th><th>DNS evidence</th><th>IP-range evidence</th></tr></thead>
              <tbody>
                {report.verified_group.map((bot) => (
                  <tr key={bot.bot}>
                    <td><strong>{bot.bot}</strong></td>
                    <td className="kr-muted">{bot.provider || '—'}</td>
                    <td className="kr-muted">{bot.kind || '—'}</td>
                    <td>{bot.visits}</td>
                    <td>{bot.unique_urls}</td>
                    <td>{bot.ips}</td>
                    <td className="kr-muted">{bot.last_seen ? String(bot.last_seen).slice(0, 16).replace('T', ' ') : '—'}</td>
                    <td className="kr-muted">{(bot.top_urls || []).slice(0, 4).join(', ') || '—'}</td>
                    <td className="kr-muted">{(bot.evidence || []).map((item) => item.method || '—').filter((value, index, all) => all.indexOf(value) === index).join(', ') || '—'}</td>
                    <td className="kr-muted">{(bot.evidence || []).map((item) => `${item.ip} → ${item.ptr || 'no PTR'} (${item.dns_status || 'dns'})`).join(' | ')}</td>
                    <td className="kr-muted">{(bot.evidence || []).map((item) => `${item.ip_range_status || 'n/a'}${item.matched_cidr ? ` ${item.matched_cidr}` : ''}`).join(' | ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Unverified requests</h3>
          {!report.unverified_group.length && <p className="kr-muted">No unverified requests.</p>}
          {report.unverified_group.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Claims to be</th><th>Provider</th><th>Requests</th><th>Unique URLs</th><th>IPs</th><th>URL activity</th><th>Why unverified</th><th>DNS evidence</th><th>IP-range evidence</th><th>Sample user agent</th></tr></thead>
              <tbody>
                {report.unverified_group.map((group) => (
                  <tr key={group.claimed_as}>
                    <td><strong>{group.claimed_as}</strong></td>
                    <td className="kr-muted">{group.provider || '—'}</td>
                    <td>{group.visits}</td>
                    <td>{group.unique_urls}</td>
                    <td>{group.ips}</td>
                    <td className="kr-muted">{(group.top_urls || []).slice(0, 4).join(', ') || '—'}</td>
                    <td className="kr-muted">{(group.reasons || []).join(', ')}</td>
                    <td className="kr-muted">{(group.evidence || []).map((item) => `${item.ip} → ${item.ptr || 'no PTR'} (${item.dns_status || 'dns'})`).join(' | ') || '—'}</td>
                    <td className="kr-muted">{(group.evidence || []).map((item) => item.ip_range_status || 'n/a').join(', ') || '—'}</td>
                    <td className="kr-muted">{group.sample_user_agent || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Spoofed requests</h3>
          {!(report.spoofed_group || []).length && <p className="kr-muted">No spoofed requests. A claim is marked spoofed only when reverse DNS names a host outside the bot’s official domains.</p>}
          {(report.spoofed_group || []).length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Claims to be</th><th>Provider</th><th>Requests</th><th>Unique URLs</th><th>IPs</th><th>URL activity</th><th>Why spoofed</th><th>DNS evidence</th><th>IP-range evidence</th><th>Sample user agent</th></tr></thead>
              <tbody>
                {report.spoofed_group.map((group) => (
                  <tr key={group.claimed_as}>
                    <td><strong>{group.claimed_as}</strong></td>
                    <td className="kr-muted">{group.provider || '—'}</td>
                    <td>{group.visits}</td>
                    <td>{group.unique_urls}</td>
                    <td>{group.ips}</td>
                    <td className="kr-muted">{(group.top_urls || []).slice(0, 4).join(', ') || '—'}</td>
                    <td className="kr-muted">{(group.reasons || []).join(', ')}</td>
                    <td className="kr-muted">{(group.evidence || []).map((item) => `${item.ip} → ${item.ptr || 'no PTR'} (${item.dns_status || 'dns'})`).join(' | ') || '—'}</td>
                    <td className="kr-muted">{(group.evidence || []).map((item) => item.ip_range_status || 'n/a').join(', ') || '—'}</td>
                    <td className="kr-muted">{group.sample_user_agent || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <details className="kr-details">
            <summary>Import request logs (authorized sources only)</summary>
            <form onSubmit={importRows}>
              <div className="kr-row">
                <select value={importSource} onChange={(e) => setImportSource(e.target.value)}>
                  <option value="server_logs">Server logs</option>
                  <option value="cdn_logs">CDN logs</option>
                  <option value="authorized_import">Authorized import</option>
                </select>
              </div>
              <textarea className="kr-textarea" rows="4" style={{ width: '100%' }} value={rowsText} onChange={(e) => setRowsText(e.target.value)} placeholder={'JSON rows or access-log lines:\n66.249.66.1 - - [01/Jan/2027:00:00:00 +0000] "GET /pricing HTTP/1.1" 200 123 "-" "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"'} />
              <button className="btn" type="submit" disabled={!rowsText.trim()}>Import rows</button>
            </form>
          </details>
        </>
      )}
    </section>
  )
}

function SensorSeoquake() {
  return (
    <section className="kr-card">
      <h2>Sensor &amp; SEOquake</h2>
      <p className="kr-muted">Sensor tracks search-result volatility by category/device. SEOquake is a page-level inspection utility. Neither proves why a ranking changed.</p>
      <div className="kr-metrics">
        <Metric label="Volatility" value="unavailable" />
        <Metric label="Category" value="unavailable" />
        <Metric label="Device" value="unavailable" />
      </div>
      <div className="kr-banner">Show a category-level volatility change and a separate page audit without inferring causality.</div>
      <h3>Page inspection (SEOquake-style)</h3>
      <div className="kr-row"><input placeholder="URL to inspect" /><button className="btn" type="button">Inspect page</button></div>
    </section>
  )
}

function SeoPatches() {
  const [domain, setDomain] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [diff, setDiff] = useState(null)
  const [manual, setManual] = useState({ page_url: '', field: 'title', current_value: '', proposed_value: '' })
  const [message, setMessage] = useState('')
  async function loadList(keepDiff) {
    const params = new URLSearchParams()
    if (statusFilter) params.set('status', statusFilter)
    if (domain) params.set('domain', domain)
    const data = await api(`/api/module-03/seo-patches?${params}`)
    setList(data)
    if (!keepDiff) setDiff(null)
  }
  useEffect(() => {
    loadList().catch(() => setList(null))
  }, [statusFilter])
  async function suggest(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await api('/api/module-03/seo-patches/suggest', {
        method: 'POST',
        body: JSON.stringify({ domain: domain || undefined }),
      })
      setMessage(`Suggestions created: ${result.suggestions_created} · already open: ${result.open_already}`)
      await loadList()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function createManual(event) {
    event.preventDefault()
    setError('')
    try {
      await api('/api/module-03/seo-patches', { method: 'POST', body: JSON.stringify(manual) })
      setManual({ page_url: '', field: 'title', current_value: '', proposed_value: '' })
      await loadList()
    } catch (err) { setError(err.message) }
  }
  async function showDiff(patch) {
    setError('')
    try { setDiff(await api(`/api/module-03/seo-patches/${patch.id}/diff`)) }
    catch (err) { setError(err.message) }
  }
  async function act(patch, action) {
    setError('')
    try {
      await api(`/api/module-03/seo-patches/${patch.id}/${action}`, { method: 'PATCH', body: JSON.stringify({}) })
      await loadList(true)
      if (diff?.patch_id === patch.id) showDiff(patch)
    } catch (err) { setError(err.message) }
  }
  const counts = list?.counts || {}
  return (
    <section className="kr-card">
      <h2>SEO Patches</h2>
      <p className="kr-muted">
        Review suggested metadata fixes, preview the diff, approve, apply through the workflow, and
        roll back to the prior version when needed. Nothing is applied without approval.
      </p>
      <form className="kr-simple" onSubmit={suggest}>
        <label className="kr-field">
          <span>Domain (optional)</span>
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="python.org" />
        </label>
        <button className="btn pri" type="submit" disabled={busy}>{busy ? 'Scanning…' : 'Suggest fixes from crawl'}</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {message && <p className="kr-banner ok">{message}</p>}
      {list && (
        <>
          <p className="kr-banner">{list.disclaimer}</p>
          <div className="kr-banner">
            <strong>suggested {counts.suggested || 0}</strong>
            {' · '}approved {counts.approved || 0}
            {' · '}applied {counts.applied || 0}
            {' · '}rolled back {counts.rolled_back || 0}
            {' · '}rejected {counts.rejected || 0}
          </div>
          <div className="kr-row">
            {[['', 'All'], ['suggested', 'Suggested'], ['approved', 'Approved'], ['applied', 'Applied'], ['rolled_back', 'Rolled back'], ['rejected', 'Rejected']].map(([id, label]) => (
              <button key={id} className={`btn${statusFilter === id ? ' pri' : ''}`} type="button" onClick={() => setStatusFilter(id)}>{label}</button>
            ))}
          </div>
          <details className="kr-details">
            <summary>Create a patch manually</summary>
            <form className="kr-row" onSubmit={createManual}>
              <input value={manual.page_url} onChange={(e) => setManual({ ...manual, page_url: e.target.value })} placeholder="Page URL" />
              <select value={manual.field} onChange={(e) => setManual({ ...manual, field: e.target.value })}>
                <option value="title">Title</option>
                <option value="meta_description">Meta description</option>
              </select>
              <input value={manual.current_value} onChange={(e) => setManual({ ...manual, current_value: e.target.value })} placeholder="Current value" />
              <input value={manual.proposed_value} onChange={(e) => setManual({ ...manual, proposed_value: e.target.value })} placeholder="Proposed value" />
              <button className="btn" type="submit">Create patch</button>
            </form>
          </details>
          {!list.patches.length && <p className="kr-muted">No patches in this view. Suggest fixes from a crawl or create one manually.</p>}
          {list.patches.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>Page</th><th>Field</th><th>Change</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                {list.patches.map((patch) => (
                  <tr key={patch.id}>
                    <td className="kr-muted">{patch.page_url}</td>
                    <td>{patch.field}</td>
                    <td className="kr-muted">
                      {(patch.current_value || '∅').slice(0, 60)}{(patch.current_value || '').length > 60 ? '…' : ''}
                      {' → '}
                      {(patch.proposed_value || '∅').slice(0, 60)}{(patch.proposed_value || '').length > 60 ? '…' : ''}
                    </td>
                    <td>
                      {patch.status}
                      <div className="kr-muted">
                        {patch.applied_at ? `applied ${String(patch.applied_at).slice(0, 10)}` : ''}
                        {patch.rolled_back_at ? ` · rolled back ${String(patch.rolled_back_at).slice(0, 10)}` : ''}
                      </div>
                    </td>
                    <td>
                      <button className="btn" type="button" onClick={() => showDiff(patch)}>Preview diff</button>
                      {' '}
                      {patch.status === 'suggested' && <button className="btn pri" type="button" onClick={() => act(patch, 'approve')}>Approve</button>}
                      {' '}
                      {patch.status === 'suggested' && <button className="btn" type="button" onClick={() => act(patch, 'reject')}>Reject</button>}
                      {' '}
                      {patch.status === 'approved' && <button className="btn pri" type="button" onClick={() => act(patch, 'apply')}>Apply</button>}
                      {' '}
                      {patch.status === 'applied' && <button className="btn" type="button" onClick={() => act(patch, 'rollback')}>Rollback</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          {diff && (
            <div className="kr-banner">
              <strong>Diff preview — {diff.field} on {diff.page_url}</strong> (status: {diff.status})
              <pre style={{ whiteSpace: 'pre-wrap', margin: '8px 0 0', fontFamily: 'monospace', fontSize: 12 }}>{diff.diff || '(no line differences)'}</pre>
              {diff.previous_value !== null && diff.previous_value !== undefined && (
                <p className="kr-muted">Prior version (rollback target): {diff.previous_value || '∅'}</p>
              )}
            </div>
          )}
        </>
      )}
    </section>
  )
}

function AiPageScan() {
  const [url, setUrl] = useState('')
  return (
    <section className="kr-card">
      <h2>Public AI Page Scan</h2>
      <p className="kr-muted">Scan a visible web page for UX, code, speed, or content feedback. No private tracking data required.</p>
      <div className="kr-row">
        <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/page" />
        <button className="btn pri" type="button">Scan page</button>
      </div>
      <div className="kr-metrics">
        <Metric label="UX" value="unavailable" />
        <Metric label="Code" value="unavailable" />
        <Metric label="Speed" value="unavailable" />
        <Metric label="Content" value="unavailable" />
      </div>
      <p className="kr-banner">For an unconnected URL, show visible-page findings only. Never display private visitor data.</p>
    </section>
  )
}

function IndexNow() {
  const [form, setForm] = useState({ host: '', key: '', action: 'updated', urls: '', key_location: '' })
  const [checkKey, setCheckKey] = useState(true)
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [observe, setObserve] = useState({ url: '', indexing_status: 'indexed', note: '' })
  async function loadReport() {
    setReport(await api('/api/module-03/indexnow/report'))
  }
  useEffect(() => {
    loadReport().catch(() => setReport(null))
  }, [])
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')
    try {
      const result = await api('/api/module-03/indexnow/submit', {
        method: 'POST',
        body: JSON.stringify({
          host: form.host,
          key: form.key,
          action: form.action,
          urls: form.urls.split(/[\n,]/).map((item) => item.trim()).filter(Boolean),
          key_location: form.key_location || undefined,
          check_key_file: checkKey,
        }),
      })
      const sub = result.submission
      setMessage(`Submission recorded: HTTP ${sub.http_status ?? 'failed'} · ${sub.accepted ? 'accepted' : 'not accepted'} · ${(sub.urls || []).length} URL(s). Indexing is tracked separately.`)
      await loadReport()
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  async function addObservation(event) {
    event.preventDefault()
    setError('')
    try {
      await api('/api/module-03/indexnow/observe', {
        method: 'POST',
        body: JSON.stringify({
          url: observe.url,
          indexing_status: observe.indexing_status,
          note: observe.note || undefined,
        }),
      })
      setObserve({ url: '', indexing_status: 'indexed', note: '' })
      await loadReport()
    } catch (err) { setError(err.message) }
  }
  const summary = report?.summary
  return (
    <section className="kr-card">
      <h2>IndexNow</h2>
      <p className="kr-muted">
        Notify participating search engines (Bing, Yandex, Seznam and others) when a URL is added,
        updated, or removed. IndexNow does not guarantee indexing — submission and indexing status
        are tracked separately.
      </p>
      <form className="kr-simple" onSubmit={submit}>
        <label className="kr-field">
          <span>Host</span>
          <input value={form.host} onChange={(e) => setForm({ ...form, host: e.target.value })} placeholder="example.com" />
        </label>
        <label className="kr-field">
          <span>IndexNow key</span>
          <input value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} placeholder="your-key-from-key-txt" />
        </label>
        <label className="kr-field">
          <span>Action</span>
          <select value={form.action} onChange={(e) => setForm({ ...form, action: e.target.value })}>
            <option value="added">Added</option>
            <option value="updated">Updated</option>
            <option value="deleted">Removed</option>
          </select>
        </label>
        <button className="btn pri" type="submit" disabled={busy || !form.host.trim() || !form.key.trim() || !form.urls.trim()}>
          {busy ? 'Submitting…' : 'Submit to IndexNow'}
        </button>
      </form>
      <p className="kr-muted" style={{ marginTop: -8 }}>
        URLs (one per line or comma separated, max 10,000):
        <textarea className="kr-textarea" rows="3" style={{ width: '100%' }} value={form.urls} onChange={(e) => setForm({ ...form, urls: e.target.value })} placeholder={'https://example.com/new-page'} />
        <label>
          <input type="checkbox" checked={checkKey} onChange={(e) => setCheckKey(e.target.checked)} />
          Check {form.key ? `${form.key}.txt` : 'key.txt'} on the host before submitting (recommended)
        </label>
      </p>
      {error && <p className="kr-error">{error}</p>}
      {message && <p className="kr-banner ok">{message}</p>}
      {report && (
        <>
          <p className="kr-banner">{report.disclaimer}</p>
          {summary && (
            <div className="kr-banner">
              <strong>{summary.submissions} submission{summary.submissions === 1 ? '' : 's'}</strong>
              {' · '}{summary.accepted_submissions} accepted by engine
              {' · '}{summary.urls_submitted} URL(s) submitted
              <br />
              <strong>{summary.observations} indexing observation{summary.observations === 1 ? '' : 's'}</strong>
              {' · '}{summary.urls_observed_indexed} URL(s) observed indexed — recorded separately
            </div>
          )}
          <h3>Submissions (engine responses)</h3>
          {!report.submissions.length && <p className="kr-muted">No submissions yet.</p>}
          {report.submissions.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>When</th><th>Host</th><th>Action</th><th>URLs</th><th>Engine response</th><th>Key check</th><th>Observed indexing (separate)</th></tr></thead>
              <tbody>
                {report.submissions.map((sub) => (
                  <tr key={sub.id}>
                    <td className="kr-muted">{String(sub.submitted_at || '').slice(0, 16).replace('T', ' ')}</td>
                    <td>{sub.host}</td>
                    <td>{sub.action_type}</td>
                    <td>{(sub.urls || []).length}</td>
                    <td>
                      HTTP {sub.http_status ?? '—'} · {sub.accepted ? 'accepted' : 'not accepted'}
                      <div className="kr-muted">{(sub.response_body || '').slice(0, 120)}</div>
                    </td>
                    <td className="kr-muted">
                      {sub.key_check?.checked
                        ? sub.key_check.reachable
                          ? `key.txt reachable${sub.key_check.body_matches_key ? ' (matches)' : ' (content differs)'}`
                          : `key.txt not reachable${sub.key_check.error ? `: ${sub.key_check.error.slice(0, 60)}` : ''}`
                        : 'not checked'}
                    </td>
                    <td className="kr-muted">
                      {sub.observed_indexing
                        ? Object.entries(sub.observed_indexing).map(([status, count]) => `${status}: ${count}`).join(', ')
                        : 'no observation yet'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
          <h3>Record indexing observation (separate record)</h3>
          <form className="kr-row" onSubmit={addObservation}>
            <input value={observe.url} onChange={(e) => setObserve({ ...observe, url: e.target.value })} placeholder="https://example.com/new-page" />
            <select value={observe.indexing_status} onChange={(e) => setObserve({ ...observe, indexing_status: e.target.value })}>
              <option value="indexed">Indexed</option>
              <option value="not_indexed">Not indexed</option>
              <option value="pending">Pending</option>
              <option value="unknown">Unknown</option>
            </select>
            <input value={observe.note} onChange={(e) => setObserve({ ...observe, note: e.target.value })} placeholder="Note (optional)" />
            <button className="btn" type="submit" disabled={!observe.url.trim()}>Record observation</button>
          </form>
          {!report.observations.length && <p className="kr-muted">No observations yet. After submitting, check the search engine later and record what you see.</p>}
          {report.observations.length > 0 && (
            <div className="kr-table-wrap">
            <table className="kr-table">
              <thead><tr><th>When</th><th>URL</th><th>Indexing status</th><th>Source</th><th>Note</th></tr></thead>
              <tbody>
                {report.observations.map((obs) => (
                  <tr key={obs.id}>
                    <td className="kr-muted">{String(obs.observed_at || '').slice(0, 16).replace('T', ' ')}</td>
                    <td className="kr-muted">{obs.url}</td>
                    <td><strong>{obs.indexing_status}</strong></td>
                    <td>{obs.source}</td>
                    <td className="kr-muted">{obs.note || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function SeoToolbar() {
  const [url, setUrl] = useState('')
  const [snapshot, setSnapshot] = useState(null)
  const [comparison, setComparison] = useState(null)
  const [checker, setChecker] = useState('keyword')
  const [checkForm, setCheckForm] = useState({ keyword: '', domain: '' })
  const [checkResult, setCheckResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const CHECKERS = [
    ['keyword', 'Keyword', (form) => form.keyword.trim()],
    ['serp', 'SERP', (form) => form.keyword.trim() && form.domain.trim()],
    ['backlink', 'Backlink', () => url.trim()],
    ['broken-link', 'Broken link', () => url.trim()],
    ['authority', 'Authority', (form) => form.domain.trim()],
  ]
  async function inspect(event) {
    event?.preventDefault()
    setBusy(true)
    setError('')
    setComparison(null)
    try { setSnapshot(await api(`/api/module-03/toolbar/inspect?url=${encodeURIComponent(url.trim())}`)) }
    catch (err) { setError(err.message); setSnapshot(null) } finally { setBusy(false) }
  }
  async function compare() {
    setError('')
    try { setComparison(await api(`/api/module-03/toolbar/compare?url=${encodeURIComponent(url.trim())}`)) }
    catch (err) { setError(err.message) }
  }
  async function runChecker(event) {
    event.preventDefault()
    setError('')
    try {
      setCheckResult(await api('/api/module-03/toolbar/check', {
        method: 'POST',
        body: JSON.stringify({ checker, url: url.trim() || undefined, domain: checkForm.domain.trim() || undefined, keyword: checkForm.keyword.trim() || undefined }),
      }))
    } catch (err) { setCheckResult(null); setError(err.message) }
  }
  const timeInfo = comparison?.comparison?.crawl_time
  return (
    <section className="kr-card">
      <h2>SEO Toolbar &amp; Free Checkers</h2>
      <p className="kr-muted">
        Inspect SEO information for any crawled URL like a browser toolbar, run focused quick
        checks, and compare a toolbar result with the same URL in the site audit — differences
        in crawl time are flagged.
      </p>
      <form className="kr-simple" onSubmit={inspect}>
        <label className="kr-field">
          <span>URL</span>
          <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.python.org/about/" />
        </label>
        <button className="btn pri" type="submit" disabled={busy || !url.trim()}>{busy ? 'Loading…' : 'Inspect'}</button>
        <button className="btn" type="button" disabled={!url.trim()} onClick={compare}>Compare with audit</button>
      </form>
      {error && <p className="kr-error">{error}</p>}
      {snapshot && (
        <>
          <p className="kr-banner">{snapshot.disclaimer}</p>
          {snapshot.status === 'not_in_index' ? (
            <p className="kr-muted">{snapshot.disclaimer}</p>
          ) : (
            <>
              <div className="kr-metrics">
                <Metric label="HTTP status" value={snapshot.http_status} />
                <Metric label="Title length" value={snapshot.title ? snapshot.title.length : 'missing'} />
                <Metric label="Meta description" value={snapshot.meta_description ? `${snapshot.meta_description.length} chars` : 'missing'} />
                <Metric label="Headings" value={snapshot.heading_count} />
                <Metric label="Words" value={snapshot.word_count} />
                <Metric label="Links (in / out / in-bound)" value={`${snapshot.links.internal} / ${snapshot.links.external} / ${snapshot.links.inbound}`} />
              </div>
              <p className="kr-muted">Title: {snapshot.title || '—'} · Canonical: {snapshot.canonical_url || '—'}</p>
              <p className="kr-muted">
                Toolbar crawled at: {snapshot.crawled_at ? String(snapshot.crawled_at).slice(0, 16).replace('T', ' ') : 'unknown'} ·
                {' '}Checks: {Object.entries(snapshot.checks || {}).map(([k, v]) => `${k}: ${v ? 'ok' : 'issue'}`).join(', ')}
              </p>
            </>
          )}
        </>
      )}
      {comparison && (
        <div className="kr-banner">
          <strong>Toolbar vs audit comparison</strong>
          {comparison.comparison?.audit_found === false && <p className="kr-muted">{comparison.comparison.summary}</p>}
          {comparison.comparison?.audit_found && (
            <>
              <p style={{ margin: '6px 0' }}>
                Toolbar crawl time: {timeInfo?.toolbar_crawled_at ? String(timeInfo.toolbar_crawled_at).slice(0, 16).replace('T', ' ') : 'unknown'}
                {' · '}Audit crawl time: {timeInfo?.audit_crawled_at ? String(timeInfo.audit_crawled_at).slice(0, 16).replace('T', ' ') : 'unknown'}
              </p>
              <p style={{ margin: '6px 0' }} className={timeInfo?.crawl_times_differ ? 'kr-error' : ''}>
                {timeInfo?.crawl_times_differ
                  ? `Crawl time difference flagged: ${timeInfo.difference_hours} hours between toolbar and audit snapshots. ${comparison.comparison.summary}`
                  : `Crawl times match (${timeInfo?.difference_hours ?? '?'} hours apart).`}
              </p>
              {comparison.comparison.field_differences.length > 0 ? (
                <p style={{ margin: '6px 0' }}>Field differences: {comparison.comparison.field_differences.map((d) => `${d.field} (toolbar: "${(d.toolbar || '∅').slice(0, 40)}" vs audit: "${(d.audit || '∅').slice(0, 40)}")`).join(' | ')}</p>
              ) : (
                <p style={{ margin: '6px 0' }} className="kr-muted">No title/meta/canonical/status differences between the two snapshots.</p>
              )}
            </>
          )}
        </div>
      )}
      <h3>Free checkers</h3>
      <form className="kr-row" onSubmit={runChecker}>
        <select value={checker} onChange={(e) => setChecker(e.target.value)}>
          {CHECKERS.map(([id, label]) => <option key={id} value={id}>{label} checker</option>)}
        </select>
        <input value={checkForm.keyword} onChange={(e) => setCheckForm({ ...checkForm, keyword: e.target.value })} placeholder="Keyword (keyword/SERP checks)" />
        <input value={checkForm.domain} onChange={(e) => setCheckForm({ ...checkForm, domain: e.target.value })} placeholder="Domain (SERP/authority checks)" />
        <button className="btn pri" type="submit">Run check</button>
      </form>
      {checkResult && (
        <pre className="kr-banner" style={{ whiteSpace: 'pre-wrap', fontFamily: 'monospace', fontSize: 12 }}>
          {JSON.stringify(checkResult, null, 2)}
        </pre>
      )}
    </section>
  )
}

const VIEW_COMPONENTS = {
  explorer: Explorer,
  rank: RankTracker,
  gsc: Gsc,
  analytics: Analytics,
  pkd: PersonalKd,
  cannibal: Cannibal,
  map: MapRank,
  strategy: Strategy,
  ai: AiVisibility,
  'dr-ur': DrUr,
  unlinked: UnlinkedMentions,
  'backlink-gap': BacklinkGap,
  authority: AuthorityNetwork,
  'risk-outreach': RiskOutreach,
  'link-reports': LinkReports,
  'crawler-source': CrawlerSource,
  'crawlers-sources': CrawlersSources,
  'site-audit': SiteAuditView,
  'technical-audit': TechnicalSeoAudit,
  'seo-toolbar': SeoToolbar,
  'bot-analytics': BotAnalytics,
  'sensor-seoquake': SensorSeoquake,
  indexnow: IndexNow,
  'seo-patches': SeoPatches,
  'ai-page-scan': AiPageScan,
  bots: BotAnalytics,
  patches: SeoPatches,
  toolbar: SeoToolbar,
}
