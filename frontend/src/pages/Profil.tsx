import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Eye, ListChecks, Plus, Save, Trash2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Bandeau, Bouton, Carte, Champ, Chargement, Entete, Interrupteur, Modale, montrer, Probleme, useAction } from '../composants/base'
import { LinkedIn, Portfolio } from '../composants/Vitrine'
import type { PointP, Profil, ReponseProfil, TexteBi } from '../types'

const NIVEAUX = { 3: 'En entreprise', 2: 'En projet', 1: 'Notions' }
const FAMILLES: [string, string][] = [['data_analyst', 'Data analyst'], ['bi', 'BI'], ['analytics_engineer', 'Analytics engineer'], ['business_analyst', 'Business analyst'], ['data_engineer', 'Data engineer'], ['data_scientist', 'Data scientist'], ['gouvernance', 'Data management'], ['projet_data', 'Projet data'], ['autre_data', 'Autre métier data']]
const vide = (): TexteBi => ({ fr: '', en: '' })
const nouvelId = () => Math.random().toString(36).slice(2, 8)

function Bilingue({ libelle, aide, v, changer, long }: { libelle: string; aide?: string; v: TexteBi; changer: (v: TexteBi) => void; long?: number }) {
  const zone = (l: 'fr' | 'en', nom: string) => long
    ? <textarea rows={long} style={{ minHeight: 0 }} lang={l} aria-label={`${libelle}, ${nom}`} placeholder={l === 'en' ? 'Version anglaise' : ''} value={v[l]} onChange={(e) => changer({ ...v, [l]: e.target.value })} />
    : <input lang={l} aria-label={`${libelle}, ${nom}`} placeholder={l === 'en' ? 'Version anglaise' : ''} value={v[l]} onChange={(e) => changer({ ...v, [l]: e.target.value })} />
  return <div className="champ"><span>{libelle}</span>{aide && <small>{aide}</small>}<div className="bi"><div data-langue="FR">{zone('fr', 'français')}</div><div data-langue="EN">{zone('en', 'anglais')}</div></div></div>
}

function Points({ points, changer, tags }: { points: PointP[]; changer: (p: PointP[]) => void; tags: string[] }) {
  const poser = (i: number, x: Partial<PointP>) => changer(points.map((p, j) => (j === i ? { ...p, ...x } : p)))
  const deplacer = (i: number, pas: number) => { const v = [...points]; [v[i], v[i + pas]] = [v[i + pas], v[i]]; changer(v) }
  return (
    <div className="champ"><span>Réalisations</span><small>Une phrase par ligne, avec un chiffre quand tu en as un. Les étiquettes servent à choisir la bonne ligne pour chaque offre.</small>
      <div className="pile">
        {points.map((p, i) => (
          <div key={p.id || i} className="bloc-point">
            <div className="bi"><div data-langue="FR"><textarea rows={3} style={{ minHeight: 0 }} aria-label={`Réalisation ${i + 1}, français`} value={p.fr} onChange={(e) => poser(i, { fr: e.target.value })} /></div><div data-langue="EN"><textarea rows={3} style={{ minHeight: 0 }} lang="en" aria-label={`Réalisation ${i + 1}, anglais`} placeholder="Version anglaise" value={p.en} onChange={(e) => poser(i, { en: e.target.value })} /></div></div>
            <div className="rang serre">
              {p.tags.map((t) => <button key={t} type="button" className="etiquette" title={`Retirer ${t}`} onClick={() => poser(i, { tags: p.tags.filter((x) => x !== t) })}>{t}<X style={{ color: 'inherit' }} aria-hidden /></button>)}
              <input className="ajout-tag" list="referentiel" placeholder="+ étiquette" aria-label="Ajouter une étiquette" onChange={(e) => { const t = e.target.value; if (tags.includes(t) && !p.tags.includes(t)) { poser(i, { tags: [...p.tags, t] }); e.target.value = '' } }} />
              <span className="pousse rang serre fixe" style={{ gap: 0 }}><Bouton petit variante="discret" icone={ArrowUp} nom="Monter" disabled={!i} onClick={() => deplacer(i, -1)} /><Bouton petit variante="discret" icone={ArrowDown} nom="Descendre" disabled={i === points.length - 1} onClick={() => deplacer(i, 1)} /><Bouton petit variante="discret" icone={Trash2} nom="Supprimer cette réalisation" onClick={() => changer(points.filter((_, j) => j !== i))} /></span>
            </div>
          </div>
        ))}
        <div><Bouton petit icone={Plus} onClick={() => changer([...points, { id: '', fr: '', en: '', tags: [] }])}>Ajouter une réalisation</Bouton></div>
      </div>
    </div>
  )
}

const SECTIONS = [['identite', 'Identité'], ['accroches', 'Titres et accroches'], ['competences', 'Compétences'], ['experiences', 'Expériences'], ['projets', 'Projets'], ['formations', 'Formations, certifications, langues'], ['reponses', 'Réponses types'], ['linkedin', 'Textes LinkedIn'], ['portfolio', 'Portfolio']] as const
type Section = (typeof SECTIONS)[number][0]

export default function PageProfil() {
  const [params, setParams] = useSearchParams()
  const { occupe, lancer } = useAction()
  const { data, error } = useQuery({ queryKey: ['profil'], queryFn: () => api<ReponseProfil>('/profil') })
  const [p, setP] = useState<Profil | null>(null)
  const [ajout, setAjout] = useState({ nom: '', groupe: '', niveau: 2 })
  const [zero, setZero] = useState(false)
  const section = (SECTIONS.some(([k]) => k === params.get('section')) ? params.get('section') : 'identite') as Section
  const actuel = p ?? data?.profil
  const change = p !== null
  useEffect(() => { if (!change) return; const f = (e: BeforeUnloadEvent) => e.preventDefault(); addEventListener('beforeunload', f); return () => removeEventListener('beforeunload', f) }, [change])
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!data || !actuel) return <Chargement />
  const poser = (x: Partial<Profil>) => setP({ ...actuel, ...x })
  const element = <K extends 'accroches' | 'experiences' | 'projets' | 'formations' | 'certifications' | 'langues' | 'reponses' | 'competences'>(cle: K, i: number, x: Partial<Profil[K][number]>) => poser({ [cle]: (actuel[cle] as object[]).map((y, j) => (j === i ? { ...y, ...x } : y)) } as Partial<Profil>)
  const retirer = (cle: 'experiences' | 'projets' | 'formations' | 'certifications' | 'langues' | 'reponses' | 'competences', i: number) => poser({ [cle]: (actuel[cle] as object[]).filter((_, j) => j !== i) } as Partial<Profil>)
  const recu = (r: ReponseProfil) => { cache.setQueryData<ReponseProfil>(['profil'], (a) => ({ ...a, ...r })); setP(null); rafraichir('offres', 'offre', 'tableau', 'marche', 'linkedin', 'portfolio') }
  const enregistrer = () => lancer('enregistrer', async () => recu(await api<ReponseProfil>('/profil', { methode: 'PUT', corps: actuel })), 'Profil enregistré. Les scores des offres sont recalculés.')
  const noms = data.referentiel?.map((r) => r.nom) ?? []
  const i = actuel.identite
  const manques = data.manques.filter((m) => m.section === section)

  return (
    <div className="page">
      <Entete titre="Mon profil" texte="La seule source de tes CV et lettres. Tremplin choisit et réordonne, mais n'ajoute jamais rien qui ne soit pas ici.">
        <Link className="bouton" to="/questionnaire"><ListChecks />Questionnaire guidé</Link>
        <Link className="bouton" to="/cv"><Eye />Voir mes CV</Link>
      </Entete>
      {data.exemple && !change && <div style={{ marginBottom: 18 }}><Bandeau ton="orange" action={<Bouton petit occupe={occupe === 'vierge'} onClick={() => lancer('vierge', async () => recu(await api<ReponseProfil>('/profil/vierge', { methode: 'POST' })), 'Profil vide. Commence par ton nom et tes coordonnées.')}>Partir d'un profil vide</Bouton>}>C'est le profil d'une personne fictive. Remplace-le par le tien avant de créer un CV.</Bandeau></div>}
      <datalist id="referentiel">{noms.map((n) => <option key={n} value={n} />)}</datalist>
      <div className="sommaire">
        <nav aria-label="Sections du profil">{SECTIONS.map(([k, n]) => <button key={k} type="button" aria-current={k === section} ref={k === section ? montrer : undefined} onClick={() => setParams({ section: k }, { replace: true })}>{n}{data.manques.some((m) => m.section === k) && <span className="point-manque" title="À compléter"><span className="invisible">, à compléter</span></span>}</button>)}</nav>
        <div className="pile" style={{ gap: 16 }}>
          {manques.length > 0 && !p && <Bandeau ton="orange">{manques.map((m) => m.texte).join(' ')}</Bandeau>}

          {section === 'identite' && <Carte titre="Identité"><div className="formulaire"><div className="colonnes">
            {([['prenom', 'Prénom'], ['nom', 'Nom'], ['email', 'E-mail'], ['telephone', 'Téléphone'], ['ville', 'Ville'], ['permis', 'Permis'], ['linkedin', 'LinkedIn'], ['github', 'GitHub'], ['site', 'Site ou portfolio']] as const).map(([k, n]) => <Champ key={k} libelle={n}><input value={i[k]} onChange={(e) => poser({ identite: { ...i, [k]: e.target.value } })} /></Champ>)}
          </div>
            <Bilingue libelle="Ta situation en une phrase" aide="La suite de « Je suis… ». Les lettres et les e-mails la reprennent telle quelle : mets-la à jour quand ton contrat change." long={3} v={actuel.situation} changer={(situation) => poser({ situation })} />
            <Bilingue libelle="Pourquoi ce métier, avec tes mots" aide="Une ou deux phrases, reprises telles quelles dans tes lettres. Vide : les lettres s'en passent." long={3} v={actuel.motivation} changer={(motivation) => poser({ motivation })} />
          </div></Carte>}

          {section === 'accroches' && actuel.accroches.map((a, n) => (
            <Carte key={a.id} titre={a.titre.fr || 'Sans titre'}><div className="formulaire">
              <Bilingue libelle="Titre du CV" v={a.titre} changer={(titre) => element('accroches', n, { titre })} /><Bilingue libelle="Accroche" long={5} v={a.texte} changer={(texte) => element('accroches', n, { texte })} />
              <div className="champ"><span>Utilisée pour les offres</span><div className="rang">{FAMILLES.map(([k, nom]) => <label key={k} className="case petit"><input type="checkbox" checked={a.familles.includes(k)} onChange={(e) => element('accroches', n, { familles: e.target.checked ? [...a.familles, k] : a.familles.filter((f) => f !== k) })} />{nom}</label>)}</div></div>
            </div></Carte>
          ))}

          {section === 'competences' && <>
            <Carte titre="Ajouter une compétence"><div className="rang">
              <input className="etire" style={{ width: 'auto', minWidth: 180 }} list="referentiel" aria-label="Compétence" placeholder="Excel, Power Query, dbt…" value={ajout.nom} onChange={(e) => setAjout({ ...ajout, nom: e.target.value })} />
              <select aria-label="Groupe" style={{ width: 'auto' }} value={ajout.groupe || actuel.groupes[0]?.cle} onChange={(e) => setAjout({ ...ajout, groupe: e.target.value })}>{actuel.groupes.map((g) => <option key={g.cle} value={g.cle}>{g.libelle.fr}</option>)}</select>
              <select aria-label="Niveau" style={{ width: 'auto' }} value={ajout.niveau} onChange={(e) => setAjout({ ...ajout, niveau: Number(e.target.value) })}>{[3, 2, 1].map((k) => <option key={k} value={k}>{NIVEAUX[k as 1 | 2 | 3]}</option>)}</select>
              <Bouton icone={Plus} disabled={!ajout.nom.trim() || actuel.competences.some((c) => c.nom.toLowerCase() === ajout.nom.trim().toLowerCase())} onClick={() => { poser({ competences: [...actuel.competences, { nom: ajout.nom.trim(), nom_en: '', groupe: ajout.groupe || actuel.groupes[0].cle, niveau: ajout.niveau, cles: null }] }); setAjout({ ...ajout, nom: '' }) }}>Ajouter</Bouton>
            </div><p className="doux petit" style={{ marginTop: 10 }}>« En entreprise » compte pour 100 % dans le score d'une offre, « En projet » pour 80 %, « Notions » pour 40 %.</p></Carte>
            {actuel.groupes.map((g) => (
              <Carte key={g.cle} titre={g.libelle.fr}>{actuel.competences.map((c, n) => c.groupe === g.cle && (
                <div key={n} className="rang fixe competence"><input aria-label="Nom" value={c.nom} onChange={(e) => element('competences', n, { nom: e.target.value })} /><input aria-label="Nom en anglais" lang="en" placeholder="Nom en anglais, si différent" value={c.nom_en} onChange={(e) => element('competences', n, { nom_en: e.target.value })} />
                  <select aria-label={`Niveau, ${c.nom}`} value={c.niveau} onChange={(e) => element('competences', n, { niveau: Number(e.target.value) })}>{[3, 2, 1].map((k) => <option key={k} value={k}>{NIVEAUX[k as 1 | 2 | 3]}</option>)}</select>
                  <Bouton petit variante="discret" icone={X} nom={`Retirer ${c.nom}`} onClick={() => retirer('competences', n)} /></div>
              ))}{!actuel.competences.some((c) => c.groupe === g.cle) && <p className="doux petit">Rien ici.</p>}</Carte>
            ))}
          </>}

          {section === 'experiences' && <>{actuel.experiences.map((e, n) => (
            <Carte key={e.id} titre={e.entreprise || 'Nouvelle expérience'} action={<Bouton petit variante="discret" icone={Trash2} nom="Supprimer cette expérience" onClick={() => retirer('experiences', n)} />}><div className="formulaire">
              <Bilingue libelle="Poste" v={e.poste} changer={(poste) => element('experiences', n, { poste })} />
              <div className="colonnes"><Champ libelle="Entreprise"><input value={e.entreprise} onChange={(x) => element('experiences', n, { entreprise: x.target.value })} /></Champ><Champ libelle="Lieu"><input value={e.lieu} onChange={(x) => element('experiences', n, { lieu: x.target.value })} /></Champ><Champ libelle="Début"><input type="month" value={e.debut} onChange={(x) => element('experiences', n, { debut: x.target.value })} /></Champ><Champ libelle="Fin" aide="Vide si tu y es encore."><input type="month" value={e.fin} onChange={(x) => element('experiences', n, { fin: x.target.value })} /></Champ></div>
              <Points points={e.points} tags={noms} changer={(points) => element('experiences', n, { points })} />
              <Interrupteur actif={e.optionnel} changer={(optionnel) => element('experiences', n, { optionnel })} libelle="Peut être retirée s'il manque de la place" />
            </div></Carte>
          ))}<div><Bouton icone={Plus} onClick={() => poser({ experiences: [{ id: nouvelId(), poste: vide(), entreprise: '', lieu: '', debut: '', fin: '', optionnel: false, points: [] }, ...actuel.experiences] })}>Ajouter une expérience</Bouton></div></>}

          {section === 'projets' && <>{actuel.projets.map((e, n) => (
            <Carte key={e.id}><details className="repli" open={!e.nom.fr}><summary><span className="etire">{e.nom.fr || 'Nouveau projet'}</span>{!e.actif && <span className="pastille">Masqué</span>}</summary><div className="formulaire" style={{ paddingTop: 8 }}>
              <Bilingue libelle="Nom" v={e.nom} changer={(nom) => element('projets', n, { nom })} />
              <Bilingue libelle="Contexte" v={e.contexte} changer={(contexte) => element('projets', n, { contexte })} />
              <div className="colonnes"><Champ libelle="Outils affichés"><input value={e.stack} onChange={(x) => element('projets', n, { stack: x.target.value })} /></Champ><Champ libelle="Lien"><input value={e.lien} onChange={(x) => element('projets', n, { lien: x.target.value })} /></Champ></div>
              <Points points={e.points} tags={noms} changer={(points) => element('projets', n, { points })} />
              <div className="champ"><span>Met en avant pour</span><div className="rang">{FAMILLES.map(([k, nom]) => <label key={k} className="case petit"><input type="checkbox" checked={e.familles.includes(k)} onChange={(x) => element('projets', n, { familles: x.target.checked ? [...e.familles, k] : e.familles.filter((f) => f !== k) })} />{nom}</label>)}</div></div>
              <div className="rang"><Interrupteur actif={e.actif} changer={(actif) => element('projets', n, { actif })} libelle="Peut apparaître dans mes CV" /><Bouton petit variante="danger" icone={Trash2} className="pousse" onClick={() => retirer('projets', n)}>Supprimer</Bouton></div>
            </div></details></Carte>
          ))}<div><Bouton icone={Plus} onClick={() => poser({ projets: [{ id: nouvelId(), nom: vide(), contexte: vide(), stack: '', lien: '', familles: ['data_analyst', 'bi'], actif: true, points: [] }, ...actuel.projets] })}>Ajouter un projet</Bouton></div></>}

          {section === 'formations' && <>{actuel.formations.map((f, n) => (
            <Carte key={f.id} titre={f.diplome.fr || 'Nouvelle formation'} action={<Bouton petit variante="discret" icone={Trash2} nom="Supprimer cette formation" onClick={() => retirer('formations', n)} />}><div className="formulaire">
              <Bilingue libelle="Diplôme" v={f.diplome} changer={(diplome) => element('formations', n, { diplome })} />
              <div className="colonnes"><Champ libelle="Établissement"><input value={f.etablissement} onChange={(e) => element('formations', n, { etablissement: e.target.value })} /></Champ><Champ libelle="Lieu"><input value={f.lieu} onChange={(e) => element('formations', n, { lieu: e.target.value })} /></Champ><Champ libelle="Début"><input value={f.debut} placeholder="2025" onChange={(e) => element('formations', n, { debut: e.target.value })} /></Champ><Champ libelle="Fin"><input value={f.fin} placeholder="2027" onChange={(e) => element('formations', n, { fin: e.target.value })} /></Champ></div>
              <Interrupteur actif={f.optionnel} changer={(optionnel) => element('formations', n, { optionnel })} libelle="Peut être retirée s'il manque de la place" />
            </div></Carte>
          ))}<div><Bouton icone={Plus} onClick={() => poser({ formations: [{ id: nouvelId(), diplome: vide(), etablissement: '', lieu: '', debut: '', fin: '', optionnel: false }, ...actuel.formations] })}>Ajouter une formation</Bouton></div>
            <Carte titre="Certifications"><div className="formulaire">{actuel.certifications.map((c, n) => <div key={c.id || n} className="bloc-point"><div className="colonnes">
              <Champ libelle="Intitulé"><input value={c.nom} onChange={(e) => element('certifications', n, { nom: e.target.value })} /></Champ><Champ libelle="Organisme"><input value={c.organisme} onChange={(e) => element('certifications', n, { organisme: e.target.value })} /></Champ>
              <Champ libelle={c.en_cours ? 'Date visée' : "Date d'obtention"}><input type="month" value={c.date} onChange={(e) => element('certifications', n, { date: e.target.value })} /></Champ><Champ libelle="Lien vers le badge"><input value={c.lien} onChange={(e) => element('certifications', n, { lien: e.target.value })} /></Champ></div>
              <div className="rang"><Interrupteur actif={c.en_cours} changer={(en_cours) => element('certifications', n, { en_cours })} libelle="En préparation" /><Bouton petit variante="danger" icone={Trash2} className="pousse" onClick={() => retirer('certifications', n)}>Supprimer</Bouton></div></div>)}
              <div><Bouton petit icone={Plus} onClick={() => poser({ certifications: [...actuel.certifications, { id: '', nom: '', organisme: '', date: '', lien: '', en_cours: false }] })}>Ajouter une certification</Bouton></div></div></Carte>
            <Carte titre="Langues"><div className="formulaire">{actuel.langues.map((l, n) => <div key={n} className="rang fixe haut"><div className="etire"><Bilingue libelle={l.nom.fr || 'Langue'} v={l.nom} changer={(nom) => element('langues', n, { nom })} /><Bilingue libelle="Niveau" v={l.niveau} changer={(niveau) => element('langues', n, { niveau })} /></div><Bouton petit variante="discret" icone={X} nom="Retirer cette langue" onClick={() => retirer('langues', n)} /></div>)}<div><Bouton petit icone={Plus} onClick={() => poser({ langues: [...actuel.langues, { nom: vide(), niveau: vide() }] })}>Ajouter une langue</Bouton></div></div></Carte>
            <Carte titre="Centres d'intérêt"><Bilingue libelle="Une ligne" v={actuel.interets} changer={(interets) => poser({ interets })} /></Carte></>}

          {section === 'reponses' && <Carte titre="Réponses aux formulaires"><p className="doux" style={{ marginBottom: 14 }}>À copier en un clic quand un site te repose toujours les mêmes questions.</p><div className="formulaire">
            {actuel.reponses.map((r, n) => <div key={r.id} className="rang fixe haut"><div className="etire pile s"><input aria-label="Question" className="fort" value={r.question} onChange={(e) => element('reponses', n, { question: e.target.value })} /><textarea aria-label={`Réponse : ${r.question}`} rows={r.reponse.length > 120 ? 4 : 2} style={{ minHeight: 0 }} value={r.reponse} placeholder={r.id === 'disponibilite' ? 'Ex. : septembre 2027' : 'Ta réponse'} onChange={(e) => element('reponses', n, { reponse: e.target.value })} />{r.id === 'disponibilite' && <small className="doux">Un mois, une date ou « tout de suite ». Elle s'affiche aussi en haut de tes CV et à la fin de tes lettres.</small>}</div><Bouton petit variante="discret" icone={X} nom="Retirer cette question" onClick={() => retirer('reponses', n)} /></div>)}
            <div><Bouton petit icone={Plus} onClick={() => poser({ reponses: [...actuel.reponses, { id: nouvelId(), question: '', reponse: '' }] })}>Ajouter une question</Bouton></div>
          </div></Carte>}

          {section === 'linkedin' && <LinkedIn />}
          {section === 'portfolio' && <Portfolio profil={data.profil} recu={recu} />}

          {change ? <div className="barre-enregistrer"><span className="etire">Modifications non enregistrées</span><Bouton variante="discret" petit onClick={() => setP(null)}>Annuler</Bouton><Bouton variante="plein" petit icone={Save} occupe={occupe === 'enregistrer'} onClick={enregistrer}>Enregistrer</Bouton></div>
            : section === 'identite' && <p className="petit"><button type="button" className="lien-discret" onClick={() => setZero(true)}>Revenir au profil d'origine</button></p>}
        </div>
      </div>
      {zero && <Modale titre="Revenir au profil d'origine ?" fermer={() => setZero(false)} pied={<><Bouton onClick={() => setZero(false)}>Garder mon profil</Bouton><Bouton variante="danger" occupe={!!occupe} onClick={() => lancer('zero', async () => { recu(await api<ReponseProfil>('/profil/reinitialiser', { methode: 'POST' })); setZero(false) }, "Profil d'origine rétabli.")}>Rétablir</Bouton></>}><p>Tout ce que tu as modifié dans ton profil sera remplacé par la version créée à partir de ton CV et de tes projets d'école. Tes CV déjà générés ne changent pas.</p></Modale>}
    </div>
  )
}
