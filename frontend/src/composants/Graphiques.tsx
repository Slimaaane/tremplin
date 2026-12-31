import { ChartNoAxesColumn, Table2 } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { jour } from '../outils'
import { Bouton, Carte } from './base'

/** Carte avec un graphique et la même information en tableau. */
export function CarteGraphique({ titre, note, entetes, lignes, children, action }: { titre: string; note?: ReactNode; entetes: string[]; lignes: (string | number)[][]; children: ReactNode; action?: ReactNode }) {
  const [tableau, setTableau] = useState(false)
  return (
    <Carte titre={titre} action={<div className="rang serre">{action}<Bouton petit variante="discret" icone={tableau ? ChartNoAxesColumn : Table2} nom={tableau ? 'Voir le graphique' : 'Voir les chiffres en tableau'} onClick={() => setTableau(!tableau)} /></div>}>
      {tableau ? (
        <div className="defile" style={{ maxHeight: 480 }} tabIndex={0}><table className="donnees">
          <thead className="fixe-haut"><tr>{entetes.map((e, i) => <th key={e} className={i ? 'num' : ''}>{e}</th>)}</tr></thead>
          <tbody>{lignes.map((l, i) => <tr key={i}>{l.map((c, j) => <td key={j} className={j ? 'num' : ''}>{c}</td>)}</tr>)}</tbody>
        </table></div>
      ) : children}
      {note && <p className="doux petit" style={{ marginTop: 12 }}>{note}</p>}
    </Carte>
  )
}

export interface Barre { nom: string; valeur: number; affiche?: string; pale?: boolean; detail?: ReactNode; cle?: string }

/** Barres horizontales d'une seule teinte ; hachures pour « pas dans ton profil ». */
export function Barres({ donnees, max, etiquette = 150, choisir }: { donnees: Barre[]; max?: number; etiquette?: number; choisir?: (b: Barre) => void }) {
  const [survol, setSurvol] = useState<number | null>(null)
  const plafond = max ?? Math.max(1, ...donnees.map((d) => d.valeur))
  return (
    <div className="barres" style={{ '--etiq': `${etiquette}px` } as React.CSSProperties} onMouseLeave={() => setSurvol(null)}>
      {donnees.map((d, i) => (
        <div key={d.nom} className="ligne" tabIndex={d.detail || choisir ? 0 : undefined} role={choisir ? 'button' : undefined} style={choisir && { cursor: 'pointer' }}
          onMouseEnter={() => setSurvol(i)} onFocus={() => setSurvol(i)} onBlur={() => setSurvol(null)} onClick={() => choisir?.(d)} onKeyDown={(e) => e.key === 'Enter' && choisir?.(d)}>
          <span className="nom" title={d.nom}>{d.nom}</span>
          <span><span className={`barre-g ${d.pale ? 'pale' : ''}`} style={{ display: 'block', width: `${(100 * d.valeur) / plafond}%` }} /></span>
          <span className="val">{d.affiche ?? d.valeur}</span>
          {survol === i && d.detail && <span className="infobulle" role="tooltip" style={{ left: `calc(${etiquette}px + 24px)`, bottom: '100%' }}>{d.detail}</span>}
        </div>
      ))}
    </div>
  )
}

function useLargeur() {
  const ref = useRef<HTMLDivElement>(null)
  const [largeur, setLargeur] = useState(560)
  useEffect(() => {
    if (!ref.current) return
    const o = new ResizeObserver(([e]) => setLargeur(Math.max(260, e.contentRect.width)))
    o.observe(ref.current)
    return () => o.disconnect()
  }, [])
  return { ref, largeur }
}

/** Candidatures et réponses par semaine, avec l'objectif en repère. */
export function Semaines({ semaines, cible }: { semaines: { debut: string; envoyees: number; reponses: number }[]; cible: number }) {
  const { ref, largeur } = useLargeur()
  const [survol, setSurvol] = useState<number | null>(null)
  const H = 190, bas = 24, haut = 14, gauche = 26
  const brut = Math.max(cible, ...semaines.map((s) => Math.max(s.envoyees, s.reponses)), 4)
  const pas = brut <= 5 ? 1 : brut <= 12 ? 4 : brut <= 25 ? 5 : Math.ceil(brut / 50) * 10
  const max = Math.ceil(brut / pas) * pas
  const y = (v: number) => haut + (H - haut - bas) * (1 - v / max)
  const pasX = (largeur - gauche) / semaines.length
  const l = Math.min(20, pasX / 3)
  const barre = (x: number, v: number) => {
    const h = y(0) - y(v), r = Math.min(4, h)
    return `M${x},${y(0)}v${-(h - r)}q0,${-r} ${r},${-r}h${l - 2 * r}q${r},0 ${r},${r}v${h - r}z`
  }
  const s = survol === null ? null : semaines[survol]
  return (
    <div ref={ref} style={{ position: 'relative' }} onMouseLeave={() => setSurvol(null)}>
      <div className="legende" style={{ marginBottom: 6 }}><span><i />Candidatures envoyées</span><span><i style={{ background: 'var(--s2)' }} />Réponses reçues</span></div>
      <svg width={largeur} height={H} role="img" aria-label="Candidatures envoyées et réponses reçues par semaine">
        {Array.from({ length: max / pas + 1 }, (_, i) => i * pas).map((v) => (
          <g key={v}><line x1={gauche} x2={largeur} y1={y(v)} y2={y(v)} stroke="var(--grille)" /><text x={gauche - 7} y={y(v) + 4} textAnchor="end">{v}</text></g>
        ))}
        {semaines.map((w, i) => {
          const c = gauche + pasX * (i + 0.5)
          return (
            <g key={w.debut} tabIndex={0} onMouseEnter={() => setSurvol(i)} onFocus={() => setSurvol(i)} onBlur={() => setSurvol(null)} aria-label={`Semaine du ${jour(w.debut)} : ${w.envoyees} envoyées, ${w.reponses} réponses`}>
              <rect x={c - pasX / 2} y={haut} width={pasX} height={H - haut - bas} fill={survol === i ? 'var(--creux)' : 'transparent'} />
              {w.envoyees > 0 && <path d={barre(c - l - 1, w.envoyees)} fill="var(--s1)" />}
              {w.reponses > 0 && <path d={barre(c + 1, w.reponses)} fill="var(--s2)" />}
              {(i % 2 === semaines.length % 2 ? pasX > 60 : true) && <text x={c} y={H - 6} textAnchor="middle">{i === semaines.length - 1 ? 'Cette sem.' : jour(w.debut)}</text>}
            </g>
          )
        })}
        <line x1={gauche} x2={largeur} y1={y(cible)} y2={y(cible)} stroke="var(--doux)" strokeDasharray="4 4" />
        <text x={gauche + 4} y={y(cible) - 5}>Objectif {cible}</text>
      </svg>
      {s && survol !== null && (
        <div className="infobulle" style={{ left: Math.min(Math.max(gauche + pasX * (survol + 0.5) - 75, 0), largeur - 165), top: 0 }}>
          Semaine du {jour(s.debut)}<br /><b>{s.envoyees}</b> envoyée{s.envoyees > 1 ? 's' : ''}, <b>{s.reponses}</b> réponse{s.reponses > 1 ? 's' : ''}
        </div>
      )}
    </div>
  )
}
