import { useQuery } from '@tanstack/react-query'
import { BookOpen, Check, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, cache } from '../api'
import { pluriel } from '../outils'
import type { Histoire, Histoires, PartieRecit } from '../types'
import { Bandeau, Bouton, Carte, Champ, Chargement, Pastille, Probleme, useAction, useRetard, Vide } from './base'

const PARTIES: { cle: PartieRecit; nom: string; aide: string; lignes: number }[] = [
  { cle: 'situation', nom: 'Situation', aide: "Pour qui, dans quel contexte, qu'est-ce qui n'allait pas ?", lignes: 2 },
  { cle: 'tache', nom: 'Ta mission', aide: "Ce qu'on attendait de toi, et la contrainte : délai, données, budget.", lignes: 2 },
  { cle: 'action', nom: 'Ce que tu as fait', aide: 'À la première personne : tes choix, dans l\'ordre, et pourquoi.', lignes: 4 },
  { cle: 'resultat', nom: 'Résultat', aide: "Ce qui a changé pour eux. Un chiffre si tu l'as vraiment, sinon un fait observable.", lignes: 2 },
]
export const duree = (s: number) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min${s % 60 ? ` ${String(s % 60).padStart(2, '0')}` : ''}`)
const mesurer = (t: string) => { const mots = (t.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) ?? []).length; return { mots, s: Math.round((60 * mots) / 150) } }

const garder = (x: Histoires) => cache.setQueryData(['histoires'], x)
export const useHistoires = () => useQuery({ queryKey: ['histoires'], queryFn: () => api<Histoires>('/histoires') })

/** Enregistre un peu après la dernière frappe, et tout de suite quand on quitte le champ. */
function useBrouillon<T>(depart: T, enregistrer: (v: T) => Promise<unknown>) {
  const [v, setV] = useState(depart)
  const [etat, setEtat] = useState('')
  const garde = useRef(JSON.stringify(depart))
  const ecrire = (x: T) => {
    const texte = JSON.stringify(x)
    if (texte === garde.current) return
    const avant = garde.current
    garde.current = texte
    setEtat('Enregistrement…')
    enregistrer(x).then(() => setEtat('Enregistré'), () => { garde.current = avant; setEtat('Pas enregistré') })
  }
  const retarde = useRetard(v, 800)
  useEffect(() => ecrire(retarde), [retarde])
  return { v, setV, etat, quitter: () => ecrire(v) }
}

function Presentation({ p }: { p: Histoires['presentation'] }) {
  const { v, setV, etat, quitter } = useBrouillon(p.texte, async (texte) => garder(await api<Histoires>('/histoires/presentation', { methode: 'PUT', corps: { texte } })))
  const m = mesurer(v)
  return (
    <Carte titre="Présente-toi" action={<span className="doux petit" role="status">{etat}</span>}>
      <p className="doux petit" style={{ marginBottom: 10 }}>Qui tu es et ce que tu fais aujourd'hui, une réalisation avec son effet, ce que tu cherches et pourquoi ici.</p>
      <textarea aria-label="Ta présentation" rows={8} value={v} onChange={(e) => setV(e.target.value)} onBlur={quitter} />
      <div className="rang petit" style={{ marginTop: 8 }}>
        <span className="doux">{pluriel(m.mots, 'mot')}, environ {duree(m.s)} à l'oral</span>
        {m.s > 130 && <Pastille ton="orange">Trop long, vise deux minutes</Pastille>}
        {m.s < 45 && <Pastille ton="orange">Un peu court, ajoute une réalisation</Pastille>}
      </div>
    </Carte>
  )
}

function Recit({ h, themes }: { h: Histoire; themes: Histoires['themes'] }) {
  const { occupe, lancer } = useAction()
  const [sur, setSur] = useState(false)
  const { titre, source, situation, tache, action, resultat } = h
  const { v, setV, etat, quitter } = useBrouillon({ titre, source, situation, tache, action, resultat, themes: h.themes }, async (corps) => garder(await api<Histoires>(`/histoires/${h.id}`, { methode: 'PUT', corps })))
  const m = mesurer(PARTIES.map((p) => v[p.cle]).join(' '))
  const manque = PARTIES.filter((p) => !v[p.cle].trim())
  return (
    <div className="formulaire" onBlur={quitter} style={{ padding: '4px 0 14px' }}>
      <Champ libelle="Titre"><input value={v.titre} onChange={(e) => setV({ ...v, titre: e.target.value })} /></Champ>
      {PARTIES.map((p) => <Champ key={p.cle} libelle={p.nom} aide={p.aide}><textarea rows={p.lignes} style={{ minHeight: 0 }} value={v[p.cle]} onChange={(e) => setV({ ...v, [p.cle]: e.target.value })} /></Champ>)}
      <div className="champ"><span>Elle répond à</span><div className="rang serre">{themes.map((t) => {
        const mis = v.themes.includes(t.cle)
        return <Bouton key={t.cle} petit actif={mis} aria-pressed={mis} icone={mis ? Check : undefined} onClick={() => setV({ ...v, themes: mis ? v.themes.filter((x) => x !== t.cle) : [...v.themes, t.cle] })}>{t.nom}</Bouton>
      })}</div></div>
      <div className="rang petit">
        <span className="doux">{manque.length ? `Il manque : ${manque.map((p) => p.nom.toLowerCase()).join(', ')}.` : `${pluriel(m.mots, 'mot')}, environ ${duree(m.s)} à l'oral.`}</span>
        {m.s > 150 && <Pastille ton="orange">Longue, vise deux minutes</Pastille>}
        <span className="doux" role="status">{etat}</span>
        <span className="pousse">{sur ? <><Bouton petit variante="danger" occupe={!!occupe} onClick={() => lancer('supprimer', async () => garder(await api<Histoires>(`/histoires/${h.id}`, { methode: 'DELETE' })))}>Supprimer</Bouton> <Bouton petit onClick={() => setSur(false)}>Garder</Bouton></> : <Bouton petit variante="discret" icone={Trash2} nom="Supprimer cette histoire" onClick={() => setSur(true)} />}</span>
      </div>
    </div>
  )
}

export function MesHistoires() {
  const { occupe, lancer } = useAction()
  const { data: d, error } = useHistoires()
  const [ouverte, setOuverte] = useState<number | null>(null)
  if (error) return <Probleme erreur={error} />
  if (!d) return <Chargement />
  const creer = (cle: string, corps: object) => lancer(cle, async () => { const x = await api<Histoires & { id: number }>('/histoires', { corps }); garder(x); setOuverte(x.id) })
  const absents = d.themes.filter((t) => !t.n)
  return (
    <div className="grille deux-tiers">
      <div className="pile" style={{ gap: 18 }}>
        <Carte titre="Mes histoires" action={<Bouton petit icone={Plus} occupe={occupe === 'libre'} onClick={() => creer('libre', { titre: 'Nouvelle histoire' })}>Ajouter</Bouton>}>
          {d.histoires.length ? d.histoires.map((h) => (
            <details key={h.id} className="repli" open={ouverte === h.id} onToggle={(e) => { if (e.currentTarget.open) setOuverte(h.id); else if (ouverte === h.id) setOuverte(null) }}>
              <summary><span className="etire">{h.titre}</span>{h.manque.length ? <Pastille ton="orange">À compléter</Pastille> : <Pastille ton="vert" icone={Check}>{duree(h.duree_s)}</Pastille>}</summary>
              {ouverte === h.id && <Recit h={h} themes={d.themes} />}
            </details>
          )) : <Vide icone={BookOpen} titre="Trois ou quatre histoires suffisent">« Raconte-moi un projet », « une difficulté », « un désaccord » : une même réalisation bien préparée répond à plusieurs questions. Pars d'une ligne de ton CV.</Vide>}
        </Carte>
        {d.propositions.length > 0 && (
          <Carte titre="À partir de ton CV">
            <p className="doux petit" style={{ marginBottom: 6 }}>Tout ce que tu écris sur ton CV peut devenir une question. Choisis celles dont tu as envie de parler.</p>
            {d.propositions.map((x) => (
              <div key={x.source} className="tache"><span className="etire"><span className="fort">{x.titre}</span><span className="doux petit" style={{ display: 'block' }}>{x.ou}</span></span><Bouton petit icone={Plus} nom={undefined} occupe={occupe === x.source} onClick={() => creer(x.source, { titre: x.titre, source: x.source, action: x.action, themes: x.themes })}>Raconter</Bouton></div>
            ))}
          </Carte>
        )}
      </div>
      <div className="pile" style={{ gap: 18, alignContent: 'start' }}>
        <Presentation p={d.presentation} />
        <Carte titre="Ce que tu peux couvrir">
          <ul className="pile s">{d.themes.map((t) => <li key={t.cle} className="rang fixe"><span className="etire">{t.nom}</span>{t.n ? <Pastille ton="vert" icone={Check}>{pluriel(t.n, 'histoire')}</Pastille> : <span className="doux petit">rien encore</span>}</li>)}</ul>
          {d.pretes > 0 && absents.length > 0 && <div style={{ marginTop: 12 }}><Bandeau>Une histoire déjà écrite peut couvrir un thème de plus : ouvre-la et coche-le.</Bandeau></div>}
        </Carte>
      </div>
    </div>
  )
}
