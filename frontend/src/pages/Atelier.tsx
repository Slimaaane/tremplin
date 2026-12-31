import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowLeft, ArrowUp, Check, CircleAlert, CodeXml, Download, FileText, Languages, LayoutTemplate, ListChecks, PenLine, Plus, Save, Search, Send, Sparkles, Trash2, Wand2, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, cache, ErreurApi, rafraichir, requete, useGabarits } from '../api'
import { Bandeau, Bouton, Carte, Champ, Chargement, Entete, Interrupteur, Modale, Onglets, Pastille, Probleme, Score, Segments, useAction, useMessage, useRetard, Vide } from '../composants/base'
import { useReglages } from '../composants/Courrier'
import { ilya, pluriel } from '../outils'
import type { CandidatureComplete, ContenuCV, ContenuLettre, DocumentComplet, DocumentResume, ListeOffres, OffreComplete, ReponseProfil } from '../types'

const COULEURS = [['#1F3A5F', 'Bleu nuit'], ['#0F5C5C', 'Vert canard'], ['#7A1F3D', 'Bordeaux'], ['#3D3A8C', 'Indigo'], ['#2B2B2B', 'Noir']] as const

function Couleur({ valeur, changer }: { valeur: string; changer: (v: string) => void }) {
  return (
    <div className="rang serre" role="group" aria-label="Couleur">
      {COULEURS.map(([c, nom]) => <button key={c} type="button" className="teinte" aria-label={nom} title={nom} aria-pressed={c.toLowerCase() === valeur.toLowerCase()} style={{ background: c }} onClick={() => changer(c)} />)}
      <input type="color" aria-label="Autre couleur" value={valeur} onChange={(e) => changer(e.target.value)} />
    </div>
  )
}

// ---------------------------------------------------------------- création

function ChoixOffre({ choisie, choisir }: { choisie: number | null; choisir: (id: number | null) => void }) {
  const [q, setQ] = useState('')
  const recherche = useRetard(q)
  const { data: o } = useQuery({ queryKey: ['offre', choisie], queryFn: () => api<OffreComplete>(`/offres/${choisie}`), enabled: !!choisie })
  const { data } = useQuery({ queryKey: ['offres', 'choix', recherche], queryFn: () => api<ListeOffres>('/offres' + requete({ q: recherche, criteres: !recherche, par_page: 12 })), enabled: !choisie })
  if (choisie) return <div className="carte" style={{ padding: '10px 12px', display: 'flex', gap: 12, alignItems: 'center' }}>{o ? <><Score valeur={o.score} taille="s" /><span className="etire"><span className="fort coupe" style={{ display: 'block' }}>{o.titre}</span><span className="doux petit">{o.entreprise}</span></span></> : <span className="etire doux">Chargement</span>}<Bouton petit variante="discret" icone={X} nom="Choisir une autre offre" onClick={() => choisir(null)} /></div>
  return (
    <div className="pile s">
      <div className="recherche" style={{ position: 'relative' }}><Search aria-hidden /><input type="search" aria-label="Chercher une offre" placeholder="Chercher une offre" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <div style={{ maxHeight: 250, overflowY: 'auto', border: '1px solid var(--bord)', borderRadius: 8 }}>
        {data?.offres.map((x) => <button key={x.id} type="button" className="ligne-offre choix" onClick={() => choisir(x.id)}><Score valeur={x.score} taille="s" /><span className="etire"><span className="coupe fort" style={{ display: 'block' }}>{x.titre}</span><span className="doux petit">{x.entreprise}</span></span></button>)}
        {data && !data.offres.length && <p className="doux petit" style={{ padding: 14 }}>Aucune offre trouvée.</p>}
      </div>
    </div>
  )
}

function Creation({ depart, fermer }: { depart: number | null; fermer: () => void }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const { data: g } = useGabarits()
  const { data: r } = useReglages()
  const { data: p } = useQuery({ queryKey: ['profil'], queryFn: () => api<ReponseProfil>('/profil') })
  const [type, setType] = useState<'cv' | 'lettre'>('cv')
  const [base, setBase] = useState(false)
  const [offre, setOffre] = useState<number | null>(depart)
  const [o, setO] = useState({ gabarit: '', couleur: '', langue: '', ordre: 'competences', disponibilite: true, ia: false, projets: {} as Record<string, 'impose' | 'exclu' | ''> })
  const projets = p?.profil.projets.filter((x) => x.actif) ?? []
  const suivre = !base && r?.reglages.cv.langue === 'offre'
  const creer = () => lancer('creer', async () => {
    const { projets: choix, ...reste } = o
    const d = await api<DocumentComplet>(`/documents/${type}`, { corps: { ...reste, gabarit: o.gabarit || null, couleur: o.couleur || null, langue: o.langue || null, offre_id: base ? null : offre, projets_imposes: Object.keys(choix).filter((k) => choix[k] === 'impose'), projets_exclus: Object.keys(choix).filter((k) => choix[k] === 'exclu') } })
    rafraichir('documents', 'offre', 'candidatures', 'candidature')
    aller(`/cv/${d.id}`)
  })
  return (
    <Modale titre="Nouveau document" fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" icone={Wand2} occupe={!!occupe} disabled={!base && !offre} onClick={creer}>{occupe ? (o.ia ? 'Reformulation en cours, jusqu’à deux minutes' : 'Mise en page…') : type === 'cv' ? 'Créer le CV' : 'Créer la lettre'}</Bouton></>}>
      <div className="formulaire">
        <div className="rang"><Segments nom="Type" valeur={type} changer={setType} options={[{ cle: 'cv', nom: 'CV' }, { cle: 'lettre', nom: 'Lettre' }]} /><Segments nom="Pour" valeur={base ? 'base' : 'offre'} changer={(v) => setBase(v === 'base')} options={[{ cle: 'offre', nom: 'Pour une offre' }, { cle: 'base', nom: type === 'cv' ? 'CV de base' : 'Lettre type' }]} /></div>
        {!base && <ChoixOffre choisie={offre} choisir={setOffre} />}
        <div className="colonnes">
          <Champ libelle="Modèle"><select value={o.gabarit || r?.reglages.cv.gabarit} onChange={(e) => setO({ ...o, gabarit: e.target.value })}>{g?.gabarits.map((x) => <option key={x.cle} value={x.cle}>{x.nom.split(',')[0]}</option>)}</select></Champ>
          <Champ libelle="Langue"><select value={o.langue} onChange={(e) => setO({ ...o, langue: e.target.value })}>{suivre && <option value="">Celle de l'annonce</option>}<option value={suivre ? 'fr' : ''}>Français</option><option value="en">Anglais</option></select></Champ>
        </div>
        <div className="champ"><span>Couleur</span><Couleur valeur={o.couleur || r?.reglages.cv.couleur || '#1F3A5F'} changer={(couleur) => setO({ ...o, couleur })} /></div>
        {type === 'cv' && <details className="repli"><summary>Plus d'options</summary>
          <div className="formulaire" style={{ padding: '6px 0 4px' }}>
            <Champ libelle="Après l'accroche"><select value={o.ordre} onChange={(e) => setO({ ...o, ordre: e.target.value })}><option value="competences">Compétences, puis expérience</option><option value="experience">Expérience, puis compétences</option></select></Champ>
            <div className="champ"><span>Projets</span><small>Par défaut, ceux qui collent le mieux à l'offre.</small>{projets.map((x) => <label key={x.id} className="rang fixe petit"><span className="etire coupe">{x.nom.fr}</span><select style={{ width: 128, minHeight: 30, padding: '2px 26px 2px 9px' }} value={o.projets[x.id] ?? ''} onChange={(e) => setO({ ...o, projets: { ...o.projets, [x.id]: e.target.value as '' } })}><option value="">Au choix</option><option value="impose">Toujours</option><option value="exclu">Jamais</option></select></label>)}</div>
            <Interrupteur actif={o.disponibilite} changer={(disponibilite) => setO({ ...o, disponibilite })} libelle="Afficher ma disponibilité" aide={p?.profil.reponses.find((x) => x.id === 'disponibilite')?.reponse || 'Pas encore renseignée dans Mon profil, Réponses types.'} />
          </div></details>}
        {r?.ia.actif && !base && <Interrupteur actif={o.ia} changer={(ia) => setO({ ...o, ia })} libelle="Reformuler avec l'IA" aide="Une à deux minutes. Toute compétence absente de ton profil est refusée." />}
      </div>
    </Modale>
  )
}

// ----------------------------------------------------------------- éditeur

function Lignes({ valeurs, changer, nom }: { valeurs: string[]; changer: (v: string[]) => void; nom: string }) {
  const deplacer = (i: number, pas: number) => { const v = [...valeurs]; [v[i], v[i + pas]] = [v[i + pas], v[i]]; changer(v) }
  return (
    <div className="pile s">
      {valeurs.map((v, i) => (
        <div key={i} className="rang fixe haut" style={{ gap: 4 }}>
          <textarea aria-label={`${nom}, ligne ${i + 1}`} rows={Math.min(5, Math.max(2, Math.ceil(v.length / 52)))} style={{ minHeight: 0, padding: '6px 9px' }} value={v} onChange={(e) => changer(valeurs.map((x, j) => (j === i ? e.target.value : x)))} />
          <div style={{ display: 'grid' }}><Bouton petit variante="discret" icone={ArrowUp} nom="Monter" disabled={!i} onClick={() => deplacer(i, -1)} /><Bouton petit variante="discret" icone={ArrowDown} nom="Descendre" disabled={i === valeurs.length - 1} onClick={() => deplacer(i, 1)} /></div>
          <Bouton petit variante="discret" icone={X} nom="Retirer cette ligne" onClick={() => changer(valeurs.filter((_, j) => j !== i))} />
        </div>
      ))}
      <div><Bouton petit variante="discret" icone={Plus} onClick={() => changer([...valeurs, ''])}>Ajouter une ligne</Bouton></div>
    </div>
  )
}

function EditeurCV({ c, changer }: { c: ContenuCV; changer: (c: ContenuCV) => void }) {
  const entrees = (cle: 'experiences' | 'projets', nom: string) => c[cle].map((e, i) => {
    const poser = (x: Partial<typeof e>) => changer({ ...c, [cle]: c[cle].map((y, j) => (j === i ? { ...y, ...x } : y)) })
    return (
      <details key={e.id} className="repli" open={cle === 'experiences' && i === 0}><summary><span className="etire coupe">{e.titre}</span></summary>
        <div className="formulaire" style={{ paddingBottom: 14 }}>
          <div className="colonnes"><Champ libelle="Titre"><input value={e.titre} onChange={(x) => poser({ titre: x.target.value })} /></Champ><Champ libelle={cle === 'projets' ? 'Outils et contexte' : 'Entreprise et lieu'}><input value={e.sous_titre} onChange={(x) => poser({ sous_titre: x.target.value })} /></Champ></div>
          <Lignes nom={e.titre} valeurs={e.points.map((p) => p.texte)} changer={(v) => poser({ points: v.map((texte, j) => ({ id: e.points[j]?.id ?? `m${j}`, texte })) })} />
          <div className="rang"><Bouton petit icone={ArrowUp} disabled={!i} onClick={() => { const l = [...c[cle]]; [l[i - 1], l[i]] = [l[i], l[i - 1]]; changer({ ...c, [cle]: l }) }}>Monter</Bouton><Bouton petit variante="danger" icone={Trash2} onClick={() => changer({ ...c, [cle]: c[cle].filter((_, j) => j !== i) })}>Retirer du CV</Bouton><span className="invisible">{nom}</span></div>
        </div>
      </details>
    )
  })
  return (
    <div className="pile" style={{ gap: 16 }}>
      <Champ libelle="Titre"><input value={c.titre} onChange={(e) => changer({ ...c, titre: e.target.value })} /></Champ>
      <Champ libelle="Accroche"><textarea rows={4} value={c.accroche} onChange={(e) => changer({ ...c, accroche: e.target.value })} /></Champ>
      <div><h3>Compétences</h3><div className="pile s" style={{ marginTop: 8 }}>{c.competences.map((l, i) => <Champ key={i} libelle={l.libelle}><textarea rows={2} style={{ minHeight: 0 }} value={l.elements.join(', ')} onChange={(e) => changer({ ...c, competences: c.competences.map((x, j) => (j === i ? { ...x, elements: e.target.value.split(/,\s*/) } : x)) })} /></Champ>)}</div></div>
      <div><h3>Expérience</h3>{entrees('experiences', 'Expérience')}</div>
      <div><h3>Projets</h3>{entrees('projets', 'Projet')}</div>
    </div>
  )
}

function EditeurLettre({ c, changer }: { c: ContenuLettre; changer: (c: ContenuLettre) => void }) {
  return (
    <div className="pile" style={{ gap: 14 }}>
      <Champ libelle="Destinataire"><textarea rows={3} style={{ minHeight: 0 }} value={c.destinataire.join('\n')} onChange={(e) => changer({ ...c, destinataire: e.target.value.split('\n') })} /></Champ>
      <Champ libelle="Lieu et date"><input value={c.lieu_date} onChange={(e) => changer({ ...c, lieu_date: e.target.value })} /></Champ>
      <Champ libelle="Objet"><input value={c.objet} onChange={(e) => changer({ ...c, objet: e.target.value })} /></Champ>
      <Champ libelle="Salutation"><input value={c.salutation} onChange={(e) => changer({ ...c, salutation: e.target.value })} /></Champ>
      {c.blocs.map((b, i) => (
        <div key={i} className="champ"><span className="rang fixe">{b.liste ? 'Liste' : `Paragraphe ${i + 1}`}<Bouton petit variante="discret" icone={X} nom="Retirer ce bloc" className="pousse" onClick={() => changer({ ...c, blocs: c.blocs.filter((_, j) => j !== i) })} /></span>
          <textarea aria-label={`Bloc ${i + 1}`} rows={b.liste ? 5 : 4} value={b.liste ? b.liste.join('\n') : b.texte} onChange={(e) => changer({ ...c, blocs: c.blocs.map((x, j) => (j === i ? (b.liste ? { liste: e.target.value.split('\n') } : { texte: e.target.value }) : x)) })} /></div>
      ))}
      <div><Bouton petit icone={Plus} onClick={() => changer({ ...c, blocs: [...c.blocs, { texte: '' }] })}>Ajouter un paragraphe</Bouton></div>
      <Champ libelle="Formule de politesse"><textarea rows={2} style={{ minHeight: 0 }} value={c.politesse} onChange={(e) => changer({ ...c, politesse: e.target.value })} /></Champ>
    </div>
  )
}

function EditeurLatex({ source, changer, ligne }: { source: string; changer: (v: string) => void; ligne?: number }) {
  const numeros = useRef<HTMLPreElement>(null)
  const zone = useRef<HTMLTextAreaElement>(null)
  const nb = source.split('\n').length
  useEffect(() => {
    if (!ligne || !zone.current) return
    const debut = source.split('\n').slice(0, ligne - 1).join('\n').length + 1
    zone.current.focus(); zone.current.setSelectionRange(debut, debut + (source.split('\n')[ligne - 1]?.length ?? 0)); zone.current.scrollTop = (ligne - 6) * 19.4
  }, [ligne])
  return (
    <div className="editeur" style={{ height: 'max(420px, calc(100dvh - 350px))' }}>
      <pre ref={numeros} aria-hidden>{Array.from({ length: nb }, (_, i) => (i + 1 === ligne ? <b key={i}>{i + 1}{'\n'}</b> : `${i + 1}\n`))}</pre>
      <textarea ref={zone} aria-label="Source LaTeX" spellCheck={false} value={source} onChange={(e) => changer(e.target.value)} onScroll={(e) => { if (numeros.current) numeros.current.scrollTop = e.currentTarget.scrollTop }}
        onKeyDown={(e) => { if (e.key !== 'Tab' || e.shiftKey) return; e.preventDefault(); const t = e.currentTarget, p = t.selectionStart; changer(source.slice(0, p) + '  ' + source.slice(t.selectionEnd)); requestAnimationFrame(() => t.setSelectionRange(p + 2, p + 2)) }} />
    </div>
  )
}

function Analyse({ d, relire }: { d: DocumentComplet; relire: () => void }) {
  const a = d.analyse
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  if (d.type === 'lettre') return <p className="doux">{pluriel(a.mots, 'mot')}, {pluriel(a.pages, 'page')}. Vise une seule page et relis le nom de l'entreprise.</p>
  const maitriser = (nom: string) => lancer('comp', async () => { await api('/profil/competences', { corps: { nom, niveau: 2 } }); rafraichir('profil', 'offres', 'offre'); dire(`${nom} est dans ton profil. Refais le CV pour l'y faire entrer.`); relire() })
  return (
    <div className="pile l">
      {a.couverture != null && (
        <div><div className="rang fixe" style={{ alignItems: 'baseline' }}><b style={{ font: '650 2.2rem/1 var(--titre)', whiteSpace: 'nowrap' }}>{a.couverture} %</b><span className="doux">des mots-clés de l'annonce sont dans ton CV{a.atteignable != null && a.atteignable > a.couverture ? `, ${a.atteignable} % possibles avec ton profil` : ''}</span></div>
          <div style={{ height: 8, borderRadius: 5, background: 'var(--neutre-pale)', marginTop: 10, overflow: 'hidden' }}><div style={{ width: `${a.couverture}%`, height: '100%', background: 'var(--s1)', borderRadius: '0 4px 4px 0' }} /></div></div>
      )}
      {!!a.oubliees?.length && <div><h3>Dans ton profil, pas dans ce CV</h3><div className="rang serre" style={{ marginTop: 8 }}>{a.oubliees.map((m) => <span key={m.nom} className="etiquette">{m.forme || m.nom}</span>)}</div></div>}
      {!!a.absentes?.length && <div><h3>Demandé, absent de ton profil</h3><p className="doux petit" style={{ margin: '3px 0 8px' }}>Rien n'est ajouté sans toi. Clique si tu maîtrises.</p><div className="rang serre">{a.absentes.map((m) => <button key={m.nom} type="button" className="etiquette manque" disabled={!!occupe} onClick={() => maitriser(m.nom)}>{m.nom}{m.souhaite && ' (un plus)'}<Plus style={{ color: 'inherit' }} aria-hidden /></button>)}</div></div>}
      {!!a.couvertes?.length && <div><h3>Repris de l'annonce</h3><div className="rang serre" style={{ marginTop: 8 }}>{a.couvertes.map((m) => <span key={m.nom} className="etiquette"><Check aria-hidden />{m.forme || m.nom}</span>)}</div></div>}
      {!!a.controles?.length && <div><h3>Lecture par un logiciel de tri</h3><ul className="pile s" style={{ marginTop: 8 }}>{a.controles.map((c) => <li key={c.texte} className="rang fixe haut petit">{c.ok ? <Check size={16} style={{ flex: 'none', marginTop: 2, color: 'var(--vert)' }} aria-label="Bon" /> : <CircleAlert size={16} style={{ flex: 'none', marginTop: 2, color: 'var(--orange)' }} aria-label="À corriger" />}<span>{c.texte}{!c.ok && c.conseil && <span className="doux"> {c.conseil}</span>}</span></li>)}</ul></div>}
      {!!a.conseils?.length && <div><h3>Conseils de l'IA</h3><ul className="pile s puces" style={{ marginTop: 8 }}>{a.conseils.map((c) => <li key={c}>{c}</li>)}</ul></div>}
      {!!a.refus?.length && <Bandeau ton="orange">{pluriel(a.refus.length, 'reformulation écartée', 'reformulations écartées')} : {a.refus.flatMap((r) => r.raisons).slice(0, 4).join(', ')}. Ton texte d'origine a été gardé.</Bandeau>}
    </div>
  )
}

type Volet = 'contenu' | 'style' | 'analyse' | 'latex'
function Editeur({ id }: { id: number }) {
  const aller = useNavigate()
  const { occupe, lancer } = useAction()
  const dire = useMessage()
  const { data: g } = useGabarits()
  const { data: d, error } = useQuery({ queryKey: ['document', id], queryFn: () => api<DocumentComplet>(`/documents/${id}`) })
  const [volet, setVolet] = useState<Volet>('contenu')
  const [contenu, setContenu] = useState<DocumentComplet['contenu'] | null>(null)
  const [source, setSource] = useState<string | null>(null)
  const [erreur, setErreur] = useState<{ message: string; ligne?: number; journal?: string } | null>(null)
  const [supprimer, setSupprimer] = useState(false)
  const change = contenu !== null || source !== null
  useEffect(() => { if (!change) return; const f = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener('beforeunload', f); return () => removeEventListener('beforeunload', f) }, [change])
  const propre = useMemo(() => contenu && nettoyer(contenu), [contenu])
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!d) return <Chargement />
  const envoyer = (corps: object) => lancer('maj', async () => {
    try {
      const x = await api<DocumentComplet>(`/documents/${id}`, { methode: 'PATCH', corps })
      cache.setQueryData(['document', id], { ...x, offre: d.offre })
      setContenu(null); setSource(null); setErreur(null)
      rafraichir('documents', 'candidature')
    } catch (e) {
      if (e instanceof ErreurApi && e.details.ligne !== undefined || e instanceof ErreurApi && e.details.journal) setErreur({ message: e.message, ligne: (e.details.ligne as number) ?? undefined, journal: e.details.journal as string })
      else throw e
    }
  })
  const autre = d.langue === 'en' ? 'fr' as const : 'en' as const
  /** Dans une candidature, CV, lettre et messages changent ensemble ; sinon, ce document seul. */
  const passer = () => lancer('langue', async () => {
    let ident: number | null
    if (d.candidature_id) {
      const x = await api<CandidatureComplete>(`/candidatures/${d.candidature_id}/langue`, { corps: { langue: autre } })
      cache.setQueryData(['candidature', x.id], x)
      ident = d.type === 'cv' ? x.cv_id : x.lettre_id
    } else ident = (await api<DocumentComplet>(`/documents/${d.type}`, { corps: { offre_id: d.offre_id, gabarit: d.gabarit, couleur: d.couleur, langue: autre } })).id
    rafraichir('documents', 'candidatures')
    if (ident) aller(`/cv/${ident}`)
  })
  const enregistrer = () => envoyer(source !== null ? { latex: source } : { contenu: propre })
  const c = contenu ?? d.contenu
  return (
    <div className="page pleine">
      <header className="entete" style={{ marginBottom: 14 }}>
        <div className="texte"><Link to="/cv" className="rang serre petit" style={{ marginBottom: 5 }}><ArrowLeft size={15} />CV et lettres</Link>
          <h1 style={{ fontSize: '1.45rem' }}>{d.nom}</h1><div className="rang serre" style={{ marginTop: 6 }}><Pastille>{d.type === 'cv' ? 'CV' : 'Lettre'}{d.langue === 'en' && ' en anglais'}</Pastille><Pastille ton={d.pages > 1 ? 'orange' : 'neutre'}>{pluriel(d.pages, 'page')}</Pastille>{d.couverture != null && <Pastille ton={d.couverture >= 60 ? 'vert' : 'neutre'}>{d.couverture} % des mots-clés</Pastille>}{d.latex_manuel && <Pastille>LaTeX modifié à la main</Pastille>}{d.offre && <Link className="petit" to={`/offres/${d.offre.id}`}>Voir l'offre</Link>}</div></div>
        <div className="actions">
          {d.candidature_id && <Link className="bouton" to={`/candidatures/${d.candidature_id}`}><Send />Ma candidature</Link>}
          {(d.langue === 'en' || d.offre?.langue === 'en') && <Bouton icone={Languages} occupe={occupe === 'langue'} disabled={change} onClick={passer}>{autre === 'fr' ? 'Version française' : 'Version anglaise'}</Bouton>}
          <a className="bouton" href={`/api/documents/${id}/source.tex`} download><CodeXml />.tex</a><a className="bouton plein" href={`/api/documents/${id}/fichier.pdf?telecharger=true`} download><Download />PDF</a>
          <Bouton icone={Trash2} nom="Supprimer ce document" onClick={() => setSupprimer(true)} />
        </div>
      </header>
      <div className="atelier">
        <div className="panneau">
          <Onglets valeur={volet} changer={setVolet} options={[{ cle: 'contenu', nom: 'Contenu', icone: PenLine }, { cle: 'style', nom: 'Style', icone: LayoutTemplate }, { cle: 'analyse', nom: 'Analyse', icone: ListChecks }, { cle: 'latex', nom: 'LaTeX', icone: CodeXml }]} />
          <div style={{ marginTop: 18 }}>
            {erreur && <div style={{ marginBottom: 14 }}><Bandeau ton="rouge">{erreur.message}{erreur.ligne && volet !== 'latex' && ` (ligne ${erreur.ligne})`}{erreur.journal && <details className="repli"><summary>Détail</summary><pre className="mono" style={{ whiteSpace: 'pre-wrap', margin: 0, maxHeight: 160, overflow: 'auto' }}>{erreur.journal}</pre></details>}</Bandeau></div>}
            {volet === 'contenu' && <>{d.latex_manuel && <div style={{ marginBottom: 14 }}><Bandeau ton="orange">Tu as modifié le LaTeX à la main. Enregistrer depuis cet onglet remplace ces modifications.</Bandeau></div>}{d.type === 'cv' ? <EditeurCV c={c} changer={(x) => { setSource(null); setContenu({ ...c, ...x }) }} /> : <EditeurLettre c={c} changer={(x) => { setSource(null); setContenu({ ...c, ...x }) }} />}</>}
            {volet === 'style' && (
              <div className="formulaire">
                <Champ libelle="Nom dans Tremplin"><input defaultValue={d.nom} onBlur={(e) => e.target.value.trim() && e.target.value !== d.nom && envoyer({ nom: e.target.value })} /></Champ>
                <div className="champ"><span>Modèle</span><div className="pile s">{g?.gabarits.map((x) => <label key={x.cle} className="case"><input type="radio" name="gabarit" checked={d.gabarit === x.cle} disabled={!!occupe} onChange={() => envoyer({ gabarit: x.cle, ...(propre ? { contenu: propre } : {}) })} /><span>{x.nom}</span></label>)}</div></div>
                <div className="champ"><span>Couleur</span><Couleur valeur={d.couleur} changer={(couleur) => envoyer({ couleur, ...(propre ? { contenu: propre } : {}) })} /></div>
                <p className="doux petit" style={{ overflowWrap: 'anywhere' }}>Fichier : {d.fichier}</p>
              </div>
            )}
            {volet === 'analyse' && <Analyse d={d} relire={() => rafraichir('document')} />}
            {volet === 'latex' && <EditeurLatex source={source ?? d.latex} changer={(v) => { setContenu(null); setSource(v) }} ligne={erreur?.ligne} />}
          </div>
          {change && <div className="barre-enregistrer"><span className="etire">Modifications non enregistrées</span><Bouton variante="discret" petit onClick={() => { setContenu(null); setSource(null); setErreur(null) }}>Annuler</Bouton><Bouton variante="plein" petit icone={Save} occupe={occupe === 'maj'} onClick={enregistrer}>{source !== null ? 'Compiler' : 'Mettre à jour'}</Bouton></div>}
        </div>
        <div className="vue">{Array.from({ length: d.pages }, (_, i) => <a key={i} href={`/api/documents/${id}/fichier.pdf`} target="_blank" rel="noreferrer" style={{ width: '100%', maxWidth: 820 }} title="Ouvrir le PDF"><img className={`feuille ${occupe === 'maj' ? 'attente' : ''}`} src={`/api/documents/${id}/apercu.png?page=${i}&largeur=1400&v=${encodeURIComponent(d.maj_le)}`} alt={`Page ${i + 1} du ${d.type === 'cv' ? 'CV' : 'courrier'}`} /></a>)}</div>
      </div>
      {supprimer && <Modale titre="Supprimer ce document ?" fermer={() => setSupprimer(false)} pied={<><Bouton onClick={() => setSupprimer(false)}>Garder</Bouton><Bouton variante="danger" icone={Trash2} onClick={() => lancer('supp', async () => { await api(`/documents/${id}`, { methode: 'DELETE' }); rafraichir('documents', 'offre', 'candidature', 'candidatures'); dire('Document supprimé.'); aller('/cv') })}>Supprimer</Bouton></>}><p>Le PDF et sa source LaTeX seront effacés définitivement.</p></Modale>}
    </div>
  )
}

function nettoyer(c: DocumentComplet['contenu']): object {
  const x = structuredClone(c) as DocumentComplet['contenu']
  const plein = (t?: string) => !!t?.trim()
  if (x.competences) x.competences = x.competences.map((l) => ({ ...l, elements: l.elements.map((e) => e.trim()).filter(Boolean) })).filter((l) => l.elements.length)
  for (const cle of ['experiences', 'projets'] as const) if (x[cle]) x[cle] = x[cle].map((e) => ({ ...e, points: e.points.filter((p) => plein(p.texte)) }))
  if (x.destinataire) x.destinataire = x.destinataire.filter(plein)
  if (x.blocs) x.blocs = x.blocs.map((b) => (b.liste ? { liste: b.liste.filter(plein) } : b)).filter((b) => (b.liste ? b.liste.length : plein(b.texte)))
  return x
}

// ----------------------------------------------------------------- galerie

export default function Atelier() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const depart = Number(params.get('offre')) || null
  const [creer, setCreer] = useState(!!depart)
  const [filtre, setFiltre] = useState<'tous' | 'cv' | 'lettre'>('tous')
  const { data, error } = useQuery({ queryKey: ['documents'], queryFn: () => api<DocumentResume[]>('/documents'), enabled: !id })
  const { data: g } = useGabarits()
  useEffect(() => { if (depart) setCreer(true) }, [depart])
  if (id) return <Editeur key={id} id={Number(id)} />
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!data) return <Chargement />
  const docs = data.filter((d) => filtre === 'tous' || d.type === filtre)
  return (
    <div className="page">
      <Entete titre="CV et lettres" texte="Chaque document part de ton profil. Tremplin choisit, réordonne et met en page, sans rien inventer.">
        <Link className="bouton" to="/profil"><PenLine />Mon profil</Link><Bouton variante="plein" icone={Plus} onClick={() => setCreer(true)}>Nouveau document</Bouton>
      </Entete>
      {g && !g.moteur && <div style={{ marginBottom: 16 }}><Bandeau ton="rouge">Le moteur LaTeX est absent. Ferme Tremplin, puis rouvre-le avec <span className="mono">{g.lanceur}</span> : il l'installe tout seul.</Bandeau></div>}
      {data.length > 0 && <div className="filtres"><Segments nom="Type de document" valeur={filtre} changer={setFiltre} options={[{ cle: 'tous', nom: 'Tous', n: data.length }, { cle: 'cv', nom: 'CV', n: data.filter((d) => d.type === 'cv').length }, { cle: 'lettre', nom: 'Lettres', n: data.filter((d) => d.type === 'lettre').length }]} /></div>}
      {docs.length ? <div className="choix-doc">{docs.map((d, i) => (
        <Link key={d.id} to={`/cv/${d.id}`}><img className="vignette" loading={i < 12 ? 'eager' : 'lazy'} src={`/api/documents/${d.id}/apercu.png?largeur=420&v=${encodeURIComponent(d.maj_le)}`} alt="" /><span><span className="fort" style={{ display: 'block', lineHeight: 1.3 }}>{d.nom}</span><span className="doux petit">{d.type === 'cv' ? 'CV' : 'Lettre'}{d.couverture != null && `, ${d.couverture} % des mots-clés`}, {ilya(d.maj_le)}</span></span></Link>
      ))}</div> : <Carte><Vide icone={FileText} titre={data.length ? 'Rien dans ce filtre' : 'Commence par ton CV de base'} action={<Bouton variante="plein" icone={Sparkles} onClick={() => setCreer(true)}>Créer un document</Bouton>}>Ensuite, chaque offre pourra avoir sa version, avec les mots de l'annonce.</Vide></Carte>}
      {creer && <Creation depart={depart} fermer={() => { setCreer(false); if (depart) setParams({}, { replace: true }) }} />}
    </div>
  )
}
