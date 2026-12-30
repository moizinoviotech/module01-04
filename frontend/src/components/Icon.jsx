const vb = { ExportBox: '0 0 16 16', SearchLink: '0 0 12 12' }

export default function Icon({ n, s = 14, className }) {
  return (
    <svg width={s} height={s} viewBox={vb[n] || '0 0 14 14'} className={className} aria-hidden="true">
      <use href={`/assets/icons/sprite.svg#${n}`} />
    </svg>
  )
}
