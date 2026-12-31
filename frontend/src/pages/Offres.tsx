import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { ArrowLeft, CalendarClock, Check, ExternalLink, EyeOff, Files, FileText, GraduationCap, Link2, Mail, MapPin, PenLine, Plus, RefreshCw, Search, SearchX, Send, SlidersHorizontal, Star, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir, requete } from '../api'
import { Cloche, useCollecte } from '../App'
import { Bandeau, Bouton, Champ, Chargement, Entete, Modale, Onglets, Pastille, PastilleStatut, Probleme, Score, useAction, useMessage, useRetard, Vide } from '../composants/base'
import { anciennete, euros, experience, jour, pluriel, TELETRAVAIL } from '../outils'
import type { CandidatureComplete, CibleComplete, ListeOffres, LotDossiers, Offre, OffreComplete, ReponseReglages } from '../types'

export function salaire(o: Offre): string {
  if (o.salaire_min) return o.salaire_max && o.salaire_max !== o.salaire_min ? `${Math.round(o.salaire_min / 1000)} à ${euros(o.salaire_max)}` : euros(o.salaire_min)
  return ''
}

function LigneOffre({ o, choisie, recherche }: { o: Offre; choisie: boolean; recherche: string }) {
  return (
    <Link to={{ pathname: `/offres/${o.id}`, search: recherche }} className={`ligne-offre ${choisie ? 'choisie' : ''} ${o.etat === 'nouvelle' ? '' : 'lue'}`} aria-current={choisie || undefined}>
      <Score valeur={o.score} />
      <div className="etire">
        <div className="rang fixe haut"><h3 className="etire">{o.titre}</h3>{o.etat === 'favorite' && <Star size={15} fill="var(--ambre)" stroke="var(--ambre)" aria-label="Favorite" style={{ flex: 'none', marginTop: 2 }} />}</div>
        <div className="infos"><span className="fort" style={{ color: 'var(--texte)' }}>{o.entreprise || 'Entreprise non précisée'}</span><span>{o.ville || o.lieu || 'Lieu non précisé'}</span></div>
        <div className="infos">
          {o.contrat && <span>{o.contrat}</span>}{o.teletravail && <span>{TELETRAVAIL[o.teletravail]}</span>}{experience(o.experience_min) && <span>{experience(o.experience_min)}</span>}{salaire(o) && <span>{salaire(o)}</span>}
          {o.debut && <span>{o.debut.vite ? 'Dès que possible' : `Début ${o.debut.dire.toLowerCase()}`}</span>}
          <span>{anciennete(o.publiee_le ?? o.collectee_le)}</span>
          {o.jeunes && <span className="fort" style={{ color: 'var(--vert)' }}>Jeunes diplômés</span>}{o.incomplete && <span>Résumé seul</span>}
        </div>
        {o.candidature && <div style={{ marginTop: 7 }}><PastilleStatut statut={o.candidature.statut} /></div>}
      </div>
    </Link>
  )
}

/** Surligne dans l'annonce les compétences acquises et souligne celles qui manquent. */
function surligner(html: string, o: OffreComplete): string {
  const acquises = new Set((o.score_detail.competences.trouvees ?? []).map((c) => c.nom))
  const formes = new Map(o.competences.filter((c) => c.forme && c.forme.length > 1).map((c) => [c.forme.toLowerCase(), acquises.has(c.nom)]))
  if (!formes.size) return html
  const motif = new RegExp(`(?<![\\p{L}\\d])(${[...formes.keys()].sort((a, b) => b.length - a.length).map((f) => f.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?![\\p{L}\\d])`, 'giu')
  const doc = new DOMParser().parseFromString(html, 'text/html')
  const noeuds: Text[] = []
  for (const w = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT); w.nextNode();) noeuds.push(w.currentNode as Text)
  for (const n of noeuds) {
    const morceaux = n.data.split(motif)
    if (morceaux.length < 2) continue
    n.replaceWith(...morceaux.map((m, i) => {
      if (i % 2 === 0) return m
      const marque = doc.createElement('mark')
      if (!formes.get(m.toLowerCase())) marque.className = 'manque'
      marque.textContent = m
      return marque
    }))
  }
  return doc.body.innerHTML
}

const BLOCS = [['competences', 'Compétences'], ['metier', 'Métier'], ['experience', 'Expérience'], ['lieu', 'Lieu'], ['contrat', 'Contrat']] as const

/** Raccourcis à une lettre, jamais pendant la saisie ni derrière une fenêtre ouverte. */
function useTouches(actions: Record<string, () => void>) {
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.repeat && e.key !== 'j' && e.key !== 'k') return
      if ((e.target as HTMLElement).closest?.('input, select, textarea') || document.querySelector('dialog[open]')) return
      const action = actions[e.key.toLowerCase()]
      if (action) { e.preventDefault(); action() }
    }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  })
}

/** Offre reçue par mail : seul son résumé est connu tant que l'annonce n'est pas collée. */
function CollerAnnonce({ o, fermer, modifier }: { o: OffreComplete; fermer: () => void; modifier: (corps: object) => Promise<OffreComplete> }) {
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [texte, setTexte] = useState('')
  const garder = () => lancer('coller', async () => { const r = await modifier({ texte }); fermer(); dire(`Annonce lue : score ${r.score} sur 100.`) })
  return (
    <Modale titre="Coller l'annonce" large fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={texte.trim().length < 80} onClick={garder}>Lire l'annonce</Bouton></>}>
      <div className="formulaire">
        <p className="doux">{o.url ? <><a href={o.url} target="_blank" rel="noreferrer">Ouvre l'annonce</a>, sélectionne tout son texte, copie-le et colle-le ici.</> : "Copie tout le texte de l'annonce et colle-le ici."} L'intitulé, l'entreprise et la ville ne changent pas. Sur LinkedIn ou Indeed, le favori « Envoyer à Tremplin » fait la même chose en un clic.</p>
        <textarea aria-label="Texte de l'annonce" rows={14} value={texte} onChange={(e) => setTexte(e.target.value)} />
      </div>
    </Modale>
  )
}

function Detail({ id, recherche, voisine }: { id: number; recherche: string; voisine?: number }) {
  const aller = useNavigate()
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const { data: o, error } = useQuery({ queryKey: ['offre', id], queryFn: () => api<OffreComplete>(`/offres/${id}`) })
  const html = useMemo(() => (o ? surligner(o.description_html, o) : ''), [o])
  const [correction, setCorrection] = useState(false)
  const [collage, setCollage] = useState(false)

  const modifier = async (corps: object) => {
    const r = await api<OffreComplete>(`/offres/${id}`, { methode: 'PATCH', corps })
    cache.setQueryData(['offre', id], r)
    rafraichir('offres', 'tableau', 'lot')
    return r
  }
  useEffect(() => { if (o?.etat === 'nouvelle') void modifier({ etat: 'vue' }) }, [o?.id, o?.etat])
  useTouches(o ? { f: () => void favori(), m: () => void masquer(), a: () => { if (o.url) window.open(o.url, '_blank', 'noreferrer') } } : {})
  if (error) return <Probleme erreur={error} />
  if (!o) return <Chargement />

  const preparer = () => lancer('preparer', async () => {
    const c = await api<CandidatureComplete>('/candidatures', { corps: { offre_id: o.id } })
    rafraichir('offres', 'offre', 'candidatures', 'tableau')
    aller(`/candidatures/${c.id}`)
  })
  const maitriser = (nom: string) => lancer('competence', async () => {
    await api('/profil/competences', { corps: { nom, niveau: 2 } })
    rafraichir('offre', 'offres', 'profil', 'tableau', 'marche')
    dire(`${nom} est dans ton profil, niveau « en projet ». Les scores sont recalculés.`, { lien: { vers: '/profil?section=competences', nom: 'Ajuster' } })
  })
  const suivre = () => o.cible ? aller(`/entreprises/${o.cible}`) : void lancer('cible', async () => {
    const x = await api<CibleComplete>('/cibles', { corps: { nom: o.entreprise } })
    rafraichir('offre', 'cibles')
    dire(`${x.nom} est dans tes entreprises suivies.`, { lien: { vers: `/entreprises/${x.id}`, nom: 'Ouvrir' } })
  })
  const masquer = () => lancer('masquer', async () => {
    await modifier({ etat: o.etat === 'masquee' ? 'vue' : 'masquee' })
    if (o.etat !== 'masquee') { dire('Offre masquée.', { lien: { vers: '/offres?etat=masquees', nom: 'Voir les masquées' } }); aller({ pathname: voisine ? `/offres/${voisine}` : '/offres', search: recherche }) }
  })
  const favori = () => lancer('favori', () => modifier({ etat: o.etat === 'favorite' ? 'vue' : 'favorite' }))
  const d = o.score_detail
  const trouvees = d.competences.trouvees ?? [], manquantes = d.competences.manquantes ?? []
  return (
    <article className="pile l">
      {collage && <CollerAnnonce o={o} fermer={() => setCollage(false)} modifier={modifier} />}
      {correction && <Corriger o={o} fermer={() => setCorrection(false)} modifier={modifier} />}
      <Link className="bouton s retour-liste" style={{ justifySelf: 'start' }} to={{ pathname: '/offres', search: recherche }}><ArrowLeft />Liste</Link>
      <header className="rang fixe haut" style={{ gap: 18 }}>
        <Score valeur={o.score} taille="grand" />
        <div className="etire">
          <h1 style={{ fontSize: '1.6rem' }}>{o.titre}</h1>
          <p className="doux rang" style={{ marginTop: 4, gap: '2px 12px' }}><span><span className="fort" style={{ color: 'var(--texte)' }}>{o.entreprise || 'Entreprise non précisée'}</span>{o.famille_nom && `, ${o.famille_nom}`}</span>{o.entreprise && <button type="button" className="lien-discret petit" disabled={occupe === 'cible'} onClick={suivre}>{o.cible ? 'Ouvrir le suivi' : 'Suivre cette entreprise'}</button>}</p>
          <div className="rang serre" style={{ marginTop: 10 }}>
            <Pastille icone={MapPin}>{o.ville || o.lieu || 'Lieu non précisé'}{o.distance_km !== null && o.distance_km > 0 && `, ${o.distance_km} km`}</Pastille>
            {o.contrat && <Pastille>{o.contrat}</Pastille>}{o.teletravail && <Pastille>{TELETRAVAIL[o.teletravail]}</Pastille>}
            {experience(o.experience_min) && <Pastille>{experience(o.experience_min)}</Pastille>}{(salaire(o) || o.salaire_texte) && <Pastille>{salaire(o) || o.salaire_texte}</Pastille>}
            {o.debut && <Pastille ton={o.debut.etat === 'tot' ? 'orange' : 'neutre'}>Début : {o.debut.dire.toLowerCase()}</Pastille>}{o.jeunes && <Pastille ton="vert">Jeunes diplômés</Pastille>}
            {o.langue === 'en' && <Pastille>Offre en anglais</Pastille>}{!o.active && <Pastille ton="orange">Offre fermée</Pastille>}
          </div>
        </div>
      </header>
      <div className="rang">
        {o.candidature
          ? <Link className="bouton plein" to={`/candidatures/${o.candidature.id}`}><Send />Ouvrir ma candidature</Link>
          : <Bouton variante="plein" icone={Send} occupe={occupe === 'preparer'} onClick={preparer}>Préparer ma candidature</Bouton>}
        <Link className="bouton" to={o.documents.find((x) => x.type === 'cv') ? `/cv/${o.documents.find((x) => x.type === 'cv')!.id}` : `/cv?offre=${o.id}`}><FileText />{o.documents.some((x) => x.type === 'cv') ? 'Voir le CV adapté' : 'Adapter mon CV'}</Link>
        {o.url && <a className="bouton" href={o.url} target="_blank" rel="noreferrer"><ExternalLink />Annonce</a>}
        <span className="rang serre fixe">
          <Bouton icone={Star} nom={o.etat === 'favorite' ? 'Retirer des favorites' : 'Mettre en favorite'} actif={o.etat === 'favorite'} onClick={favori} />
          <Bouton icone={EyeOff} nom={o.etat === 'masquee' ? 'Réafficher cette offre' : 'Masquer cette offre'} actif={o.etat === 'masquee'} onClick={masquer} />
          {(o.importee || !o.entreprise) && <Bouton icone={PenLine} nom="Corriger le poste, l'entreprise ou le lieu" onClick={() => setCorrection(true)} />}
          {o.supprimable && !o.candidature && <Bouton icone={Trash2} nom="Supprimer cette offre" onClick={() => lancer('supprimer', async () => { await api(`/offres/${o.id}`, { methode: 'DELETE' }); rafraichir('offres', 'tableau'); aller('/offres') })} />}
        </span>
      </div>

      {o.incomplete && <Bandeau icone={Mail} action={<Bouton petit onClick={() => setCollage(true)}>Coller l'annonce</Bouton>}>Reçue par une alerte mail : seul le résumé est connu, le score est donc une estimation. Colle l'annonce entière avant de préparer ton CV et ta lettre.</Bandeau>}
      <section className="carte">
        <header><h2>Pourquoi {o.score} sur 100</h2></header>
        <div className="jauge">{BLOCS.map(([cle, nom]) => {
          const b = d[cle]
          return [<span key={cle}>{nom}</span>, <span key={cle + 'p'} className="piste"><i style={{ width: `${(100 * b.points) / b.max}%` }} /></span>, <span key={cle + 'n'} className="doux chiffres">{b.points}/{b.max}</span>, <span key={cle + 't'} className="doux quoi">{b.texte}</span>]
        })}</div>
        {d.plafond && <p className="petit doux" style={{ marginTop: 10 }}>Note ramenée de {d.plafond.avant} à {o.score} : {d.plafond.raison}.</p>}
        {trouvees.length > 0 && <div style={{ marginTop: 16 }}><h3 style={{ marginBottom: 7 }}>Tu les as déjà</h3><div className="rang serre">{trouvees.map((c) => <span key={c.nom} className="etiquette"><Check aria-hidden />{c.nom}{c.force < 0.8 && ' (notions)'}</span>)}</div></div>}
        {manquantes.length > 0 && (
          <div style={{ marginTop: 14 }}><h3 style={{ marginBottom: 7 }}>Pas dans ton profil</h3>
            <div className="rang serre">{manquantes.map((c) => <button key={c.nom} type="button" className="etiquette manque" disabled={!!occupe} title={`Ajouter ${c.nom} à mon profil`} onClick={() => maitriser(c.nom)}>{c.nom}{c.souhaite && ' (un plus)'}<Plus style={{ color: 'inherit' }} aria-hidden /></button>)}</div>
            <p className="doux petit" style={{ marginTop: 7 }}>Clique sur une compétence si tu la maîtrises : elle entre dans ton profil et dans tes prochains CV.</p>
          </div>
        )}
      </section>

      {o.debut?.etat === 'tot' && <Bandeau ton="orange" icone={CalendarClock}>{o.debut.vite ? 'Cette offre veut quelqu’un dès que possible' : `Cette offre commence en ${o.debut.dire.toLowerCase()}`}, et tu es disponible en {o.disponible}. Demande si la date est souple avant de préparer un dossier.</Bandeau>}
      {o.jeunes && !o.titre_original.includes(o.jeunes) && <Bandeau icone={GraduationCap}>Ouverte aux jeunes diplômés : « {o.jeunes} »</Bandeau>}
      {o.email_contact && <Bandeau icone={Mail}>Contact indiqué dans l'annonce : <b>{o.email_contact}</b></Bandeau>}
      <section>
        <h2 style={{ marginBottom: 10 }}>L'annonce</h2>
        {/* HTML nettoyé par le serveur : ni script, ni image, ni style */}
        <div className="description" dangerouslySetInnerHTML={{ __html: html || (o.incomplete ? '<p>Le message ne contenait pas de description.</p>' : '<p>Pas de description.</p>') }} />
        <p className="doux petit" style={{ marginTop: 18 }}>{o.source}, {o.publiee_le ? `publiée ${anciennete(o.publiee_le)}` : `ajoutée ${anciennete(o.collectee_le)}`}.{o.autres_sources.length > 0 && <> Aussi sur {o.autres_sources.map((s) => <a key={s.id} href={s.url} target="_blank" rel="noreferrer">{s.source}</a>)}.</>}</p>
      </section>
    </article>
  )
}

/** Une annonce collée ou lue sur une page inconnue peut être mal comprise. */
function Corriger({ o, fermer, modifier }: { o: OffreComplete; fermer: () => void; modifier: (corps: object) => Promise<unknown> }) {
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [f, setF] = useState({ titre: o.titre, entreprise: o.entreprise, lieu: o.lieu, contrat: o.contrat ?? '' })
  const ecrire = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const envoyer = () => lancer('corriger', async () => {
    await modifier(f)
    rafraichir('candidatures', 'candidature')
    fermer()
    dire(o.documents.length ? 'Offre corrigée. Régénère le CV et la lettre pour reprendre ces informations.' : 'Offre corrigée.')
  })
  return (
    <Modale titre="Corriger l'offre" fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={f.titre.trim().length < 2} onClick={envoyer}>Enregistrer</Bouton></>}>
      <div className="formulaire">
        <Champ libelle="Poste"><input value={f.titre} onChange={ecrire('titre')} /></Champ>
        <Champ libelle="Entreprise"><input value={f.entreprise} onChange={ecrire('entreprise')} /></Champ>
        <div className="colonnes">
          <Champ libelle="Lieu"><input value={f.lieu} placeholder="Ville ou département" onChange={ecrire('lieu')} /></Champ>
          <Champ libelle="Contrat"><select value={f.contrat} onChange={ecrire('contrat')}><option value="">Non précisé</option>{['CDI', 'CDD', 'Freelance', 'Alternance', 'Stage'].map((x) => <option key={x}>{x}</option>)}</select></Champ>
        </div>
      </div>
    </Modale>
  )
}

/** Favorites sans dossier : CV, lettre et message préparés en une fois. Rien n'est envoyé. */
function Dossiers() {
  const { occupe, lancer } = useAction()
  const { data: l } = useQuery({ queryKey: ['lot'], queryFn: () => api<LotDossiers>('/candidatures/lot'), refetchInterval: (q) => (q.state.data?.en_cours ? 1500 : false) })
  if (!l || (!l.en_cours && !l.possibles && !l.resumes)) return null
  const preparer = () => lancer('lot', async () => { cache.setQueryData(['lot'], await api<LotDossiers>('/candidatures/lot', { methode: 'POST' })) })
  return (
    <div className="lot" role="status">
      {l.en_cours ? <>
        <span className="etire"><span className="fort">Dossier {Math.min(l.fait + 1, l.total)} sur {l.total}{l.nom && ` : ${l.nom}`}</span><span className="piste" style={{ marginTop: 7 }}><i style={{ width: `${(100 * l.fait) / l.total}%` }} /></span></span>
      </> : <>
        <span className="etire">
          {l.possibles > 0 && <span className="fort" style={{ display: 'block' }}>{pluriel(l.possibles, 'favorite sans dossier', 'favorites sans dossier')}</span>}
          {l.echecs.length > 0 && <span className="petit" style={{ display: 'block', color: 'var(--rouge)' }}>Pas réussi pour {l.echecs.join(', ')}. Réessaie, ou prépare le dossier depuis l'offre.</span>}
          <span className="doux petit" style={{ display: 'block' }}>{l.possibles > 0 && "CV, lettre et message, à relire ensuite. Rien n'est envoyé. "}{l.resumes > 0 && `${pluriel(l.resumes, 'favorite reçue par mail attend', 'favorites reçues par mail attendent')} son annonce complète.`}</span>
        </span>
        {l.possibles > 0 && <Bouton petit variante="plein" icone={Files} occupe={occupe === 'lot'} onClick={preparer}>{l.possibles > 1 ? `Préparer les ${l.possibles} dossiers` : 'Préparer le dossier'}</Bouton>}
      </>}
    </div>
  )
}

export function Importer({ fermer }: { fermer: () => void }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const [mode, setMode] = useState<'lien' | 'texte'>('lien')
  const [f, setF] = useState({ url: '', texte: '', titre: '', entreprise: '', lieu: '' })
  const [erreur, setErreur] = useState('')
  const ecrire = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const envoyer = () => lancer('import', async () => {
    setErreur('')
    try {
      const r = await api<{ id: number }>('/offres/import', { corps: mode === 'lien' ? { url: f.url } : f })
      rafraichir('offres', 'tableau')
      fermer()
      aller(`/offres/${r.id}?etat=importees`)
    } catch (e) { setErreur((e as Error).message) }
  })
  return (
    <Modale titre="Ajouter une offre" fermer={fermer} large={mode === 'texte'} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={mode === 'lien' ? !f.url : f.texte.length < 80} onClick={envoyer}>Analyser l'offre</Bouton></>}>
      <Onglets valeur={mode} changer={setMode} options={[{ cle: 'lien', nom: 'Par lien', icone: Link2 }, { cle: 'texte', nom: 'Par texte', icone: FileText }]} />
      <div className="formulaire" style={{ marginTop: 16 }}>
        {erreur && <Bandeau ton="orange" action={mode === 'lien' && <Bouton petit onClick={() => setMode('texte')}>Coller le texte</Bouton>}>{erreur}</Bandeau>}
        {mode === 'lien' ? (
          <Champ libelle="Adresse de l'annonce" aide="Fonctionne avec la plupart des sites carrières. LinkedIn et Indeed bloquent la lecture automatique : colle le texte, ou utilise le favori Tremplin (Réglages, Sources).">
            <input type="url" autoFocus placeholder="https://" value={f.url} onChange={ecrire('url')} />
          </Champ>
        ) : (
          <>
            <Champ libelle="Texte complet de l'annonce"><textarea autoFocus rows={10} value={f.texte} onChange={ecrire('texte')} /></Champ>
            <div className="colonnes">
              <Champ libelle="Poste"><input value={f.titre} placeholder="Trouvé dans le texte" onChange={ecrire('titre')} /></Champ>
              <Champ libelle="Entreprise"><input value={f.entreprise} placeholder="Trouvée dans le texte" onChange={ecrire('entreprise')} /></Champ>
              <Champ libelle="Lieu"><input value={f.lieu} placeholder="Trouvé dans le texte" onChange={ecrire('lieu')} /></Champ>
            </div>
            <Champ libelle="Lien (facultatif)"><input type="url" value={f.url} onChange={ecrire('url')} /></Champ>
          </>
        )}
      </div>
    </Modale>
  )
}

const COCHES = [['jeunes', 'Jeunes diplômés'], ['compatible', 'Début compatible avec le mien'], ['salaire', 'Salaire affiché']] as const
const SECONDAIRES = ['contrat', 'teletravail', 'exp', 'age', ...COCHES.map(([cle]) => cle)]

export default function Offres() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const aller = useNavigate()
  const [ajout, setAjout] = useState(false)
  const [texte, setTexte] = useState(params.get('q') ?? '')
  const q = useRetard(texte)
  const { data: regl } = useQuery({ queryKey: ['reglages'], queryFn: () => api<ReponseReglages>('/reglages') })
  const { data: collecte } = useCollecte()
  const { occupe, lancer } = useAction()
  const poser = (cle: string, valeur: string) => setParams((p) => { if (valeur) p.set(cle, valeur); else p.delete(cle); return p }, { replace: true })
  useEffect(() => { if ((params.get('q') ?? '') !== q) poser('q', q) }, [q])

  const etat = params.get('etat') ?? 'actives'
  const filtres = {
    q: params.get('q') ?? '', etat, criteres: params.get('tout') !== '1', familles: params.get('famille') ?? undefined, contrats: params.get('contrat') ?? undefined,
    teletravail: params.get('teletravail') ?? undefined, age_max: params.get('age') ?? undefined, experience_max: params.get('exp') ?? undefined, tri: params.get('tri') ?? 'score', salaire: params.get('salaire') === '1',
    jeunes: params.get('jeunes') === '1', compatible: params.get('compatible') === '1',
  }
  const liste = useInfiniteQuery({
    queryKey: ['offres', filtres], initialPageParam: 1, placeholderData: keepPreviousData,
    queryFn: ({ pageParam }) => api<ListeOffres>('/offres' + requete({ ...filtres, page: pageParam })),
    getNextPageParam: (d) => (d.page * d.par_page < d.total ? d.page + 1 : undefined),
  })
  const total = liste.data?.pages[0].total ?? 0
  const offres = liste.data?.pages.flatMap((p) => p.offres) ?? []
  const recherche = params.toString() ? '?' + params.toString() : ''
  const affichee = id ? Number(id) : null
  const secondaires = SECONDAIRES.filter((k) => params.get(k)).length
  const actifs = secondaires + ['famille', 'q'].filter((k) => params.get(k)).length
  const [plus, setPlus] = useState(secondaires > 0)
  const rang = offres.findIndex((o) => o.id === affichee)
  const lire = (o?: { id: number }) => { if (o) aller({ pathname: `/offres/${o.id}`, search: recherche }, { replace: !!affichee }) }
  useTouches({
    j: () => { if (rang + 1 < offres.length) lire(offres[rang + 1]); else if (liste.hasNextPage && !liste.isFetchingNextPage) void liste.fetchNextPage() },
    k: () => { if (rang > 0) lire(offres[rang - 1]) },
  })
  useEffect(() => { document.querySelector('.ligne-offre.choisie')?.scrollIntoView({ block: 'nearest' }) }, [affichee])
  const collecter = () => lancer('collecte', async () => { await api('/offres/collecte', { methode: 'POST' }); setTimeout(() => rafraichir('collecte'), 300) })

  return (
    <div className="page pleine">
      <Entete titre="Offres" texte={liste.data ? `${pluriel(total, 'offre')}${filtres.criteres && etat !== 'importees' && etat !== 'favorites' ? ' dans tes critères' : ''}` : ' '}>
        <Bouton icone={RefreshCw} occupe={collecte?.en_cours || occupe === 'collecte'} onClick={collecter}>{collecte?.en_cours ? `${collecte.fait} sources sur ${collecte.total}` : 'Actualiser'}</Bouton>
        <Bouton variante="plein" icone={Plus} onClick={() => setAjout(true)}>Ajouter une offre</Bouton>
        <Cloche />
      </Entete>
      <div className="filtres">
        <div className="recherche"><Search aria-hidden /><input type="search" aria-label="Rechercher dans les offres" placeholder="Poste, entreprise, outil…" value={texte} onChange={(e) => setTexte(e.target.value)} /></div>
        <Bouton actif={filtres.criteres} aria-pressed={filtres.criteres} icone={filtres.criteres ? Check : undefined} title="Métiers, contrats et région choisis dans Réglages" onClick={() => poser('tout', filtres.criteres ? '1' : '')}>Mes critères</Bouton>
        <select aria-label="Afficher" value={etat} onChange={(e) => poser('etat', e.target.value === 'actives' ? '' : e.target.value)}>
          <option value="actives">Toutes les actives</option><option value="nouvelles">Pas encore lues</option><option value="favorites">Favorites</option><option value="alertes">Reçues par mail</option><option value="importees">Ajoutées par moi</option><option value="masquees">Masquées</option><option value="fermees">Fermées</option>
        </select>
        <select aria-label="Métier" value={params.get('famille') ?? ''} onChange={(e) => poser('famille', e.target.value)}><option value="">Tous les métiers</option>{regl?.familles.map((f) => <option key={f.cle} value={f.cle}>{f.nom}</option>)}</select>
        <select aria-label="Trier par" value={filtres.tri} onChange={(e) => poser('tri', e.target.value === 'score' ? '' : e.target.value)}><option value="score">Meilleur score</option><option value="date">Plus récentes</option><option value="distance">Plus proches</option></select>
        <Bouton icone={SlidersHorizontal} actif={plus || secondaires > 0} aria-expanded={plus} onClick={() => setPlus(!plus)}>Filtres{secondaires > 0 && ` (${secondaires})`}</Bouton>
      </div>
      {plus && <div className="filtres">
        <select aria-label="Date de publication" value={params.get('age') ?? ''} onChange={(e) => poser('age', e.target.value)}><option value="">Toutes les dates</option><option value="7">Moins d'une semaine</option><option value="30">Moins d'un mois</option><option value="90">Moins de 3 mois</option></select>
        <select aria-label="Contrat" value={params.get('contrat') ?? ''} onChange={(e) => poser('contrat', e.target.value)}><option value="">Tous les contrats</option>{regl?.contrats.map((c) => <option key={c}>{c}</option>)}</select>
        <select aria-label="Expérience demandée" value={params.get('exp') ?? ''} onChange={(e) => poser('exp', e.target.value)}><option value="">Toute expérience</option><option value="1">1 an ou moins</option><option value="2">2 ans ou moins</option><option value="3">3 ans ou moins</option></select>
        <select aria-label="Télétravail" value={params.get('teletravail') ?? ''} onChange={(e) => poser('teletravail', e.target.value)}><option value="">Avec ou sans télétravail</option><option value="hybride">Télétravail partiel</option><option value="total">Télétravail total</option></select>
        {COCHES.map(([cle, nom]) => <label key={cle} className="case petit"><input type="checkbox" checked={params.get(cle) === '1'} onChange={(e) => poser(cle, e.target.checked ? '1' : '')} />{nom}</label>)}
        {secondaires > 0 && <Bouton petit variante="discret" onClick={() => setParams((p) => { SECONDAIRES.forEach((k) => p.delete(k)); return p }, { replace: true })}>Effacer</Bouton>}
      </div>}
      <div className={`double ${affichee ? 'lit' : ''}`}>
        <div className="liste" style={{ opacity: liste.isPlaceholderData ? 0.6 : 1 }}>
          {etat === 'favorites' && <Dossiers />}
          {liste.error ? <Probleme erreur={liste.error} /> : !liste.data ? <Chargement /> : offres.length ? (
            <>
              {offres.map((o) => <LigneOffre key={o.id} o={o} choisie={o.id === affichee} recherche={recherche} />)}
              {liste.hasNextPage && <div style={{ padding: 16, textAlign: 'center' }}><Bouton occupe={liste.isFetchingNextPage} onClick={() => liste.fetchNextPage()}>Afficher les suivantes</Bouton></div>}
            </>
          ) : (
            <Vide icone={SearchX} titre="Aucune offre" action={actifs || etat !== 'actives' ? <Bouton onClick={() => { setTexte(''); setParams({}, { replace: true }) }}>Effacer les filtres</Bouton> : filtres.criteres ? <Bouton onClick={() => poser('tout', '1')}>Voir toutes les offres data</Bouton> : undefined}>
              {collecte?.en_cours ? 'La collecte est en cours, les offres arrivent.' : 'Rien ne correspond à ces filtres.'}
            </Vide>
          )}
        </div>
        <div className="lecture" key={affichee ?? 0}>
          {affichee ? <Detail id={affichee} recherche={recherche} voisine={(offres[rang + 1] ?? offres[rang - 1])?.id} /> : <Vide icone={Search} titre="Choisis une offre">Tu verras son score expliqué, les compétences qu'elle demande et de quoi postuler.{collecte?.passages[0] && ` Dernière collecte : ${jour(collecte.passages[0].fin)}, ${pluriel(collecte.passages[0].lues, 'annonce lue', 'annonces lues')}.`}<span className="au-clavier">Au clavier : <kbd>J</kbd> et <kbd>K</kbd> pour passer d'une offre à l'autre, <kbd>F</kbd> favorite, <kbd>M</kbd> masquer, <kbd>A</kbd> ouvrir l'annonce.</span></Vide>}
        </div>
      </div>
      {ajout && <Importer fermer={() => setAjout(false)} />}
    </div>
  )
}
