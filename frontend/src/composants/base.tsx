import { Check, CircleAlert, CircleCheck, Copy, Inbox, Info, LoaderCircle, X, type LucideIcon } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type KeyboardEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { STATUTS, type Ton } from '../outils'
import type { Statut } from '../types'

type BoutonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: 'contour' | 'plein' | 'discret' | 'danger'; icone?: LucideIcon; occupe?: boolean; petit?: boolean; actif?: boolean; nom?: string
}

/** Sans texte, `nom` donne l'intitulé lu par les lecteurs d'écran et affiché au survol. */
export function Bouton({ variante = 'contour', icone: Icone, occupe, petit, actif, nom, children, className = '', ...reste }: BoutonProps) {
  const classes = ['bouton', variante !== 'contour' && variante, petit && 's', actif && 'actif', !children && 'icone', className].filter(Boolean).join(' ')
  return (
    <button type="button" aria-label={nom} title={nom} {...reste} className={classes} disabled={reste.disabled || occupe} aria-busy={occupe || undefined}>
      {occupe ? <LoaderCircle className="tourne" aria-hidden /> : Icone && <Icone aria-hidden />}
      {children}
    </button>
  )
}

export function Pastille({ ton = 'neutre', icone: Icone, children }: { ton?: Ton; icone?: LucideIcon; children: ReactNode }) {
  return <span className={`pastille ${ton}`}>{Icone && <Icone aria-hidden />}{children}</span>
}

const ICONES_TON: Partial<Record<Ton, LucideIcon>> = { vert: Check, rouge: X }
export function PastilleStatut({ statut }: { statut: Statut }) {
  const s = STATUTS[statut]
  return <Pastille ton={s.ton} icone={ICONES_TON[s.ton]}>{s.nom}</Pastille>
}

export function Score({ valeur, taille = '' }: { valeur: number; taille?: '' | 's' | 'grand' }) {
  const niveau = valeur >= 80 ? 'bon' : valeur >= 65 ? 'moyen' : ''
  return <span className={`score ${niveau} ${taille}`} title={`Score ${valeur} sur 100`}><span className="invisible">Score </span>{valeur}</span>
}

export function Entete({ titre, texte, children }: { titre: ReactNode; texte?: ReactNode; children?: ReactNode }) {
  return (
    <header className="entete">
      <div className="texte"><h1>{titre}</h1>{texte && <p>{texte}</p>}</div>
      {children && <div className="actions">{children}</div>}
    </header>
  )
}

export function Carte({ titre, action, children, className = '' }: { titre?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`carte ${className}`}>
      {(titre || action) && <header>{titre && <h2>{titre}</h2>}{action && <div className="pousse">{action}</div>}</header>}
      {children}
    </section>
  )
}

export function Champ({ libelle, aide, children }: { libelle: string; aide?: ReactNode; children: ReactNode }) {
  return <label className="champ"><span>{libelle}</span>{children}{aide && <small>{aide}</small>}</label>
}

export function Interrupteur({ actif, changer, libelle, aide, desactive }: { actif: boolean; changer: (v: boolean) => void; libelle: ReactNode; aide?: ReactNode; desactive?: boolean }) {
  return (
    <label className="case">
      <input type="checkbox" role="switch" className="interrupteur" checked={actif} disabled={desactive} onChange={(e) => changer(e.target.checked)} />
      <span>{libelle}{aide && <small className="petit">{aide}</small>}</span>
    </label>
  )
}

export interface Option<T extends string> { cle: T; nom: ReactNode; n?: number; icone?: LucideIcon }
export function Segments<T extends string>({ valeur, options, changer, nom }: { valeur: T; options: Option<T>[]; changer: (v: T) => void; nom: string }) {
  return (
    <div className="segments" role="group" aria-label={nom}>
      {options.map((o) => (
        <button key={o.cle} type="button" aria-pressed={o.cle === valeur} onClick={() => changer(o.cle)}>{o.nom}{o.n !== undefined && <span className="n">{o.n}</span>}</button>
      ))}
    </div>
  )
}

export function Onglets<T extends string>({ valeur, options, changer }: { valeur: T; options: Option<T>[]; changer: (v: T) => void }) {
  const fleche = (e: React.KeyboardEvent) => {
    const pas = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!pas) return
    const i = options.findIndex((o) => o.cle === valeur)
    const suivant = options[(i + pas + options.length) % options.length]
    changer(suivant.cle)
    ;(e.currentTarget.children[options.indexOf(suivant)] as HTMLElement).focus()
  }
  return (
    <div className="onglets" role="tablist" onKeyDown={fleche}>
      {options.map(({ cle, nom, n, icone: Icone }) => (
        <button key={cle} type="button" role="tab" aria-selected={cle === valeur} ref={cle === valeur ? montrer : undefined} tabIndex={cle === valeur ? 0 : -1} onClick={() => changer(cle)}>
          {Icone && <Icone aria-hidden />}{nom}{n ? <span className="pastille">{n}</span> : null}
        </button>
      ))}
    </div>
  )
}

export function Modale({ titre, fermer, children, pied, large }: { titre: string; fermer: () => void; children: ReactNode; pied?: ReactNode; large?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (d && !d.open) {
      d.showModal() // le navigateur met le curseur sur « Fermer » : on le place sur le premier champ
      d.querySelector<HTMLElement>('.contenu :is(input:not([type=checkbox], [type=radio]), textarea, select)')?.focus()
    }
    return () => d?.close()
  }, [])
  // Entrée dans un champ valide, comme dans un formulaire. Jamais une suppression : ce bouton-là n'est pas « plein ».
  const entree = (e: KeyboardEvent) => {
    const champ = e.target as HTMLInputElement
    if (e.key !== 'Enter' || e.nativeEvent.isComposing || champ.tagName !== 'INPUT' || ['checkbox', 'radio', 'search', 'color'].includes(champ.type)) return
    e.preventDefault()
    ref.current?.querySelector<HTMLButtonElement>('footer .plein:not(:disabled)')?.click()
  }
  return (
    <dialog ref={ref} className={`modale ${large ? 'large' : ''}`} aria-label={titre} onCancel={(e) => { e.preventDefault(); fermer() }} onMouseDown={(e) => e.target === ref.current && fermer()} onKeyDown={entree}>
      <header><h2>{titre}</h2><Bouton variante="discret" petit icone={X} nom="Fermer" onClick={fermer} /></header>
      <div className="contenu">{children}</div>
      {pied && <footer>{pied}</footer>}
    </dialog>
  )
}

/** Sur un écran étroit, le menu des sections défile : on amène la section ouverte sous les yeux. */
export const montrer = (e: HTMLElement | null) => {
  const menu = e?.parentElement
  if (e && menu && menu.scrollWidth > menu.clientWidth) menu.scrollLeft = e.offsetLeft - (menu.clientWidth - e.offsetWidth) / 2
}

export function Vide({ icone: Icone = Inbox, titre, children, action }: { icone?: LucideIcon; titre: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="vide"><Icone aria-hidden /><h3>{titre}</h3>{children && <p>{children}</p>}{action && <div className="rang">{action}</div>}</div>
}

export function Chargement({ texte = 'Chargement' }: { texte?: string }) {
  return <div className="chargement" role="status"><LoaderCircle className="tourne" size={26} aria-hidden /><span className="invisible">{texte}</span></div>
}

export function Bandeau({ ton = 'bleu', icone: Icone, children, action }: { ton?: 'bleu' | 'orange' | 'rouge' | 'vert'; icone?: LucideIcon; children: ReactNode; action?: ReactNode }) {
  const I = Icone ?? (ton === 'vert' ? CircleCheck : ton === 'bleu' ? Info : CircleAlert)
  return <div className={`bandeau ${ton}`}><I aria-hidden /><div className="etire">{children}</div>{action}</div>
}

export function Probleme({ erreur, reessayer }: { erreur: unknown; reessayer?: () => void }) {
  return <Bandeau ton="rouge" action={reessayer && <Bouton petit onClick={reessayer}>Réessayer</Bouton>}>{erreur instanceof Error ? erreur.message : 'Une erreur est survenue.'}</Bandeau>
}

export function Copier({ texte, libelle = 'Copier' }: { texte: string; libelle?: string }) {
  const [fait, setFait] = useState(false)
  const copier = async () => {
    await navigator.clipboard.writeText(texte)
    setFait(true)
    setTimeout(() => setFait(false), 1600)
  }
  return <Bouton petit icone={fait ? Check : Copy} onClick={copier} disabled={!texte}>{fait ? 'Copié' : libelle}</Bouton>
}

// ---------------------------------------------------------------- messages

interface Bulle { id: number; texte: string; erreur?: boolean; alerte?: boolean; lien?: { vers: string; nom: string }; action?: { nom: string; faire: () => void } }
const Contexte = createContext<(texte: string, options?: Omit<Bulle, 'id' | 'texte'>) => void>(() => {})
export const useMessage = () => useContext(Contexte)

/** Bouton à glisser dans la barre de favoris. React refuse les adresses « javascript: » : l'élément est posé à la main. */
export function Favori({ code, nom }: { code: string; nom: string }) {
  const boite = useRef<HTMLSpanElement>(null)
  const dire = useRef(useMessage())
  useEffect(() => {
    const a = document.createElement('a')
    a.href = code
    a.textContent = nom
    a.className = 'bouton'
    a.onclick = (e) => { e.preventDefault(); dire.current('Glisse ce bouton dans ta barre de favoris.') }
    boite.current?.replaceChildren(a)
  }, [code, nom])
  return <span ref={boite} />
}

export function Messages({ children }: { children: ReactNode }) {
  const [bulles, setBulles] = useState<Bulle[]>([])
  const fermer = useCallback((id: number) => setBulles((b) => b.filter((x) => x.id !== id)), [])
  const dire = useCallback((texte: string, options: Omit<Bulle, 'id' | 'texte'> = {}) => {
    const id = Date.now() + Math.random()
    setBulles((b) => [...b.slice(-2), { id, texte, ...options }])
    setTimeout(() => fermer(id), options.erreur || options.action ? 9000 : 5000)
  }, [fermer])
  return (
    <Contexte.Provider value={dire}>
      {children}
      <div className="bulles" role="status" aria-live="polite">
        {bulles.map((b) => (
          <div key={b.id} className={`bulle ${b.erreur ? 'erreur' : ''}`}>
            {b.erreur || b.alerte ? <CircleAlert aria-hidden /> : <CircleCheck aria-hidden />}
            <div>{b.texte} {b.lien && <Link to={b.lien.vers} onClick={() => fermer(b.id)}>{b.lien.nom}</Link>}{b.action && <button type="button" className="suite" onClick={() => { fermer(b.id); b.action!.faire() }}>{b.action.nom}</button>}</div>
            <button type="button" aria-label="Fermer" onClick={() => fermer(b.id)}><X /></button>
          </div>
        ))}
      </div>
    </Contexte.Provider>
  )
}

/** Lance une action, montre l'attente, affiche l'erreur en clair. */
export function useAction() {
  const dire = useMessage()
  const [occupe, setOccupe] = useState<string | null>(null)
  const lancer = useCallback(async <T,>(nom: string, action: () => Promise<T>, succes?: string): Promise<T | undefined> => {
    setOccupe(nom)
    try {
      const r = await action()
      if (succes) dire(succes)
      return r
    } catch (e) {
      dire(e instanceof Error ? e.message : 'Une erreur est survenue.', { erreur: true })
      return undefined
    } finally {
      setOccupe(null)
    }
  }, [dire])
  return { occupe, lancer }
}

/** Enregistre tout seul : un instant après la dernière lettre, en quittant le champ (`partir`) ou en changeant d'écran. */
export function useSauvegarde<T>(garder: (v: T) => void, delai = 600) {
  const attente = useRef<number | undefined>(undefined)
  const dernier = useRef<{ garder: (v: T) => void; v?: T }>({ garder })
  useEffect(() => { dernier.current.garder = garder })
  const partir = useCallback(() => {
    if (attente.current === undefined) return
    clearTimeout(attente.current)
    attente.current = undefined
    dernier.current.garder(dernier.current.v as T)
  }, [])
  useEffect(() => partir, [partir])
  const noter = useCallback((v: T) => { dernier.current.v = v; clearTimeout(attente.current); attente.current = window.setTimeout(partir, delai) }, [partir, delai])
  return { noter, partir }
}

/** Valeur retardée : évite une requête à chaque lettre tapée. */
export function useRetard<T>(valeur: T, delai = 250): T {
  const [v, setV] = useState(valeur)
  useEffect(() => {
    const t = setTimeout(() => setV(valeur), delai)
    return () => clearTimeout(t)
  }, [valeur, delai])
  return v
}
