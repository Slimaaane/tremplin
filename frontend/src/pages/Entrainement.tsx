import { useQuery } from '@tanstack/react-query'
import { BookOpen, Check, CircleAlert, Database, Eye, GraduationCap, Lightbulb, Mic, Play, RotateCcw, Sigma, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, rafraichir, requete as parametres } from '../api'
import { Bandeau, Bouton, Carte, Chargement, Entete, Onglets, Pastille, Probleme, useAction, Vide } from '../composants/base'
import { MesHistoires } from '../composants/Histoires'
import { Simulation } from '../composants/Simulation'
import { phrase, pluriel, quand } from '../outils'

interface Question { id: string; theme: string; question: string; reponse: string; tags: string[]; niveau: number; niveau_acquis: number; vues: number; a_revoir: boolean; prochaine_le: string | null }
interface Theme { nom: string; total: number; acquises: number }
interface Exercice { id: string; niveau: number; titre: string; theme: string; enonce: string; indice: string }
interface ExerciceDax { id: string; niveau: number; titre: string; enonce: string; indice: string; solution: string; pourquoi: string }
interface Table { nom: string; lignes: number; colonnes: { nom: string; type: string }[] }
interface Resultat { colonnes?: string[]; lignes?: (string | number | null)[][]; tronque?: boolean; erreur?: string }

function Cartes() {
  const [theme, setTheme] = useState('')
  const [pile, setPile] = useState<Question[] | null>(null)
  const [vue, setVue] = useState(false)
  const [bilan, setBilan] = useState({ su: 0, non: 0 })
  const { data, error } = useQuery({ queryKey: ['revision', theme], queryFn: () => api<{ cartes: Question[]; themes: Theme[] }>('/revision' + parametres({ theme })), staleTime: 0 })
  useEffect(() => { if (data && pile === null) setPile(data.cartes.filter((c) => c.a_revoir).slice(0, 12)) }, [data, pile])
  const recommencer = (t = theme, toutes = false) => { setTheme(t); setVue(false); setBilan({ su: 0, non: 0 }); setPile(toutes && data ? data.cartes.slice(0, 12) : null); rafraichir('revision') }
  const q = pile?.[0]
  const repondre = (su: boolean) => {
    if (!q || !pile) return
    void api(`/revision/${q.id}`, { corps: { su } }).then(() => rafraichir('revision'))
    setBilan((b) => (su ? { ...b, su: b.su + 1 } : { ...b, non: b.non + 1 }))
    setPile(su ? pile.slice(1) : [...pile.slice(1), q])
    setVue(false)
  }
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if (!q || (e.target as HTMLElement).closest('input, select, textarea, button, a')) return
      if (e.key === ' ') { e.preventDefault(); setVue(true) }
      if (vue && e.key === '1') repondre(false)
      if (vue && e.key === '2') repondre(true)
    }
    addEventListener('keydown', touche)
    return () => removeEventListener('keydown', touche)
  })
  if (error) return <Probleme erreur={error} />
  if (!data || !pile) return <Chargement />
  const prochaine = data.cartes.filter((c) => !c.a_revoir).map((c) => c.prochaine_le!).sort()[0]
  return (
    <div className="grille deux-tiers">
      <div className="pile">
        <Carte className="carte-question">
          {q ? (
            <>
              <div className="rang petit doux"><Pastille>{q.theme}</Pastille><span className="pousse">{pluriel(pile.length, 'carte restante', 'cartes restantes')}</span></div>
              <h2>{q.question}</h2>
              {vue ? <p className="reponse" style={{ whiteSpace: 'pre-line' }}>{q.reponse}</p> : <p className="doux">Réponds à voix haute avant de regarder.</p>}
              <div className="rang">{vue ? <><Bouton icone={RotateCcw} onClick={() => repondre(false)}>À revoir</Bouton><Bouton variante="plein" icone={Check} onClick={() => repondre(true)}>Je savais</Bouton></> : <Bouton variante="plein" icone={Eye} onClick={() => setVue(true)}>Voir la réponse</Bouton>}</div>
            </>
          ) : (
            <Vide icone={GraduationCap} titre={bilan.su ? `Série terminée : ${pluriel(bilan.su, 'réponse sue', 'réponses sues')}` : 'Rien à revoir pour le moment'} action={<Bouton onClick={() => recommencer(theme, true)}>Réviser quand même</Bouton>}>{prochaine ? `${phrase(`Prochaine carte ${quand(prochaine)}`)} Une réponse sue revient plus tard, une réponse ratée revient tout de suite.` : ''}</Vide>
          )}
        </Carte>
        {q && <p className="doux petit">Au clavier : espace pour la réponse, 1 pour « À revoir », 2 pour « Je savais ».</p>}
      </div>
      <Carte titre="Thèmes">
        <div className="pile s">
          <button type="button" className={`theme ${theme ? '' : 'choisi'}`} onClick={() => recommencer('')}><span className="etire">Tous</span><span className="doux petit">{data.themes.reduce((n, t) => n + t.acquises, 0)} acquises sur {data.themes.reduce((n, t) => n + t.total, 0)}</span></button>
          {data.themes.map((t) => <button key={t.nom} type="button" className={`theme ${theme === t.nom ? 'choisi' : ''}`} onClick={() => recommencer(t.nom)}><span className="etire">{t.nom}</span><span className="doux petit chiffres">{t.acquises}/{t.total}</span><span className="piste"><i style={{ width: `${(100 * t.acquises) / t.total}%` }} /></span></button>)}
        </div>
      </Carte>
    </div>
  )
}

function Tableur({ r }: { r: Resultat }) {
  if (r.erreur) return <Bandeau ton="orange"><span className="mono">{r.erreur}</span></Bandeau>
  return (
    <div>
      <div className="defile" style={{ maxHeight: 340, border: '1px solid var(--bord)', borderRadius: 8 }}><table className="donnees"><thead><tr>{r.colonnes!.map((c, i) => <th key={i} className={typeof r.lignes!.find((l) => l[i] !== null)?.[i] === 'number' ? 'num' : ''} style={{ position: 'sticky', top: 0, background: 'var(--surface)' }}>{c}</th>)}</tr></thead>
        <tbody>{r.lignes!.map((l, i) => <tr key={i}>{l.map((v, j) => <td key={j} className={typeof v === 'number' ? 'num' : ''}>{v === null ? <span className="doux">NULL</span> : String(v)}</td>)}</tr>)}</tbody></table></div>
      <p className="doux petit" style={{ marginTop: 6 }}>{pluriel(r.lignes!.length, 'ligne')}{r.tronque && ', affichage limité'}</p>
    </div>
  )
}

const NIVEAUX = ['', 'Facile', 'Moyen', 'Difficile']

/** Exercices réussis, gardés dans ce navigateur. */
function useFaits(cle: string) {
  const [faits, setFaits] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem(cle) ?? '[]') } catch { return [] } })
  const marquer = (id: string, oui: boolean) => {
    const suite = oui ? [...new Set([...faits, id])] : faits.filter((x) => x !== id)
    setFaits(suite)
    try { localStorage.setItem(cle, JSON.stringify(suite)) } catch { /* stockage bloqué */ }
  }
  return [faits, marquer] as const
}

function Dax() {
  const { data } = useQuery({ queryKey: ['dax'], queryFn: () => api<{ exercices: ExerciceDax[]; tables: { nom: string; colonnes: string[] }[] }>('/dax'), staleTime: Infinity })
  const [faits, marquer] = useFaits('dax_faits')
  const [choix, setChoix] = useState('ca')
  const [textes, setTextes] = useState<Record<string, string>>({})
  const [aide, setAide] = useState<'' | 'indice' | 'solution'>('')
  if (!data) return <Chargement />
  const i = Math.max(0, data.exercices.findIndex((e) => e.id === choix)), x = data.exercices[i], suivant = data.exercices[i + 1]
  const ouvrir = (id: string) => { setChoix(id); setAide('') }
  const noter = (juste: boolean) => { marquer(x.id, juste); if (suivant) ouvrir(suivant.id); else setAide('') }
  return (
    <div className="grille" style={{ gridTemplateColumns: 'minmax(210px, 270px) minmax(0, 1fr)' }} data-pli>
      <Carte titre="Exercices"><div className="pile s">{data.exercices.map((e) => <button key={e.id} type="button" className={`theme ${x.id === e.id ? 'choisi' : ''}`} onClick={() => ouvrir(e.id)}><span className="etire">{e.titre}</span>{faits.includes(e.id) && <Check size={16} aria-label="réussi" style={{ color: 'var(--vert)' }} />}</button>)}</div></Carte>
      <Carte>
        <div className="rang" style={{ marginBottom: 8 }}><h2>{x.titre}</h2><Pastille>{NIVEAUX[x.niveau]}</Pastille></div>
        <p style={{ maxWidth: '74ch' }}>{x.enonce}</p>
        <dl className="schema" aria-label="Modèle">{data.tables.map((t) => <div key={t.nom}><dt>{t.nom}</dt><dd>{t.colonnes.join(', ')}</dd></div>)}</dl>
        <textarea className="code" aria-label="Ta mesure DAX" spellCheck={false} rows={8} style={{ marginTop: 14 }} value={textes[x.id] ?? ''} placeholder="Ma mesure =" onChange={(e) => setTextes({ ...textes, [x.id]: e.target.value })} />
        <div className="rang" style={{ marginTop: 10 }}>
          <Bouton variante="plein" icone={Eye} onClick={() => setAide('solution')}>Comparer avec la solution</Bouton>
          {aide !== 'solution' && <Bouton variante="discret" icone={Lightbulb} onClick={() => setAide(aide === 'indice' ? '' : 'indice')}>Indice</Bouton>}
        </div>
        {aide === 'indice' && <div style={{ marginTop: 12 }}><Bandeau icone={Lightbulb}>{x.indice}</Bandeau></div>}
        {aide === 'solution' && <>
          <pre className="solution">{x.solution}</pre>
          <p style={{ maxWidth: '74ch', marginTop: 10 }}>{x.pourquoi}</p>
          <div className="rang" style={{ marginTop: 14 }}><Bouton icone={Check} onClick={() => noter(true)}>J'avais bon</Bouton><Bouton icone={RotateCcw} onClick={() => noter(false)}>À refaire</Bouton></div>
        </>}
        <p className="doux petit" style={{ marginTop: 14 }}>Tremplin ne sait pas exécuter le DAX. Écris ta mesure sans regarder, puis compare : plusieurs écritures peuvent être justes. La mesure CA du premier exercice sert dans les suivants.</p>
      </Carte>
    </div>
  )
}

function Sql() {
  const { occupe, lancer } = useAction()
  const { data } = useQuery({ queryKey: ['sql'], queryFn: () => api<{ exercices: Exercice[]; tables: Table[] }>('/sql'), staleTime: Infinity })
  const [choix, setChoix] = useState<string>('ca_mois')
  const [faits, marquer] = useFaits('sql_faits')
  const [code, setCode] = useState<Record<string, string>>({})
  const [retour, setRetour] = useState<{ juste?: boolean; message?: string; resultat: Resultat } | null>(null)
  const [aide, setAide] = useState<'' | 'indice' | 'solution'>('')
  const [solution, setSolution] = useState('')
  if (!data) return <Chargement />
  const libre = choix === 'libre', x = data.exercices.find((e) => e.id === choix)
  const texte = code[choix] ?? (libre ? 'SELECT *\nFROM commandes\nLIMIT 10' : '')
  const ouvrir = (id: string) => { setChoix(id); setRetour(null); setAide('') }
  const executer = (verifier: boolean) => lancer(verifier ? 'verifier' : 'executer', async () => {
    const r = await api<{ juste?: boolean; message?: string; resultat: Resultat }>('/sql', { corps: { requete: texte, exercice: verifier ? choix : null } })
    setRetour(r)
    if (r.juste) marquer(choix, true)
  })
  const voir = () => lancer('solution', async () => { setSolution((await api<{ solution: string }>(`/sql/${choix}/solution`)).solution); setAide('solution') })
  return (
    <div className="grille" style={{ gridTemplateColumns: 'minmax(210px, 270px) minmax(0, 1fr)' }} data-pli>
      <div className="pile">
        <Carte titre="Exercices"><div className="pile s">{data.exercices.map((e) => <button key={e.id} type="button" className={`theme ${choix === e.id ? 'choisi' : ''}`} onClick={() => ouvrir(e.id)}><span className="etire">{e.titre}<span className="doux petit" style={{ display: 'block' }}>{e.theme}</span></span>{faits.includes(e.id) && <Check size={16} style={{ color: 'var(--vert)' }} aria-label="Réussi" />}</button>)}<button type="button" className={`theme ${libre ? 'choisi' : ''}`} onClick={() => ouvrir('libre')}><span className="etire">Requête libre</span></button></div></Carte>
      </div>
      <div className="pile">
        <Carte>
          {x ? <><div className="rang" style={{ marginBottom: 8 }}><h2>{x.titre}</h2><Pastille>{NIVEAUX[x.niveau]}</Pastille></div><p style={{ maxWidth: '74ch' }}>{x.enonce}</p></> : <><h2>Requête libre</h2><p className="doux" style={{ marginTop: 6 }}>Explore la base avec du SQLite. Elle est en lecture seule.</p></>}
          <dl className="schema" aria-label="Tables disponibles">{data.tables.map((t) => <div key={t.nom}><dt title={`${t.lignes} lignes`}>{t.nom}</dt><dd>{t.colonnes.map((c) => c.nom).join(', ')}</dd></div>)}</dl>
          <textarea className="code" aria-label="Requête SQL" spellCheck={false} rows={10} style={{ marginTop: 14 }} value={texte} placeholder="SELECT …" onChange={(e) => setCode({ ...code, [choix]: e.target.value })} onKeyDown={(e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); void executer(!libre) } }} />
          <div className="rang" style={{ marginTop: 10 }}>
            {!libre && <Bouton variante="plein" icone={Check} occupe={occupe === 'verifier'} disabled={!texte.trim()} onClick={() => executer(true)}>Vérifier</Bouton>}
            <Bouton icone={Play} variante={libre ? 'plein' : 'contour'} occupe={occupe === 'executer'} disabled={!texte.trim()} onClick={() => executer(false)}>Exécuter</Bouton>
            {x && <><Bouton variante="discret" icone={Lightbulb} onClick={() => setAide(aide === 'indice' ? '' : 'indice')}>Indice</Bouton><Bouton variante="discret" icone={Eye} onClick={voir}>Solution</Bouton></>}
          </div>
          {aide === 'indice' && x && <div style={{ marginTop: 12 }}><Bandeau icone={Lightbulb}>{x.indice}</Bandeau></div>}
          {aide === 'solution' && <pre className="solution">{solution}</pre>}
        </Carte>
        {retour && <Carte>{retour.juste !== undefined && <div style={{ marginBottom: 12 }}><Bandeau ton={retour.juste ? 'vert' : 'orange'} icone={retour.juste ? Check : retour.resultat.erreur ? CircleAlert : X}>{retour.message}</Bandeau></div>}{!(retour.juste !== undefined && retour.resultat.erreur) && <Tableur r={retour.resultat} />}</Carte>}
      </div>
    </div>
  )
}

type Mode = 'questions' | 'simulation' | 'histoires' | 'sql' | 'dax'
export default function Entrainement() {
  const [params, setParams] = useSearchParams()
  const mode = (params.get('mode') as Mode) ?? 'questions'
  return (
    <div className="page">
      <Entete titre="Entraînement" texte="Réviser les questions qui reviennent, répondre à voix haute, préparer ses histoires, pratiquer le SQL et le DAX." />
      <Onglets valeur={mode} changer={(m) => setParams(m === 'questions' ? {} : { mode: m }, { replace: true })} options={[{ cle: 'questions', nom: 'Questions', icone: GraduationCap }, { cle: 'simulation', nom: 'Simulation', icone: Mic }, { cle: 'histoires', nom: 'Mes histoires', icone: BookOpen }, { cle: 'sql', nom: 'Test SQL', icone: Database }, { cle: 'dax', nom: 'Test DAX', icone: Sigma }]} />
      <div style={{ marginTop: 18 }}>{mode === 'sql' ? <Sql /> : mode === 'dax' ? <Dax /> : mode === 'simulation' ? <Simulation /> : mode === 'histoires' ? <MesHistoires /> : <Cartes />}</div>
    </div>
  )
}
