import Icon from './Icon'
import { topNav } from '../data'

const LOGO_A =
  'M2 4.5V7H8.68893V10.0645H4.90329C2.18465 10.0645 0.64209 11.5343 0.64209 14.1419C0.64209 16.7495 2.18613 18.2277 4.90476 18.2277H5.10044C6.60117 18.2277 7.77577 17.6844 8.68893 16.7933L8.69528 18H12V4.5H2ZM5.94838 15.837C4.55618 15.837 3.92584 15.2937 3.92584 14.1419C3.92584 12.9901 4.55671 12.49 5.94838 12.4687H8.68893C8.68893 14.3593 7.81908 15.7286 5.94838 15.837Z'
const LOGO_TEXT =
  'M42.2637 4.51465C46.1999 4.51473 48.0048 6.38314 48.0049 10.5557V12.4033H39.7842V12.9688C39.7842 15.0335 40.4587 15.75 42.2637 15.75C43.633 15.75 44.1334 15.4898 44.4814 14.5771H47.7441C47.2875 17.1844 45.5257 18.2275 42.2637 18.2275C38.3273 18.2275 36.5001 16.3591 36.5 12.1865V10.5557C36.5001 6.38305 38.3273 4.51465 42.2637 4.51465ZM62.9131 4.53613C66.4362 4.53617 67.6324 5.384 68.1328 8.20898H64.957C64.7833 7.36169 64.0655 7.03558 63 7.01367C61.4779 7.01368 61.2607 7.64364 61.2607 8.55664C61.2608 9.29535 61.5213 9.59971 62.5215 9.75195L64.5879 10.0557C67.2194 10.4467 68.3721 11.6431 68.3721 13.9248C68.3719 16.9024 66.806 18.2275 63.3262 18.2275C60.5637 18.2275 58.3459 17.7713 57.9326 14.5547H61.1514C61.4994 15.511 62.1092 15.75 63.3271 15.75C64.7185 15.7499 65.1973 15.3799 65.1973 14.1631C65.1972 13.3592 64.8049 12.9677 63.8047 12.8154L61.7383 12.5117C59.1941 12.1426 58.0851 10.9687 58.085 8.73047C58.085 5.84026 59.5855 4.53613 62.9131 4.53613ZM57.7217 2.5H54.6982C53.5894 2.5 53.2666 2.7389 53.2666 4.04297V4.5H56.7422V7H53.2842V18.0107H50L50.001 4.33984C50.0011 1.29775 51.0881 0.015689 54.6543 0.015625H57.7217V2.5ZM17.75 4.5H22V7H17.75V18.002H14.5V0H17.75V4.5ZM25.25 18H22V7H25.25V18ZM35.75 7H31.25V18H28V4.5H35.75V7ZM42.2627 7.01367C40.4579 7.01372 39.7842 7.73059 39.7842 9.77344V10.0781H44.7207V9.77344C44.7207 7.73052 44.0676 7.01367 42.2627 7.01367Z'

export default function Header() {
  return (
    <>
      <div className="top">
        <nav className="topnav">
          <a className="logo" href="#" aria-label="Ahrefs">
            <svg width="69" height="20" fill="none">
              <path d={LOGO_A} fill="#FF8800" />
              <path d={LOGO_TEXT} fill="#FFFFFF" />
            </svg>
          </a>
          <button className="all" type="button" aria-label="All tools">
            <Icon n="Grid" s={14} />
            <span>All tools</span>
          </button>
          <ul className="menu">
            {topNav.map((t) => (
              <li key={t.label}>
                <a href="#" className={t.active ? 'active' : ''}>
                  <span className="nl">
                    {t.label}
                    {t.isNew && (
                      <span className="new">
                        <span>New</span>
                      </span>
                    )}
                  </span>
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="top-right">
          <button className="ico-btn" type="button" aria-label="Search">
            <Icon n="Search" s={16} />
          </button>
          <button className="ico-btn" type="button" aria-label="Feedback">
            <Icon n="ExportBox" s={16} />
          </button>
          <a className="upgrade" href="#">
            <Icon n="Stars" s={14} />
            <span>Upgrade</span>
          </a>
          <button className="ws" type="button">
            <span>Team AI's workspace</span>
            <Icon n="CaretDown" s={8} />
          </button>
        </div>
      </div>

      <div className="sub">
        <div className="sub-inner">
          <div className="sub-title">Keyword Research</div>
          <div className="search">
            <button className="seg proto" type="button" aria-label="Protocol">
              <span>http + https</span>
              <Icon n="CaretDown" s={8} />
            </button>
            <div className="seg field">
              <input defaultValue="wordcount.com" spellCheck="false" placeholder="Domain or URL" />
              <a className="f-ic open" href="#" aria-label="Open wordcount.com">
                <Icon n="OpenInNew" s={14} />
              </a>
              <button className="f-ic close" type="button" aria-label="Clear">
                <Icon n="Close" s={14} />
              </button>
            </div>
            <button className="seg mode" type="button" aria-label="Mode">
              <span>Subdomains</span>
              <Icon n="CaretDown" s={8} />
            </button>
            <button className="seg go" type="button" aria-label="Search">
              <Icon n="Search" s={14} />
            </button>
          </div>
          <div className="sub-right">
            <button className="sub-btn" type="button">
              <Icon n="Setting" s={14} />
              <span>Settings</span>
            </button>
            <button className="sub-btn" type="button">
              <Icon n="LookerStudio" s={14} />
              <span>Data Studio</span>
            </button>
          </div>
        </div>
      </div>
    </>
  )
}
