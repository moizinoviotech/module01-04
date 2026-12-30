import Icon from './Icon'
import { sidebar as defaultSidebar } from '../data'

export default function Sidebar({ sections = defaultSidebar, activeView, onSelect }) {
  return (
    <aside className="side">
      {sections.map((sec, i) => (
        <section key={sec.title || i} className="sec">
          {sec.title && (
            <div className="sec-row">
              <span>{sec.title}</span>
              {sec.caret && <Icon n="CaretUpBold" s={8} />}
            </div>
          )}
          {sec.note && <div className="side-row note">{sec.note}</div>}
          {sec.items.map((it) => {
            const item = typeof it === 'string' ? { label: it } : it
            const isActive = activeView ? item.view === activeView : Boolean(item.active)
            const clickable = Boolean(item.view && onSelect)
            const cls = 'side-row' + (isActive ? ' on' : '')
            const content = (
              <>
                <span>{item.label}</span>
                {item.icon && <Icon n={item.icon} s={12} className="row-ic" />}
                {item.isNew && (
                  <span className="new">
                    <span>New</span>
                  </span>
                )}
              </>
            )
            if (clickable) {
              return (
                <button
                  key={item.label}
                  type="button"
                  className={cls}
                  title={item.label}
                  onClick={() => onSelect(item.view)}
                >
                  {content}
                </button>
              )
            }
            return (
              <a key={item.label} href={item.href || '#'} className={cls} title={item.label}>
                {content}
              </a>
            )
          })}
        </section>
      ))}
    </aside>
  )
}
