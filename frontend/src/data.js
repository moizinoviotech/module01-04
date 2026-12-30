export const topNav = [
  { label: 'Dashboard' },
  { label: 'Brand Radar' },
  { label: 'AI Content Helper' },
  { label: 'SMM' },
  { label: 'Traffic Explorer', isNew: true },
  { label: 'Site Explorer', active: true },
  { label: 'Keywords Explorer' },
  { label: 'Content Explorer' },
  { label: 'Site Audit' },
]

export const rail = [
  { label: 'Brand Radar', icon: 'radar', link: true },
  { label: 'Site Explorer', icon: 'globe', link: true, active: true },
  { label: 'Traffic Explorer', icon: 'eye', link: true },
  { label: 'Web Analytics', icon: 'bars' },
  { label: 'Bot Analytics', icon: 'bot' },
  { label: 'Site Audit', icon: 'audit' },
  { label: 'Rank Tracker', icon: 'trend' },
  { label: 'GSC Insights', icon: 'gsc' },
]

export const sidebar = [
  {
    items: [
      { label: 'Overview', active: true },
      { label: 'Page inspect', icon: 'SearchLink' },
      'Site structure',
      'Calendar',
      'Opportunities',
    ],
  },
  { title: 'Traffic Analytics', note: 'Moved to:', items: [{ label: 'Traffic Explorer', isNew: true }] },
  { title: 'Competitive analysis', caret: true, items: ['Content gap', 'Link intersect'] },
  {
    title: 'Backlink profile',
    caret: true,
    items: ['Backlinks', 'Broken backlinks', 'Referring domains', 'Anchors', 'Linking authors', 'Referring IPs'],
  },
  {
    title: 'Organic search',
    caret: true,
    items: ['Organic keywords', 'Organic positions', 'Top pages', 'Organic competitors', { label: 'Keyword lists', isNew: true }],
  },
  { title: 'Paid search', caret: true, items: ['Paid keywords', 'Ads', 'Paid pages'] },
  { title: 'Pages', caret: true, items: ['Best by links', 'Crawled pages'] },
  { title: 'Outgoing links', caret: true, items: ['Linked domains', 'Outgoing anchors', 'Outgoing links'] },
  { title: 'Internal links', caret: true, items: ['Internal links', 'Most linked pages', 'Internal anchors'] },
  { title: 'Legacy', caret: true, items: ['Paid keywords', 'Ads', 'Paid pages'] },
]
