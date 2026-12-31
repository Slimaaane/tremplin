import { useQuery } from '@tanstack/react-query'
import { Building2, CalendarDays, CalendarPlus, Check, ChevronLeft, ChevronRight, Download, Send } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, rafraichir } from '../api'
import { Cloche } from '../App'
import { Bouton, Carte, Chargement, Entete, Pastille, Probleme, useAction, Vide } from '../composants/base'
import { heure, pluriel, quand } from '../outils'
import type { Candidature, Rdv } from '../types'

const TYPES = { telephone: 'Téléphone', visio: 'Visio', sur_place: 'Sur place', test: 'Test technique' }
interface Etape { id: number; nom: string; action: string; relance_le: string }
const cleJour = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`

function Mois({ rdv, relances }: { rdv: Set<string>; relances: Set<string> }) {
  const [base, setBase] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1))
  const debut = new Date(base); debut.setDate(1 - ((base.getDay() + 6) % 7))
  const cases = Array.from({ length: 42 }, (_, i) => new Date(debut.getFullYear(), debut.getMonth(), debut.getDate() + i))
  const aujourdhui = cleJour(new Date()), avancer = (n: number) => setBase(new Date(base.getFullYear(), base.getMonth() + n, 1))
  const nom = base.toLocaleDateString('fr', { month: 'long', year: 'numeric' })
  return (
    <Carte titre={nom[0].toUpperCase() + nom.slice(1)} action={<div className="rang serre"><Bouton petit variante="discret" icone={ChevronLeft} nom="Mois précédent" onClick={() => avancer(-1)} /><Bouton petit variante="discret" icone={ChevronRight} nom="Mois suivant" onClick={() => avancer(1)} /></div>}>
      <div className="mois">
        {['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'].map((j) => <span key={j} className="t">{j}</span>)}
        {cases.slice(0, cases[35].getMonth() === base.getMonth() ? 42 : 35).map((d) => {
          const k = cleJour(d), r = rdv.has(k), x = relances.has(k)
          return <span key={k} className={`j ${d.getMonth() !== base.getMonth() ? 'hors' : ''} ${k === aujourdhui ? 'auj' : ''} ${r ? 'rdv' : ''}`} title={[r && 'Entretien', x && 'Relance prévue'].filter(Boolean).join(', ') || undefined}>{d.getDate()}{x && <i />}{(r || x) && <span className="invisible">{r ? ' entretien' : ''}{x ? ' relance' : ''}</span>}</span>
        })}
      </div>
      <div className="legende" style={{ marginTop: 12 }}><span><i style={{ background: 'var(--vert-pale)', boxShadow: 'inset 0 0 0 1px var(--vert)' }} />Entretien</span><span><i style={{ width: 7, height: 7, borderRadius: 9, background: 'var(--s2)' }} />Relance</span></div>
    </Carte>
  )
}

export default function Agenda() {
  const { occupe, lancer } = useAction()
  const { data, error } = useQuery({ queryKey: ['agenda'], queryFn: () => api<{ entretiens: Rdv[]; relances: Candidature[]; entreprises: Etape[] }>('/agenda') })
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!data) return <Chargement />
  const avenir = data.entretiens.filter((e) => !e.passe), passes = data.entretiens.filter((e) => e.passe).reverse()
  const fin = new Date(); fin.setHours(23, 59, 59)
  const dues = data.relances.filter((c) => new Date(c.relance_le!) <= fin), plusTard = data.relances.filter((c) => new Date(c.relance_le!) > fin)
  const aReprendre = data.entreprises.filter((e) => new Date(e.relance_le) <= fin), ensuite = data.entreprises.filter((e) => new Date(e.relance_le) > fin)
  const parJour = new Map<string, { date: Date; rdv: Rdv[]; relances: Candidature[]; etapes: Etape[] }>()
  const du = (iso: string) => { const d = new Date(iso), k = cleJour(d); if (!parJour.has(k)) parJour.set(k, { date: d, rdv: [], relances: [], etapes: [] }); return parJour.get(k)! }
  avenir.forEach((e) => du(e.debut).rdv.push(e))
  plusTard.forEach((c) => du(c.relance_le!).relances.push(c))
  ensuite.forEach((e) => du(e.relance_le).etapes.push(e))
  const suite = [...parJour.values()].sort((a, b) => a.date.getTime() - b.date.getTime())
  const cles = (isos: string[]) => new Set(isos.map((i) => cleJour(new Date(i))))
  return (
    <div className="page">
      <Entete titre="Agenda" texte={`${pluriel(avenir.length, 'entretien')} à venir, ${pluriel(dues.length, 'relance')} à faire`}>{data.entretiens.length > 0 && <a className="bouton" href="/api/agenda/tremplin.ics" download><Download />Exporter vers mon calendrier</a>}<Cloche /></Entete>
      <div className="grille deux-tiers">
        <div className="pile" style={{ gap: 18 }}>
          {dues.length > 0 && (
            <Carte titre="À relancer">
              {dues.map((c) => (
                <div key={c.id} className="tache"><span className="rond orange"><Send aria-hidden /></span>
                  <span className="etire"><Link to={`/candidatures/${c.id}?onglet=messages`} className="fort">{c.entreprise}</Link><span className="doux petit coupe" style={{ display: 'block' }}>{c.poste}, envoyée {quand(c.envoyee_le)}</span></span>
                  <Link className="bouton s" to={`/candidatures/${c.id}?onglet=messages`}>Écrire</Link>
                  <Bouton petit icone={Check} nom="Relance déjà faite" occupe={occupe === `r${c.id}`} onClick={() => lancer(`r${c.id}`, async () => { await api(`/candidatures/${c.id}/relancee`, { corps: { detail: '' } }); rafraichir('agenda', 'candidatures', 'tableau') }, `Relance notée pour ${c.entreprise}.`)} />
                </div>
              ))}
            </Carte>
          )}
          {aReprendre.length > 0 && (
            <Carte titre="Entreprises à reprendre">{aReprendre.map((e) => (
              <Link key={e.id} to={`/entreprises/${e.id}`} className="tache"><span className="rond orange"><Building2 aria-hidden /></span><span className="etire"><span className="fort">{e.nom}</span><span className="doux petit" style={{ display: 'block' }}>{e.action || 'Reprendre contact'}</span></span><span className="doux petit">{quand(e.relance_le)}</span></Link>
            ))}</Carte>
          )}
          <Carte titre="À venir">
            {suite.length ? <ul className="agenda">{suite.map((j) => (
              <li key={cleJour(j.date)} className="jour">
                <div><div className="fort">{j.date.toLocaleDateString('fr', { weekday: 'long', day: 'numeric', month: 'long' })}</div><div className="doux petit">{quand(j.date.toISOString())}</div></div>
                <div className="pile">
                  {j.rdv.map((e) => <div key={e.id} className="rang fixe haut"><Pastille ton="vert" icone={CalendarDays}>{heure(e.debut)}</Pastille><div className="etire"><Link to={`/candidatures/${e.candidature_id}?onglet=entretien`} className="fort">{e.entreprise}</Link><div className="doux petit">{e.poste}, {TYPES[e.type].toLowerCase()}, {e.duree_min} min</div>{e.lieu && <div className="petit">{/^https?:\/\//.test(e.lieu) ? <a href={e.lieu} target="_blank" rel="noreferrer">Rejoindre la visio</a> : e.lieu}</div>}</div><a className="bouton s" href={`/api/agenda/tremplin.ics?entretien_id=${e.id}`} download>Calendrier</a></div>)}
                  {j.relances.map((c) => <div key={c.id} className="rang fixe petit"><Send size={14} style={{ flex: 'none', color: 'var(--faible)' }} /><span className="etire">Relancer <Link to={`/candidatures/${c.id}?onglet=messages`}>{c.entreprise}</Link> <span className="doux">si personne ne répond</span></span></div>)}
                  {j.etapes.map((e) => <div key={`e${e.id}`} className="rang fixe petit"><Building2 size={14} style={{ flex: 'none', color: 'var(--faible)' }} /><span className="etire"><Link to={`/entreprises/${e.id}`}>{e.nom}</Link> <span className="doux">{e.action || 'reprendre contact'}</span></span></div>)}
                </div>
              </li>
            ))}</ul> : <Vide icone={CalendarPlus} titre="Rien de prévu" action={<Link className="bouton" to="/candidatures">Voir mes candidatures</Link>}>Les relances se planifient toutes seules après chaque envoi. Les entretiens s'ajoutent depuis une candidature.</Vide>}
          </Carte>
          {passes.length > 0 && <Carte titre="Entretiens passés">{passes.map((e) => <Link key={e.id} className="tache" to={`/candidatures/${e.candidature_id}?onglet=entretien`}><span className="etire"><span className="fort">{e.entreprise}</span> <span className="doux petit">{e.poste}</span><span className="doux petit coupe" style={{ display: 'block' }}>{e.bilan || 'Bilan à écrire'}</span></span><span className="doux petit">{quand(e.debut)}</span></Link>)}</Carte>}
        </div>
        <Mois rdv={cles(data.entretiens.map((e) => e.debut))} relances={cles([...data.relances.map((c) => c.relance_le!), ...data.entreprises.map((e) => e.relance_le)])} />
      </div>
    </div>
  )
}
