import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Check, Mic, MicOff, Play, RotateCcw, Square, Timer, Volume2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir, requete } from '../api'
import { ilya, pluriel, type Ton } from '../outils'
import type { Candidature } from '../types'
import { Bandeau, Bouton, Carte, Champ, Chargement, Interrupteur, Pastille, Probleme, useAction } from './base'
import { duree, useHistoires } from './Histoires'

type Genre = 'complet' | 'rh' | 'technique' | 'cas'
type Note = 0 | 1 | 2
interface Posee { id: string; theme: string; question: string; reponse: string; duree_s: number }
interface Serie { genre: Genre; pour: { id: number; poste: string; entreprise: string } | null; questions: Posee[] }
interface Passee { quand: string; genre: Genre; pour: string; duree_s: number; total: number; bien: number; correct: number; faible: number }

const GENRES: { cle: Genre; nom: string; texte: string }[] = [
  { cle: 'complet', nom: 'Entretien complet', texte: '8 questions, 20 minutes environ : présentation, motivation, technique, étude de cas.' },
  { cle: 'rh', nom: 'Premier échange', texte: '7 questions, 15 minutes environ : ton parcours, tes choix, ta façon de travailler.' },
  { cle: 'technique', nom: 'Technique', texte: '6 questions, 10 minutes environ : SQL, Power BI, DAX, modélisation.' },
  { cle: 'cas', nom: 'Études de cas', texte: '3 cas, 15 minutes environ : réfléchis à voix haute, on juge la méthode.' },
]
const NOTES: { note: Note; nom: string; ton: Ton }[] = [{ note: 0, nom: 'À retravailler', ton: 'orange' }, { note: 1, nom: 'Correct', ton: 'bleu' }, { note: 2, nom: 'Bien', ton: 'vert' }]
// Quelle histoire ressortir pour quelle question.
const HISTOIRE: Record<string, string> = { com_projet: 'reussite', com_echec: 'erreur', com_erreur: 'erreur', com_desaccord: 'client', com_priorite: 'delai', com_faiblesse: 'apprentissage' }
const horloge = (s: number) => `${s < 0 ? '+' : ''}${Math.floor(Math.abs(s) / 60)}:${String(Math.abs(s) % 60).padStart(2, '0')}`

/** Enregistreur gardé dans l'onglet : rien n'est écrit sur le disque ni envoyé. */
function useMicro(actif: boolean) {
  const [url, setUrl] = useState('')
  const [refus, setRefus] = useState('')
  const micro = useRef<{ flux: MediaStream; prise: MediaRecorder } | null>(null)
  const adresse = useRef('')
  const oublier = () => { if (adresse.current) URL.revokeObjectURL(adresse.current); adresse.current = ''; setUrl('') }
  const couper = () => { const m = micro.current; micro.current = null; if (m?.prise.state === 'recording') m.prise.stop(); m?.flux.getTracks().forEach((t) => t.stop()) }
  const debut = async () => {
    oublier()
    if (!actif || refus) return
    try {
      const flux = await navigator.mediaDevices.getUserMedia({ audio: true })
      const prise = new MediaRecorder(flux), morceaux: Blob[] = []
      prise.ondataavailable = (e) => { if (e.data.size) morceaux.push(e.data) }
      prise.onstop = () => { if (morceaux.length) { adresse.current = URL.createObjectURL(new Blob(morceaux, { type: prise.mimeType })); setUrl(adresse.current) } }
      prise.start()
      micro.current = { flux, prise }
    } catch { setRefus("Le micro n'est pas disponible. Autorise-le dans ton navigateur, ou continue sans t'enregistrer.") }
  }
  useEffect(() => () => { couper(); if (adresse.current) URL.revokeObjectURL(adresse.current) }, [])
  return { url, refus, debut, couper, oublier }
}

/** Voix française installée sur l'ordinateur. Les voix en ligne sont écartées : la question ne sort pas d'ici. */
function useVoixLocale() {
  const [voix, setVoix] = useState<SpeechSynthesisVoice | null>(null)
  useEffect(() => {
    const chercher = () => { const v = speechSynthesis.getVoices().filter((x) => x.localService && /^fr/i.test(x.lang)); setVoix(v.find((x) => x.default) ?? v.find((x) => x.lang === 'fr-FR') ?? v[0] ?? null) }
    chercher() // la liste arrive souvent après le premier appel
    speechSynthesis.addEventListener('voiceschanged', chercher)
    return () => speechSynthesis.removeEventListener('voiceschanged', chercher)
  }, [])
  return voix
}

function dire(texte: string, voix: SpeechSynthesisVoice) {
  speechSynthesis.cancel()
  const parole = new SpeechSynthesisUtterance(texte)
  parole.voice = voix; parole.lang = voix.lang
  speechSynthesis.speak(parole)
}

function Deroule({ serie, micro: enregistre, voix, fini, arreter }: { serie: Serie; micro: boolean; voix: SpeechSynthesisVoice | null; fini: (notes: Record<string, Note>, secondes: number) => void; arreter: () => void }) {
  const [i, setI] = useState(0)
  const [phase, setPhase] = useState<'reponse' | 'corrige'>('reponse')
  const [ecoule, setEcoule] = useState(0)
  const depart = useRef(Date.now())
  const total = useRef(0)
  const [notes, setNotes] = useState<Record<string, Note>>({})
  const micro = useMicro(enregistre)
  const { data: h } = useHistoires()
  const q = serie.questions[i]
  useEffect(() => {
    depart.current = Date.now(); setEcoule(0); setPhase('reponse')
    if (voix) dire(q.question, voix)
    void micro.debut()
    return () => speechSynthesis.cancel()
  }, [i])
  useEffect(() => {
    if (phase !== 'reponse') return
    const t = setInterval(() => setEcoule(Math.floor((Date.now() - depart.current) / 1000)), 250)
    return () => clearInterval(t)
  }, [phase, i])
  const terminer = () => { const s = Math.floor((Date.now() - depart.current) / 1000); setEcoule(s); total.current += s; micro.couper(); speechSynthesis.cancel(); setPhase('corrige') }
  const noter = (note: Note) => {
    const suite = { ...notes, [q.id]: note }
    setNotes(suite); micro.oublier()
    if (i + 1 < serie.questions.length) setI(i + 1); else fini(suite, total.current)
  }
  useEffect(() => {
    const touche = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest('input, select, textarea, button, a, audio')) return
      if (phase === 'reponse' && e.key === ' ') { e.preventDefault(); terminer() }
      if (phase === 'corrige' && ['1', '2', '3'].includes(e.key)) noter((Number(e.key) - 1) as Note)
    }
    addEventListener('keydown', touche)
    return () => removeEventListener('keydown', touche)
  })
  const reste = q.duree_s - ecoule
  const histoire = h?.histoires.find((x) => !x.manque.length && x.themes.includes(HISTOIRE[q.id]))
  return (
    <div className="pile">
      <div className="rang petit doux">
        <span>Question {i + 1} sur {serie.questions.length}</span><Pastille>{q.theme}</Pastille>{serie.pour && <span>{serie.pour.poste}, {serie.pour.entreprise}</span>}
        <span className="pousse"><Bouton petit variante="discret" icone={X} onClick={() => (Object.keys(notes).length ? fini(notes, total.current) : arreter())}>Arrêter</Bouton></span>
      </div>
      <Carte className="carte-question">
        <h2>{q.question}</h2>
        {phase === 'reponse' ? <>
          <div className="rang"><span className="chrono chiffres" role="timer" style={reste < 0 ? { color: 'var(--orange)' } : undefined}>{horloge(reste)}</span><span className="doux petit">{reste < 0 ? 'Temps dépassé : conclus en une phrase.' : `Réponds à voix haute, comme en face de quelqu'un.`}</span></div>
          <div className="piste simulation"><i style={{ width: `${Math.max(0, Math.min(100, (100 * reste) / q.duree_s))}%` }} /></div>
          <div className="rang"><Bouton variante="plein" icone={Square} onClick={terminer}>J'ai fini</Bouton>{voix && <Bouton icone={Volume2} nom="Relire la question" onClick={() => dire(q.question, voix)} />}{enregistre && !micro.refus && <span className="rang serre petit doux"><Mic size={15} style={{ color: 'var(--rouge)' }} />Enregistrement en cours</span>}</div>
          {micro.refus && <Bandeau ton="orange" icone={MicOff}>{micro.refus}</Bandeau>}
        </> : <>
          <p className="doux petit">Tu as parlé {duree(ecoule)} sur {duree(q.duree_s)} prévues.</p>
          {micro.url && <audio controls src={micro.url} style={{ width: '100%', maxWidth: 460 }} aria-label="Ta réponse enregistrée" />}
          {q.id === 'com_presentation' && h && !h.presentation.a_ecrire && <div><h3>Ta présentation</h3><p className="reponse" style={{ whiteSpace: 'pre-line', marginTop: 6 }}>{h.presentation.texte}</p></div>}
          {histoire && <div><h3>Ton histoire : {histoire.titre}</h3><p className="reponse" style={{ marginTop: 6 }}>{[histoire.situation, histoire.tache, histoire.action, histoire.resultat].join(' ')}</p></div>}
          <div><h3>Ce qu'on attend</h3><p className="reponse" style={{ whiteSpace: 'pre-line', marginTop: 6 }}>{q.reponse}</p></div>
          <div className="rang">{NOTES.map((n) => <Bouton key={n.note} variante={n.note === 2 ? 'plein' : 'contour'} icone={n.note === 2 ? Check : n.note === 0 ? RotateCcw : undefined} onClick={() => noter(n.note)}>{n.nom}</Bouton>)}</div>
        </>}
      </Carte>
      <p className="doux petit">Au clavier : espace quand tu as fini, puis 1, 2 ou 3 pour te noter.</p>
    </div>
  )
}

export function Simulation() {
  const [params, setParams] = useSearchParams()
  const pour = params.get('candidature') ?? ''
  const { occupe, lancer } = useAction()
  const [genre, setGenre] = useState<Genre>('complet')
  const [micro, setMicro] = useState(false)
  const [lire, setLire] = useState(false)
  const voix = useVoixLocale()
  const [serie, setSerie] = useState<Serie | null>(null)
  const [bilan, setBilan] = useState<{ serie: Serie; notes: Record<string, Note>; secondes: number } | null>(null)
  const { data: passees, error } = useQuery({ queryKey: ['simulations'], queryFn: () => api<Passee[]>('/simulations') })
  const { data: candidatures } = useQuery({ queryKey: ['candidatures'], queryFn: () => api<Candidature[]>('/candidatures') })
  const ouvertes = (candidatures ?? []).filter((c) => !['refusee', 'retiree', 'sans_reponse'].includes(c.statut) || String(c.id) === pour)
  const lancerSerie = (s: Serie) => { setBilan(null); setSerie(s) }
  const commencer = () => lancer('serie', async () => lancerSerie(await api<Serie>('/simulation' + requete({ genre, candidature: pour }))))
  const finir = (notes: Record<string, Note>, secondes: number) => {
    const s = serie!
    setSerie(null); setBilan({ serie: s, notes, secondes })
    void lancer('bilan', async () => {
      cache.setQueryData(['simulations'], await api<Passee[]>('/simulations', { corps: { genre: s.genre, duree_s: secondes, notes, pour: s.pour ? `${s.pour.poste}, ${s.pour.entreprise}` : '' } }))
      rafraichir('revision')
    })
  }
  if (error) return <Probleme erreur={error} />
  if (!passees) return <Chargement />
  if (serie) return <Deroule serie={serie} micro={micro} voix={lire ? voix : null} fini={finir} arreter={() => setSerie(null)} />
  if (bilan) {
    const vues = bilan.serie.questions.filter((q) => q.id in bilan.notes), faibles = vues.filter((q) => bilan.notes[q.id] === 0), bien = vues.filter((q) => bilan.notes[q.id] === 2).length
    return (
      <Carte titre={`Bilan : ${pluriel(bien, 'réponse solide', 'réponses solides')} sur ${vues.length}`} action={<span className="doux petit">{duree(bilan.secondes)} de parole</span>}>
        {vues.map((q) => { const n = NOTES[bilan.notes[q.id]]; return <details key={q.id} className="repli"><summary><span className="etire">{q.question}</span><Pastille ton={n.ton}>{n.nom}</Pastille></summary><p style={{ padding: '0 0 12px 23px', maxWidth: '72ch', whiteSpace: 'pre-line' }}>{q.reponse}</p></details> })}
        <p className="doux petit" style={{ margin: '12px 0' }}>Les réponses à retravailler reviennent aujourd'hui dans l'onglet Questions.</p>
        <div className="rang">
          {faibles.length > 0 && <Bouton variante="plein" icone={RotateCcw} onClick={() => lancerSerie({ ...bilan.serie, questions: faibles })}>Refaire {pluriel(faibles.length, 'question')}</Bouton>}
          <Bouton icone={ArrowRight} onClick={() => setBilan(null)}>Nouvelle série</Bouton>
          {bilan.serie.pour && <Link className="bouton" to={`/candidatures/${bilan.serie.pour.id}?onglet=entretien`}>Revenir au dossier</Link>}
        </div>
      </Carte>
    )
  }
  return (
    <div className="grille deux-tiers">
      <Carte titre="Simuler un entretien">
        <div className="formulaire">
          <div className="grille deux" role="group" aria-label="Type d'entretien" style={{ gap: 8 }}>{GENRES.map((g) => <button key={g.cle} type="button" aria-pressed={genre === g.cle} className={`theme ${genre === g.cle ? 'choisi' : ''}`} style={{ borderColor: genre === g.cle ? undefined : 'var(--bord)', alignContent: 'start' }} onClick={() => setGenre(g.cle)}><span className="etire"><span className="fort">{g.nom}</span><span className="doux petit" style={{ display: 'block' }}>{g.texte}</span></span></button>)}</div>
          {ouvertes.length > 0 && <Champ libelle="Pour un poste précis" aide="Les questions techniques suivront ce que l'annonce demande."><select value={pour} onChange={(e) => setParams((p) => { if (e.target.value) p.set('candidature', e.target.value); else p.delete('candidature'); return p }, { replace: true })}><option value="">Non, selon mon profil</option>{ouvertes.map((c) => <option key={c.id} value={c.id}>{c.poste}, {c.entreprise}</option>)}</select></Champ>}
          <Interrupteur actif={micro} changer={setMicro} libelle="M'enregistrer pour me réécouter" aide="Le son reste dans cette page : il n'est ni gardé, ni envoyé, et il disparaît à la question suivante." />
          <Interrupteur actif={lire && !!voix} changer={setLire} desactive={!voix} libelle="Lire les questions à voix haute" aide={voix ? `Avec la voix ${voix.name.split(' (')[0]}, installée sur ton ordinateur.` : 'Aucune voix française sur cet ordinateur. Ajoute-en une dans ses réglages : Contenu énoncé sur Mac, Voix sur Windows.'} />
          <div><Bouton variante="plein" icone={Play} occupe={occupe === 'serie'} onClick={commencer}>Commencer</Bouton></div>
        </div>
      </Carte>
      <Carte titre="Tes dernières séries">
        {passees.length ? passees.slice(0, 8).map((x) => <div key={x.quand} className="tache"><span className="rond"><Timer aria-hidden /></span><span className="etire"><span className="fort">{GENRES.find((g) => g.cle === x.genre)?.nom}</span><span className="doux petit" style={{ display: 'block' }}>{ilya(x.quand)}, {duree(x.duree_s)}{x.pour && `, ${x.pour}`}</span></span><Pastille ton={x.bien * 2 >= x.total ? 'vert' : 'orange'}>{x.bien} sur {x.total}</Pastille></div>)
          : <p className="doux">Parler à voix haute est plus difficile que relire une réponse. Commence par une série courte : l'onglet garde tes résultats.</p>}
      </Carte>
    </div>
  )
}
