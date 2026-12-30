export const topNav = [
  { label: 'Keyword Research', module: 'm1', active: true },
  { label: 'Backlinks', module: 'm2' },
]

export const rail = [
  { label: 'Keyword Research', icon: 'gsc', link: true, active: true },
  { label: 'Backlinks', icon: 'trend', link: true },
]

export const moduleSidebars = {
  m1: [
    {
      title: 'Keyword research',
      caret: true,
      items: [
        { label: 'Keywords Explorer', view: 'explorer', active: true },
        { label: 'Keyword Strategy Builder', view: 'strategy' },
        { label: 'Personal Keyword Difficulty', view: 'pkd' },
      ],
    },
    {
      title: 'Rank tracking',
      caret: true,
      items: [
        { label: 'Rank Tracker', view: 'rank' },
        { label: 'AI Search Visibility', view: 'ai' },
        { label: 'Map Rank Tracker', view: 'map' },
      ],
    },
    {
      title: 'Optimization',
      caret: true,
      items: [
        { label: 'Cannibalization Report', view: 'cannibal' },
      ],
    },
    {
      title: 'Performance',
      caret: true,
      items: [
        { label: 'GSC Insights', view: 'gsc' },
        { label: 'Web Analytics', view: 'analytics' },
      ],
    },
  ],
  m2: [
    {
      title: 'Backlinks',
      caret: true,
      items: [
        { label: 'DR & UR', view: 'dr-ur', active: true },
        { label: 'Unlinked Mentions & Prospects', view: 'unlinked' },
        { label: 'Backlink Intelligence & Content Gap', view: 'backlink-gap' },
      ],
    },
    {
      title: 'Authority & risk',
      caret: true,
      items: [
        { label: 'Authority Score & Network Graph', view: 'authority' },
        { label: 'Backlink Risk & Outreach', view: 'risk-outreach' },
      ],
    },
    {
      title: 'Reports',
      caret: true,
      items: [
        { label: 'Backlink & Link Building Reports', view: 'link-reports' },
      ],
    },
  ],
}

export const sidebar = moduleSidebars.m1
