import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Check, Download, ExternalLink, ImagePlus, Link2, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { pluriel } from '../outils'
import type { FicheProjet, PortfolioLu, Profil, ReglagesPortfolio, ReponseProfil, TextesLinkedIn } from '../types'
import { Bandeau, Bouton, Carte, Champ, Chargement, Copier, Interrupteur, Probleme, Segments, useAction, useSauvegarde } from './base'

const LANGUES = [{ cle: 'fr' as const, nom: 'Français' }, { cle: 'en' as const, nom: 'Anglais' }]

// ---------------------------------------------------------------- LinkedIn

/** Texte à retoucher puis à copier, avec la limite du site. */
function ACopier({ libelle, aide, texte, max, lignes = 2 }: { libelle: string; aide?: string; texte: string; max: number; lignes?: number }) {
  const [v, setV] = useState(texte)
  const trop = v.length > max
  return (
    <div className="champ">
      <div className="rang fixe"><span className="etire fort">{libelle}</span><span className="chiffres petit" style={{ color: trop ? 'var(--rouge)' : 'var(--doux)' }}>{v.length} sur {max}</span><Copier texte={v} /></div>
      <textarea aria-label={libelle} rows={lignes} style={{ minHeight: 0 }} value={v} onChange={(e) => setV(e.target.value)} />
      {trop ? <small style={{ color: 'var(--rouge)' }}>Trop long de {pluriel(v.length - max, 'caractère', 'caractères')} : LinkedIn le refusera.</small> : aide && <small>{aide}</small>}
    </div>
  )
}

export function LinkedIn() {
  const [langue, setLangue] = useState<'fr' | 'en'>('fr')
  const [email, setEmail] = useState(false)
  const { occupe, lancer } = useAction()
  const { data: d, error } = useQuery({ queryKey: ['linkedin', langue, email], queryFn: () => api<TextesLinkedIn>(`/vitrine/linkedin?langue=${langue}&email=${email}`) })
  if (error) return <Probleme erreur={error} />
  if (!d) return <Chargement />
  const cle = `${langue}-${email}`
  return (
    <>
      <Carte titre="Tes textes pour LinkedIn" action={<Segments nom="Langue" valeur={langue} options={LANGUES} changer={setLangue} />}>
        <p className="doux">Ils viennent de ton profil Tremplin, sans rien ajouter. Retouche-les ici avant de les copier. Pour changer aussi tes CV, corrige plutôt ton profil.</p>
        <div className="rang" style={{ marginTop: 14 }}>
          {d.profil ? <a className="bouton plein" href={d.profil} target="_blank" rel="noreferrer"><ExternalLink aria-hidden />Ouvrir mon LinkedIn</a> : <Link className="bouton" to="/profil?section=identite">Ajouter l'adresse de mon LinkedIn</Link>}
          <Bouton icone={Check} occupe={occupe === 'fait'} onClick={() => lancer('fait', async () => { await api('/plan/taches/linkedin', { methode: 'PUT', corps: { etat: 'fait' } }); rafraichir('plan', 'tableau') }, 'Noté dans ton plan.')}>C'est à jour</Bouton>
        </div>
      </Carte>

      <Carte key={`t-${cle}`} titre="Titre">
        <div className="formulaire">
          {d.titres.map((t, i) => <ACopier key={t} libelle={i ? 'Autre version, avec ton poste actuel' : 'Version avec tes outils'} texte={t} max={d.limites.titre} aide={i ? undefined : "C'est ce que les recruteurs lisent dans les résultats de recherche, et ce sur quoi ils filtrent."} />)}
        </div>
      </Carte>

      <Carte key={`i-${cle}`} titre="Infos">
        <div className="formulaire">
          <ACopier libelle="Résumé" lignes={20} texte={d.infos} max={d.limites.infos} aide="Seules les deux ou trois premières lignes se voient sans cliquer : garde l'essentiel au début." />
          {d.email && <Interrupteur actif={email} changer={setEmail} libelle="Ajouter mon e-mail à la fin" aide="Il sera visible de tous les membres de LinkedIn." />}
        </div>
      </Carte>

      {d.experiences.length > 0 && <Carte key={`e-${cle}`} titre="Expériences">
        <div className="formulaire">{d.experiences.map((e) => (
          <ACopier key={e.id} libelle={`${e.poste}, ${e.entreprise} (${e.periode})`} lignes={Math.min(10, 3 + e.texte.split('\n').length)} texte={e.texte} max={d.limites.experience} aide={e.competences.length ? `Compétences à associer à ce poste : ${e.competences.join(', ')}.` : undefined} />
        ))}</div>
      </Carte>}

      {d.projets.length > 0 && <Carte key={`p-${cle}`} titre="Projets">
        <p className="doux petit" style={{ marginBottom: 14 }}>Dans LinkedIn : « Ajouter une section », puis « Projets ». Deux ou trois suffisent.</p>
        <div className="formulaire">{d.projets.map((x) => <ACopier key={x.id} libelle={x.nom} lignes={4} texte={x.texte} max={d.limites.experience} aide={x.lien ? `Lien à ajouter : ${x.lien}` : undefined} />)}</div>
      </Carte>}

      <Carte titre="Compétences" action={<Copier texte={d.competences.join('\n')} />}>
        <p className="doux petit" style={{ marginBottom: 10 }}>Dans cet ordre : d'abord ce que tu fais en entreprise, puis ce que les offres de tes critères demandent le plus. Mets les cinq premières en avant.</p>
        <ol className="rang serre" style={{ listStyle: 'none', padding: 0, margin: 0 }}>{d.competences.map((c, i) => <li key={c} className={`pastille ${i < 5 ? 'bleu' : 'neutre'}`}>{c}</li>)}</ol>
        {d.notions.length > 0 && <p className="doux petit" style={{ marginTop: 12 }}>Laissées de côté : {d.notions.join(', ')}. Ce sont des notions, et LinkedIn n'affiche pas le niveau.</p>}
      </Carte>

      <Carte titre="Le reste du profil">
        <ul className="puces">
          <li><span className="fort">Photo.</span> Visage net, fond simple.</li>
          <li><span className="fort">Adresse du profil.</span> Raccourcis-la en prénom-nom : elle va aussi sur ton CV.</li>
          <li><span className="fort">À l'écoute d'opportunités.</span> Indique {d.metiers.length ? d.metiers.join(', ') : 'tes métiers'} et choisis « recruteurs uniquement ». LinkedIn essaie de le cacher à ton employeur, sans le garantir.</li>
          <li><span className="fort">Sélection.</span> Épingle ton portfolio et un projet avec une image.</li>
          <li><span className="fort">Recommandation.</span> Demande-la à la personne qui t'encadre en entreprise, sur un projet précis.</li>
        </ul>
      </Carte>
    </>
  )
}

// --------------------------------------------------------------- Portfolio

/** Texte enregistré tout seul. */
function useAuto(valeur: string, garder: (v: string) => void) {
  const [v, setV] = useState(valeur)
  const { noter, partir } = useSauvegarde(garder)
  return { value: v, onBlur: partir, onChange: (e: { target: { value: string } }) => { setV(e.target.value); noter(e.target.value) } }
}

function Fiche({ f, projet, rang, nb, poser, retirer, deplacer, image, version }: {
  f: FicheProjet; projet: PortfolioLu['projets'][number]; rang: number; nb: number; poser: (x: Partial<FicheProjet>) => void; retirer: () => void; deplacer: (pas: number) => void
  image: (fichier: File | null) => Promise<unknown>; version: number
}) {
  const [ouvert, setOuvert] = useState(false)
  const question = useAuto(f.question, (v) => poser({ question: v })), resultat = useAuto(f.resultat, (v) => poser({ resultat: v })), legende = useAuto(f.legende, (v) => poser({ legende: v }))
  const manque = [!projet.image && 'image', !f.question && 'question'].filter(Boolean).join(' et ')
  return (
    <div className="tache" style={{ display: 'block' }}>
      <div className="rang fixe">
        <input type="checkbox" checked aria-label={`Montrer ${projet.nom}`} onChange={retirer} />
        <button type="button" className="etire lien-ligne" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}><span className="fort">{projet.nom}</span><span className="doux petit" style={{ display: 'block' }}>{manque ? `Il manque : ${manque}` : 'Complet'}</span></button>
        <Bouton petit variante="discret" icone={ArrowUp} nom={`Monter ${projet.nom}`} disabled={!rang} onClick={() => deplacer(-1)} />
        <Bouton petit variante="discret" icone={ArrowDown} nom={`Descendre ${projet.nom}`} disabled={rang === nb - 1} onClick={() => deplacer(1)} />
        <Bouton petit onClick={() => setOuvert(!ouvert)}>{ouvert ? 'Fermer' : manque ? 'Compléter' : 'Modifier'}</Bouton>
      </div>
      {ouvert && <div className="formulaire" style={{ padding: '14px 0 6px 28px' }}>
        <Champ libelle="La question" aide="Celle à laquelle le projet répond, comme tu la dirais à quelqu'un qui n'est pas du métier."><textarea rows={2} style={{ minHeight: 0 }} maxLength={600} {...question} /></Champ>
        <Champ libelle="Le résultat" aide="Ce que tu as trouvé ou rendu possible. Un chiffre si tu en as un vrai."><textarea rows={2} style={{ minHeight: 0 }} maxLength={600} {...resultat} /></Champ>
        <div className="champ"><span>Image</span>
          {projet.image && <img src={`/api/vitrine/portfolio/images/${f.id}.webp?v=${version}`} alt={f.legende || `Image de ${projet.nom}`} style={{ maxWidth: 320, width: '100%', borderRadius: 'var(--r-petit)', border: '1px solid var(--bord)' }} />}
          <div className="rang serre">
            <label className="bouton s"><ImagePlus aria-hidden />{projet.image ? 'Changer' : 'Choisir une image'}<input type="file" className="invisible" accept="image/png,image/jpeg,image/webp" onChange={(e) => { const x = e.target.files?.[0]; if (x) void image(x); e.target.value = '' }} /></label>
            {projet.image && <Bouton petit icone={Trash2} onClick={() => image(null)}>Retirer</Bouton>}
          </div>
          <small>PNG, JPEG ou WebP. Jamais la capture d'un rapport client : refais-le avec des données publiques ou inventées.</small>
        </div>
        {projet.image && <Champ libelle="Légende"><input maxLength={200} {...legende} /></Champ>}
        {!projet.lien && <p className="petit doux">Pas de lien vers le code. <Link to="/profil?section=projets">Ajoute-le dans Projets</Link>, s'il est public.</p>}
      </div>}
    </div>
  )
}

function Intro({ valeur, modele, garder }: { valeur: string; modele: string; garder: (v: string) => void }) {
  return <textarea rows={4} maxLength={900} placeholder={modele} {...useAuto(valeur, garder)} />
}

/** La page à sa largeur d'ordinateur, réduite à la place disponible. */
function Apercu({ src }: { src: string }) {
  const cadre = useRef<HTMLDivElement>(null)
  const [large, setLarge] = useState(0)
  useEffect(() => { const o = new ResizeObserver(([e]) => setLarge(e.contentRect.width)); if (cadre.current) o.observe(cadre.current); return () => o.disconnect() }, [])
  const echelle = Math.min(1, large / 1160)
  return (
    <div ref={cadre} style={{ height: 560, overflow: 'hidden', border: '1px solid var(--bord)', borderRadius: 'var(--r-petit)', background: 'var(--surface)' }}>
      {large > 0 && <iframe title="Aperçu du portfolio" src={src} sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox" style={{ display: 'block', border: 0, width: large / echelle, height: 560 / echelle, transform: `scale(${echelle})`, transformOrigin: '0 0' }} />}
    </div>
  )
}

export function Portfolio({ profil, recu }: { profil: Profil; recu: (r: ReponseProfil) => void }) {
  const { data: d, error } = useQuery({ queryKey: ['portfolio'], queryFn: () => api<PortfolioLu>('/vitrine/portfolio') })
  const [version, setVersion] = useState(() => Date.now())
  const envois = useRef(0), file = useRef<Promise<unknown>>(Promise.resolve())
  const { occupe, lancer } = useAction()
  /** Part toujours du dernier état connu : deux champs modifiés coup sur coup ne s'effacent pas l'un l'autre. */
  const poser = (x: (r: ReglagesPortfolio) => Partial<ReglagesPortfolio>) => {
    const avant = cache.getQueryData<PortfolioLu>(['portfolio'])
    if (!avant) return
    const suite = { ...avant.reglages, ...x(avant.reglages) }, rang = ++envois.current
    cache.setQueryData<PortfolioLu>(['portfolio'], { ...avant, reglages: suite })
    // Un envoi à la fois, et seulement le plus récent : sinon le serveur pourrait finir par le plus ancien.
    file.current = file.current.then(() => lancer('regler', async () => {
      if (rang !== envois.current) return
      const recus = await api<PortfolioLu>('/vitrine/portfolio', { methode: 'PUT', corps: suite })
      if (rang !== envois.current) return
      cache.setQueryData(['portfolio'], recus)
      setVersion(Date.now())
    }))
  }
  if (error) return <Probleme erreur={error} />
  if (!d) return <Chargement />
  const r = d.reglages
  const fiches = (x: (f: FicheProjet[]) => FicheProjet[]) => poser((y) => ({ fiches: x(y.fiches) }))
  const image = (id: string) => (fichier: File | null) => lancer('image', async () => {
    await api(`/vitrine/portfolio/images/${id}`, fichier ? { methode: 'PUT', fichier } : { methode: 'DELETE' })
    await cache.invalidateQueries({ queryKey: ['portfolio'] })
    setVersion(Date.now())
  }, fichier ? 'Image ajoutée.' : 'Image retirée.')
  const montres = r.fiches.map((f) => ({ f, projet: d.projets.find((x) => x.id === f.id) })).filter((x): x is { f: FicheProjet; projet: PortfolioLu['projets'][number] } => !!x.projet)
  const autres = d.projets.filter((x) => !r.fiches.some((f) => f.id === x.id))
  const adresse = d.depot && `https://${d.depot}`
  const page = '/api/vitrine/portfolio/page'
  return (
    <>
      <Carte titre="Ton portfolio" action={<a className="bouton s" href={page} target="_blank" rel="noreferrer"><ExternalLink aria-hidden />Ouvrir en grand</a>}>
        <p className="doux" style={{ marginBottom: 14 }}>Une page web faite avec ton profil, à mettre en ligne toi-même. Elle montre ton nom, ton parcours et tes projets, jamais ton téléphone ni ta ville.</p>
        <Apercu src={`${page}?v=${version}`} />
        {d.conseils.length > 0 && <ul className="puces petit" style={{ marginTop: 14 }}>{d.conseils.map((c) => <li key={c}>{c}</li>)}</ul>}
      </Carte>

      <Carte titre="Projets montrés" action={<span className="doux petit">{pluriel(montres.length, 'projet', 'projets')}</span>}>
        <div>{montres.map(({ f, projet }, i) => (
          <Fiche key={f.id} f={f} projet={projet} rang={i} nb={montres.length} version={version} image={image(f.id)}
            poser={(x) => fiches((v) => v.map((y) => (y.id === f.id ? { ...y, ...x } : y)))} retirer={() => fiches((v) => v.filter((y) => y.id !== f.id))}
            deplacer={(pas) => fiches((v) => { const w = [...v], k = w.findIndex((y) => y.id === f.id); [w[k], w[k + pas]] = [w[k + pas], w[k]]; return w })} />
        ))}</div>
        {autres.length > 0 && <details className="repli" style={{ marginTop: 10 }}><summary>{pluriel(autres.length, 'autre projet', 'autres projets')}</summary>
          {autres.map((x) => <label key={x.id} className="tache" style={{ cursor: 'pointer' }}><input type="checkbox" checked={false} onChange={() => fiches((v) => [...v, { id: x.id, question: '', resultat: '', legende: '' }])} /><span className="etire">{x.nom}<span className="doux petit" style={{ display: 'block' }}>{x.outils}</span></span></label>)}
        </details>}
      </Carte>

      <Carte titre="Présentation">
        <div className="formulaire">
          <Champ libelle="Texte d'introduction" aide="Vide : la page reprend l'accroche de ton métier visé."><Intro key={r.langue} valeur={r.intro} modele={d.intro_profil} garder={(v) => poser(() => ({ intro: v }))} /></Champ>
          <div className="rang" style={{ gap: 28 }}>
            <div className="champ"><span>Langue</span><Segments nom="Langue de la page" valeur={r.langue} options={LANGUES} changer={(langue) => poser(() => ({ langue }))} /></div>
            <div className="champ"><span>Couleur</span><div className="rang serre" role="radiogroup" aria-label="Couleur">{Object.entries(d.couleurs).map(([k, c]) => <button key={k} type="button" role="radio" aria-checked={k === r.couleur} aria-label={k} title={k} onClick={() => poser(() => ({ couleur: k }))} style={{ width: 30, height: 30, borderRadius: '50%', background: c, border: '3px solid var(--surface)', outline: k === r.couleur ? '2px solid var(--texte)' : '1px solid var(--bord-fort)', cursor: 'pointer' }} />)}</div></div>
          </div>
          {d.email && <Interrupteur actif={r.email} changer={(email) => poser(() => ({ email }))} libelle="Montrer mon e-mail" aide="Pratique pour te joindre, mais les robots le liront aussi." />}
        </div>
      </Carte>

      <Carte titre="La mettre en ligne">
        <p className="doux" style={{ marginBottom: 12 }}>GitHub l'héberge sans frais. Tremplin ne publie rien à ta place : la page devient publique quand tu suis ces étapes.</p>
        <ol className="puces" style={{ listStyle: 'decimal', display: 'grid', gap: 10, margin: '0 0 16px' }}>
          <li>Télécharge la page et ouvre le fichier ZIP. <a className="bouton s" href="/api/vitrine/portfolio/site.zip" download><Download aria-hidden />Télécharger</a></li>
          <li><a href="https://github.com/new" target="_blank" rel="noreferrer">Crée un dépôt public</a> qui s'appelle {d.depot ? <><span className="fort">{d.depot}</span> <Copier texte={d.depot} /></> : <span className="fort">ton-pseudo.github.io</span>}</li>
          <li>Dans ce dépôt, clique sur « Add file » puis « Upload files ». Dépose le contenu du ZIP, puis « Commit changes ».</li>
          <li>Dans « Settings » puis « Pages », vérifie que la source est « Deploy from a branch ». La page apparaît en dix minutes au plus.</li>
          <li>{d.site ? <>Ton profil contient déjà l'adresse <a href={d.site} target="_blank" rel="noreferrer">{d.site.replace('https://', '')}</a>, reprise sur tes CV.</> : adresse
            ? <>Quand elle s'affiche, ajoute son adresse à ton profil : elle ira sur tes CV. <Bouton petit icone={Link2} occupe={occupe === 'site'} onClick={() => lancer('site', async () => { recu(await api<ReponseProfil>('/profil', { methode: 'PUT', corps: { ...profil, identite: { ...profil.identite, site: d.depot } } })); rafraichir('portfolio') }, 'Adresse ajoutée à ton profil.')}>Ajouter l'adresse</Bouton></>
            : <>Quand elle s'affiche, ajoute son adresse dans <Link to="/profil?section=identite">Identité</Link> : elle ira sur tes CV.</>}</li>
        </ol>
        <Bandeau>Après un changement, télécharge de nouveau la page et remplace les fichiers dans le dépôt.</Bandeau>
      </Carte>
    </>
  )
}
