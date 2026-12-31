import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BellPlus, BookmarkCheck, BookmarkPlus, Building2, CalendarClock, Check, ExternalLink, Landmark, Plus, Search, Send, Trash2, Users } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Bandeau, Bouton, Carte, Champ, Chargement, Entete, Modale, Onglets, Pastille, PastilleStatut, Probleme, Score, Segments, useAction, useMessage, useRetard, Vide } from '../composants/base'
import { Brouillon, ChoixModele } from '../composants/Brouillon'
import { ilya, jour, pluriel, quand, type Ton } from '../outils'
import type { CandidatureComplete, Cible, CibleComplete, EtatCible, FicheRegistre, ListeCibles, PersonneCible, Programme } from '../types'

const ETATS: Record<EtatCible, { nom: string; ton: Ton }> = {
  a_contacter: { nom: 'À contacter', ton: 'neutre' }, contactee: { nom: 'Contactée', ton: 'bleu' }, echange: { nom: 'En échange', ton: 'vert' }, ecartee: { nom: 'Écartée', ton: 'neutre' },
}
const lien = (url: string) => /^https?:\/\//.test(url)
const change = (x: CibleComplete) => { cache.setQueryData(['cible', x.id], x); rafraichir('cibles', 'tableau', 'agenda', 'offre') }

// ------------------------------------------------------------------- liste

function Ligne({ e }: { e: Cible }) {
  const details = [e.activite, e.effectif, e.ville].filter(Boolean).join(' · ')
  return (
    <Link to={`/entreprises/${e.id}`} className="tache" style={e.etat === 'ecartee' ? { opacity: 0.65 } : undefined}>
      {e.score !== null ? <Score valeur={e.score} /> : <span className="rond"><Building2 aria-hidden /></span>}
      <span className="etire">
        <span className="rang serre"><span className="fort">{e.nom}</span><Pastille ton={ETATS[e.etat].ton}>{ETATS[e.etat].nom}</Pastille></span>
        <span className="doux petit" style={{ display: 'block' }}>{e.dans_criteres ? `${pluriel(e.dans_criteres, 'offre')} dans tes critères` : e.offres ? `${pluriel(e.offres, 'offre')} hors critères` : 'Aucune offre en ce moment'}{e.candidatures > 0 && `, ${pluriel(e.candidatures, 'candidature')}`}{details && ` · ${details}`}</span>
        {e.action && <span className="petit" style={{ display: 'block' }}>{e.action}</span>}
      </span>
      {e.relance_le && <Pastille ton={e.echue ? 'orange' : 'neutre'} icone={CalendarClock}>{quand(e.relance_le)}</Pastille>}
    </Link>
  )
}

function dateProgramme(p: Programme): [Ton, string] {
  if (p.etat === 'ouvert') return [p.jours! <= 21 ? 'orange' : 'vert', p.jours === 0 ? "Dernier jour aujourd'hui" : `Ouvert jusqu'au ${jour(p.ferme, true)}, ${pluriel(p.jours!, 'jour')}`]
  if (p.etat === 'bientot') return ['bleu', `Ouvre le ${jour(p.ouvre, true)}, dans ${pluriel(p.jours!, 'jour')}`]
  return ['neutre', p.etat === 'ferme' ? 'Candidatures closes' : 'Date non annoncée']
}

function CarteProgramme({ p, suivre, occupe }: { p: Programme; suivre?: () => void; occupe?: boolean }) {
  const [ton, date] = dateProgramme(p)
  return (
    <Carte titre={p.entreprise} action={<Pastille ton={ton} icone={CalendarClock}>{date}</Pastille>}>
      <p><span className="fort">{p.nom}.</span> {p.cadre}.</p>
      <div className="grille deux" style={{ margin: '14px 0' }}>
        <div><h3>Étapes</h3><ul className="pile s puces petit" style={{ marginTop: 6 }}>{p.etapes.map((x) => <li key={x}>{x}</li>)}</ul></div>
        <div><h3>Conditions</h3><ul className="pile s puces petit" style={{ marginTop: 6 }}>{p.conditions.map((x) => <li key={x}>{x}</li>)}</ul></div>
      </div>
      <Bandeau ton="orange">{p.attention}</Bandeau>
      <div className="rang" style={{ marginTop: 14 }}>
        {suivre && (p.cible ? <Link className="bouton" to={`/entreprises/${p.cible}`}><BookmarkCheck />Voir le suivi</Link> : p.etat !== 'ferme' && <Bouton variante="plein" icone={BellPlus} occupe={occupe} onClick={suivre}>Suivre et me le rappeler</Bouton>)}
        <a className="bouton" href={p.url} target="_blank" rel="noreferrer"><ExternalLink />Page officielle</a>
      </div>
    </Carte>
  )
}

function Ajouter({ fermer }: { fermer: () => void }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const [f, setF] = useState({ nom: '', site: '' })
  const creer = () => lancer('ajout', async () => { const x = await api<CibleComplete>('/cibles', { corps: f }); change(x); aller(`/entreprises/${x.id}`) })
  return (
    <Modale titre="Ajouter une entreprise" fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={!f.nom.trim()} onClick={creer}>Suivre</Bouton></>}>
      <div className="formulaire">
        <Champ libelle="Nom"><input value={f.nom} placeholder="Doctolib" onChange={(e) => setF({ ...f, nom: e.target.value })} /></Champ>
        <Champ libelle="Page carrières (facultatif)"><input value={f.site} placeholder="https://" onChange={(e) => setF({ ...f, site: e.target.value })} /></Champ>
      </div>
    </Modale>
  )
}

type Vue = 'suivies' | 'suggestions' | 'programmes' | 'sites'
function Liste() {
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [params, setParams] = useSearchParams()
  const [ajout, setAjout] = useState(false)
  const { data: d, error, refetch } = useQuery({ queryKey: ['cibles'], queryFn: () => api<ListeCibles>('/cibles') })
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!d) return <Chargement />
  const vue = (params.get('vue') as Vue) ?? (d.cibles.length ? 'suivies' : 'suggestions')
  const voir = (v: Vue) => setParams({ vue: v }, { replace: true })
  const suivre = (cle: string, appel: () => Promise<CibleComplete>) => lancer(cle, async () => { const x = await appel(); change(x); dire(`${x.nom} : suivi commencé.`, { lien: { vers: `/entreprises/${x.id}`, nom: 'Ouvrir' } }) })
  const ajouter = (nom: string, site = '') => suivre(nom, () => api<CibleComplete>('/cibles', { corps: { nom, site } }))
  const suivies = new Map(d.cibles.map((c) => [c.nom.toLowerCase(), c.id]))
  const presse = vue !== 'programmes' && d.programmes.find((p) => !p.cible && p.jours !== null && (p.etat === 'ouvert' || (p.etat === 'bientot' && p.jours <= 45)))
  return (
    <div className="page">
      <Entete titre="Entreprises" texte="Celles que tu vises, même sans annonce : qui contacter, quand revenir vers elles, et une candidature spontanée prête à relire."><Bouton icone={Plus} onClick={() => setAjout(true)}>Ajouter une entreprise</Bouton></Entete>
      {presse && <div style={{ marginBottom: 18 }}><Bandeau ton={presse.etat === 'ouvert' ? 'orange' : 'bleu'} icone={CalendarClock} action={<Bouton petit onClick={() => voir('programmes')}>Voir</Bouton>}>{presse.nom.startsWith(presse.entreprise) ? <b>{presse.nom}</b> : <><b>{presse.entreprise}</b>, {presse.nom}</>} : {dateProgramme(presse)[1].replace(/^O/, 'o').replace(/^D/, 'd')}.</Bandeau></div>}
      <Onglets valeur={vue} changer={voir} options={[
        { cle: 'suivies', nom: 'Suivies', icone: BookmarkCheck, n: d.cibles.length }, { cle: 'suggestions', nom: 'Elles recrutent', icone: Search, n: d.suggestions.length },
        { cle: 'programmes', nom: 'Programmes datés', icone: CalendarClock, n: d.programmes.filter((p) => p.etat !== 'ferme').length }, { cle: 'sites', nom: 'Sites à regarder', icone: ExternalLink, n: d.a_surveiller.length },
      ]} />
      <div style={{ marginTop: 18 }}>
        {vue === 'suivies' && (d.cibles.length ? <Carte className="nue-bas">{d.cibles.map((e) => <Ligne key={e.id} e={e} />)}</Carte>
          : <Carte><Vide icone={Building2} titre="Aucune entreprise suivie" action={<Bouton variante="plein" onClick={() => voir('suggestions')}>Voir celles qui recrutent</Bouton>}>Choisis-en quelques-unes où tu te verrais travailler. Tremplin te dira quand elles publient une offre et quand revenir vers elles.</Vide></Carte>)}
        {vue === 'suggestions' && (d.suggestions.length ? <Carte className="nue-bas">
          <p className="doux petit" style={{ marginBottom: 6 }}>Elles ont des offres dans tes critères aujourd'hui. Si un poste commence trop tôt pour toi, c'est quand même une bonne raison de leur écrire.</p>
          {d.suggestions.map((x) => (
            <div key={x.nom} className="tache">
              <Score valeur={x.score} />
              <span className="etire"><span className="fort">{x.nom}</span><span className="doux petit" style={{ display: 'block' }}>{pluriel(x.offres, 'offre')}{x.ville && `, ${x.ville}`} · <Link to={`/offres/${x.meilleure.id}`}>{x.meilleure.titre}</Link></span></span>
              <Bouton petit icone={BookmarkPlus} occupe={occupe === x.nom} onClick={() => ajouter(x.nom)}>Suivre</Bouton>
            </div>
          ))}</Carte> : <Carte><Vide icone={Search} titre="Rien de nouveau">Toutes les entreprises qui recrutent dans tes critères sont déjà suivies ou contactées.</Vide></Carte>)}
        {vue === 'programmes' && <div className="pile" style={{ gap: 18 }}>
          <p className="doux">Dates relevées le {jour(d.releve_le, true)} sur les pages officielles ou dans leurs extraits. Vérifie-les toujours sur la page avant de compter dessus.</p>
          {d.programmes.map((p) => <CarteProgramme key={p.id} p={p} occupe={occupe === p.id} suivre={() => suivre(p.id, () => api<CibleComplete>(`/cibles/programmes/${p.id}`, { methode: 'POST' }))} />)}
        </div>}
        {vue === 'sites' && <Carte className="nue-bas">
          <p className="doux petit" style={{ marginBottom: 6 }}>Leurs offres ne peuvent pas être collectées automatiquement. Regarde ces sites de temps en temps : si une annonce te plaît, copie son lien dans Offres, « Ajouter une offre ».</p>
          {d.a_surveiller.map((x) => {
            const id = suivies.get(x.entreprise.toLowerCase())
            return (
              <div key={x.entreprise} className="tache">
                <span className="etire"><a className="fort" href={x.url} target="_blank" rel="noreferrer">{x.entreprise}</a><span className="doux petit" style={{ display: 'block' }}>{x.note}</span></span>
                {id ? <Link className="bouton s" to={`/entreprises/${id}`}><BookmarkCheck />Suivie</Link> : <Bouton petit icone={BookmarkPlus} occupe={occupe === x.entreprise} onClick={() => ajouter(x.entreprise, x.url)}>Suivre</Bouton>}
              </div>
            )
          })}
        </Carte>}
      </div>
      {ajout && <Ajouter fermer={() => setAjout(false)} />}
    </div>
  )
}

// ------------------------------------------------------------------- fiche

type Modifier = (corps: object, succes?: string) => Promise<unknown>

function ProchaineEtape({ e, modifier }: { e: CibleComplete; modifier: Modifier }) {
  const [action, setAction] = useState(e.action)
  const [date, setDate] = useState(e.relance_le?.slice(0, 10) ?? '')
  useEffect(() => { setAction(e.action); setDate(e.relance_le?.slice(0, 10) ?? '') }, [e.action, e.relance_le])
  const dans = (jours: number) => { const d = new Date(Date.now() + jours * 86_400_000); return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10) }
  const garder = (a = action, d = date) => modifier({ action: a.trim(), relance_le: d ? new Date(d + 'T09:00').toISOString() : null }, d ? `Rappel prévu ${quand(new Date(d + 'T09:00').toISOString())}.` : 'Enregistré.')
  const modifie = action.trim() !== e.action || date !== (e.relance_le?.slice(0, 10) ?? '')
  return (
    <Carte titre="Prochaine étape" action={e.relance_le && <Pastille ton={e.echue ? 'orange' : 'neutre'} icone={CalendarClock}>{quand(e.relance_le)}</Pastille>}>
      <div className="formulaire">
        <Champ libelle="Quoi"><input value={action} placeholder="Écrire à la responsable de l'équipe data" onChange={(x) => setAction(x.target.value)} /></Champ>
        <div className="rang">
          <input type="date" aria-label="Quand" style={{ width: 'auto' }} value={date} onChange={(x) => setDate(x.target.value)} />
          {([['Dans 3 jours', 3], ['Une semaine', 7], ['Un mois', 30]] as const).map(([nom, n]) => <Bouton key={n} petit variante="discret" onClick={() => setDate(dans(n))}>{nom}</Bouton>)}
        </div>
        <div className="rang">
          <Bouton variante={modifie ? 'plein' : 'contour'} disabled={!modifie} onClick={() => garder()}>Enregistrer</Bouton>
          {(e.action || e.relance_le) && <Bouton icone={Check} onClick={async () => { await api(`/cibles/${e.id}/journal`, { corps: { texte: `Fait : ${e.action || 'prochaine étape'}` } }); await modifier({ action: '', relance_le: null }, 'Noté dans le journal.') }}>C'est fait</Bouton>}
        </div>
      </div>
    </Carte>
  )
}

function PrendreContact({ e, modifier }: { e: CibleComplete; modifier: Modifier }) {
  const { occupe, lancer } = useAction()
  const [genre, setGenre] = useState<string | null>(null)
  const recherche = e.liens.find((l) => l.nom === (genre === 'recruteur' ? 'Recrutement' : genre === 'cooptation' ? e.liens.find((x) => x.nom.startsWith('Anciens'))?.nom : 'Équipe data'))?.url
  return (
    <Carte titre="Prendre contact">
      <ChoixModele modeles={e.messages} choisi={genre} choisir={setGenre} />
      {genre ? <div style={{ marginTop: 14 }}>
        <Brouillon adresse={`/cibles/${e.id}/message?genre=${genre}`} noms={e.contacts_liste.map((k) => k.nom)} lien={recherche} occupe={!!occupe}
          envoye={(m, a) => lancer('envoye', async () => {
            await api(`/cibles/${e.id}/journal`, { corps: { texte: `${m.nom}${a ? `, à ${a}` : ''}` } })
            await modifier(e.etat === 'a_contacter' ? { etat: 'contactee' } : {}, 'Noté. Un rappel est prévu si personne ne répond.')
            setGenre(null)
          })} />
      </div> : <p className="doux petit" style={{ marginTop: 10 }}>Écris de préférence à une personne de l'équipe data. Le message est prêt : tu le relis, tu le complètes et tu l'envoies toi-même.</p>}
    </Carte>
  )
}

function Registre({ e, fermer }: { e: CibleComplete; fermer: () => void }) {
  const { occupe, lancer } = useAction()
  const [q, setQ] = useState(e.nom)
  const cherche = useRetard(q.trim(), 450)
  const { data, error, isFetching } = useQuery({ queryKey: ['registre', cherche], queryFn: () => api<FicheRegistre[]>(`/cibles/${e.id}/registre?q=${encodeURIComponent(cherche)}`), enabled: cherche.length >= 3, retry: false, staleTime: 300_000 })
  const choisir = (siren: string) => lancer(siren, async () => { change(await api<CibleComplete>(`/cibles/${e.id}/registre`, { methode: 'PUT', corps: { siren } })); fermer() }, 'Fiche complétée.')
  return (
    <Modale titre="Trouver l'entreprise dans le registre" fermer={fermer}>
      <div className="formulaire">
        <Champ libelle="Nom ou numéro SIREN" aide="Recherche dans l'annuaire public des entreprises (api.gouv.fr). Seul ce texte est envoyé."><input value={q} onChange={(x) => setQ(x.target.value)} /></Champ>
        {error ? <Probleme erreur={error} /> : isFetching ? <Chargement /> : data?.length ? <div>{data.map((r) => (
          <div key={r.siren} className="tache"><span className="etire"><span className="fort">{r.nom}</span><span className="doux petit" style={{ display: 'block' }}>{[r.ville, r.activite, r.effectif, r.creation && `créée en ${r.creation}`].filter(Boolean).join(' · ')}</span></span><Bouton petit occupe={occupe === r.siren} onClick={() => choisir(r.siren)}>Choisir</Bouton></div>
        ))}</div> : cherche.length >= 3 && <p className="doux">Aucune entreprise en activité à ce nom. Essaie sa raison sociale, souvent en bas de son site.</p>}
      </div>
    </Modale>
  )
}

function Info({ nom, children }: { nom: string; children: ReactNode }) {
  return <div className="rang fixe haut" style={{ padding: '6px 0', borderTop: '1px solid var(--bord)' }}><span className="doux petit" style={{ width: 92, flex: 'none' }}>{nom}</span><span className="etire">{children}</span></div>
}

function Personnes({ e, modifier }: { e: CibleComplete; modifier: Modifier }) {
  const vide: PersonneCible = { nom: '', role: '', email: '', lien: '', note: '' }
  const [k, setK] = useState<PersonneCible | null>(null)
  return (
    <Carte titre="Personnes" action={!k && <Bouton petit icone={Plus} onClick={() => setK(vide)}>Ajouter</Bouton>}>
      {e.contacts_liste.map((x, i) => (
        <div key={i} className="tache"><span className="etire"><span className="fort">{x.nom}</span> <span className="doux petit">{x.role}</span><span className="petit" style={{ display: 'block' }}>{x.email} {lien(x.lien) && <a href={x.lien} target="_blank" rel="noreferrer">Profil</a>}</span>{x.note && <span className="doux petit" style={{ display: 'block' }}>{x.note}</span>}</span>
          <Bouton petit variante="discret" icone={Trash2} nom={`Retirer ${x.nom}`} onClick={() => modifier({ contacts: e.contacts_liste.filter((_, j) => j !== i) })} /></div>
      ))}
      {!e.contacts_liste.length && !k && <p className="doux petit">Note les personnes repérées sur LinkedIn : leur prénom entrera dans tes messages.</p>}
      {k && <div className="formulaire" style={{ marginTop: 10 }}>
        <div className="colonnes"><Champ libelle="Nom"><input autoFocus value={k.nom} onChange={(x) => setK({ ...k, nom: x.target.value })} /></Champ><Champ libelle="Rôle"><input value={k.role} placeholder="Lead data analyst" onChange={(x) => setK({ ...k, role: x.target.value })} /></Champ></div>
        <Champ libelle="E-mail"><input type="email" value={k.email} onChange={(x) => setK({ ...k, email: x.target.value })} /></Champ>
        <Champ libelle="Lien (LinkedIn)"><input type="url" value={k.lien} onChange={(x) => setK({ ...k, lien: x.target.value })} /></Champ>
        <Champ libelle="Note"><input value={k.note} placeholder="Promo 2022, équipe finance" onChange={(x) => setK({ ...k, note: x.target.value })} /></Champ>
        <div className="rang"><Bouton variante="plein" disabled={!k.nom.trim()} onClick={async () => { await modifier({ contacts: [...e.contacts_liste, { ...k, nom: k.nom.trim() }] }); setK(null) }}>Ajouter</Bouton><Bouton onClick={() => setK(null)}>Annuler</Bouton></div>
      </div>}
    </Carte>
  )
}

function NotesEtJournal({ e }: { e: CibleComplete }) {
  const { occupe, lancer } = useAction()
  const [notes, setNotes] = useState(e.notes)
  const [etat, setEtat] = useState('')
  const [texte, setTexte] = useState('')
  const retarde = useRetard(notes, 700)
  useEffect(() => {
    if (retarde === e.notes) return
    setEtat('Enregistrement…')
    void api<CibleComplete>(`/cibles/${e.id}`, { methode: 'PATCH', corps: { notes: retarde } }).then((x) => { cache.setQueryData(['cible', e.id], x); setEtat('Enregistré') }, () => setEtat('Pas enregistré'))
  }, [retarde])
  const ajouter = () => lancer('journal', async () => { change(await api<CibleComplete>(`/cibles/${e.id}/journal`, { corps: { texte: texte.trim() } })); setTexte('') })
  return <>
    <Carte titre="Notes" action={<span className="doux petit" role="status">{etat}</span>}><textarea aria-label="Notes" rows={5} value={notes} placeholder="Ce qui t'attire, leurs outils, ce qu'on t'a dit…" onChange={(x) => setNotes(x.target.value)} /></Carte>
    <Carte titre="Journal">
      <form className="rang fixe" onSubmit={(x) => { x.preventDefault(); if (texte.trim()) void ajouter() }}><input aria-label="Ajouter au journal" value={texte} placeholder="Appel, rencontre, réponse…" onChange={(x) => setTexte(x.target.value)} /><Bouton type="submit" icone={Plus} nom="Ajouter au journal" occupe={!!occupe} disabled={!texte.trim()} /></form>
      <ol className="journal" style={{ marginTop: 14 }}>{e.journal.map((x, i) => <li key={i}><div>{x.texte}</div><div className="doux petit">{ilya(x.quand)}</div></li>)}</ol>
    </Carte>
  </>
}

function Spontanee({ e, fermer }: { e: CibleComplete; fermer: () => void }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const [poste, setPoste] = useState(e.postes[0] ?? 'Data Analyst')
  const creer = () => lancer('spontanee', async () => {
    const c = await api<CandidatureComplete>(`/cibles/${e.id}/spontanee`, { corps: { poste: poste.trim() } })
    rafraichir('cible', 'cibles', 'candidatures', 'tableau')
    aller(`/candidatures/${c.id}`)
  })
  return (
    <Modale titre={`Candidature spontanée, ${e.nom}`} fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={poste.trim().length < 2} onClick={creer}>Ouvrir le dossier</Bouton></>}>
      <div className="formulaire">
        <Champ libelle="Poste visé" aide="Le titre du CV, l'ordre de tes compétences et la lettre suivront ce poste."><input list="postes" value={poste} onChange={(x) => setPoste(x.target.value)} /></Champ>
        <datalist id="postes">{e.postes.map((p) => <option key={p} value={p} />)}</datalist>
        <p className="doux petit">Tremplin ouvre un dossier avec le CV, une lettre qui se présente comme une candidature spontanée, et l'e-mail à relire. Rien ne part sans toi.</p>
      </div>
    </Modale>
  )
}

function Fiche({ id }: { id: number }) {
  const aller = useNavigate()
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [ouvert, setOuvert] = useState<'registre' | 'spontanee' | 'oublier' | null>(null)
  const { data: e, error } = useQuery({ queryKey: ['cible', id], queryFn: () => api<CibleComplete>(`/cibles/${id}`) })
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!e) return <Chargement />
  const modifier: Modifier = (corps, succes) => lancer('maj', async () => change(await api<CibleComplete>(`/cibles/${id}`, { methode: 'PATCH', corps })), succes)
  const f = e.fiche, bonnes = e.offres_liste.filter((o) => o.dans_criteres), autres = e.offres_liste.filter((o) => !o.dans_criteres)
  const offre = (o: CibleComplete['offres_liste'][number]) => (
    <Link key={o.id} to={`/offres/${o.id}`} className="tache"><Score valeur={o.score} /><span className="etire"><span className="fort" style={{ display: 'block' }}>{o.titre}</span><span className="doux petit">{[o.ville, o.contrat, o.debut && `début : ${o.debut.dire.toLowerCase()}`].filter(Boolean).join(' · ')}</span></span></Link>
  )
  return (
    <div className="page">
      <Link to="/entreprises" className="rang serre petit" style={{ marginBottom: 12 }}><ArrowLeft size={15} />Entreprises</Link>
      <header className="entete">
        <div className="texte"><h1>{e.nom}</h1><p>{[e.activite, e.effectif, e.ville].filter(Boolean).join(' · ') || 'Suivie depuis ' + jour(e.creee_le)}</p></div>
        <div className="actions">
          <Bouton variante="plein" icone={Send} onClick={() => setOuvert('spontanee')}>Candidature spontanée</Bouton>
          <Bouton icone={Trash2} nom="Ne plus suivre cette entreprise" onClick={() => setOuvert('oublier')} />
        </div>
      </header>
      <div style={{ marginBottom: 18 }}><Segments nom="Où en es-tu avec cette entreprise ?" valeur={e.etat} changer={(etat) => void modifier({ etat })} options={(Object.keys(ETATS) as EtatCible[]).map((k) => ({ cle: k, nom: ETATS[k].nom }))} /></div>
      <div className="grille deux-tiers">
        <div className="pile" style={{ gap: 18 }}>
          {e.programmes.filter((p) => p.etat !== 'ferme').map((p) => <CarteProgramme key={p.id} p={p} />)}
          <ProchaineEtape e={e} modifier={modifier} />
          <PrendreContact e={e} modifier={modifier} />
          <Carte titre="Offres en ce moment" className="nue-bas">
            {bonnes.map(offre)}
            {!e.offres_liste.length && <p className="doux">Aucune offre data collectée. {lien(e.site) ? <>Regarde <a href={e.site} target="_blank" rel="noreferrer">leur page carrières</a>.</> : 'Une nouvelle offre apparaîtra ici.'}</p>}
            {autres.length > 0 && <details className="repli"><summary>{pluriel(autres.length, 'offre')} hors de tes critères</summary>{autres.map(offre)}</details>}
          </Carte>
          {e.candidatures_liste.length > 0 && <Carte titre="Tes candidatures" className="nue-bas">{e.candidatures_liste.map((c) => (
            <Link key={c.id} to={`/candidatures/${c.id}`} className="tache"><span className="etire"><span className="fort">{c.poste}</span><span className="doux petit" style={{ display: 'block' }}>{[c.spontanee ? 'Candidature spontanée' : 'Sur annonce', c.envoyee_le && `envoyée ${quand(c.envoyee_le)}`].filter(Boolean).join(', ')}</span></span><PastilleStatut statut={c.statut} /></Link>
          ))}</Carte>}
        </div>
        <div className="pile" style={{ gap: 18, alignContent: 'start' }}>
          <Carte titre="Où regarder"><div className="rang serre">{e.liens.map((l) => <a key={l.nom} className="bouton s" href={l.url} target="_blank" rel="noreferrer">{l.nom.startsWith('Anciens') || l.nom === 'Équipe data' || l.nom === 'Recrutement' ? <Users /> : <ExternalLink />}{l.nom}</a>)}</div>
            {!lien(e.site) && <AdresseSite modifier={modifier} />}</Carte>
          <Carte titre="Carte d'identité" action={f && <Bouton petit variante="discret" onClick={() => setOuvert('registre')}>Changer</Bouton>}>
            {f ? <div>
              <Info nom="Raison sociale">{f.nom}</Info>{f.effectif && <Info nom="Taille">{f.effectif}{f.categorie && `, ${f.categorie.toLowerCase().replace('pme', 'PME')}`}</Info>}{f.activite && <Info nom="Activité">{f.activite}</Info>}
              {f.ville && <Info nom="Siège">{f.ville}{f.code_postal && ` (${f.code_postal})`}</Info>}{f.creation && <Info nom="Création">{f.creation}</Info>}{f.ca && <Info nom="Chiffre d'affaires">{(f.ca.montant / 1_000_000).toLocaleString('fr', { maximumFractionDigits: f.ca.montant < 10_000_000 ? 1 : 0 })} M€ en {f.ca.annee}</Info>}
            </div> : <><p className="doux petit">Taille, activité, siège et chiffre d'affaires, depuis le registre public. Utile avant un entretien.</p><Bouton icone={Landmark} className="" style={{ marginTop: 12 }} onClick={() => setOuvert('registre')}>Compléter</Bouton></>}
          </Carte>
          <Personnes e={e} modifier={modifier} />
          <NotesEtJournal e={e} />
        </div>
      </div>
      {ouvert === 'registre' && <Registre e={e} fermer={() => setOuvert(null)} />}
      {ouvert === 'spontanee' && <Spontanee e={e} fermer={() => setOuvert(null)} />}
      {ouvert === 'oublier' && <Modale titre={`Ne plus suivre ${e.nom} ?`} fermer={() => setOuvert(null)} pied={<><Bouton onClick={() => setOuvert(null)}>Garder</Bouton><Bouton variante="danger" icone={Trash2} occupe={occupe === 'oublier'} onClick={() => lancer('oublier', async () => { await api(`/cibles/${id}`, { methode: 'DELETE' }); rafraichir('cibles', 'tableau', 'agenda'); dire(`${e.nom} n'est plus suivie.`); aller('/entreprises') })}>Ne plus suivre</Bouton></>}>
        <p>Les personnes, les notes et le journal de cette entreprise seront effacés définitivement. Tes candidatures restent. Pour simplement la mettre de côté, choisis « Écartée ».</p>
      </Modale>}
    </div>
  )
}

function AdresseSite({ modifier }: { modifier: Modifier }) {
  const [site, setSite] = useState('')
  return <form className="rang fixe" style={{ marginTop: 12 }} onSubmit={(x) => { x.preventDefault(); if (site.trim()) void modifier({ site: site.trim() }, 'Adresse enregistrée.') }}><input aria-label="Adresse de la page carrières" value={site} placeholder="Colle ici leur page carrières" onChange={(x) => setSite(x.target.value)} /><Bouton type="submit" icone={Check} nom="Enregistrer l'adresse" disabled={!site.trim()} /></form>
}

export default function Entreprises() {
  const { id } = useParams()
  return id ? <Fiche key={id} id={Number(id)} /> : <Liste />
}
