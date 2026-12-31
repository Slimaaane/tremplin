import { useQuery } from '@tanstack/react-query'
import { Bell, BookOpenCheck, BriefcaseBusiness, Building2, CalendarDays, ChartColumn, FileText, Gauge, Inbox, Kanban, ListChecks, Menu, MessageSquareReply, Moon, RefreshCw, Send, Settings, Sun, UserRound, type LucideIcon } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api, rafraichir } from './api'
import { Bouton, Chargement, useAction, useMessage, Vide } from './composants/base'
import { ilya, pluriel } from './outils'
import type { Collecte, NotificationT, Tableau } from './types'

const Accueil = lazy(() => import('./pages/Tableau'))
const Offres = lazy(() => import('./pages/Offres'))
const Plan = lazy(() => import('./pages/Plan'))
const Entreprises = lazy(() => import('./pages/Entreprises'))
const Candidatures = lazy(() => import('./pages/Candidatures'))
const Dossier = lazy(() => import('./pages/Dossier'))
const Reponses = lazy(() => import('./pages/Reponses'))
const Agenda = lazy(() => import('./pages/Agenda'))
const Atelier = lazy(() => import('./pages/Atelier'))
const Entrainement = lazy(() => import('./pages/Entrainement'))
const PageMarche = lazy(() => import('./pages/Marche'))
const PageProfil = lazy(() => import('./pages/Profil'))
const PageReglages = lazy(() => import('./pages/Reglages'))
const PageQuestionnaire = lazy(() => import('./pages/Questionnaire'))
const Capture = lazy(() => import('./pages/Capture'))

const Logo = () => (
  <svg viewBox="0 0 32 32" aria-hidden><path d="M4 25h24" stroke="#5E7186" strokeWidth="2.6" strokeLinecap="round" /><path d="M5 20.5 22 14" stroke="#C6F24E" strokeWidth="3.6" strokeLinecap="round" /><circle cx="25" cy="7" r="3.4" fill="#C6F24E" /></svg>
)

export function useCollecte() {
  return useQuery({ queryKey: ['collecte'], queryFn: () => api<Collecte>('/offres/collecte'), refetchInterval: (q) => (q.state.data?.en_cours ? 1000 : 60_000) })
}

function useDirect() {
  const dire = useMessage()
  useEffect(() => {
    const flux = new EventSource('/api/flux')
    let recues: NotificationT[] = [], minuteur = 0
    const annoncer = () => {
      const [n] = recues
      if (recues.length > 1) dire(`${recues.length} nouvelles notifications.`)
      else if (n) dire(n.titre, { alerte: n.niveau === 'alerte', ...(n.lien ? { lien: { vers: n.lien, nom: 'Voir' } } : {}) })
      recues = []
    }
    flux.onmessage = (e) => {
      const m = JSON.parse(e.data) as { type: string; notification?: NotificationT }
      if (m.type === 'notification' && m.notification) {
        rafraichir('notifications', 'tableau', 'candidatures')
        recues.push(m.notification)
        clearTimeout(minuteur)
        minuteur = window.setTimeout(annoncer, 900)
      }
      if (m.type === 'offres') rafraichir('offres', 'tableau', 'collecte', 'marche')
      if (m.type === 'candidatures') rafraichir('lot', 'candidatures', 'candidature', 'offres', 'offre', 'documents', 'tableau', 'plan')
      if (m.type === 'courriels') rafraichir('courriels', 'candidatures', 'candidature', 'tableau')
    }
    return () => { clearTimeout(minuteur); flux.close() }
  }, [dire])
}

const ICONES: Record<string, LucideIcon> = { offre: BriefcaseBusiness, reponse: MessageSquareReply, relance: Send, entretien: CalendarDays, systeme: Settings }

export function Cloche() {
  const [ouvert, setOuvert] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const { data } = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ non_lues: number; notifications: NotificationT[] }>('/notifications') })
  useEffect(() => {
    if (!ouvert) return
    const fermer = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOuvert(false) }
    document.addEventListener('mousedown', fermer)
    document.addEventListener('keydown', fermer)
    return () => { document.removeEventListener('mousedown', fermer); document.removeEventListener('keydown', fermer) }
  }, [ouvert])
  const lire = async (ids?: number[]) => { await api('/notifications/lues', { corps: { ids: ids ?? null } }); rafraichir('notifications') }
  const n = data?.non_lues ?? 0
  return (
    <div className="cloche" ref={ref}>
      <Bouton icone={Bell} nom={n ? `Notifications : ${pluriel(n, 'non lue', 'non lues')}` : 'Notifications'} aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)} />
      {n > 0 && <span className="point" aria-hidden>{n > 99 ? '99+' : n}</span>}
      {ouvert && (
        <div className="volet">
          <header><h2 className="etire">Notifications</h2>{n > 0 && <Bouton petit variante="discret" onClick={() => lire()}>Tout marquer comme lu</Bouton>}</header>
          {data?.notifications.length ? data.notifications.map((x) => {
            const Icone = ICONES[x.genre] ?? Bell
            return (
              <Link key={x.id} to={x.lien || '/'} className={`notif ${x.lue ? '' : 'neuve'}`} onClick={() => { setOuvert(false); if (!x.lue) void lire([x.id]) }}>
                <Icone aria-hidden /><span className="etire"><span className="fort" style={{ display: 'block' }}>{x.titre}</span><span className="doux petit">{x.texte}</span><span className="doux mini" style={{ display: 'block' }}>{ilya(x.creee_le)}</span></span>
              </Link>
            )
          }) : <Vide icone={Bell} titre="Rien pour l'instant">Les nouvelles offres, les réponses et les relances s'affichent ici.</Vide>}
        </div>
      )}
    </div>
  )
}

function Etat() {
  const { data } = useCollecte()
  const { occupe, lancer } = useAction()
  const derniere = data?.passages[0]
  const collecter = () => lancer('collecte', async () => { await api('/offres/collecte', { methode: 'POST' }); setTimeout(() => rafraichir('collecte'), 300) })
  return (
    <button type="button" onClick={collecter} disabled={data?.en_cours || !!occupe}>
      <RefreshCw className={data?.en_cours ? 'tourne' : ''} aria-hidden />
      <span className="etire">
        {data?.en_cours ? `Collecte ${data.fait}/${data.total}` : derniere ? `Offres à jour ${ilya(derniere.fin)}` : 'Récupérer les offres'}
        {data?.en_cours && <span className="progres" style={{ display: 'block', marginTop: 5 }}><i style={{ width: `${(100 * data.fait) / Math.max(1, data.total)}%` }} /></span>}
      </span>
    </button>
  )
}

function Theme() {
  const [sombre, setSombre] = useState(document.documentElement.dataset.theme === 'sombre')
  const changer = () => {
    const choix = sombre ? 'clair' : 'sombre'
    document.documentElement.dataset.theme = choix
    try { localStorage.setItem('theme', choix) } catch { /* stockage bloqué */ }
    setSombre(!sombre)
  }
  return <button type="button" onClick={changer}>{sombre ? <Sun aria-hidden /> : <Moon aria-hidden />}{sombre ? 'Thème clair' : 'Thème sombre'}</button>
}

function Cadre() {
  useDirect()
  const [menu, setMenu] = useState(false)
  const lieu = useLocation()
  const { data: t } = useQuery({ queryKey: ['tableau'], queryFn: () => api<Tableau>('/tableau') })
  useEffect(() => setMenu(false), [lieu.pathname])
  const reponses = t?.a_faire.filter((x) => x.type === 'reponse').length, reprendre = t?.a_faire.filter((x) => x.type === 'entreprise').length
  const liens: ([string, string, LucideIcon, number?] | null)[] = [
    ['/', 'Tableau de bord', Gauge], ['/plan', 'Mon plan', ListChecks], ['/offres', 'Offres', BriefcaseBusiness, t?.compteurs.offres_pertinentes], ['/entreprises', 'Entreprises', Building2, reprendre], ['/candidatures', 'Candidatures', Kanban, t?.compteurs.en_cours],
    ['/reponses', 'Réponses', Inbox, reponses], ['/agenda', 'Agenda', CalendarDays], null,
    ['/cv', 'CV et lettres', FileText], ['/entrainement', 'Entraînement', BookOpenCheck], ['/marche', 'Marché', ChartColumn], null, ['/profil', 'Mon profil', UserRound], ['/reglages', 'Réglages', Settings],
  ]
  return (
    <div className="cadre">
      <div className="menu-mobile">
        <button type="button" aria-label="Ouvrir le menu" onClick={() => setMenu(true)}><Menu /></button>
        <Link to="/" className="marque"><Logo />Tremplin</Link>
      </div>
      {menu && <div className="voile" onClick={() => setMenu(false)} />}
      <nav className={`barre ${menu ? 'ouverte' : ''}`} aria-label="Menu principal">
        <Link to="/" className="marque"><Logo />Tremplin</Link>
        {liens.map((l, i) => l ? (
          <NavLink key={l[0]} to={l[0]} end={l[0] === '/'} className={({ isActive }) => `lien ${isActive ? 'actif' : ''}`}>
            {(([, nom, Icone, n]) => <><Icone aria-hidden />{nom}{n ? <span className="compte">{n}</span> : null}</>)(l)}
          </NavLink>
        ) : <hr key={i} />)}
        <div className="pied"><Etat /><Theme /></div>
      </nav>
      <main style={{ minWidth: 0 }}><Suspense fallback={<Chargement />}><Outlet /></Suspense></main>
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/capture" element={<Suspense fallback={<Chargement />}><Capture /></Suspense>} />
      <Route element={<Cadre />}>
        <Route index element={<Accueil />} />
        <Route path="offres/:id?" element={<Offres />} />
        <Route path="plan" element={<Plan />} />
        <Route path="entreprises/:id?" element={<Entreprises />} />
        <Route path="candidatures" element={<Candidatures />} />
        <Route path="candidatures/:id" element={<Dossier />} />
        <Route path="reponses" element={<Reponses />} />
        <Route path="agenda" element={<Agenda />} />
        <Route path="cv/:id?" element={<Atelier />} />
        <Route path="entrainement" element={<Entrainement />} />
        <Route path="marche" element={<PageMarche />} />
        <Route path="profil" element={<PageProfil />} />
        <Route path="questionnaire" element={<PageQuestionnaire />} />
        <Route path="reglages" element={<PageReglages />} />
        <Route path="*" element={<Vide titre="Cette page n'existe pas" action={<Link className="bouton" to="/">Retour au tableau de bord</Link>} />} />
      </Route>
    </Routes>
  )
}
