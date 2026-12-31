import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, CircleCheck, ClipboardPaste, Inbox, Mail, MailSearch, Send } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, rafraichir } from '../api'
import { Cloche } from '../App'
import { Bandeau, Bouton, Chargement, Entete, Pastille, PastilleStatut, Probleme, Segments, useAction, useMessage, Vide } from '../composants/base'
import { Coller, Lecture } from '../composants/Courrier'
import { CATEGORIES, ilya, jour, phrase, pluriel, quand } from '../outils'
import type { Candidature, CourrielComplet, CourrielResume } from '../types'

type Boite = { courriels: CourrielResume[]; actif: boolean; configure: boolean; bilan: { quand: string; erreur: string | null; lus: number; gardes: number } | null }
type Vue = 'traiter' | 'positives' | 'refus' | 'attente' | 'toutes'
type Ligne = { cle: string; quand: string; m?: CourrielResume; c?: Candidature }

const POSITIFS = ['entretien', 'proposition', 'acceptee'], POSITIVES = ['entretien', 'test', 'proposition']
const jours = (iso: string) => Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000)

/** Messages reçus et candidatures dont le résultat a été noté à la main, dans une seule liste. */
function classer(vue: Vue, courriels: CourrielResume[], candidatures: Candidature[]): Ligne[] {
  const mails = (f: (m: CourrielResume) => boolean): Ligne[] => courriels.filter(f).map((m) => ({ cle: `m${m.id}`, quand: m.quand, m }))
  const sansMail = (statuts: string[], categories: string[]): Ligne[] => candidatures
    .filter((c) => statuts.includes(c.statut) && !courriels.some((m) => m.candidature?.id === c.id && categories.includes(m.categorie)))
    .map((c) => ({ cle: `c${c.id}`, quand: c.close_le ?? c.premiere_reponse_le ?? c.maj_le, c }))
  const lignes = {
    traiter: () => mails((m) => !m.traite),
    positives: () => [...mails((m) => POSITIVES.includes(m.categorie)), ...sansMail(POSITIFS, POSITIVES)],
    refus: () => [...mails((m) => m.categorie === 'refus'), ...sansMail(['refusee'], ['refus'])],
    attente: () => candidatures.filter((c) => ['envoyee', 'relancee', 'sans_reponse'].includes(c.statut) && !c.premiere_reponse_le).map((c) => ({ cle: `c${c.id}`, quand: c.envoyee_le ?? c.creee_le, c })),
    toutes: () => mails(() => true),
  }[vue]()
  return lignes.sort((a, b) => (vue === 'attente' ? a.quand.localeCompare(b.quand) : b.quand.localeCompare(a.quand)))
}

function LigneReponse({ l, choisie, ouvrir }: { l: Ligne; choisie: boolean; ouvrir: () => void }) {
  if (l.m) {
    const m = l.m, cat = CATEGORIES[m.categorie]
    return (
      <button type="button" className={`ligne-offre ${choisie ? 'choisie' : ''} ${m.traite ? 'lue' : ''}`} style={{ width: '100%', border: 0, borderBottom: '1px solid var(--bord)', background: choisie ? undefined : 'none', textAlign: 'left' }} onClick={ouvrir} aria-current={choisie || undefined}>
        <div className="etire">
          <div className="rang fixe"><h3 className="etire coupe">{m.candidature?.entreprise ?? (m.de_nom || m.de_adresse || 'Expéditeur inconnu')}</h3><span className="doux mini">{quand(m.quand)}</span></div>
          <div className="petit coupe" style={{ margin: '2px 0 1px' }}>{m.sujet}</div><div className="doux petit coupe">{m.extrait}</div>
          <div className="rang serre" style={{ marginTop: 7 }}><Pastille ton={cat.ton}>{cat.nom}</Pastille>{!m.traite && <Pastille ton="orange">À valider</Pastille>}</div>
        </div>
      </button>
    )
  }
  const c = l.c!
  const attente = ['envoyee', 'relancee', 'sans_reponse'].includes(c.statut), due = attente && !!c.relance_le && new Date(c.relance_le) <= new Date()
  return (
    <Link to={`/candidatures/${c.id}${attente ? '?onglet=messages' : ''}`} className="ligne-offre">
      <div className="etire">
        <div className="rang fixe"><h3 className="etire coupe">{c.entreprise}</h3><span className="doux mini">{attente && c.envoyee_le ? pluriel(jours(c.envoyee_le), 'jour') : quand(l.quand)}</span></div>
        <div className="petit coupe" style={{ margin: '2px 0 7px' }}>{c.poste}</div>
        <div className="rang serre"><PastilleStatut statut={c.statut} />{due ? <Pastille ton="orange" icone={Send}>À relancer</Pastille> : attente && c.relance_le ? <span className="doux petit">relance {quand(c.relance_le)}</span> : null}</div>
      </div>
    </Link>
  )
}

export default function Reponses() {
  const [params, setParams] = useSearchParams()
  const [coller, setColler] = useState(false)
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const boite = useQuery({ queryKey: ['courriels'], queryFn: () => api<Boite>('/courriels') })
  const { data: candidatures } = useQuery({ queryKey: ['candidatures'], queryFn: () => api<Candidature[]>('/candidatures') })
  const id = Number(params.get('mail')) || null
  const { data: m } = useQuery({ queryKey: ['courriel', id], queryFn: () => api<CourrielComplet>(`/courriels/${id}`), enabled: !!id })
  if (boite.error) return <div className="page"><Probleme erreur={boite.error} reessayer={boite.refetch} /></div>
  if (!boite.data || !candidatures) return <Chargement />
  const { courriels, actif, bilan } = boite.data
  const nb = (v: Vue) => classer(v, courriels, candidatures).length
  const demandee = params.get('vue') as Vue | null
  const vue: Vue = demandee ?? (nb('traiter') ? 'traiter' : courriels.length ? 'toutes' : candidatures.some((c) => c.envoyee_le) ? 'attente' : 'toutes')
  const lignes = classer(vue, courriels, candidatures)
  const poser = (v: Record<string, string | null>) => setParams((p) => { for (const [k, x] of Object.entries(v)) x ? p.set(k, x) : p.delete(k); return p }, { replace: true })
  const relever = () => lancer('relever', async () => {
    const r = await api<{ message: string }>('/courriels/relever', { methode: 'POST' })
    rafraichir('courriels', 'candidatures', 'tableau')
    dire(r.message)
  })
  const vides: Record<Vue, [string, string]> = {
    traiter: ['Rien à valider', 'Quand une réponse arrive, Tremplin la classe et te demande de confirmer.'],
    positives: ['Pas encore de réponse positive', 'Les invitations en entretien, tests et propositions arrivent ici.'],
    refus: ['Aucun refus', ''], attente: ['Aucune candidature en attente', 'Les candidatures envoyées sans réponse apparaissent ici, avec leur date de relance.'],
    toutes: ['Aucune réponse reçue', actif ? 'Ta boîte est relevée automatiquement.' : 'Connecte ta boîte mail, ou colle une réponse reçue ailleurs.'],
  }
  return (
    <div className="page pleine">
      <Entete titre="Réponses" texte={actif ? (bilan ? `Boîte relevée ${ilya(bilan.quand)}` : 'Boîte connectée, premier relevé dans un instant') : "Ta boîte mail n'est pas connectée"}>
        {actif && <Bouton icone={MailSearch} occupe={occupe === 'relever'} onClick={relever}>Relever maintenant</Bouton>}
        <Bouton variante="plein" icone={ClipboardPaste} onClick={() => setColler(true)}>Coller une réponse</Bouton><Cloche />
      </Entete>
      {!actif && <div style={{ marginBottom: 14 }}><Bandeau icone={Mail} action={<Link className="bouton s" to="/reglages?section=courriel">Connecter</Link>}>Connecte ta boîte mail pour savoir tout de suite si une entreprise t'a répondu. Tremplin la lit sans rien modifier et ne garde que les messages liés à tes candidatures.</Bandeau></div>}
      {bilan?.erreur && <div style={{ marginBottom: 14 }}><Bandeau ton="rouge" action={<Link className="bouton s" to="/reglages?section=courriel">Réglages</Link>}>{bilan.erreur}</Bandeau></div>}
      <div className="filtres">
        <Segments nom="Filtrer les réponses" valeur={vue} changer={(v) => poser({ vue: v, mail: null })} options={[{ cle: 'traiter', nom: 'À valider', n: nb('traiter') }, { cle: 'positives', nom: 'Positives', n: nb('positives') }, { cle: 'refus', nom: 'Refus', n: nb('refus') }, { cle: 'attente', nom: 'Sans réponse', n: nb('attente') }, { cle: 'toutes', nom: 'Tous les messages', n: courriels.length }]} />
      </div>
      <div className={`double ${id ? 'lit' : ''}`}>
        <div className="liste">{lignes.length ? lignes.map((l) => <LigneReponse key={l.cle} l={l} choisie={l.m?.id === id} ouvrir={() => poser({ mail: String(l.m!.id), vue })} />) : <Vide icone={vue === 'traiter' ? CircleCheck : Inbox} titre={vides[vue][0]}>{vides[vue][1]}</Vide>}</div>
        <div className="lecture" key={id ?? 0}>
          {id ? (m ? <><Bouton petit icone={ArrowLeft} className="retour-liste" onClick={() => poser({ mail: null })}>Liste</Bouton><Lecture m={m} candidatures={candidatures} />
            <p className="petit" style={{ marginTop: 28 }}><button type="button" className="lien-discret" onClick={() => lancer('retirer', async () => { await api(`/courriels/${m.id}`, { methode: 'DELETE' }); poser({ mail: null }); rafraichir('courriels', 'candidature') }, 'Message retiré de Tremplin. Il reste dans ta boîte mail.')}>Ce message n'a rien à voir avec mes candidatures</button></p></> : <Chargement />)
            : <Vide icone={Mail} titre={lignes.length ? 'Choisis une réponse' : 'Rien à lire'}>{candidatures.length ? `${pluriel(candidatures.filter((c) => c.envoyee_le).length, 'candidature envoyée', 'candidatures envoyées')}, ${pluriel(candidatures.filter((c) => c.premiere_reponse_le).length, 'a reçu une réponse', 'ont reçu une réponse')}. Dernière réponse\u00a0: ${phrase(jour(courriels[0]?.quand) || 'aucune')}` : 'Tes candidatures envoyées apparaîtront ici dès la première réponse.'}</Vide>}
        </div>
      </div>
      {coller && <Coller fermer={(nouveau) => { setColler(false); if (nouveau) poser({ mail: String(nouveau), vue: 'toutes' }) }} />}
    </div>
  )
}
