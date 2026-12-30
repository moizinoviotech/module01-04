import Icon from './Icon'
import { sidebar } from '../data'

export default function Sidebar() {
  return (
    <aside className="side">
      {sidebar.map((sec, i) => (
        <section key={i} className="sec">
          {sec.title && (
            <div className="sec-row">
              <span>{sec.title}</span>
              {sec.caret && <Icon n="CaretUpBold" s={8} />}
            </div>
          )}
          {sec.note && <div className="side-row note">{sec.note}</div>}
          {sec.items.map((it) => {
            const item = typeof it === 'string' ? { label: it } : it
            return (
              <a key={item.label} href="#" className={'side-row' + (item.active ? ' on' : '')} title={item.label}>
                <span>{item.label}</span>
                {item.icon && <Icon n={item.icon} s={12} className="row-ic" />}
                {item.isNew && (
                  <span className="new">
                    <span>New</span>
                  </span>
                )}
              </a>
            )
          })}
        </section>
      ))}
    </aside>
  )
}
