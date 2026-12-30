import { railIcons } from '../railIcons'
import { rail } from '../data'

function RailIcon({ name, active }) {
  const paths = railIcons[name]
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
      {active && <path d={paths[0]} fill="#ffdbb3" />}
      {paths.slice(1).map((d, i) => (
        <path key={i} d={d} fill="currentColor" fillRule="evenodd" clipRule="evenodd" />
      ))}
    </svg>
  )
}

export default function Rail() {
  return (
    <nav className="rail">
      {rail.map((r) => {
        const cls = 'rail-item' + (r.link ? ' is-link' : '') + (r.active ? ' active' : '')
        const inner = (
          <>
            <span className="ri-ico"><RailIcon name={r.icon} active={r.active} /></span>
            <span className="ri-lab">{r.label}</span>
          </>
        )
        return r.link ? (
          <a key={r.label} href="#" className={cls} title={r.label}>{inner}</a>
        ) : (
          <button key={r.label} type="button" className={cls} title={r.label}>{inner}</button>
        )
      })}
    </nav>
  )
}
