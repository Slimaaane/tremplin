import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, CalendarClock, Check, EyeOff, ExternalLink, Plus, RotateCcw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Bandeau, Bouton, Carte, Chargement, Entete, Pastille, Probleme, useAction } from '../composants/base'
import { jour, pluriel } from '../outils'
import type { PhasePlan, PlanComplet, TachePlan } from '../types'

const JOUR = 86_400_000
const temps = (iso: string) => new Date(iso + 'T12:00').getTime()
const moisCourt = (iso: string) => new Date(iso + 'T12:00').toLocaleDateString('fr', { month: 'long' })
const MESURES = { candidatures: 'Candidatures envoyées', contacts: 'Entreprises contactées', simulations: "Simulations d'entretien" }

/** « janvier », « février et mars », « avril à juin » */
function dire(p: PhasePlan) {
  const a = moisCourt(p.debut), b = moisCourt(p.fin)
  const ecart = (new Date(p.fin).getFullYear() - new Date(p.debut).getFullYear()) * 12 + new Date(p.fin).getMonth() - new Date(p.debut).getMonth()
  return ecart === 0 ? a : ecart === 1 ? `${a} et ${b}` : `${a} à ${b}`
}

function Frise({ p }: { p: PlanComplet }) {
  const debut = temps(p.phases[0].debut), total = Math.max(JOUR, temps(p.phases[3].fin) - debut)
  const ici = Math.min(100, Math.max(0, (100 * (Date.now() - debut)) / total))
  return (
    <div className="frise" role="img" aria-label={p.phases.map((x) => `${x.nom}, ${dire(x)}`).join('. ')}>
      <div className="temps">{p.phases.map((x) => <span key={x.cle} className={x.etat} style={{ flexGrow: Math.max(1, (temps(x.fin) - temps(x.debut)) / JOUR) }} />)}<i style={{ left: `${ici}%` }} /></div>
      <div className="noms">{p.phases.map((x) => <span key={x.cle} className={x.etat} style={{ flexGrow: Math.max(1, (temps(x.fin) - temps(x.debut)) / JOUR) }}><b>{x.nom}</b><small>{dire(x)}</small></span>)}</div>
    </div>
  )
}

function Tache({ t, marquer, retirer, occupe }: { t: TachePlan; marquer: (id: string, etat: string) => void; retirer: (id: string) => void; occupe: string | null }) {
  const externe = /^https?:/.test(t.lien)
  if (t.ecartee) return <li className="etape-plan ecartee"><span className="etire doux petit">{t.titre}</span><Bouton petit variante="discret" icone={RotateCcw} onClick={() => marquer(t.id, '')}>Remettre</Bouton></li>
  return (
    <li className="etape-plan">
      <input type="checkbox" id={t.id} checked={t.fait} disabled={t.compte || occupe === t.id} title={t.compte ? 'Compté par Tremplin' : undefined} onChange={(e) => marquer(t.id, e.target.checked ? 'fait' : '')} />
      <div className="etire">
        <label htmlFor={t.id} className="fort" style={t.fait ? { color: 'var(--doux)' } : undefined}>{t.titre}</label>
        {t.auto && t.sur > 1 && <span className="doux petit chiffres"> {t.n} sur {t.sur}</span>}
        {!t.fait && t.detail && <p className="doux petit">{t.detail}</p>}
      </div>
      {t.echeance && !t.fait && <Pastille ton={temps(t.echeance) - Date.now() < 21 * JOUR ? 'orange' : 'neutre'} icone={CalendarClock}>{jour(t.echeance)}</Pastille>}
      {t.lien && !t.fait && (externe ? <a className="bouton s" href={t.lien} target="_blank" rel="noreferrer" aria-label={`Ouvrir : ${t.titre}`}><ExternalLink />Voir</a> : <Link className="bouton s" to={t.lien} aria-label={`Ouvrir : ${t.titre}`}><ArrowUpRight />Ouvrir</Link>)}
      {t.perso ? <Bouton petit variante="discret" icone={Trash2} nom={`Supprimer : ${t.titre}`} onClick={() => retirer(t.id)} /> : !t.fait && <Bouton petit variante="discret" icone={EyeOff} nom={`Pas pour moi : ${t.titre}`} onClick={() => marquer(t.id, 'ecartee')} />}
    </li>
  )
}

function Phase({ x, garder }: { x: PhasePlan; garder: (p: PlanComplet) => void }) {
  const { occupe, lancer } = useAction()
  const [texte, setTexte] = useState('')
  const marquer = (id: string, etat: string) => void lancer(id, async () => garder(await api<PlanComplet>(`/plan/taches/${id}`, { methode: 'PUT', corps: { etat } })))
  const retirer = (id: string) => void lancer(id, async () => garder(await api<PlanComplet>(`/plan/taches/${id}`, { methode: 'DELETE' })))
  const ajouter = () => lancer('ajout', async () => { garder(await api<PlanComplet>('/plan/taches', { corps: { phase: x.cle, titre: texte.trim() } })); setTexte('') })
  const reste = x.total - x.faites
  return (
    <details className="carte phase" open={x.etat === 'en_cours'}>
      <summary>
        <span className="etire"><h2>{x.nom}</h2><span className="doux petit">{dire(x)[0].toUpperCase() + dire(x).slice(1)}. {x.but}</span></span>
        {reste === 0 ? <Pastille ton="vert" icone={Check}>Terminé</Pastille> : <Pastille ton={x.etat === 'passee' ? 'orange' : x.etat === 'en_cours' ? 'bleu' : 'neutre'}>{x.etat === 'passee' ? `Reste ${reste}` : `${x.faites} sur ${x.total}`}</Pastille>}
      </summary>
      <ul>{x.taches.map((t) => <Tache key={t.id} t={t} marquer={marquer} retirer={retirer} occupe={occupe} />)}</ul>
      <form className="rang fixe" style={{ marginTop: 12 }} onSubmit={(e) => { e.preventDefault(); if (texte.trim()) void ajouter() }}><input aria-label={`Ajouter une étape à « ${x.nom} »`} value={texte} placeholder="Ajouter une étape à toi" onChange={(e) => setTexte(e.target.value)} /><Bouton type="submit" icone={Plus} nom="Ajouter cette étape" occupe={occupe === 'ajout'} disabled={!texte.trim()} /></form>
    </details>
  )
}

export default function Plan() {
  const { occupe, lancer } = useAction()
  const { data: p, error, refetch } = useQuery({ queryKey: ['plan'], queryFn: () => api<PlanComplet>('/plan') })
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!p) return <Chargement />
  const garder = (x: PlanComplet) => { cache.setQueryData(['plan'], x); rafraichir('tableau') }
  const s = p.semaine
  const enRetard = p.phases.filter((x) => x.etat === 'passee').flatMap((x) => x.taches.filter((t) => !t.fait && !t.ecartee))
  const viser = () => lancer('objectif', async () => { await api('/reglages/suivi', { methode: 'PATCH', corps: { objectif_semaine: s.conseil } }); rafraichir('plan', 'tableau', 'reglages') }, `Objectif : ${pluriel(s.conseil, 'candidature')} par semaine.`)
  return (
    <div className="page">
      <Entete titre="Mon plan" texte={`Disponible en ${p.disponible.dire}, dans ${p.disponible.mois} mois. Un recrutement de cadre prend douze semaines en moyenne : les dates ci-dessous en partent, à rebours.`}><Link className="bouton" to="/questionnaire"><CalendarClock />Changer ma date</Link></Entete>
      <div className="pile l">
        {!p.disponible.dite && <Bandeau ton="orange" action={<Link className="bouton s" to="/questionnaire">Répondre</Link>}>Tu n'as pas encore donné ta date de disponibilité. En attendant, le plan vise la prochaine rentrée.</Bandeau>}
        <div className="carte"><Frise p={p} /></div>
        <div className="grille deux-tiers">
          <div className="pile" style={{ gap: 14 }}>{p.phases.map((x) => <Phase key={x.cle} x={x} garder={garder} />)}</div>
          <div className="pile" style={{ gap: 18, alignContent: 'start' }}>
            <Carte titre="Cette semaine">
              <div className="pile">{s.mesures.map((m) => (
                <div key={m.cle}><div className="rang fixe petit"><span className="etire">{MESURES[m.cle]}</span><span className="chiffres"><b>{m.fait}</b> <span className="doux">sur {m.conseil}</span></span></div><div className="piste simulation" style={{ marginTop: 5 }}><i style={{ width: `${Math.min(100, (100 * m.fait) / m.conseil)}%` }} /></div></div>
              ))}</div>
              {s.objectif !== s.conseil && <div style={{ marginTop: 14 }}><p className="doux petit">Ton objectif est réglé sur {s.objectif} par semaine. Pour cette période, {s.conseil} candidatures bien choisies suffisent.</p><div className="rang" style={{ marginTop: 8 }}><Bouton petit occupe={!!occupe} onClick={viser}>Passer l'objectif à {s.conseil}</Bouton></div></div>}
            </Carte>
            {enRetard.length > 0 && <Carte titre="Resté en route"><ul className="pile s petit">{enRetard.slice(0, 5).map((t) => <li key={t.id}>{t.lien && !/^https?:/.test(t.lien) ? <Link to={t.lien}>{t.titre}</Link> : t.titre}</li>)}</ul>{enRetard.length > 5 && <p className="doux petit" style={{ marginTop: 8 }}>Et {pluriel(enRetard.length - 5, 'autre')} dans les périodes passées.</p>}</Carte>}
            <p className="doux petit">Le découpage et les quantités sont des repères, pas des règles. Durée d'un recrutement : <a href={p.source.url} target="_blank" rel="noreferrer">{p.source.nom}</a>.</p>
          </div>
        </div>
      </div>
    </div>
  )
}
