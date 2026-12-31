import { BadgeCheck, Building2, Check, CircleAlert, Download, ExternalLink, KeyRound, Plus, Save, Trash2, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, rafraichir, useGabarits } from '../api'
import { useCollecte } from '../App'
import { Bandeau, Bouton, Carte, Champ, Chargement, Entete, Favori, Interrupteur, montrer, Pastille, Probleme, useAction, useMessage } from '../composants/base'
import { Cases, Mots } from '../composants/Choix'
import { useReglages } from '../composants/Courrier'
import { FAVORI_ENVOYER, favoriRemplir } from '../favoris'
import { ilya, pluriel } from '../outils'
import type { AlertesMail, Entreprise, Reglages, ReponseProfil, ReponseReglages } from '../types'

const SECTIONS = [['recherche', 'Recherche'], ['sources', "Sources d'offres"], ['courriel', 'Boîte mail'], ['suivi', 'Suivi et relances'], ['notifications', 'Notifications'], ['ia', 'IA'], ['donnees', 'Données']] as const
type Section = (typeof SECTIONS)[number][0]
type Cle = 'recherche' | 'sources' | 'collecte' | 'courriel' | 'suivi' | 'notifications' | 'ia' | 'cv'

/** Section modifiable : garde un brouillon et n'enregistre que ce qui a changé. */
function useBrouillon<K extends Cle>(regl: Reglages, cle: K) {
  const { occupe, lancer } = useAction()
  const [b, setB] = useState<Partial<Reglages[K]>>({})
  const v = { ...regl[cle], ...b } as Reglages[K]
  const change = Object.keys(b).length > 0
  const enregistrer = (direct?: Partial<Reglages[K]>, message = 'Réglages enregistrés.') => lancer('enregistrer', async () => {
    await api(`/reglages/${cle}`, { methode: 'PATCH', corps: direct ?? b })
    await rafraichirTout()
    setB({})
    return true
  }, message)
  const barre = change && <div className="barre-enregistrer"><span className="etire">Modifications non enregistrées</span><Bouton variante="discret" petit onClick={() => setB({})}>Annuler</Bouton><Bouton variante="plein" petit icone={Save} occupe={!!occupe} onClick={() => enregistrer()}>Enregistrer</Bouton></div>
  return { v, poser: (x: Partial<Reglages[K]>) => setB({ ...b, ...x }), enregistrer, barre, occupe }
}
async function rafraichirTout() { rafraichir('reglages', 'offres', 'offre', 'tableau', 'marche', 'courriels'); await new Promise((r) => setTimeout(r, 120)) }

/** Champ secret : la valeur part dans le coffre du système et ne revient jamais dans la page. */
function Secret({ nom, r, aide }: { nom: string; r: ReponseReglages; aide?: ReactNode }) {
  const [v, setV] = useState('')
  const { occupe, lancer } = useAction()
  const la = r.secrets[nom]
  const envoyer = () => lancer('secret', async () => { await api(`/secrets/${nom}`, { methode: 'PUT', corps: { valeur: v } }); setV(''); rafraichir('reglages') }, `Enregistré dans le ${r.systeme.coffre}.`)
  return (
    <Champ libelle={r.noms_secrets[nom]} aide={aide}>
      <div className="rang fixe">
        <input type="password" autoComplete="off" value={v} placeholder={la ? 'Enregistré. Saisis une nouvelle valeur pour la remplacer.' : ''} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && v && envoyer()} />
        {v ? <Bouton icone={KeyRound} occupe={!!occupe} onClick={envoyer}>Enregistrer</Bouton> : la ? <><Pastille ton="vert" icone={Check}>Enregistré</Pastille><Bouton icone={Trash2} nom={`Effacer : ${r.noms_secrets[nom]}`} onClick={() => lancer('secret', async () => { await api(`/secrets/${nom}`, { methode: 'DELETE' }); rafraichir('reglages') }, `Effacé du ${r.systeme.coffre}.`)} /></> : null}
      </div>
    </Champ>
  )
}

function Recherche({ r }: { r: ReponseReglages }) {
  const { v, poser, barre } = useBrouillon(r.reglages, 'recherche')
  const cv = useBrouillon(r.reglages, 'cv')
  const { data: g } = useGabarits()
  return (
    <>
      <Carte titre="Ce que tu cherches"><div className="formulaire">
        <div className="champ"><span>Métiers</span><Cases options={r.familles} valeurs={v.familles} changer={(familles) => poser({ familles })} /></div>
        <div className="champ"><span>Contrats</span><Cases options={r.contrats.map((c) => ({ cle: c, nom: c }))} valeurs={v.contrats} changer={(contrats) => poser({ contrats })} /></div>
        <div className="colonnes"><Champ libelle="Ton expérience, en années" aide="Compte aussi l'alternance. Les offres qui demandent beaucoup plus sont plafonnées."><input type="number" min={0} max={40} step={0.5} value={v.experience_ans} onChange={(e) => poser({ experience_ans: Number(e.target.value) })} /></Champ><Champ libelle="Ta ville" aide="Sert à calculer les distances."><input value={v.domicile} onChange={(e) => poser({ domicile: e.target.value })} /></Champ></div>
        <div className="champ"><span>Régions</span><Cases options={r.regions} valeurs={v.regions} changer={(regions) => poser({ regions })} /></div>
        <Interrupteur actif={v.teletravail_ok} changer={(teletravail_ok) => poser({ teletravail_ok })} libelle="Accepter le télétravail total hors de ces régions" />
      </div></Carte>
      <Carte titre="Affiner"><div className="formulaire">
        <div className="champ"><span>Mots cherchés sur les sites d'emploi</span><Mots valeurs={v.mots_cles} changer={(mots_cles) => poser({ mots_cles })} placeholder="Ajouter, puis Entrée" /></div>
        <div className="champ"><span>Masquer les offres qui contiennent</span><Mots valeurs={v.mots_exclus} changer={(mots_exclus) => poser({ mots_exclus })} placeholder="Ex. : SAP, déplacements" /></div>
        <div className="champ"><span>Entreprises à écarter</span><Mots valeurs={v.entreprises_exclues} changer={(entreprises_exclues) => poser({ entreprises_exclues })} placeholder="Nom de l'entreprise" /></div>
        <Champ libelle={`Me prévenir à partir d'un score de ${v.seuil_alerte}`}><input type="range" min={40} max={95} step={5} value={v.seuil_alerte} onChange={(e) => poser({ seuil_alerte: Number(e.target.value) })} /></Champ>
      </div></Carte>
      <Carte titre="Présentation de tes CV"><div className="colonnes">
        <Champ libelle="Modèle par défaut"><select value={cv.v.gabarit} onChange={(e) => cv.enregistrer({ gabarit: e.target.value })}>{g?.gabarits.map((x) => <option key={x.cle} value={x.cle}>{x.nom.split(',')[0]}</option>)}</select></Champ>
        <Champ libelle="Couleur par défaut"><input type="color" value={cv.v.couleur} onChange={(e) => cv.poser({ couleur: e.target.value })} onBlur={() => cv.enregistrer()} /></Champ>
        <Champ libelle="Langue des CV, lettres et messages" aide="Pour une seule candidature, change-la dans son dossier."><select value={cv.v.langue} onChange={(e) => cv.enregistrer({ langue: e.target.value as 'fr' | 'offre' })}><option value="fr">Toujours en français</option><option value="offre">Celle de l'annonce</option></select></Champ>
      </div></Carte>
      {barre}
    </>
  )
}

const SOURCES: { cle: string; nom: string; aide: string; secrets?: string[]; lien?: [string, string] }[] = [
  { cle: 'entreprises', nom: 'Pages carrières des entreprises', aide: "Lues directement chez l'employeur. Aucune inscription." },
  { cle: 'arbeitnow', nom: 'Arbeitnow', aide: 'Offres européennes, surtout en anglais. Aucune inscription.' },
  { cle: 'jobicy', nom: 'Jobicy', aide: 'Offres en télétravail. Aucune inscription.' },
  { cle: 'adzuna', nom: 'Adzuna', aide: 'Regroupe des milliers d’annonces françaises. Clé gratuite, deux minutes : la source la plus utile à ajouter.', secrets: ['adzuna_id', 'adzuna_cle'], lien: ['https://developer.adzuna.com/signup', 'Créer ma clé'] },
  { cle: 'france_travail', nom: 'France Travail', aide: "L'accès à l'API est soumis à autorisation et rarement donné à un particulier.", secrets: ['ft_id', 'ft_secret'], lien: ['https://francetravail.io', 'Voir les conditions'] },
  { cle: 'service_public', nom: 'Choisir le service public', aide: 'Postes de la fonction publique. Télécharge un fichier de 150 Mo à chaque collecte.' },
]

function Sources({ r }: { r: ReponseReglages }) {
  const { v, enregistrer } = useBrouillon(r.reglages, 'sources')
  const coll = useBrouillon(r.reglages, 'collecte')
  const { data: c } = useCollecte()
  const { data: p } = useQuery({ queryKey: ['profil'], queryFn: () => api<ReponseProfil>('/profil') })
  const { occupe, lancer } = useAction()
  const dire = useMessage()
  const [page, setPage] = useState({ url: '', nom: '' })
  const [q, setQ] = useState('')
  const passage = c?.passages[0]
  const entreprises = [...r.reglages.entreprises].sort((a, b) => a.nom.localeCompare(b.nom, 'fr')).filter((e) => e.nom.toLowerCase().includes(q.toLowerCase()))
  const cible = (e: Entreprise) => `/entreprises/${e.type}/${encodeURIComponent(e.slug)}`
  const suivre = () => lancer('suivre', async () => {
    const x = await api<{ entreprise: Entreprise; lues: number; ajoutees: number }>('/entreprises', { corps: page })
    setPage({ url: '', nom: '' }); rafraichir('reglages', 'offres', 'tableau')
    dire(`${x.entreprise.nom} suivie : ${pluriel(x.lues, 'annonce lue', 'annonces lues')}, ${pluriel(x.ajoutees, 'offre data ajoutée', 'offres data ajoutées')}.`)
  })
  return (
    <>
      <Carte titre="D'où viennent les offres">
        <div className="pile" style={{ gap: 16 }}>{SOURCES.map((s) => (
          <div key={s.cle} className="pile s"><div className="rang fixe haut"><div className="etire"><Interrupteur actif={v[s.cle]} changer={(x) => enregistrer({ [s.cle]: x }, x ? `${s.nom} : activé.` : `${s.nom} : désactivé.`)} libelle={<b>{s.nom}</b>} aide={s.aide} /></div>{s.lien && <a className="petit" href={s.lien[0]} target="_blank" rel="noreferrer">{s.lien[1]}</a>}</div>
            {s.secrets && v[s.cle] && <div className="colonnes" style={{ paddingLeft: 47 }}>{s.secrets.map((n) => <Secret key={n} nom={n} r={r} />)}</div>}</div>
        ))}</div>
      </Carte>
      <Carte titre="Deux favoris pour ton navigateur"><p style={{ maxWidth: '70ch' }}>Glisse ces boutons dans la barre de favoris de ton navigateur. Ils agissent sur la page que tu regardes, seulement quand tu cliques dessus.</p>
        <div className="pile" style={{ marginTop: 14, gap: 14 }}>
          <div className="rang fixe haut"><span style={{ width: 190, flex: 'none' }}><Favori code={FAVORI_ENVOYER} nom="Envoyer à Tremplin" /></span><span className="petit">Sur une annonce LinkedIn, Indeed, Welcome to the Jungle ou autre : Tremplin récupère le texte et calcule le score. <span className="doux">Si la description est mal lue, sélectionne-la avant de cliquer.</span></span></div>
          {p && <div className="rang fixe haut"><span style={{ width: 190, flex: 'none' }}><Favori code={favoriRemplir(p.profil)} nom="Remplir avec Tremplin" /></span><span className="petit">Sur un formulaire de candidature : il écrit ton nom, ton e-mail, ton téléphone, tes liens et ta ville dans les champs vides. Il n'envoie rien. <span className="doux">Il contient tes coordonnées du moment : glisse-le à nouveau si tu les changes.</span></span></div>}
        </div>
      </Carte>
      <Carte titre="Rythme"><div className="rang"><Interrupteur actif={coll.v.auto} changer={(auto) => coll.enregistrer({ auto })} libelle="Chercher automatiquement" /><select aria-label="Intervalle" style={{ width: 'auto' }} disabled={!coll.v.auto} value={coll.v.intervalle_h} onChange={(e) => coll.enregistrer({ intervalle_h: Number(e.target.value) })}>{[3, 6, 12, 24].map((h) => <option key={h} value={h}>toutes les {h} heures</option>)}</select>{r.taches.collecte && <span className="doux petit">Prochaine collecte {ilya(r.taches.collecte)}</span>}</div>
        {passage?.detail && <details className="repli" style={{ marginTop: 10 }}><summary>Dernière collecte : {pluriel(passage.lues, 'annonce lue', 'annonces lues')}, {pluriel(passage.retenues, 'offre data', 'offres data')}, {pluriel(passage.nouvelles, 'nouvelle')}</summary><div className="defile" style={{ maxHeight: 320 }}><table className="donnees"><thead><tr><th>Source</th><th className="num">Lues</th><th className="num">Data</th><th className="num">Nouvelles</th><th>État</th></tr></thead><tbody>{passage.detail.map((d) => <tr key={d.nom}><td>{d.nom}</td><td className="num">{d.lues}</td><td className="num">{d.retenues}</td><td className="num">{d.nouvelles}</td><td className="petit">{d.erreur ? <span style={{ color: 'var(--orange)' }}>{d.erreur}</span> : 'OK'}</td></tr>)}</tbody></table></div></details>}
      </Carte>
      <Carte titre={`Entreprises suivies (${r.reglages.entreprises.filter((e) => e.actif).length})`} action={<input type="search" aria-label="Filtrer les entreprises" placeholder="Filtrer" style={{ width: 170 }} value={q} onChange={(e) => setQ(e.target.value)} />}>
        <div className="rang" style={{ marginBottom: 14 }}><input type="url" aria-label="Page carrières" className="etire" style={{ width: 'auto', minWidth: 240 }} placeholder="https://jobs.lever.co/entreprise" value={page.url} onChange={(e) => setPage({ ...page, url: e.target.value })} /><input aria-label="Nom de l'entreprise" style={{ width: 170 }} placeholder="Nom (facultatif)" value={page.nom} onChange={(e) => setPage({ ...page, nom: e.target.value })} /><Bouton icone={Plus} occupe={occupe === 'suivre'} disabled={!page.url} onClick={suivre}>Suivre</Bouton></div>
        <p className="doux petit" style={{ marginBottom: 12 }}>Fonctionne avec les pages Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Workable et Teamtailor.</p>
        <div className="entreprises">{entreprises.map((e) => <div key={e.type + e.slug} className="rang fixe"><label className="case etire"><input type="checkbox" checked={e.actif} onChange={(x) => lancer('ent', async () => { await api(cible(e), { methode: 'PATCH', corps: { actif: x.target.checked } }); rafraichir('reglages') })} /><span className="coupe">{e.nom}</span></label><Bouton petit variante="discret" icone={X} nom={`Ne plus suivre ${e.nom}`} onClick={() => lancer('ent', async () => { await api(cible(e), { methode: 'DELETE' }); rafraichir('reglages') })} /></div>)}</div>
        {!entreprises.length && <p className="doux"><Building2 size={15} /> Aucune entreprise à ce nom.</p>}
      </Carte>
    </>
  )
}

const BOITES: Record<string, { nom: string; imap_hote: string; smtp_hote: string; smtp_port: number; securite: string; aide: ReactNode }> = {
  gmail: { nom: 'Gmail', imap_hote: 'imap.gmail.com', smtp_hote: 'smtp.gmail.com', smtp_port: 465, securite: 'ssl', aide: <>Google demande un mot de passe d'application : active la validation en deux étapes, puis <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">crée-le ici</a> et colle les 16 lettres. Ton vrai mot de passe ne marche pas.</> },
  icloud: { nom: 'iCloud', imap_hote: 'imap.mail.me.com', smtp_hote: 'smtp.mail.me.com', smtp_port: 587, securite: 'starttls', aide: <>Crée un mot de passe pour application sur <a href="https://account.apple.com" target="_blank" rel="noreferrer">account.apple.com</a>, rubrique Connexion et sécurité.</> },
  yahoo: { nom: 'Yahoo', imap_hote: 'imap.mail.yahoo.com', smtp_hote: 'smtp.mail.yahoo.com', smtp_port: 465, securite: 'ssl', aide: 'Crée un mot de passe d’application dans la sécurité de ton compte Yahoo.' },
  autre: { nom: 'Autre', imap_hote: '', smtp_hote: '', smtp_port: 465, securite: 'ssl', aide: "Renseigne les serveurs indiqués par ton fournisseur. Outlook et Hotmail n'acceptent plus ce mode de connexion : utilise plutôt une autre adresse, ou colle les réponses à la main." },
}

function Alertes({ actif, changer }: { actif: boolean; changer: (v: boolean) => void }) {
  const { data: d } = useQuery({ queryKey: ['alertes'], queryFn: () => api<AlertesMail>('/courriels/alertes') })
  const recues = Object.entries(d?.recues ?? {})
  return (
    <Carte titre="Tes alertes emploi" action={d && d.total > 0 ? <Pastille ton="vert" icone={Check}>{pluriel(d.total, 'offre reçue', 'offres reçues')}</Pastille> : undefined}>
      <p className="doux" style={{ marginBottom: 14 }}>Tremplin ne parcourt ni LinkedIn, ni Indeed, ni HelloWork, ni l'Apec. Mais ces sites t'écrivent si tu crées une alerte. Tremplin lit alors ces messages, en tire l'intitulé, l'entreprise, la ville et le lien, et les range avec les autres offres.</p>
      <Interrupteur actif={actif} changer={changer} libelle="Ajouter les offres de mes alertes" aide={recues.length ? `Déjà reçues : ${recues.map(([nom, n]) => `${nom} ${n}`).join(', ')}.` : 'Seulement les métiers de la data. Les alertes de plus de trois semaines sont laissées de côté.'} />
      <h3 style={{ margin: '20px 0 4px', fontSize: '1rem' }}>Créer une alerte</h3>
      <p className="doux petit">Choisis l'envoi quotidien, avec l'adresse connectée à Tremplin. Deux alertes par site suffisent.</p>
      <div style={{ marginTop: 6 }}>{d?.recherches.map((x) => (
        <div key={x.site} className="tache souple"><span className="etire"><span className="fort">{x.site}</span><span className="doux petit" style={{ display: 'block' }}>{x.aide}</span></span><span className="rang serre">{x.liens.map((l) => <a key={l.nom} className="bouton s" href={l.url} target="_blank" rel="noreferrer"><ExternalLink aria-hidden />{l.nom}</a>)}</span></div>
      ))}</div>
    </Carte>
  )
}

function Courriel({ r }: { r: ReponseReglages }) {
  const { v, poser, enregistrer, barre } = useBrouillon(r.reglages, 'courriel')
  const { occupe, lancer } = useAction()
  const [test, setTest] = useState<{ ok: boolean; lecture: string | null; envoi: string | null } | null>(null)
  const boite = Object.entries(BOITES).find(([k, b]) => k !== 'autre' && b.imap_hote === v.imap_hote)?.[0] ?? 'autre'
  const tester = () => lancer('tester', async () => { setTest(null); if (barre) await enregistrer(undefined, 'Adresse enregistrée.'); const t = await api<{ ok: boolean; lecture: string | null; envoi: string | null }>('/courriels/tester', { methode: 'POST' }); setTest(t); if (!t.lecture && !r.reglages.courriel.actif) await enregistrer({ actif: true }, 'Boîte connectée. Le premier relevé commence.') })
  return (
    <>
      <Carte titre="Connecter ta boîte" action={v.actif ? <Pastille ton="vert" icone={Check}>Relevée toutes les {v.intervalle_min} min</Pastille> : <Pastille>Non connectée</Pastille>}><div className="formulaire">
        <div className="colonnes"><Champ libelle="Fournisseur"><select value={boite} onChange={(e) => { const { nom: _n, aide: _a, ...b } = BOITES[e.target.value]; poser(b) }}>{Object.entries(BOITES).map(([k, b]) => <option key={k} value={k}>{b.nom}</option>)}</select></Champ><Champ libelle="Adresse"><input type="email" autoComplete="off" value={v.adresse} placeholder="prenom.nom@gmail.com" onChange={(e) => poser({ adresse: e.target.value.trim() })} /></Champ><Champ libelle="Nom affiché"><input value={v.nom} placeholder="Celui de ton profil" onChange={(e) => poser({ nom: e.target.value })} /></Champ></div>
        {boite === 'autre' && <div className="colonnes"><Champ libelle="Serveur de lecture (IMAP)"><input value={v.imap_hote} onChange={(e) => poser({ imap_hote: e.target.value.trim() })} /></Champ><Champ libelle="Port"><input type="number" value={v.imap_port} onChange={(e) => poser({ imap_port: Number(e.target.value) })} /></Champ><Champ libelle="Serveur d'envoi (SMTP)"><input value={v.smtp_hote} onChange={(e) => poser({ smtp_hote: e.target.value.trim() })} /></Champ><Champ libelle="Port"><input type="number" value={v.smtp_port} onChange={(e) => poser({ smtp_port: Number(e.target.value) })} /></Champ><Champ libelle="Sécurité"><select value={v.securite} onChange={(e) => poser({ securite: e.target.value })}><option value="ssl">SSL</option><option value="starttls">STARTTLS</option></select></Champ></div>}
        <Secret nom="courriel_mdp" r={r} aide={BOITES[boite].aide} />
        <div className="rang"><Bouton variante="plein" icone={BadgeCheck} occupe={occupe === 'tester'} disabled={!v.adresse || !r.secrets.courriel_mdp} onClick={tester}>Tester et connecter</Bouton>{v.actif && <Bouton onClick={() => enregistrer({ actif: false }, 'Boîte déconnectée. Tes messages déjà lus restent ici.')}>Déconnecter</Bouton>}{!r.secrets.courriel_mdp && <span className="doux petit">Enregistre d'abord ton mot de passe d'application.</span>}</div>
        {test && <Bandeau ton={test.ok ? 'vert' : 'orange'}><div>{test.lecture ? `Lecture : ${test.lecture}` : 'Lecture : tout va bien.'}</div><div>{test.envoi ? `Envoi : ${test.envoi}` : 'Envoi : tout va bien.'}</div></Bandeau>}
      </div></Carte>
      <Alertes actif={v.alertes} changer={(alertes) => poser({ alertes })} />
      <Carte titre="Ce que Tremplin fait de tes messages"><ul className="pile s puces"><li>Il ouvre ta boîte en lecture seule : rien n'est marqué comme lu, déplacé ou supprimé.</li><li>Il garde seulement les messages liés à une candidature, sur cet ordinateur. D'une alerte, il ne garde que les offres.</li><li>Ton mot de passe est dans le {r.systeme.coffre}, pas dans un fichier.</li><li>Aucun e-mail ne part sans que tu cliques sur « Envoyer maintenant ».</li></ul>
        <div className="formulaire" style={{ marginTop: 18 }}><div className="colonnes"><Champ libelle="Relever toutes les (minutes)"><input type="number" min={3} max={240} value={v.intervalle_min} onChange={(e) => poser({ intervalle_min: Number(e.target.value) })} /></Champ><Champ libelle="Premier relevé, jours en arrière"><input type="number" min={1} max={180} value={v.historique_jours} onChange={(e) => poser({ historique_jours: Number(e.target.value) })} /></Champ></div>
          <Interrupteur actif={v.maj_auto} changer={(maj_auto) => poser({ maj_auto })} libelle="Mettre à jour les statuts sans me demander" aide="Seulement quand la lecture du message est sûre. Sinon, Tremplin te pose la question dans Réponses." /></div>
      </Carte>
      {barre}
    </>
  )
}

function Suivi({ r }: { r: ReponseReglages }) {
  const { v, poser, barre } = useBrouillon(r.reglages, 'suivi')
  const n = (k: keyof typeof v, libelle: string, aide: string) => <Champ libelle={libelle} aide={aide}><input type="number" min={1} max={365} value={v[k]} onChange={(e) => poser({ [k]: Number(e.target.value) })} /></Champ>
  return <><Carte titre="Relances"><div className="colonnes">{n('relance_jours', 'Première relance après (jours)', 'Une semaine est un bon rythme.')}{n('relance2_jours', 'Deuxième relance après (jours)', 'Comptés après la première.')}{n('sans_reponse_jours', 'Classer « sans réponse » après (jours)', 'Tu pourras toujours la rouvrir.')}</div></Carte><Carte titre="Objectif"><div className="colonnes">{n('objectif_semaine', 'Candidatures par semaine', 'Affiché sur le tableau de bord.')}</div></Carte>{barre}</>
}

function Notifs({ r }: { r: ReponseReglages }) {
  const { v, enregistrer } = useBrouillon(r.reglages, 'notifications')
  const { occupe, lancer } = useAction()
  const tester = (canal: string, ok: string) => lancer(canal, () => api('/notifications/tester', { corps: { canal } }), ok)
  return (
    <Carte titre="Comment te prévenir"><div className="pile" style={{ gap: 20 }}>
      <div className="rang fixe haut"><div className="etire"><Interrupteur actif={v.macos} changer={(macos) => enregistrer({ macos })} libelle="Notifications de l'ordinateur" aide="Réponse reçue, offre au-dessus de ton seuil, relance à faire, entretien demain." /></div><Bouton petit occupe={occupe === 'macos'} onClick={() => tester('macos', `Envoyée. Si rien ne s'affiche, ${r.systeme.notifications}.`)}>Tester</Bouton></div>
      <div className="pile"><div className="rang fixe haut"><div className="etire"><Interrupteur actif={v.discord} changer={(discord) => enregistrer({ discord })} libelle="Discord, pour les recevoir sur ton téléphone" aide="Dans ton serveur : Paramètres du salon, Intégrations, Webhooks, Nouveau, puis copie l'adresse." /></div><Bouton petit occupe={occupe === 'discord'} disabled={!r.secrets.discord_webhook} onClick={() => tester('discord', 'Message envoyé sur Discord.')}>Tester</Bouton></div>{v.discord && <div style={{ paddingLeft: 47 }}><Secret nom="discord_webhook" r={r} /></div>}</div>
      <div className="rang fixe haut"><div className="etire"><Interrupteur actif={v.resume_mail} changer={(resume_mail) => enregistrer({ resume_mail })} desactive={!r.secrets.courriel_mdp} libelle="Résumé du matin par e-mail" aide={r.secrets.courriel_mdp ? 'Les nouvelles offres et ce que tu as à faire, envoyés à ta propre adresse.' : "Connecte d'abord ta boîte mail."} /></div>{v.resume_mail && <><input type="time" aria-label="Heure du résumé" style={{ width: 'auto' }} defaultValue={v.heure_resume} onBlur={(e) => e.target.value !== v.heure_resume && enregistrer({ heure_resume: e.target.value })} /><Bouton petit occupe={occupe === 'resume'} onClick={() => tester('resume', "Résumé envoyé à ton adresse.")}>Tester</Bouton></>}</div>
      <p className="doux petit" style={{ maxWidth: '72ch' }}>Tremplin te prévient tant qu'il tourne, même si cette page est fermée. Pour qu'il démarre avec ta session, lance <span className="mono">{r.systeme.demarrage.activer}</span> dans son dossier. Pour arrêter : <span className="mono">{r.systeme.demarrage.arreter}</span>.</p>
    </div></Carte>
  )
}

function Ia({ r }: { r: ReponseReglages }) {
  const { v, enregistrer } = useBrouillon(r.reglages, 'ia')
  const choix: [string, string, ReactNode, boolean][] = [
    ['aucun', 'Sans IA', 'Les CV, les lettres et les fiches sont construits par des règles. Gratuit, immédiat, rien ne sort de ton ordinateur.', true],
    ['claude_code', 'Claude Code, déjà installé', <>Utilise l'abonnement Claude connecté dans le terminal. Si la connexion a expiré : <span className="mono">claude auth login</span>.</>, r.ia.claude_code],
    ['api', 'API Claude', 'Facturée à l’usage sur la Console Anthropic. Colle ta clé ci-dessous, ou connecte-toi avec l’outil ant.', true],
  ]
  return (
    <>
      <Carte titre="Reformuler avec l'IA"><div className="pile">{choix.map(([k, nom, aide, possible]) => <label key={k} className="case"><input type="radio" name="moteur" checked={v.moteur === k} disabled={!possible} onChange={() => enregistrer({ moteur: k })} /><span><b>{nom}</b>{!possible && ' (introuvable sur cet ordinateur)'}<small className="petit">{aide}</small></span></label>)}</div>
        {v.moteur === 'api' && <div style={{ marginTop: 16 }}><Secret nom="anthropic_cle" r={r} aide={<>Se crée sur <a href="https://platform.claude.com/settings/keys" target="_blank" rel="noreferrer">platform.claude.com</a>. Le modèle utilisé conserve les échanges 30 jours.</>} /></div>}
      </Carte>
      {v.moteur !== 'aucun' && <><Carte titre="Tes réponses aux recruteurs"><Interrupteur actif={v.courriels} changer={(courriels) => enregistrer({ courriels })} libelle="Demander à l'IA de lire les réponses ambiguës" aide="Le texte de ces messages est alors envoyé à Claude. Désactivé, seules les règles locales les lisent." /></Carte>
        <Bandeau>Quand tu coches « Reformuler avec l'IA », ton profil et l'annonce sont envoyés à Claude. Chaque phrase revient passée au crible : si elle cite un outil ou un chiffre absent de ton profil, elle est écartée.</Bandeau></>}
    </>
  )
}

function Donnees({ r }: { r: ReponseReglages }) {
  return (
    <>
      <Carte titre="Exporter"><div className="pile" style={{ gap: 14 }}>
        <div className="rang"><span className="etire"><b>Modèle Power BI</b><span className="doux petit" style={{ display: 'block' }}>Tes candidatures et les offres en étoile, avec les mesures DAX prêtes à coller. Un projet de plus à montrer.</span></span><a className="bouton" href="/api/export/powerbi.zip" download><Download />Télécharger</a></div>
        <div className="rang"><span className="etire"><b>Candidatures</b><span className="doux petit" style={{ display: 'block' }}>Un fichier CSV qui s'ouvre dans Excel.</span></span><a className="bouton" href="/api/export/candidatures.csv" download><Download />Télécharger</a></div>
        <div className="rang"><span className="etire"><b>Sauvegarde complète</b><span className="doux petit" style={{ display: 'block' }}>Base et documents, sans tes mots de passe. Une copie de la base est aussi faite chaque jour dans donnees/sauvegardes.</span></span><a className="bouton" href="/api/export/sauvegarde.zip" download><Download />Télécharger</a></div>
      </div></Carte>
      <Carte titre="État"><ul className="pile s">
        <li className="rang serre">{r.latex ? <Check size={16} style={{ color: 'var(--vert)' }} /> : <CircleAlert size={16} style={{ color: 'var(--rouge)' }} />}Moteur LaTeX {r.latex ? 'installé' : 'absent'}</li>
        <li className="rang serre">{Object.values(r.taches).some(Boolean) ? <Check size={16} style={{ color: 'var(--vert)' }} /> : <CircleAlert size={16} style={{ color: 'var(--orange)' }} />}Tâches de fond {Object.values(r.taches).some(Boolean) ? 'actives tant que Tremplin tourne' : 'arrêtées'}</li>
        <li className="rang serre"><Check size={16} style={{ color: 'var(--vert)' }} />Accessible seulement depuis cet ordinateur</li>
      </ul></Carte>
    </>
  )
}

export default function PageReglages() {
  const [params, setParams] = useSearchParams()
  const { data: r, error, refetch } = useReglages()
  const section = (SECTIONS.some(([k]) => k === params.get('section')) ? params.get('section') : 'recherche') as Section
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!r) return <Chargement />
  return (
    <div className="page">
      <Entete titre="Réglages" />
      <div className="sommaire">
        <nav aria-label="Sections des réglages">{SECTIONS.map(([k, n]) => <button key={k} type="button" aria-current={k === section} ref={k === section ? montrer : undefined} onClick={() => setParams({ section: k }, { replace: true })}>{n}</button>)}</nav>
        <div className="pile" style={{ gap: 16 }} key={section}>
          {section === 'recherche' && <Recherche r={r} />}{section === 'sources' && <Sources r={r} />}{section === 'courriel' && <Courriel r={r} />}{section === 'suivi' && <Suivi r={r} />}{section === 'notifications' && <Notifs r={r} />}{section === 'ia' && <Ia r={r} />}{section === 'donnees' && <Donnees r={r} />}
        </div>
      </div>
    </div>
  )
}
