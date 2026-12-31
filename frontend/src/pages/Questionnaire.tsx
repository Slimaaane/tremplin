import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BadgeCheck, Check, ExternalLink, FileText, FolderGit2, Plus, RotateCcw, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Bandeau, Bouton, Carte, Champ, Chargement, Entete, Interrupteur, montrer, Pastille, Probleme, Segments, useAction, useRetard, useSauvegarde } from '../composants/base'
import { Bascules, Mots } from '../composants/Choix'
import { euros, pluriel } from '../outils'
import type { Certification, TexteBi } from '../types'

type CleEtape = 'recherche' | 'chiffres' | 'travail' | 'outils' | 'preuves' | 'liens'
type Unite = '' | 'minute' | 'heure' | 'jour' | 'semaine'
interface ReponseChiffre { valeur: string; precision: '' | 'environ' | 'plus'; unite: Unite; apres: string; unite_apres: Unite }
interface Chiffre {
  id: string; ou: string; projet: boolean; origine: TexteBi; actuel: TexteBi; deja: boolean; etat: 'a_faire' | 'fait' | 'passe'; reponses: Record<string, ReponseChiffre>
  mesures: { cle: string; question: string; exemple: string; duree: boolean }[]
}
interface Mesures { couverture: number; score: number; fortes: number }
type Teletravail = 'indifferent' | 'partiel' | 'frequent' | 'sur_site' | 'total'
type Groupe = 'relation' | 'donnees' | 'plateforme'
interface Etat {
  etapes: { cle: CleEtape; titre: string; faite: boolean; nb: number; total: number }[]
  effet: { offres: number; avant: Mesures; maintenant: Mesures }; offres_metier: number
  recherche: {
    salaire_min: number; salaire_cible: number; regions: string[]; familles: string[]; contrats: string[]; entreprises_exclues: string[]; teletravail: Teletravail | null
    mobilite: { vehicule: boolean; demenager: boolean }; mobilite_dite: boolean; disponibilite: string; ville: string; permis: string; phrase_salaire: string; phrase_mobilite: string
  }
  reperes: { lieu: string; bas: number; haut: number; source: string; url: string }[]
  salaires_lus: { id: number; titre: string; entreprise: string; bas: number; haut: number | null; experience: number | null }[]
  familles: { cle: string; nom: string }[]; regions: { cle: string; nom: string }[]; chiffres: Chiffre[]
  travail: { poste: string; cles: string[]; textes: Record<Groupe, TexteBi | null>; groupes: { cle: Groupe; titre: string; activites: { cle: string; question: string; nb: number }[] }[] }
  outils: { nom: string; categorie: string; nb: number; reponse: number | null; notions: boolean }[]
  certifications: { liste: Certification[]; suggestions: { nom: string; organisme: string; note: string }[] }
  anglais: { niveau: string; phrase: string }
  liens: { projets: { id: string; nom: string; lien: string }[]; site: string; github: string; motivation: TexteBi }
}
/** `vite` applique la réponse à l'écran sans attendre : deux clics rapprochés partent ainsi du bon état. */
type Envoyer = (chemin: string, corps: unknown, methode?: 'PUT' | 'POST', vite?: (d: Etat) => Etat) => Promise<Etat | undefined>

export const cleQuestionnaire = ['questionnaire']

/** Champ enregistré quand on en sort, ou avec Entrée. */
function Saisie({ valeur, enregistrer, ...reste }: { valeur: string; enregistrer: (v: string) => void } & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'onBlur'>) {
  const [v, setV] = useState(valeur)
  useEffect(() => setV(valeur), [valeur])
  const finir = () => { if (v.trim() !== valeur) enregistrer(v.trim()) }
  return <input {...reste} value={v} onChange={(e) => setV(e.target.value)} onBlur={finir} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); finir() } }} />
}

function Bilingue({ v, changer, sortir, nom, lignes = 3 }: { v: TexteBi; changer: (v: TexteBi) => void; sortir?: () => void; nom: string; lignes?: number }) {
  return (
    <div className="bi">
      {(['fr', 'en'] as const).map((l) => (
        <div key={l} data-langue={l.toUpperCase()}><textarea rows={lignes} lang={l} style={{ minHeight: 0 }} aria-label={`${nom}, ${l === 'fr' ? 'français' : 'anglais'}`} placeholder={l === 'en' ? 'Version anglaise' : ''} value={v[l]} onChange={(e) => changer({ ...v, [l]: e.target.value })} onBlur={sortir} /></div>
      ))}
    </div>
  )
}

function Effet({ e }: { e: Etat['effet'] }) {
  const lignes: [string, keyof Mesures, string][] = [['Mots-clés des offres présents dans ton profil', 'couverture', ' %'], ['Score moyen', 'score', ''], ['Offres à 75 ou plus', 'fortes', '']]
  return (
    <div className="mesures trois" aria-live="polite">
      {lignes.map(([nom, k, unite]) => {
        const ecart = e.maintenant[k] - e.avant[k]
        return <div key={k} className="mesure"><b>{e.maintenant[k]}{unite}</b><span>{nom}</span> <small className={ecart > 0 ? 'hausse' : ecart < 0 ? '' : 'cache'}>{ecart > 0 ? '+' : ''}{ecart}{unite && ' points'} depuis le début</small></div>
      })}
    </div>
  )
}

// ------------------------------------------------------------- 1. recherche

const RYTHMES: { cle: Teletravail; nom: string }[] = [{ cle: 'indifferent', nom: 'Peu importe' }, { cle: 'sur_site', nom: 'Sur site' }, { cle: 'partiel', nom: '1 à 2 jours' }, { cle: 'frequent', nom: '3 jours ou plus' }, { cle: 'total', nom: 'Total' }]

function Reperes({ d }: { d: Etat }) {
  const min = 28000, max = 52000, place = (n: number) => `${(100 * (Math.min(max, Math.max(min, n)) - min)) / (max - min)}%`
  const { salaire_min: bas, salaire_cible: haut } = d.recherche
  return (
    <div className="reperes" role="group" aria-label="Repères de salaire pour 0 à 2 ans d'expérience">
      {d.reperes.map((r) => (
        <div key={r.url} className="repere">
          <a href={r.url} target="_blank" rel="noreferrer" className="petit">{r.source}</a>
          <span className="piste"><i style={{ left: place(r.bas), right: `calc(100% - ${place(r.haut)})` }} />{bas > 0 && <em style={{ left: place(bas), right: `calc(100% - ${place(Math.max(haut, bas))})` }} />}</span>
          <span className="petit chiffres">{euros(r.bas)} à {euros(r.haut)}<span className="doux">, {r.lieu}</span></span>
        </div>
      ))}
      <p className={`doux mini ${bas > 0 ? '' : 'cache'}`}>La zone encadrée est ta fourchette.</p>
    </div>
  )
}

function Recherche({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const r = d.recherche
  const mettre = (x: Partial<Etat['recherche']>) => envoyer('/recherche', x, 'PUT', (a) => ({ ...a, recherche: { ...a.recherche, ...x } }))
  const argent = (v: string) => { const n = Number(v.replace(/[^\d]/g, '')); return n > 0 && n < 1000 ? n * 1000 : n }
  return <>
    <Carte titre="Ton salaire">
      <div className="formulaire">
        <div className="colonnes">
          <Champ libelle="Ton minimum, brut par an" aide="En dessous, l'offre passe en bas de la liste."><Saisie inputMode="numeric" placeholder="38 000" valeur={r.salaire_min ? r.salaire_min.toLocaleString('fr') : ''} enregistrer={(v) => mettre({ salaire_min: argent(v) })} /></Champ>
          <Champ libelle="Ton objectif, brut par an" aide="Le haut de la fourchette que tu annonces."><Saisie inputMode="numeric" placeholder="42 000" valeur={r.salaire_cible ? r.salaire_cible.toLocaleString('fr') : ''} enregistrer={(v) => mettre({ salaire_cible: argent(v) })} /></Champ>
        </div>
        <div className="superpose">
          <div className={r.salaire_min || r.salaire_cible ? 'cache' : ''}><Bandeau action={<Bouton petit onClick={() => mettre({ salaire_min: 38000, salaire_cible: 42000 })}>Reprendre</Bouton>}>Point de départ raisonnable pour un premier CDI à Paris après deux ans d'alternance : 38&nbsp;000 à 42&nbsp;000&nbsp;€.</Bandeau></div>
          <div className={r.salaire_min || r.salaire_cible ? '' : 'cache'}><Bandeau icone={FileText}><span className="doux">Dans les formulaires : </span>{r.phrase_salaire || '…'}</Bandeau></div>
        </div>
        <div><h3 style={{ marginBottom: 8 }}>Ce qui se pratique avec 0 à 2 ans d'expérience</h3><Reperes d={d} /></div>
        {d.salaires_lus.length > 0 && <details className="repli"><summary>Salaires écrits dans les offres de ta base</summary><table className="donnees"><tbody>{d.salaires_lus.map((o) => <tr key={o.id}><td><Link to={`/offres/${o.id}`}>{o.titre}</Link><span className="doux petit"> {o.entreprise}</span></td><td className="num">{o.experience ? pluriel(o.experience, 'an') : ''}</td><td className="num">{euros(o.bas)}{o.haut && o.haut !== o.bas ? ` à ${euros(o.haut)}` : ''}</td></tr>)}</tbody></table></details>}
      </div>
    </Carte>
    <Carte titre="Où tu peux travailler">
      <div className="formulaire">
        <div className="champ"><span>Régions</span><Bascules nom="Régions" options={d.regions} valeurs={r.regions} changer={(regions) => mettre({ regions })} /><small>{r.regions.length ? 'Les offres des autres régions passent en bas de la liste.' : 'Aucune région choisie : toute la France compte.'}</small></div>
        <div className="rang" style={{ gap: '10px 26px' }}>
          <Interrupteur actif={r.mobilite.vehicule} changer={(vehicule) => mettre({ mobilite: { ...r.mobilite, vehicule } })} libelle="J'ai une voiture" />
          <Interrupteur actif={r.mobilite.demenager} changer={(demenager) => mettre({ mobilite: { ...r.mobilite, demenager } })} libelle="Je peux déménager" />
          {!r.mobilite_dite && <Bouton petit icone={Check} onClick={() => mettre({ mobilite: r.mobilite })}>C'est bien ça</Bouton>}
        </div>
        {r.mobilite_dite && <p className="petit"><span className="doux">Dans les formulaires : </span>{r.phrase_mobilite}</p>}
        <div className="champ"><span>Télétravail souhaité</span><div><Segments nom="Télétravail souhaité" valeur={(r.teletravail ?? '') as Teletravail} options={RYTHMES} changer={(teletravail) => mettre({ teletravail })} /></div></div>
      </div>
    </Carte>
    <Carte titre="Les postes que tu vises">
      <div className="formulaire">
        <div className="champ"><span>Métiers</span><Bascules nom="Métiers" options={d.familles} valeurs={r.familles} changer={(familles) => familles.length && mettre({ familles })} /></div>
        <div className="champ"><span>Contrats</span><Bascules nom="Contrats" options={['CDI', 'CDD', 'Freelance'].map((c) => ({ cle: c, nom: c }))} valeurs={r.contrats} changer={(contrats) => contrats.length && mettre({ contrats })} /></div>
        <div className="champ"><span>Entreprises à ne jamais te montrer</span><Mots valeurs={r.entreprises_exclues} changer={(entreprises_exclues) => mettre({ entreprises_exclues })} placeholder="Nom, puis Entrée" /></div>
        <p className="petit"><span className="doux">Disponibilité : </span>{r.disponibilite || 'non renseignée'} <Link to="/profil?section=reponses">Changer</Link></p>
      </div>
    </Carte>
  </>
}

// -------------------------------------------------------------- 2. chiffres

const REPONSE_VIDE: ReponseChiffre = { valeur: '', precision: '', unite: '', apres: '', unite_apres: '' }
const MINUTES: Record<Unite, number> = { '': 0, minute: 1, heure: 60, jour: 1440, semaine: 10_080 }
const temps = (v: string, u: Unite) => Number(v.trim().replace(',', '.')) * MINUTES[u]
const plusLong = (r: ReponseChiffre) => r.valeur.trim() !== '' && r.apres.trim() !== '' && temps(r.apres, r.unite_apres) >= temps(r.valeur, r.unite)
const UNITES: [Unite, string][] = [['minute', 'minutes'], ['heure', 'heures'], ['jour', 'jours'], ['semaine', 'semaines']]

function Duree({ nom, valeur, unite, changer }: { nom: string; valeur: string; unite: Unite; changer: (v: string, u: Unite) => void }) {
  return (
    <div className="rang fixe serre"><span className="petit doux" style={{ width: 76 }}>{nom}</span>
      <input style={{ width: 74 }} inputMode="decimal" aria-label={`${nom}, durée`} value={valeur} onChange={(e) => changer(e.target.value, unite || 'heure')} />
      <select style={{ width: 'auto' }} aria-label={`${nom}, unité`} value={unite || 'heure'} onChange={(e) => changer(valeur, e.target.value as Unite)}>{UNITES.map(([u, n]) => <option key={u} value={u}>{n}</option>)}</select>
    </div>
  )
}

function UnChiffre({ c, ouvert, ouvrir, suivant, envoyer }: { c: Chiffre; ouvert: boolean; ouvrir: () => void; suivant: () => void; envoyer: Envoyer }) {
  const [rep, setRep] = useState<Record<string, ReponseChiffre>>(c.reponses)
  const [texte, setTexte] = useState<TexteBi | null>(c.etat === 'fait' ? c.actuel : null)
  const [touche, setTouche] = useState(false) // phrase retouchée à la main : on ne la remplace plus
  const { occupe, lancer } = useAction()
  const differe = useRetard(rep, 220)
  const rempli = Object.values(rep).some((r) => r.valeur.trim())
  useEffect(() => {
    if (touche || differe === c.reponses) return
    let garde = true
    api<TexteBi>(`/questionnaire/chiffres/${c.id}/phrase`, { corps: { reponses: differe } }).then((t) => garde && setTexte(t)).catch(() => {})
    return () => { garde = false }
  }, [differe, c.id, c.reponses, touche])
  const poser = (cle: string, x: Partial<ReponseChiffre>) => { setTouche(false); setRep((r) => ({ ...r, [cle]: { ...REPONSE_VIDE, ...r[cle], ...x } })) }
  const finir = (action: 'enregistrer' | 'passer' | 'annuler') => lancer(action, async () => {
    const utiles = Object.fromEntries(Object.entries(rep).filter(([, r]) => r.valeur.trim()))
    const recu = await envoyer(`/chiffres/${c.id}`, { action, ...(action === 'enregistrer' ? { reponses: utiles, texte } : {}) })
    if (!recu) return
    if (action === 'annuler') { setRep({}); setTexte(null); setTouche(false) } else suivant()
  })
  const etat = c.etat === 'fait' ? <Pastille ton="vert" icone={Check}>Chiffrée</Pastille> : c.etat === 'passe' ? <Pastille>Passée</Pastille> : c.deja ? <Pastille>A déjà un chiffre</Pastille> : null
  return (
    <li className={`question ${ouvert ? 'ouverte' : ''}`}>
      <button type="button" className="titre" aria-expanded={ouvert} onClick={ouvrir}><span className="etire"><span className="doux mini" style={{ display: 'block' }}>{c.ou}</span>{c.actuel.fr}</span>{etat}</button>
      {ouvert && (
        <div className="formulaire" style={{ paddingTop: 12 }}>
          {c.mesures.map((m) => {
            const r = rep[m.cle] ?? REPONSE_VIDE
            return m.duree ? (
              <div key={m.cle} className="champ"><span>{m.question}</span><div className="rang" style={{ gap: '6px 20px' }}>
                <Duree nom="Avant" valeur={r.valeur} unite={r.unite} changer={(valeur, unite) => poser(m.cle, { valeur, unite, unite_apres: r.unite_apres || 'heure' })} />
                <Duree nom="Maintenant" valeur={r.apres} unite={r.unite_apres} changer={(apres, unite_apres) => poser(m.cle, { apres, unite_apres, unite: r.unite || 'heure' })} />
              </div>{plusLong(r) && <small>Le temps « Maintenant » n'est pas plus court : il ne sera pas écrit.</small>}</div>
            ) : (
              <div key={m.cle} className="champ"><span>{m.question}</span><div className="rang fixe serre">
                <select style={{ width: 'auto' }} aria-label="Précision" value={r.precision} onChange={(e) => poser(m.cle, { precision: e.target.value as ReponseChiffre['precision'] })}><option value="">Exactement</option><option value="environ">Environ</option><option value="plus">Plus de</option></select>
                <input style={{ width: 130 }} inputMode="text" aria-label={m.question} placeholder={`ex. ${Number(m.exemple).toLocaleString('fr')}`} value={r.valeur} onChange={(e) => poser(m.cle, { valeur: e.target.value })} />
              </div></div>
            )
          })}
          {texte && (rempli || c.etat === 'fait') && <div className="champ"><span>Ta phrase sur le CV</span><Bilingue nom="Ta phrase" v={texte} changer={(t) => { setTouche(true); setTexte(t) }} /><small>Tu peux la retoucher. Garde des chiffres que tu sais expliquer en entretien.</small></div>}
          <div className="rang">
            <Bouton variante="plein" icone={Check} disabled={!rempli || !texte?.fr.trim()} occupe={occupe === 'enregistrer'} onClick={() => finir('enregistrer')}>Garder cette phrase</Bouton>
            {c.etat === 'fait' ? <Bouton variante="discret" icone={RotateCcw} occupe={occupe === 'annuler'} onClick={() => finir('annuler')}>Revenir à la phrase d'origine</Bouton> : <Bouton variante="discret" occupe={occupe === 'passer'} onClick={() => finir('passer')}>Je n'ai pas de chiffre</Bouton>}
          </div>
        </div>
      )}
    </li>
  )
}

function Chiffres({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const [ouvert, setOuvert] = useState<string | null>(() => d.chiffres.find((c) => c.etat === 'a_faire' && !c.projet)?.id ?? null)
  const suivant = (id: string) => () => { const i = d.chiffres.findIndex((c) => c.id === id); setOuvert(d.chiffres.slice(i + 1).find((c) => c.etat === 'a_faire' && c.projet === d.chiffres[i].projet)?.id ?? null) }
  const liste = (projet: boolean) => <ul className="questions">{d.chiffres.filter((c) => c.projet === projet).map((c) => <UnChiffre key={c.id} c={c} ouvert={ouvert === c.id} ouvrir={() => setOuvert(ouvert === c.id ? null : c.id)} suivant={suivant(c.id)} envoyer={envoyer} />)}</ul>
  return <>
    <Carte titre="Au travail"><p className="doux" style={{ marginBottom: 10 }}>C'est ce qui manque le plus à ton CV. Un ordre de grandeur honnête suffit : « environ 10 » vaut mieux que rien.</p>{liste(false)}</Carte>
    {d.chiffres.some((c) => c.projet) && <Carte titre="Dans tes projets, si tu as encore cinq minutes">{liste(true)}</Carte>}
  </>
}

// --------------------------------------------------------------- 3. travail

function Travail({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const t = d.travail
  const [textes, setTextes] = useState(t.textes)
  useEffect(() => setTextes(t.textes), [t.textes])
  if (!t.poste) return <Bandeau ton="orange" action={<Link className="bouton s" to="/profil?section=experiences">Mon profil</Link>}>Ajoute d'abord une expérience dans ton profil.</Bandeau>
  const cocher = (cle: string, oui: boolean) => {
    const cles = oui ? [...t.cles, cle] : t.cles.filter((x) => x !== cle)
    void envoyer('/activites', { cles }, 'PUT', (a) => ({ ...a, travail: { ...a.travail, cles } }))
  }
  return <>
    <p className="doux">Coche seulement ce que tu fais vraiment chez {t.poste}. Chaque groupe devient une ligne de ton expérience, utilisée quand une offre la demande.</p>
    {t.groupes.map((g) => {
      const texte = textes[g.cle]
      return (
        <Carte key={g.cle} titre={g.titre}>
          <div className="pile">
            {g.activites.map((a) => <label key={a.cle} className="case"><input type="checkbox" checked={t.cles.includes(a.cle)} onChange={(e) => cocher(a.cle, e.target.checked)} /><span>{a.question}{a.nb > 1 && <small className="petit">Cité par {a.nb} offres sur {d.offres_metier}</small>}</span></label>)}
            {texte && <div className="champ"><span>Ligne ajoutée à ton expérience</span><Bilingue lignes={2} nom={g.titre} v={texte} changer={(v) => setTextes({ ...textes, [g.cle]: v })} sortir={() => { if (JSON.stringify(texte) !== JSON.stringify(t.textes[g.cle])) void envoyer('/activites', { cles: t.cles, textes: { [g.cle]: texte } }) }} /></div>}
          </div>
        </Carte>
      )
    })}
  </>
}

// ---------------------------------------------------------------- 4. outils

const NIVEAUX: { cle: string; nom: string }[] = [{ cle: '3', nom: 'En entreprise' }, { cle: '2', nom: 'En projet' }, { cle: '1', nom: 'Notions' }, { cle: '0', nom: 'Non' }]

function Outils({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const reste = d.outils.filter((o) => o.reponse === null && !o.notions).length
  const repondre = (nom: string, niveau: number | null) => envoyer('/outils', { nom, niveau }, 'PUT', (a) => ({ ...a, outils: a.outils.map((o) => (o.nom === nom ? { ...o, reponse: niveau } : o)) }))
  return (
    <Carte titre="As-tu déjà utilisé ces outils ?" action={reste > 0 && <Bouton petit onClick={() => envoyer('/outils/reste', {}, 'POST')}>Non pour les {reste} restants</Bouton>}>
      <p className="doux" style={{ marginBottom: 6 }}>Les offres de tes métiers les demandent et ton profil n'en parle pas, ou à peine. Un cours ou un projet d'école compte comme « En projet ».</p>
      <ul className="outils">{d.outils.map((o) => (
        <li key={o.nom} className={o.reponse === null ? '' : 'repondu'}>
          <span className="etire"><span className="fort">{o.nom}</span> <span className="doux petit">{pluriel(o.nb, 'offre')} sur {d.offres_metier}{o.notions ? ', noté « Notions » pour l’instant' : ''}</span></span>
          <Segments nom={o.nom} valeur={o.reponse === null ? '' : String(o.reponse)} options={NIVEAUX} changer={(v) => repondre(o.nom, Number(v) === o.reponse ? null : Number(v))} />
        </li>
      ))}</ul>
    </Carte>
  )
}

// --------------------------------------------------------------- 5. preuves

function Preuves({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const { liste, suggestions } = d.certifications
  const [anglais, setAnglais] = useState(() => { const [niveau, reste = ''] = d.anglais.niveau.split(', '); const m = reste.match(/^(\S+)\s+(.+)$/); return { niveau, test: m?.[1] ?? 'TOEIC', points: m?.[2] ?? '' } })
  const garder = (l: Certification[]) => envoyer('/certifications', { liste: l }, 'PUT', (a) => ({ ...a, certifications: { ...a.certifications, liste: l } }))
  const poser = (i: number, x: Partial<Certification>) => garder(liste.map((c, j) => (j === i ? { ...c, ...x } : c)))
  const ajouter = (nom: string, organisme: string) => garder([...liste, { id: '', nom, organisme, date: '', lien: '', en_cours: false }])
  const libres = suggestions.filter((x) => !liste.some((c) => c.nom === x.nom))
  const [autre, setAutre] = useState('')
  const [parcours, setParcours] = useState(anglais)
  const envoyerAnglais = (x: typeof anglais) => { setAnglais(x); setParcours(x); void envoyer('/anglais', x) }
  return <>
    <Carte titre="Tes certifications">
      <div className="pile">
        {liste.map((c, i) => (
          <div key={c.id || i} className="bloc-point">
            <div className="rang fixe"><BadgeCheck size={18} aria-hidden style={{ color: 'var(--vert)', flex: 'none' }} /><span className="fort etire">{c.nom}<span className="doux petit"> {c.organisme}</span></span><Bouton petit variante="discret" icone={Trash2} nom={`Retirer ${c.nom}`} onClick={() => garder(liste.filter((_, j) => j !== i))} /></div>
            <div className="colonnes">
              <Champ libelle={c.en_cours ? 'Date visée' : "Date d'obtention"}><input type="month" value={c.date} onChange={(e) => poser(i, { date: e.target.value })} /></Champ>
              <Champ libelle="Lien vers le badge"><Saisie valeur={c.lien} placeholder="learn.microsoft.com/…" enregistrer={(lien) => poser(i, { lien })} /></Champ>
            </div>
            <Interrupteur actif={c.en_cours} changer={(en_cours) => poser(i, { en_cours })} libelle="Je la prépare encore" aide="Le CV écrit « en préparation »." />
          </div>
        ))}
        <div className="champ"><span>{liste.length ? 'En ajouter une autre' : 'Ajoute celles que tu as, ou que tu prépares'}</span>
          <div className="rang serre">{libres.map((x) => <Bouton key={x.nom} petit icone={Plus} title={x.note} onClick={() => ajouter(x.nom, x.organisme)}>{x.nom}</Bouton>)}</div>
        </div>
        <div className="rang"><input style={{ width: 'auto', minWidth: 220 }} className="etire" placeholder="Une autre certification" aria-label="Une autre certification" value={autre} onChange={(e) => setAutre(e.target.value)} /><Bouton icone={Plus} disabled={!autre.trim()} onClick={() => { void ajouter(autre.trim(), ''); setAutre('') }}>Ajouter</Bouton></div>
        {!liste.length && <p className="doux petit">Aucune ? La PL-300 est l'examen Microsoft de Power BI, ton outil principal. Tu as jusqu'à septembre 2027 pour la passer.</p>}
      </div>
    </Carte>
    <Carte titre="Ton anglais">
      <div className="colonnes">
        <Champ libelle="Niveau"><select value={anglais.niveau} onChange={(e) => envoyerAnglais({ ...anglais, niveau: e.target.value })}>{[...new Set([anglais.niveau, 'A2', 'B1', 'B2', 'C1', 'C2', 'bilingue'])].filter(Boolean).map((n) => <option key={n}>{n}</option>)}</select></Champ>
        <Champ libelle="Test officiel"><select value={anglais.test} onChange={(e) => (anglais.points ? envoyerAnglais({ ...anglais, test: e.target.value }) : setAnglais({ ...anglais, test: e.target.value }))}>{[...new Set([anglais.test, 'TOEIC', 'TOEFL', 'IELTS', 'Linguaskill', 'Cambridge'])].map((n) => <option key={n}>{n}</option>)}</select></Champ>
        <Champ libelle="Score obtenu" aide="Vide si tu n'as pas passé de test."><Saisie valeur={parcours.points} placeholder="850" enregistrer={(points) => envoyerAnglais({ ...anglais, points })} /></Champ>
      </div>
    </Carte>
  </>
}

// ----------------------------------------------------------------- 6. liens

function Liens({ d, envoyer }: { d: Etat; envoyer: Envoyer }) {
  const l = d.liens
  const { occupe, lancer } = useAction()
  const [trouves, setTrouves] = useState<{ depots: { nom: string; url: string; texte: string; langage: string }[]; propositions: Record<string, string> } | null>(null)
  const [motivation, setMotivation] = useState(l.motivation)
  const auto = useSauvegarde((m: TexteBi) => void envoyer('/liens', { motivation: m }))
  const chercher = () => lancer('depots', async () => setTrouves(await api('/questionnaire/depots')))
  const publies = l.projets.filter((p) => p.lien).length
  return <>
    <Carte titre="Ce qu'un recruteur peut ouvrir">
      <div className="formulaire">
        <div className="colonnes">
          <Champ libelle="GitHub"><Saisie valeur={l.github} placeholder="github.com/ton-compte" enregistrer={(github) => envoyer('/liens', { github })} /></Champ>
          <Champ libelle="Site ou portfolio"><Saisie valeur={l.site} placeholder="ton-site.fr" enregistrer={(site) => envoyer('/liens', { site })} /></Champ>
        </div>
        <div className="rang"><Bouton icone={FolderGit2} occupe={!!occupe} disabled={!l.github} onClick={chercher}>Retrouver mes dépôts publics</Bouton><span className="doux petit">Tremplin demande à GitHub la liste publique de ton compte, seulement quand tu cliques.</span></div>
        {trouves && !trouves.depots.length && <Bandeau ton="orange">Aucun dépôt public sur ce compte. Publier deux ou trois projets propres aide beaucoup : le recruteur voit ton code.</Bandeau>}
        {trouves && <datalist id="depots">{trouves.depots.map((x) => <option key={x.url} value={x.url}>{x.texte || x.nom}</option>)}</datalist>}
      </div>
    </Carte>
    <Carte titre={`Liens de tes projets${publies ? `, ${publies} sur ${l.projets.length}` : ''}`}>
      <p className="doux" style={{ marginBottom: 12 }}>Le titre d'un projet devient cliquable dans le PDF. Ne mets que des pages publiques, sans mot de passe dans le code.</p>
      <div className="formulaire">{l.projets.map((p) => {
        const idee = !p.lien && trouves?.propositions[p.id]
        return (
          <div key={p.id} className="champ"><span>{p.nom}</span><div className="rang fixe">
            <Saisie list="depots" valeur={p.lien} aria-label={`Lien, ${p.nom}`} placeholder="github.com/ton-compte/projet" enregistrer={(lien) => envoyer('/liens', { projets: { [p.id]: lien } })} />
            {p.lien && <a className="bouton icone" href={`https://${p.lien.replace(/^https?:\/\//, '')}`} target="_blank" rel="noreferrer" aria-label={`Ouvrir ${p.nom}`} title="Ouvrir"><ExternalLink /></a>}
          </div>{idee && <small><button type="button" className="lien-discret" onClick={() => envoyer('/liens', { projets: { [p.id]: idee } })}>Utiliser {idee}</button></small>}</div>
        )
      })}</div>
    </Carte>
    <Carte titre="Pourquoi ce métier, avec tes mots">
      <p className="doux" style={{ marginBottom: 10 }}>Une ou deux phrases, reprises telles quelles dans tes lettres. Pour trouver l'idée : le moment de ton travail que tu préfères, un tableau de bord dont tu es content, ce que tu veux apprendre dans ton prochain poste.</p>
      <Bilingue nom="Ta motivation" v={motivation} changer={(m) => { setMotivation(m); auto.noter(m) }} sortir={auto.partir} />
    </Carte>
  </>
}

// -------------------------------------------------------------------- page

export default function PageQuestionnaire() {
  const [params, setParams] = useSearchParams()
  const naviguer = useNavigate()
  const { occupe, lancer } = useAction()
  const envois = useRef(0), file = useRef<Promise<unknown>>(Promise.resolve()), depart = useRef<string | null>(null)
  const { data: d, error, refetch } = useQuery({ queryKey: cleQuestionnaire, queryFn: () => api<Etat>('/questionnaire'), staleTime: 0 })
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!d) return <Chargement />
  // L'étape de départ est choisie une seule fois : répondre à la dernière question ne doit pas faire changer de page.
  depart.current ??= (d.etapes.find((e) => !e.faite) ?? d.etapes[0]).cle
  const demandee = params.get('etape') ?? depart.current
  const fini = demandee === 'fin'
  const i = Math.max(0, d.etapes.findIndex((e) => e.cle === demandee))
  const etape = d.etapes[i]
  const aller = (cle: string) => { setParams({ etape: cle }, { replace: true }); scrollTo({ top: 0 }) }
  // Une demande à la fois, dans l'ordre : un champ quitté en cliquant sur « Étape suivante » est enregistré avant le changement d'étape.
  const envoyer: Envoyer = (chemin, corps, methode = 'PUT', vite) => {
    const rang = ++envois.current
    if (vite) cache.setQueryData<Etat>(cleQuestionnaire, (a) => a && vite(a))
    const tour = file.current.then(async () => {
      const recu = await lancer('envoyer', () => api<Etat>(`/questionnaire${chemin}`, { methode, corps }))
      if (!recu) void refetch()
      else if (rang === envois.current) { cache.setQueryData(cleQuestionnaire, recu); rafraichir('profil', 'offres', 'offre', 'tableau', 'marche', 'reglages') }
      return recu
    })
    file.current = tour
    return tour
  }
  const refaire = () => lancer('cv', async () => {
    const nouveau = await api<{ id: number }>('/documents/cv', { corps: {} })
    rafraichir('documents', 'tableau')
    naviguer(`/cv/${nouveau.id}`)
  })
  const continuer = async () => { await envoyer(`/etapes/${etape.cle}`, { faite: true }); aller(d.etapes[i + 1]?.cle ?? 'fin') }
  const corps: Record<CleEtape, ReactNode> = {
    recherche: <Recherche d={d} envoyer={envoyer} />, chiffres: <Chiffres d={d} envoyer={envoyer} />, travail: <Travail d={d} envoyer={envoyer} />,
    outils: <Outils d={d} envoyer={envoyer} />, preuves: <Preuves d={d} envoyer={envoyer} />, liens: <Liens d={d} envoyer={envoyer} />,
  }
  return (
    <div className="page">
      <Entete titre="Compléter mon profil" texte="Six étapes, une dizaine de minutes. Tout s'enregistre au fur et à mesure, et rien n'entre dans ton CV sans que tu l'aies dit." />
      <div className="sommaire">
        <nav aria-label="Étapes">{d.etapes.map((e) => <button key={e.cle} type="button" aria-current={!fini && e.cle === etape.cle} ref={!fini && e.cle === etape.cle ? montrer : undefined} onClick={() => aller(e.cle)}>{e.titre}{e.faite ? <Check size={15} aria-label="faite" style={{ flex: 'none', alignSelf: 'center', color: 'var(--vert)' }} /> : e.total > 0 && e.nb > 0 ? <span className="doux mini">{e.nb}/{e.total}</span> : null}</button>)}</nav>
        <div className="pile" style={{ gap: 16 }}>
          <Effet e={d.effet} />
          {fini ? (
            <Carte titre="C'est noté">
              <p>Tes CV, tes lettres, tes scores et tes réponses aux formulaires utilisent maintenant ces informations. Les CV déjà créés ne changent pas : le nouveau s'ajoute à côté.</p>
              <div className="rang" style={{ marginTop: 14 }}><Bouton variante="plein" icone={FileText} occupe={occupe === 'cv'} onClick={refaire}>{occupe === 'cv' ? 'Mise en page…' : 'Refaire mon CV de base'}</Bouton><Link className="bouton" to="/offres">Voir mes offres</Link><Link className="bouton" to="/profil">Relire mon profil</Link></div>
            </Carte>
          ) : <>
            <div key={etape.cle} className="pile" style={{ gap: 16 }}>{corps[etape.cle]}</div>
            <div className="rang"><Bouton variante="plein" onClick={continuer}>{i + 1 < d.etapes.length ? 'Étape suivante' : 'Terminer'}<ArrowRight aria-hidden /></Bouton>{i > 0 && <Bouton variante="discret" onClick={() => aller(d.etapes[i - 1].cle)}>Étape précédente</Bouton>}</div>
          </>}
        </div>
      </div>
    </div>
  )
}
