import { useQuery } from '@tanstack/react-query'
import { CalendarPlus, Check, FileText, Mail, Paperclip, Send, Sparkles, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { CATEGORIES, jourHeure, jourSeul, STATUTS, TYPES_RDV } from '../outils'
import type { Candidature, CandidatureComplete, Categorie, CourrielComplet, ReponseReglages, Statut } from '../types'
import { aCompleter } from './Brouillon'
import { Bandeau, Bouton, Champ, Chargement, Copier, Modale, Pastille, useAction, useMessage } from './base'

export const useReglages = () => useQuery({ queryKey: ['reglages'], queryFn: () => api<ReponseReglages>('/reglages') })

export function suiviChange(c?: CandidatureComplete) {
  if (c) cache.setQueryData(['candidature', c.id], c)
  rafraichir('candidatures', 'tableau', 'agenda', 'offres', 'offre', 'courriels', 'courriel')
}

const SANS_REPONSE = /no-?reply|ne-?pas-?repondre|do-?not-?reply|notification/i
export type TypeMessage = 'candidature' | 'relance' | 'remerciement' | 'debut' | 'confirmation' | 'creneaux' | 'delai' | 'negociation' | 'acceptation' | 'decliner' | 'retour' | 'retrait'

/** Rédige, vérifie et envoie un e-mail. Rien ne part sans la confirmation. */
export function Composer({ c, type, apres }: { c: CandidatureComplete; type: TypeMessage; apres?: () => void }) {
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const { data: r } = useReglages()
  const [confirme, setConfirme] = useState(false)
  const dernier = c.courriels.find((m) => m.sens === 'recu' && m.de_adresse && !SANS_REPONSE.test(m.de_adresse))?.de_adresse
  const [a, setA] = useState(c.email_contact || c.contacts.find((k) => k.email)?.email || dernier || '')
  const [m, setM] = useState<{ sujet: string; corps: string } | null>(type === 'candidature' && c.message.corps ? { sujet: c.message.sujet ?? '', corps: c.message.corps } : null)
  const disponibles = [c.cv_id, c.lettre_id].flatMap((id) => c.documents.filter((d) => d.id === id && d.fichier))
  const [pieces, setPieces] = useState<number[]>(type === 'candidature' ? disponibles.map((d) => d.id) : [])
  const liste = disponibles.map((d) => d.id).join()
  useEffect(() => { if (type === 'candidature') setPieces(disponibles.map((d) => d.id)) }, [liste])
  useEffect(() => { if (!m) void api<{ sujet: string; corps: string }>(`/candidatures/${c.id}/message?type=${type}`).then(setM) }, [])
  if (!m || !r) return <Chargement />
  const pret = !!r.reglages.courriel.adresse && r.secrets.courriel_mdp
  const adresseOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(a.trim())
  const garder = () => { if (type === 'candidature') void api(`/candidatures/${c.id}`, { methode: 'PATCH', corps: { message: m, email_contact: a.trim() || null } }).then((x) => cache.setQueryData(['candidature', c.id], x)) }
  const envoyer = () => lancer('envoi', async () => {
    const x = await api<CandidatureComplete>(`/candidatures/${c.id}/envoyer`, { corps: { type, a: a.trim(), ...m, pieces } })
    setConfirme(false)
    suiviChange(x)
    dire(`E-mail envoyé à ${a.trim()}.`)
    apres?.()
  })
  const joints = disponibles.filter((d) => pieces.includes(d.id)), reste = aCompleter(`${m.sujet}\n${m.corps}`)
  return (
    <div className="formulaire">
      <div className="colonnes">
        <Champ libelle="À" aide={!a && "L'annonce n'indique pas d'adresse. Cherche celle du recruteur sur le site ou sur LinkedIn."}><input type="email" value={a} placeholder="recrutement@entreprise.fr" onChange={(e) => setA(e.target.value)} onBlur={garder} /></Champ>
        <Champ libelle="Objet"><input value={m.sujet} onChange={(e) => setM({ ...m, sujet: e.target.value })} onBlur={garder} /></Champ>
      </div>
      <Champ libelle="Message"><textarea rows={type === 'candidature' ? 13 : 10} value={m.corps} onChange={(e) => setM({ ...m, corps: e.target.value })} onBlur={garder} /></Champ>
      {disponibles.length > 0 && (
        <div className="rang">{disponibles.map((d) => (
          <label key={d.id} className="case petit"><input type="checkbox" checked={pieces.includes(d.id)} onChange={(e) => setPieces(e.target.checked ? [...pieces, d.id] : pieces.filter((x) => x !== d.id))} /><span className="coupe" title={d.fichier ?? undefined}><Paperclip size={13} style={{ verticalAlign: -2 }} /> {d.fichier}</span></label>
        ))}</div>
      )}
      {reste.length > 0 && <Bandeau ton="orange">À compléter avant l'envoi : {reste.join(', ')}.</Bandeau>}
      {!pret && <Bandeau icone={Mail} action={<Link className="bouton s" to="/reglages?section=courriel">Connecter ma boîte</Link>}>Pour envoyer d'ici et détecter la réponse, connecte ta boîte mail. Sinon, ouvre le message dans ta messagerie et ajoute les PDF toi-même.</Bandeau>}
      <div className="rang">
        {pret && <Bouton variante="plein" icone={Send} disabled={!adresseOk || !m.sujet.trim() || !m.corps.trim() || reste.length > 0} onClick={() => setConfirme(true)}>Envoyer…</Bouton>}
        <a className="bouton" href={`mailto:${encodeURIComponent(a.trim())}?subject=${encodeURIComponent(m.sujet)}&body=${encodeURIComponent(m.corps)}`}><Mail />Ouvrir dans ma messagerie</a>
        <Copier texte={m.corps} libelle="Copier le message" />
      </div>
      {confirme && (
        <Modale titre="Envoyer cet e-mail ?" fermer={() => setConfirme(false)} pied={<><Bouton onClick={() => setConfirme(false)}>Relire</Bouton><Bouton variante="plein" icone={Send} occupe={occupe === 'envoi'} onClick={envoyer}>Envoyer maintenant</Bouton></>}>
          <dl className="pile s">
            <div><span className="doux">De </span>{r.reglages.courriel.adresse}</div>
            <div><span className="doux">À </span><b>{a.trim()}</b></div>
            <div><span className="doux">Objet </span>{m.sujet}</div>
            <div><span className="doux">Pièces jointes </span>{joints.length ? joints.map((d) => d.fichier).join(', ') : 'aucune'}</div>
          </dl>
          {type === 'candidature' && !joints.length && <div style={{ marginTop: 12 }}><Bandeau ton="orange">Ton CV n'est pas joint.</Bandeau></div>}
        </Modale>
      )}
    </div>
  )
}

/** Un message reçu : ce que Tremplin en a compris, et ce que tu décides. */
export function Lecture({ m, candidatures, dansDossier }: { m: CourrielComplet; candidatures?: Candidature[]; dansDossier?: boolean }) {
  const { occupe, lancer } = useAction()
  const maj = (action: () => Promise<unknown>, succes?: string) => lancer('decision', async () => { await action(); rafraichir('courriels', 'courriel', 'candidatures', 'candidature', 'tableau', 'agenda', 'offres') }, succes)
  const decider = (statut: Statut | null) => maj(() => api(`/courriels/${m.id}/decision`, { corps: statut ? { statut } : { ignorer: true } }), statut ? `Candidature passée en « ${STATUTS[statut].nom} ».` : undefined)
  const c = m.candidature, cat = CATEGORIES[m.categorie]
  return (
    <article className="pile l">
      {!dansDossier && <header>
        <h2 style={{ fontSize: '1.35rem' }}>{m.sujet || '(sans objet)'}</h2>
        <p className="doux" style={{ marginTop: 4 }}>{m.de_nom || m.de_adresse || 'Expéditeur non précisé'}{m.de_nom && m.de_adresse && ` (${m.de_adresse})`}, {jourHeure(m.quand)}</p>
      </header>}
      <section className="carte" style={{ background: 'var(--creux)', boxShadow: 'none' }}>
        <div className="rang"><Pastille ton={cat.ton}>{cat.nom}</Pastille><span className="doux petit">{m.confiance >= 100 ? 'classé par toi' : m.confiance >= 80 ? 'lecture sûre' : m.confiance >= 55 ? 'à vérifier' : 'lecture incertaine'}</span>
          <label className="rang serre pousse petit doux">Corriger
            <select value={m.categorie} style={{ width: 'auto', minHeight: 30, padding: '2px 28px 2px 9px' }} onChange={(e) => maj(() => api(`/courriels/${m.id}`, { methode: 'PATCH', corps: { categorie: e.target.value as Categorie } }))}>{Object.entries(CATEGORIES).map(([k, x]) => <option key={k} value={k}>{x.nom}</option>)}</select>
          </label>
        </div>
        {m.indices.length > 0 && m.confiance < 100 && <p className="petit doux" style={{ marginTop: 9 }}>Repéré dans le message : {m.indices.slice(0, 3).map((i, n) => <span key={i}>{n > 0 && ', '}« {i} »</span>)}</p>}
        {!m.traite && m.statut_propose && c && c.statut !== m.statut_propose && (
          <div className="rang" style={{ marginTop: 14 }}>
            <span className="etire">Passer <b>{c.entreprise}</b> en « {STATUTS[m.statut_propose].nom} » ?</span>
            <Bouton variante="plein" petit icone={Check} occupe={!!occupe} onClick={() => decider(m.statut_propose)}>Oui, mettre à jour</Bouton><Bouton petit icone={X} disabled={!!occupe} onClick={() => decider(null)}>Non</Bouton>
          </div>
        )}
        {m.rendez_vous && c && !['refusee', 'retiree', 'acceptee'].includes(c.statut) && (
          <div className="rang" style={{ marginTop: 14 }}>
            <span className="etire"><CalendarPlus size={15} style={{ verticalAlign: -2, marginRight: 6 }} aria-hidden />{m.rendez_vous.heure_sure ? <b>{jourHeure(m.rendez_vous.debut)}</b> : <><b>{jourSeul(m.rendez_vous.debut)}</b>, heure à préciser</>}<span className="doux petit"> ({TYPES_RDV[m.rendez_vous.type].toLowerCase()}, {m.rendez_vous.duree_min} min)</span></span>
            {m.rendez_vous.note ? <Pastille ton="vert">Dans ton agenda</Pastille> : <Link className="bouton s" to={`/candidatures/${c.id}?onglet=entretien&rdv=${m.id}`}>Noter ce rendez-vous</Link>}
          </div>
        )}
        {!m.traite && !m.statut_propose && m.categorie === 'infos' && (
          <div className="rang" style={{ marginTop: 14 }}><span className="etire">On attend une réponse de ta part.</span><Bouton petit icone={Check} occupe={!!occupe} onClick={() => decider(null)}>J'ai répondu</Bouton></div>
        )}
        {!dansDossier && (
          <div className="rang" style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--bord)' }}>
            {c ? <><span className="etire">Candidature : <Link to={`/candidatures/${c.id}`}>{c.poste}, {c.entreprise}</Link>{m.rattachement?.raisons?.length ? <span className="doux petit"> ({m.rattachement.raisons.join(', ')})</span> : null}</span></>
              : <span className="etire">Aucune candidature reconnue. {m.suggestions?.length ? 'Laquelle est-ce ?' : 'Choisis-la dans la liste.'}</span>}
            <select aria-label="Rattacher à une candidature" value={c?.id ?? ''} style={{ width: 'auto', maxWidth: 260 }} onChange={(e) => e.target.value && maj(() => api(`/courriels/${m.id}/rattacher`, { corps: { candidature_id: Number(e.target.value) } }), 'Message rattaché.')}>
              <option value="">Choisir…</option>{candidatures?.map((x) => <option key={x.id} value={x.id}>{x.entreprise}, {x.poste}</option>)}
            </select>
          </div>
        )}
      </section>
      {c && ['entretien', 'test'].includes(m.categorie) && !m.rendez_vous && !dansDossier && <div className="rang"><Link className="bouton" to={`/candidatures/${c.id}?onglet=entretien`}><CalendarPlus />Noter la date et préparer l'entretien</Link></div>}
      {c && m.categorie === 'refus' && !dansDossier && <div className="rang"><Link className="bouton" to="/offres"><Sparkles />Voir d'autres offres</Link></div>}
      <div className="lettre-recue">{m.corps || <span className="doux">Message vide.</span>}</div>
    </article>
  )
}

/** Réponse copiée depuis LinkedIn, un portail ou une autre boîte mail. */
export function Coller({ candidature, fermer }: { candidature?: number; fermer: (id?: number) => void }) {
  const { occupe, lancer } = useAction()
  const [f, setF] = useState({ de: '', sujet: '', corps: '' })
  const envoyer = () => lancer('coller', async () => {
    const m = await api<CourrielComplet>('/courriels/coller', { corps: { ...f, candidature_id: candidature ?? null } })
    rafraichir('courriels', 'candidatures', 'candidature', 'tableau')
    fermer(m.id)
  })
  return (
    <Modale titre="Coller une réponse" fermer={() => fermer()} pied={<><Bouton onClick={() => fermer()}>Annuler</Bouton><Bouton variante="plein" icone={FileText} occupe={!!occupe} disabled={f.corps.trim().length < 10} onClick={envoyer}>Analyser</Bouton></>}>
      <div className="formulaire">
        <p className="doux">Tremplin reconnaît si c'est un refus, un entretien ou une demande, et retrouve la candidature.</p>
        <Champ libelle="Message reçu"><textarea autoFocus rows={9} value={f.corps} onChange={(e) => setF({ ...f, corps: e.target.value })} /></Champ>
        <div className="colonnes">
          <Champ libelle="Expéditeur (facultatif)"><input value={f.de} placeholder="nom@entreprise.fr" onChange={(e) => setF({ ...f, de: e.target.value })} /></Champ>
          <Champ libelle="Objet (facultatif)"><input value={f.sujet} onChange={(e) => setF({ ...f, sujet: e.target.value })} /></Champ>
        </div>
      </div>
    </Modale>
  )
}
