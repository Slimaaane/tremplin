import { useQuery } from '@tanstack/react-query'
import { ArrowRightLeft, CalendarDays, Clock, Download, Kanban, List, Mail, Plus, Send } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Cloche } from '../App'
import { Bouton, Champ, Chargement, Entete, Modale, PastilleStatut, Probleme, Score, Segments, useAction, useMessage, Vide } from '../composants/base'
import { CANAUX, heure, jour, pluriel, quand, STATUTS } from '../outils'
import type { Candidature, CandidatureComplete, Statut } from '../types'

const COLONNES: { cle: string; nom: string; statuts: Statut[]; vers: Statut }[] = [
  { cle: 'a_preparer', nom: 'À préparer', statuts: ['a_preparer'], vers: 'a_preparer' },
  { cle: 'envoyee', nom: 'En attente', statuts: ['envoyee', 'relancee'], vers: 'envoyee' },
  { cle: 'entretien', nom: 'Entretien', statuts: ['entretien'], vers: 'entretien' },
  { cle: 'proposition', nom: 'Proposition', statuts: ['proposition', 'acceptee'], vers: 'proposition' },
  { cle: 'refusee', nom: 'Terminées', statuts: ['refusee', 'sans_reponse', 'retiree'], vers: 'refusee' },
]

/** Statuts qui partagent une colonne : la carte dit lequel. */
const MELANGEES: Statut[] = ['acceptee', 'refusee', 'sans_reponse', 'retiree']

function info(c: Candidature) {
  if (c.prochain_entretien) return <span className="rang serre" style={{ color: 'var(--vert)' }}><CalendarDays size={14} />{quand(c.prochain_entretien)} à {heure(c.prochain_entretien)}</span>
  if (c.a_lire) return <Link to={`/candidatures/${c.id}?onglet=messages`} className="rang serre" style={{ color: 'var(--lien)' }}><Mail size={14} />Réponse à lire</Link>
  if (c.statut === 'entretien') return c.nb_entretiens ? <span>Entretien passé</span> : <Link to={`/candidatures/${c.id}?onglet=entretien`} className="rang serre" style={{ color: 'var(--lien)' }}><CalendarDays size={14} />Noter la date</Link>
  if (c.relance_le && ['envoyee', 'relancee'].includes(c.statut)) {
    const due = new Date(c.relance_le) <= new Date()
    return <span className="rang serre" style={{ color: due ? 'var(--orange)' : undefined }}><Clock size={14} />{due ? 'À relancer' : `Relance le ${new Date(c.relance_le).toLocaleDateString('fr', { day: 'numeric', month: 'short' })}`}</span>
  }
  if (c.close_le) return <span>{quand(c.close_le)}</span>
  return <span>{c.envoyee_le ? `Envoyée ${quand(c.envoyee_le)}` : `Ouverte ${quand(c.creee_le)}`}</span>
}

function Fiche({ c, changer, tenir }: { c: Candidature; changer: (c: Candidature, s: Statut) => void; tenir: (id: number | null) => void }) {
  const [tenue, setTenue] = useState(false)
  return (
    <article className={`fiche ${tenue ? 'tenue' : ''}`} draggable onDragStart={(e) => { e.dataTransfer.setData('text/plain', String(c.id)); e.dataTransfer.effectAllowed = 'move'; setTenue(true); tenir(c.id) }} onDragEnd={() => { setTenue(false); tenir(null) }}>
      <div className="rang fixe haut"><div className="etire"><Link to={`/candidatures/${c.id}`} draggable={false}>{c.poste}</Link><div className="petit">{c.entreprise}</div></div>{c.score !== null && <Score valeur={c.score} taille="s" />}</div>
      <div className="pied petit doux">{MELANGEES.includes(c.statut) ? <PastilleStatut statut={c.statut} /> : info(c)}
        <span className="bascule" title="Changer le statut"><ArrowRightLeft size={14} aria-hidden />
          <select aria-label={`Statut, ${c.poste}, ${c.entreprise}`} value={c.statut} onChange={(e) => changer(c, e.target.value as Statut)}>{Object.entries(STATUTS).map(([k, s]) => <option key={k} value={k}>{s.nom}</option>)}</select>
        </span>
      </div>
    </article>
  )
}

function Nouvelle({ fermer }: { fermer: () => void }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const [f, setF] = useState({ entreprise: '', poste: '', lieu: '', url: '', statut: 'envoyee', canal: 'linkedin', quand: new Date().toLocaleDateString('sv') })
  const ecrire = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const creer = () => lancer('creer', async () => {
    const c = await api<CandidatureComplete>('/candidatures', { corps: { ...f, quand: f.statut === 'a_preparer' ? null : new Date(f.quand + 'T09:00').toISOString(), canal: f.statut === 'a_preparer' ? null : f.canal } })
    rafraichir('candidatures', 'tableau')
    aller(`/candidatures/${c.id}`)
  })
  return (
    <Modale titre="Ajouter une candidature" fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={!f.entreprise || !f.poste} onClick={creer}>Ajouter</Bouton></>}>
      <div className="formulaire">
        <p className="doux">Pour une candidature envoyée ailleurs. Tremplin suivra les relances et reconnaîtra la réponse.</p>
        <Champ libelle="Poste"><input autoFocus value={f.poste} onChange={ecrire('poste')} /></Champ>
        <div className="colonnes"><Champ libelle="Entreprise"><input value={f.entreprise} onChange={ecrire('entreprise')} /></Champ><Champ libelle="Lieu"><input value={f.lieu} onChange={ecrire('lieu')} /></Champ></div>
        <div className="colonnes">
          <Champ libelle="Où en es-tu ?"><select value={f.statut} onChange={ecrire('statut')}>{Object.entries(STATUTS).map(([k, s]) => <option key={k} value={k}>{s.nom}</option>)}</select></Champ>
          {f.statut !== 'a_preparer' && <><Champ libelle="Envoyée le"><input type="date" value={f.quand} onChange={ecrire('quand')} /></Champ><Champ libelle="Par"><select value={f.canal} onChange={ecrire('canal')}>{Object.entries(CANAUX).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Champ></>}
        </div>
        <Champ libelle="Lien (facultatif)"><input type="url" value={f.url} onChange={ecrire('url')} /></Champ>
      </div>
    </Modale>
  )
}

export default function Candidatures() {
  const { data, error, refetch } = useQuery({ queryKey: ['candidatures'], queryFn: () => api<Candidature[]>('/candidatures') })
  const [vue, setVue] = useState<'kanban' | 'liste'>(() => (window.innerWidth < 820 ? 'liste' : 'kanban'))
  const [ajout, setAjout] = useState(false)
  const [cible, setCible] = useState<string | null>(null)
  const [, tenir] = useState<number | null>(null)
  const { lancer } = useAction()
  const dire = useMessage()
  const changer = (c: Candidature, statut: Statut) => {
    if (c.statut === statut) return
    cache.setQueryData<Candidature[]>(['candidatures'], (l) => l?.map((x) => (x.id === c.id ? { ...x, statut } : x)))
    const relire = () => rafraichir('candidatures', 'candidature', 'tableau', 'offres', 'agenda')
    const annuler = () => void lancer('annuler', () => api(`/candidatures/${c.id}/annuler`, { methode: 'POST' }), `${c.entreprise} : retour à « ${STATUTS[c.statut].nom} ».`).finally(relire)
    void lancer('statut', () => api(`/candidatures/${c.id}/statut`, { corps: { statut } }))
      .then((ok) => ok && dire(`${c.entreprise} : passée en « ${STATUTS[statut].nom} ».`, { action: { nom: 'Annuler', faire: annuler } })).finally(relire)
  }
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!data) return <Chargement />
  const ouvertes = data.filter((c) => !['refusee', 'sans_reponse', 'retiree', 'acceptee'].includes(c.statut)).length
  return (
    <div className="page pleine">
      <Entete titre="Candidatures" texte={data.length ? `${pluriel(data.length, 'candidature')}, ${pluriel(ouvertes, 'en cours', 'en cours')}.${vue === 'kanban' ? ' Glisse une carte pour changer son statut.' : ''}` : undefined}>
        <Segments nom="Affichage" valeur={vue} changer={setVue} options={[{ cle: 'kanban', nom: <><Kanban size={15} />Tableau</> }, { cle: 'liste', nom: <><List size={15} />Liste</> }]} />
        {data.length > 0 && <a className="bouton" href="/api/export/candidatures.csv" download><Download />CSV</a>}
        <Bouton variante="plein" icone={Plus} onClick={() => setAjout(true)}>Ajouter</Bouton>
        <Cloche />
      </Entete>
      {!data.length ? (
        <div className="carte"><Vide icone={Send} titre="Aucune candidature pour l'instant" action={<><Link className="bouton plein" to="/offres">Choisir une offre</Link><Bouton onClick={() => setAjout(true)}>Ajouter une candidature déjà envoyée</Bouton></>}>Ouvre une offre et clique sur « Préparer ma candidature » : le CV, la lettre et le message sont créés pour toi.</Vide></div>
      ) : vue === 'kanban' ? (
        <div className="kanban">
          {COLONNES.map((col) => {
            const cartes = data.filter((c) => col.statuts.includes(c.statut))
            return (
              <section key={col.cle} className={`colonne ${cible === col.cle ? 'cible' : ''}`} aria-label={col.nom}
                onDragOver={(e) => { e.preventDefault(); if (cible !== col.cle) setCible(col.cle) }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setCible(null) }}
                onDrop={(e) => { e.preventDefault(); setCible(null); const c = data.find((x) => x.id === Number(e.dataTransfer.getData('text/plain'))); if (c && !col.statuts.includes(c.statut)) changer(c, col.vers) }}>
                <header><h3>{col.nom}</h3><span className="n">{cartes.length}</span></header>
                <div className="cartes">{cartes.map((c) => <Fiche key={c.id} c={c} changer={changer} tenir={tenir} />)}{!cartes.length && <p className="doux petit" style={{ padding: '6px 6px 14px' }}>Rien ici.</p>}</div>
              </section>
            )
          })}
        </div>
      ) : (
        <div className="carte nue defile" style={{ marginBottom: 24, overflowY: 'auto' }}>
          <table className="donnees">
            <thead><tr><th>Poste</th><th>Entreprise</th><th>Statut</th><th>Envoyée</th><th>Suite</th><th className="num">Score</th></tr></thead>
            <tbody>{data.map((c) => (
              <tr key={c.id}><td><Link to={`/candidatures/${c.id}`} className="fort">{c.poste}</Link></td><td>{c.entreprise}</td><td><PastilleStatut statut={c.statut} /></td><td className="doux" style={{ whiteSpace: 'nowrap' }}>{jour(c.envoyee_le)}</td><td className="petit doux" style={{ whiteSpace: 'nowrap' }}>{info(c)}</td><td className="num">{c.score ?? ''}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {ajout && <Nouvelle fermer={() => setAjout(false)} />}
    </div>
  )
}
