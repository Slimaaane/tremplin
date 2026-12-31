import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, BookOpen, BriefcaseBusiness, Building2, CalendarClock, CalendarDays, CalendarPlus, Check, ClipboardPaste, Download, ExternalLink, FilePenLine, History, Mail, Mic, Plus, RefreshCw, Send, Sparkles, Trash2, Wand2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, cache, rafraichir } from '../api'
import { Bandeau, Bouton, Carte, Champ, Chargement, Copier, Favori, Interrupteur, Modale, Onglets, Pastille, PastilleStatut, Probleme, Score, Segments, useAction, useMessage, useRetard, Vide } from '../composants/base'
import { Brouillon, ChoixModele } from '../composants/Brouillon'
import { useHistoires } from '../composants/Histoires'
import { Coller, Composer, Lecture, suiviChange, useReglages, type TypeMessage } from '../composants/Courrier'
import { favoriRemplir } from '../favoris'
import { CANAUX, de, heure, ilya, jour, jourHeure, jourSeul, pluriel, quand, STATUTS, TYPES_RDV, versChampDate } from '../outils'
import type { CandidatureComplete, CibleComplete, CourrielComplet, DocumentResume, Fiche, Rdv, ReponseProfil, Statut } from '../types'


function Etapes({ c }: { c: CandidatureComplete }) {
  const refus = c.statut === 'refusee'
  const faits = [!!c.cv_id || c.statut !== 'a_preparer', !!c.envoyee_le, !!c.premiere_reponse_le, c.entretiens.length > 0 || ['entretien', 'proposition', 'acceptee'].includes(c.statut), ['proposition', 'acceptee', 'refusee'].includes(c.statut)]
  const noms = ['Dossier', c.envoyee_le ? `Envoyée le ${jour(c.envoyee_le)}` : 'Envoi', 'Réponse', 'Entretien', refus ? 'Refus' : c.statut === 'acceptee' ? 'Acceptée' : 'Décision']
  return <ol className="etapes" aria-label="Avancement">{noms.map((n, i) => <li key={i} className={`${faits[i] ? 'fait' : ''} ${refus && i === 4 ? 'refus' : ''}`}>{n}<span className="invisible">{faits[i] ? ' : fait' : ' : à venir'}</span></li>)}</ol>
}

function Piece({ d, versions, choisir, refaire, occupe }: { d: DocumentResume; versions: DocumentResume[]; choisir: (id: number) => void; refaire: () => void; occupe: boolean }) {
  return (
    <div className="pile s">
      <Link to={`/cv/${d.id}`}><img className="vignette" src={`/api/documents/${d.id}/apercu.png?largeur=520&v=${encodeURIComponent(d.maj_le)}`} alt={`Aperçu : ${d.type === 'cv' ? 'CV' : 'lettre'}`} /></Link>
      <div className="rang serre"><span className="fort">{d.type === 'cv' ? 'CV' : 'Lettre'}</span>{d.couverture !== null && <Pastille ton={d.couverture >= 60 ? 'vert' : 'neutre'}>{d.couverture} % des mots-clés</Pastille>}{d.pages > 1 && <Pastille ton="orange">{d.pages} pages</Pastille>}</div>
      {versions.length > 1 && <select aria-label="Version" value={d.id} onChange={(e) => choisir(Number(e.target.value))}>{versions.map((v) => <option key={v.id} value={v.id}>Version du {jour(v.cree_le)}, {heure(v.cree_le)}{v.langue === 'en' ? ' (anglais)' : ''}</option>)}</select>}
      <div className="rang serre">
        <Link className="bouton s" to={`/cv/${d.id}`}><FilePenLine />Modifier</Link>
        <a className="bouton s" href={`/api/documents/${d.id}/fichier.pdf?telecharger=true`} download><Download />PDF</a>
        <Bouton petit variante="discret" icone={RefreshCw} nom="Refaire avec le profil actuel" occupe={occupe} onClick={refaire} />
      </div>
    </div>
  )
}

const LANGUES = [{ cle: 'fr' as const, nom: 'Français' }, { cle: 'en' as const, nom: 'Anglais' }]

function Preparer({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const { occupe, lancer } = useAction()
  const { data: r } = useReglages()
  const [ia, setIa] = useState(false)
  const [voulue, setVoulue] = useState(c.langue)
  const enAnglais = c.offre?.langue === 'en' || c.documents.some((d) => d.langue === 'en')
  const passer = (langue: 'fr' | 'en') => { if (!occupe && langue !== c.langue) void lancer('langue', async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}/langue`, { corps: { langue } })), langue === 'fr' ? 'Ton dossier est en français.' : 'Ton dossier est en anglais.') }
  const preparer = (corps: object, nom = 'tout') => lancer(nom, async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}/preparer`, { corps: { cv: true, lettre: true, ia, ...corps } })))
  const choisir = (champ: 'cv_id' | 'lettre_id') => (id: number) => lancer('version', async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}`, { methode: 'PATCH', corps: { [champ]: id } })))
  const cv = c.documents.find((d) => d.id === c.cv_id), lettre = c.documents.find((d) => d.id === c.lettre_id)
  if (!cv && !lettre) {
    return (
      <Carte>
        <Vide icone={Wand2} titre="Crée ton dossier en un clic" action={<Bouton variante="plein" icone={Wand2} occupe={occupe === 'tout'} onClick={() => preparer({ langue: voulue })}>{occupe === 'tout' ? 'Création du CV et de la lettre…' : 'Créer mon CV et ma lettre'}</Bouton>}>
          {c.offre ? "Ton CV est réordonné selon l'annonce, ta lettre s'appuie sur tes réalisations et le message d'envoi est prêt. Tout reste modifiable." : "Le CV et la lettre viseront ce poste et cette entreprise. " + (c.spontanee ? "La lettre se présente comme une candidature spontanée." : "Pour les adapter aux mots de l'annonce, ajoute-la d'abord dans Offres.")}
        </Vide>
        {enAnglais && <div className="rang" style={{ justifyContent: 'center', paddingBottom: 14 }}><span className="doux petit">L'annonce est en anglais. Ton dossier sera en</span><Segments nom="Langue du dossier" valeur={voulue} options={LANGUES} changer={setVoulue} /></div>}
        {r?.ia.actif && c.offre && <div className="rang" style={{ justifyContent: 'center', paddingBottom: 12 }}><Interrupteur actif={ia} changer={setIa} libelle="Reformuler avec l'IA" aide="Une à deux minutes. Rien n'est ajouté à ton profil." /></div>}
      </Carte>
    )
  }
  return (
    <Carte titre="CV et lettre" action={r?.ia.actif && c.offre ? <Bouton petit icone={Sparkles} occupe={occupe === 'ia'} onClick={() => preparer({ ia: true }, 'ia')}>Reformuler avec l'IA</Bouton> : undefined}>
      {enAnglais && <div className="rang" style={{ marginBottom: 16 }}><span className="doux petit etire">{occupe === 'langue' ? "Je prépare l'autre version…" : `${c.offre?.langue === 'en' ? "L'annonce est en anglais. " : ''}CV, lettre et messages en`}</span><Segments nom="Langue du dossier" valeur={c.langue} options={LANGUES} changer={passer} /></div>}
      <div className="grille deux" style={{ gap: 18 }}>
        {cv ? <Piece d={cv} versions={c.documents.filter((d) => d.type === 'cv')} choisir={choisir('cv_id')} occupe={occupe === 'cv'} refaire={() => preparer({ lettre: false }, 'cv')} /> : <Vide titre="Pas de CV" action={<Bouton icone={Plus} occupe={occupe === 'cv'} onClick={() => preparer({ lettre: false }, 'cv')}>Créer le CV</Bouton>} />}
        {lettre ? <Piece d={lettre} versions={c.documents.filter((d) => d.type === 'lettre')} choisir={choisir('lettre_id')} occupe={occupe === 'lettre'} refaire={() => preparer({ cv: false }, 'lettre')} /> : <Vide titre="Pas de lettre" action={<Bouton icone={Plus} occupe={occupe === 'lettre'} onClick={() => preparer({ cv: false }, 'lettre')}>Créer la lettre</Bouton>} />}
      </div>
    </Carte>
  )
}

function SurSite({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const { data: p } = useQuery({ queryKey: ['profil'], queryFn: () => api<ReponseProfil>('/profil') })
  const { occupe, lancer } = useAction()
  const lien = c.offre?.url_postuler || c.url
  const [canal, setCanal] = useState(lien?.includes('linkedin') ? 'linkedin' : lien?.includes('indeed') ? 'indeed' : 'site')
  const i = p?.profil.identite
  const lignes: [string, string][] = i ? [['Prénom', i.prenom], ['Nom', i.nom], ['E-mail', i.email], ['Téléphone', i.telephone], ['LinkedIn', i.linkedin], ['GitHub', i.github]] : []
  const fait = () => lancer('fait', async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}/statut`, { corps: { statut: 'envoyee', canal } })), 'Candidature enregistrée. Une relance est prévue si personne ne répond.')
  return (
    <div className="pile" style={{ gap: 18 }}>
      <ol className="pile">
        <li className="rang"><span className="etire">1. {c.spontanee ? 'Ouvre leur page carrières et cherche « candidature spontanée ».' : "Ouvre le formulaire de l'entreprise."}</span>{lien ? <a className="bouton" href={lien} target="_blank" rel="noreferrer"><ExternalLink />{c.spontanee ? 'Ouvrir leur site' : 'Ouvrir le formulaire'}</a> : <span className="doux petit">Aucun lien enregistré</span>}</li>
        <li><span>2. Joins tes PDF et remplis les champs.</span>
          {p && <div className="rang fixe" style={{ marginTop: 10 }}><Favori code={favoriRemplir(p.profil)} nom="Remplir avec Tremplin" /><span className="doux petit">Glisse ce bouton une fois dans ta barre de favoris. Clique dessus dans le formulaire : tes coordonnées s'écrivent, rien n'est envoyé.</span></div>}
          <div style={{ marginTop: 12 }}>
            {lignes.filter(([, v]) => v).map(([n, v]) => <div key={n} className="rang fixe" style={{ padding: '5px 0', borderTop: '1px solid var(--bord)' }}><span className="doux petit" style={{ width: 84, flex: 'none' }}>{n}</span><span className="etire coupe">{v}</span><Copier texte={v} /></div>)}
            {c.reponses.map((x) => <div key={x.id} className="rang fixe haut" style={{ padding: '8px 0', borderTop: '1px solid var(--bord)' }}><span className="etire"><span className="doux petit" style={{ display: 'block' }}>{x.question}</span>{x.reponse || <Link to="/profil?section=reponses" className="petit">Ajouter ta réponse</Link>}</span><Copier texte={x.reponse} /></div>)}
          </div>
        </li>
      </ol>
      <div className="rang" style={{ paddingTop: 14, borderTop: '1px solid var(--bord)' }}>
        <span className="etire">3. Une fois le formulaire envoyé, note-le ici.</span>
        <select aria-label="Où as-tu postulé ?" value={canal} onChange={(e) => setCanal(e.target.value)} style={{ width: 'auto' }}>{Object.entries(CANAUX).filter(([k]) => k !== 'email').map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
        <Bouton variante="plein" icone={Check} occupe={!!occupe} onClick={fait}>J'ai postulé</Bouton>
      </div>
    </div>
  )
}

function OngletDossier({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const [voie, setVoie] = useState<'email' | 'site'>(c.email_contact ? 'email' : 'site')
  const o = c.offre
  return <>
    {c.statut === 'a_preparer' && o?.debut?.etat === 'tot' && (
      <div style={{ marginBottom: 18 }}><Bandeau ton="orange" icone={CalendarClock} action={<Link className="bouton s" to="?onglet=messages&modele=debut">Poser la question</Link>}>
        L'annonce demande un début {o.debut.vite ? 'dès que possible' : `en ${o.debut.dire.toLowerCase()}`} et tu es disponible en {o.disponible}. Demande si la date est souple avant d'y passer du temps.
      </Bandeau></div>
    )}
    <div className="grille deux">
      <Preparer c={c} maj={maj} />
      {c.statut === 'a_preparer' ? (
        <Carte titre="Envoyer" action={<Segments nom="Moyen d'envoi" valeur={voie} changer={setVoie} options={[{ cle: 'site', nom: 'Sur le site' }, { cle: 'email', nom: 'Par e-mail' }]} />}>
          {voie === 'email' ? <Composer key={c.langue} c={c} type="candidature" /> : <SurSite c={c} maj={maj} />}
        </Carte>
      ) : (
        <Carte titre="Candidature envoyée">
          <dl className="pile">
            <div className="rang"><span className="doux" style={{ width: 110 }}>Envoyée</span><span>{c.envoyee_le ? jourSeul(c.envoyee_le) : 'date non précisée'}</span></div>
            <div className="rang"><span className="doux" style={{ width: 110 }}>Par</span><span>{c.canal ? CANAUX[c.canal] ?? c.canal : 'non précisé'}</span></div>
            {c.relance_le && ['envoyee', 'relancee'].includes(c.statut) && <div className="rang"><span className="doux" style={{ width: 110 }}>Relance</span><input type="date" aria-label="Date de relance" style={{ width: 'auto' }} value={c.relance_le.slice(0, 10)} onChange={(e) => e.target.value && void api<CandidatureComplete>(`/candidatures/${c.id}`, { methode: 'PATCH', corps: { relance_le: new Date(e.target.value + 'T09:00').toISOString() } }).then(maj)} /><span className="doux petit">{quand(c.relance_le)}</span></div>}
            {c.nb_relances > 0 && <div className="rang"><span className="doux" style={{ width: 110 }}>Déjà relancée</span><span>{c.nb_relances} fois</span></div>}
          </dl>
          <div className="rang" style={{ marginTop: 16 }}><Link className="bouton" to="?onglet=messages"><Send />Relancer ou répondre</Link></div>
        </Carte>
      )}
    </div>
  </>
}

function OngletMessages({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const { occupe, lancer } = useAction()
  const attente = ['envoyee', 'relancee'].includes(c.statut)
  const [ecrire, setEcrire] = useState<'relance' | 'remerciement' | null>(attente && c.relance_le && new Date(c.relance_le) <= new Date() ? 'relance' : null)
  const [coller, setColler] = useState(false)
  const [params, setParams] = useSearchParams()
  const genre = params.get('modele'), modele = c.modeles.find((m) => m.genre === genre)
  const choisir = (g: string | null) => setParams((p) => { if (g) p.set('modele', g); else p.delete('modele'); return p }, { replace: true })
  const passe = c.entretiens.some((e) => e.passe)
  return (
    <div className="pile l">
      <div className="rang">
        {attente && <Bouton icone={Send} actif={ecrire === 'relance'} onClick={() => setEcrire(ecrire === 'relance' ? null : 'relance')}>Écrire une relance</Bouton>}
        {(passe || (c.statut === 'entretien' && !c.entretiens.length)) && <Bouton icone={Mail} actif={ecrire === 'remerciement'} onClick={() => setEcrire(ecrire === 'remerciement' ? null : 'remerciement')}>Remercier après l'entretien</Bouton>}
        <Bouton icone={ClipboardPaste} onClick={() => setColler(true)}>Coller une réponse</Bouton>
      </div>
      {ecrire && (
        <Carte titre={ecrire === 'relance' ? `Relance${c.nb_relances ? ` n° ${c.nb_relances + 1}` : ''}` : 'Remerciement'} action={ecrire === 'relance' && <Bouton petit icone={Check} occupe={occupe === 'relance'} onClick={() => lancer('relance', async () => { maj(await api<CandidatureComplete>(`/candidatures/${c.id}/relancee`, { corps: { detail: '' } })); setEcrire(null) }, 'Relance notée.')}>Déjà fait ailleurs</Bouton>}>
          <Composer key={ecrire + c.langue} c={c} type={ecrire} apres={() => setEcrire(null)} />
        </Carte>
      )}
      {c.modeles.length > 0 && (
        <Carte titre="Messages prêts à relire">
          <ChoixModele modeles={c.modeles} choisi={genre} choisir={choisir} />
          {modele && <div style={{ marginTop: 14 }}>{modele.canal === 'email' ? <Composer key={modele.genre + c.langue} c={c} type={modele.genre as TypeMessage} apres={() => choisir(null)} />
            : <Brouillon adresse={`/candidatures/${c.id}/message?type=${modele.genre}&langue=${c.langue}`} noms={c.contacts.map((k) => k.nom)} lien={`https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(`${c.entreprise} ${modele.genre === 'recruteur' ? 'recrutement' : 'data'}`)}`} occupe={occupe === 'note'}
                envoye={(m, a) => lancer('note', async () => { maj(await api<CandidatureComplete>(`/candidatures/${c.id}/journal`, { corps: { titre: `${m.nom} envoyé${m.genre === 'invitation' ? 'e' : ''}`, detail: a ? `À ${a}` : '' } })); choisir(null) }, 'Noté dans le journal.')} />}</div>}
        </Carte>
      )}
      {c.courriels.length ? c.courriels.map((m) => (
        <Carte key={m.id}>
          <header className="rang" style={{ marginBottom: 12 }}><Pastille ton={m.sens === 'envoye' ? 'bleu' : 'neutre'}>{m.sens === 'envoye' ? 'Envoyé' : 'Reçu'}</Pastille><span className="fort etire">{m.sujet}</span><span className="doux petit">{jourHeure(m.quand)}</span></header>
          {m.sens === 'recu' ? <Lecture m={m} dansDossier /> : <details className="repli"><summary>À {m.a_adresse}</summary><div className="lettre-recue">{m.corps}</div></details>}
        </Carte>
      )) : !ecrire && !modele && <Carte><Vide icone={Mail} titre="Aucun message">Les réponses reçues sur ta boîte mail arrivent ici toutes seules. Pour LinkedIn ou un portail, colle le message.</Vide></Carte>}
      {coller && <Coller candidature={c.id} fermer={() => { setColler(false); maj() }} />}
    </div>
  )
}

type Repere = NonNullable<CourrielComplet['rendez_vous']>
function FormEntretien({ c, rdv, repere, fermer, maj }: { c: CandidatureComplete; rdv?: Rdv; repere?: Repere; fermer: () => void; maj: (x?: CandidatureComplete) => void }) {
  const { occupe, lancer } = useAction()
  const demain = new Date(Date.now() + 86_400_000); demain.setHours(10, 0, 0, 0)
  const [f, setF] = useState({ type: (rdv ?? repere)?.type ?? 'visio', debut: versChampDate((rdv ?? repere)?.debut ?? demain.toISOString()), duree_min: (rdv ?? repere)?.duree_min ?? 45, lieu: (rdv ?? repere)?.lieu ?? '', notes: rdv?.notes ?? '', bilan: rdv?.bilan ?? '' })
  const enregistrer = () => lancer('rdv', async () => {
    const corps = { ...f, debut: new Date(f.debut).toISOString() }
    maj(await api<CandidatureComplete>(`/candidatures/${c.id}/entretiens${rdv ? `/${rdv.id}` : ''}`, { methode: rdv ? 'PUT' : 'POST', corps }))
    fermer()
  }, 'Entretien enregistré. Rappel la veille.')
  return (
    <Modale titre={rdv ? "Modifier l'entretien" : 'Nouvel entretien'} fermer={fermer} pied={<><Bouton onClick={fermer}>Annuler</Bouton><Bouton variante="plein" occupe={!!occupe} disabled={!f.debut} onClick={enregistrer}>Enregistrer</Bouton></>}>
      <div className="formulaire">
        {repere && <Bandeau>{repere.heure_sure ? "Date lue dans le message. Vérifie-la avant d'enregistrer." : "Seul le jour est lu dans le message. Indique l'heure."}</Bandeau>}
        <div className="colonnes">
          <Champ libelle="Date et heure"><input type="datetime-local" value={f.debut} onChange={(e) => setF({ ...f, debut: e.target.value })} /></Champ>
          <Champ libelle="Durée (minutes)"><input type="number" min={5} max={600} step={5} value={f.duree_min} onChange={(e) => setF({ ...f, duree_min: Number(e.target.value) })} /></Champ>
          <Champ libelle="Format"><select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value as Rdv['type'] })}>{Object.entries(TYPES_RDV).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Champ>
        </div>
        <Champ libelle="Adresse ou lien de visio"><input value={f.lieu} onChange={(e) => setF({ ...f, lieu: e.target.value })} /></Champ>
        <Champ libelle="À préparer"><textarea rows={3} value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Champ>
        {rdv && <Champ libelle="Bilan après l'entretien" aide="Questions posées, points à reprendre, suite annoncée."><textarea rows={4} value={f.bilan} onChange={(e) => setF({ ...f, bilan: e.target.value })} /></Champ>}
      </div>
    </Modale>
  )
}

function FicheEntretien({ f }: { f: Fiche }) {
  return (
    <div className="pile l">
      {f.resume && <p style={{ maxWidth: '72ch' }}>{f.resume}</p>}
      {!!f.points_forts?.length && <div><h3>À mettre en avant</h3><ul className="pile s" style={{ marginTop: 8 }}>{f.points_forts.map((x) => <li key={x} className="rang fixe haut"><Check size={16} style={{ flex: 'none', marginTop: 3, color: 'var(--vert)' }} />{x}</li>)}</ul></div>}
      {!!f.preuves?.length && <div><h3>Tes preuves, dans l'ordre de l'annonce</h3><dl className="pile" style={{ marginTop: 10 }}>{f.preuves.map((p) => <div key={p.texte}><dt className="fort">{p.competence} <span className="doux petit" style={{ fontWeight: 400 }}>{p.ou}</span></dt><dd style={{ margin: 0 }}>{p.texte}</dd></div>)}</dl></div>}
      {!!f.ecarts?.length && <div><h3>Ce qu'on peut te demander et que tu n'as pas</h3><ul className="pile s" style={{ marginTop: 8 }}>{f.ecarts.map((e) => <li key={e.nom}><b>{e.nom}</b>{e.souhaite && ' (un plus)'}{e.proche ? ` : dis que tu ne l'as pas utilisé, et pars ${de(e.proche)}.` : ' : dis-le simplement, et explique comment tu apprends un nouvel outil.'}</li>)}</ul></div>}
      {!!f.questions_ia?.length && <div><h3>Questions propres à cette offre</h3>{f.questions_ia.map((q) => <details key={q.question} className="repli"><summary>{q.question}</summary><div className="pile s" style={{ padding: '0 0 12px 23px' }}><p className="doux">{q.pourquoi}</p><p>{q.piste}</p></div></details>)}</div>}
      {!!f.questions?.length && <div><h3>Questions probables</h3>{f.questions.map((q) => <details key={q.id} className="repli"><summary>{q.question}</summary><p style={{ padding: '0 0 12px 23px', maxWidth: '72ch', whiteSpace: 'pre-line' }}>{q.reponse}</p></details>)}</div>}
      <div className="grille deux">
        {!!f.a_demander?.length && <div><h3>À demander</h3><ul className="pile s puces" style={{ marginTop: 8 }}>{f.a_demander.map((x) => <li key={x}>{x}</li>)}</ul></div>}
        {!!f.a_verifier?.length && <div><h3>À vérifier avant</h3><ul className="pile s puces" style={{ marginTop: 8 }}>{f.a_verifier.map((x) => <li key={x}>{x}</li>)}</ul></div>}
      </div>
    </div>
  )
}

function Entrainer({ c }: { c: CandidatureComplete }) {
  const { data: h } = useHistoires()
  const pretes = h?.histoires.filter((x) => !x.manque.length) ?? []
  return (
    <Carte titre="T'entraîner à voix haute" action={<Link className="bouton s" to={`/entrainement?mode=simulation&candidature=${c.id}`}><Mic />Simuler cet entretien</Link>}>
      {pretes.length ? <><h3>Tes histoires prêtes</h3><ul className="pile s puces" style={{ marginTop: 8 }}>{pretes.map((x) => <li key={x.id}><Link to="/entrainement?mode=histoires">{x.titre}</Link> <span className="doux petit">{x.themes.map((t) => h!.themes.find((y) => y.cle === t)?.nom.toLowerCase()).join(', ')}</span></li>)}</ul></>
        : <p className="doux">Prépare deux ou trois histoires avant l'entretien : un projet, une difficulté, un travail en équipe. <Link to="/entrainement?mode=histoires">Écrire mes histoires</Link></p>}
    </Carte>
  )
}

function OngletEntretien({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const { occupe, lancer } = useAction()
  const { data: r } = useReglages()
  const [params, setParams] = useSearchParams()
  const repere = c.courriels.find((m) => String(m.id) === params.get('rdv'))?.rendez_vous
  const [form, setForm] = useState<Rdv | 'nouveau' | null>(repere && !repere.note ? 'nouveau' : null)
  const fermer = () => { setForm(null); if (params.has('rdv')) setParams((p) => { p.delete('rdv'); return p }, { replace: true }) }
  const generer = (ia: boolean) => lancer(ia ? 'ia' : 'fiche', async () => { await api(`/candidatures/${c.id}/fiche`, { corps: { ia } }); maj(await api<CandidatureComplete>(`/candidatures/${c.id}`)) })
  return (
    <div className="pile l">
      <Carte titre="Rendez-vous" action={<Bouton petit icone={CalendarPlus} onClick={() => setForm('nouveau')}>Ajouter</Bouton>}>
        {c.entretiens.length ? <ul>{c.entretiens.map((e) => (
          <li key={e.id} className="tache">
            <span className={`rond ${e.passe ? '' : 'vert'}`}><CalendarDays aria-hidden /></span>
            <span className="etire"><span className="fort">{jourHeure(e.debut)}</span><span className="doux petit" style={{ display: 'block' }}>{TYPES_RDV[e.type]}, {e.duree_min} min{e.lieu && ', '}{/^https?:\/\//.test(e.lieu) ? <a href={e.lieu} target="_blank" rel="noreferrer">lien de la visio</a> : e.lieu}</span>{e.bilan && <span className="petit" style={{ display: 'block', whiteSpace: 'pre-line' }}>{e.bilan}</span>}</span>
            <a className="bouton s" href={`/api/agenda/tremplin.ics?entretien_id=${e.id}`} download>Calendrier</a>
            <Bouton petit icone={FilePenLine} nom={e.passe ? 'Écrire le bilan' : 'Modifier'} onClick={() => setForm(e)} />
            <Bouton petit variante="discret" icone={Trash2} nom="Supprimer ce rendez-vous" onClick={() => lancer('supp', async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}/entretiens/${e.id}`, { methode: 'DELETE' })))} />
          </li>
        ))}</ul> : <p className="doux">Aucun rendez-vous noté.</p>}
      </Carte>
      <Entrainer c={c} />
      <Carte titre="Fiche de préparation" action={c.fiche.questions && <div className="rang serre">{r?.ia.actif && c.offre && <Bouton petit icone={Sparkles} occupe={occupe === 'ia'} onClick={() => generer(true)}>Approfondir avec l'IA</Bouton>}<Bouton petit icone={RefreshCw} occupe={occupe === 'fiche'} onClick={() => generer(false)}>Refaire</Bouton></div>}>
        {c.fiche.questions ? <FicheEntretien f={c.fiche} /> : <Vide icone={BookOpen} titre="Prépare cet entretien" action={<Bouton variante="plein" icone={Wand2} occupe={occupe === 'fiche'} onClick={() => generer(false)}>Créer la fiche</Bouton>}>Tes réalisations à citer, ce que l'annonce demande et que tu n'as pas, les questions probables avec leurs réponses.</Vide>}
      </Carte>
      {form && <FormEntretien c={c} rdv={form === 'nouveau' ? undefined : form} repere={form === 'nouveau' ? repere ?? undefined : undefined} fermer={fermer} maj={maj} />}
    </div>
  )
}

function OngletJournal({ c, maj }: { c: CandidatureComplete; maj: (x?: CandidatureComplete) => void }) {
  const { occupe, lancer } = useAction()
  const [notes, setNotes] = useState(c.notes)
  const [etat, setEtat] = useState('')
  const retarde = useRetard(notes, 700)
  useEffect(() => {
    if (retarde === c.notes) return
    setEtat('Enregistrement…')
    void api<CandidatureComplete>(`/candidatures/${c.id}`, { methode: 'PATCH', corps: { notes: retarde } }).then((x) => { cache.setQueryData(['candidature', c.id], x); setEtat('Enregistré') }, () => setEtat('Pas enregistré'))
  }, [retarde])
  const [k, setK] = useState<{ nom: string; role: string; email: string; telephone: string; lien: string } | null>(null)
  return (
    <div className="grille deux">
      <Carte titre="Historique">
        <ol className="journal">{c.evenements.map((e) => <li key={e.id} className={e.type === 'statut' ? 'statut' : ''}><div className="fort">{e.titre}</div>{e.detail && <div className="petit" style={{ whiteSpace: 'pre-line' }}>{e.detail}</div>}<div className="doux petit">{ilya(e.quand)}</div></li>)}</ol>
      </Carte>
      <div className="pile" style={{ gap: 18 }}>
        <Carte titre="Notes" action={<span className="doux petit" role="status">{etat}</span>}><textarea aria-label="Notes" rows={7} value={notes} placeholder="Infos sur l'équipe, salaire évoqué, impressions…" onChange={(e) => setNotes(e.target.value)} /></Carte>
        <Carte titre="Contacts" action={!k && <Bouton petit icone={Plus} onClick={() => setK({ nom: '', role: '', email: '', telephone: '', lien: '' })}>Ajouter</Bouton>}>
          {c.contacts.map((x) => <div key={x.id} className="tache"><span className="etire"><span className="fort">{x.nom}</span> <span className="doux petit">{x.role}</span><span className="petit" style={{ display: 'block' }}>{[x.email, x.telephone].filter(Boolean).join(', ')} {/^https?:\/\//.test(x.lien) && <a href={x.lien} target="_blank" rel="noreferrer">Profil</a>}</span></span><Bouton petit variante="discret" icone={Trash2} nom={`Retirer ${x.nom}`} onClick={() => lancer('contact', async () => maj(await api<CandidatureComplete>(`/candidatures/${c.id}/contacts/${x.id}`, { methode: 'DELETE' })))} /></div>)}
          {!c.contacts.length && !k && <p className="doux">Note ici le recruteur ou la personne qui t'a parlé du poste.</p>}
          {k && <div className="formulaire" style={{ marginTop: 10 }}>
            <div className="colonnes"><Champ libelle="Nom"><input autoFocus value={k.nom} onChange={(e) => setK({ ...k, nom: e.target.value })} /></Champ><Champ libelle="Rôle"><input value={k.role} onChange={(e) => setK({ ...k, role: e.target.value })} /></Champ></div>
            <div className="colonnes"><Champ libelle="E-mail"><input type="email" value={k.email} onChange={(e) => setK({ ...k, email: e.target.value })} /></Champ><Champ libelle="Téléphone"><input value={k.telephone} onChange={(e) => setK({ ...k, telephone: e.target.value })} /></Champ></div>
            <Champ libelle="Lien (LinkedIn)"><input type="url" value={k.lien} onChange={(e) => setK({ ...k, lien: e.target.value })} /></Champ>
            <div className="rang"><Bouton variante="plein" occupe={!!occupe} disabled={!k.nom.trim()} onClick={() => lancer('contact', async () => { maj(await api<CandidatureComplete>(`/candidatures/${c.id}/contacts`, { corps: k })); setK(null) })}>Ajouter</Bouton><Bouton onClick={() => setK(null)}>Annuler</Bouton></div>
          </div>}
        </Carte>
      </div>
    </div>
  )
}

type Onglet = 'dossier' | 'messages' | 'entretien' | 'journal'
export default function Dossier() {
  const id = Number(useParams().id)
  const aller = useNavigate()
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [params, setParams] = useSearchParams()
  const [supprimer, setSupprimer] = useState(false)
  const { data: c, error } = useQuery({ queryKey: ['candidature', id], queryFn: () => api<CandidatureComplete>(`/candidatures/${id}`) })
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!c) return <Chargement />
  const maj = (x?: CandidatureComplete) => { suiviChange(x); if (!x) void cache.invalidateQueries({ queryKey: ['candidature', id] }) }
  const onglet = (params.get('onglet') as Onglet) ?? 'dossier'
  const attendus = c.courriels.filter((m) => m.sens === 'recu' && !m.traite).length
  const suivre = () => c.cible ? aller(`/entreprises/${c.cible}`) : void lancer('cible', async () => {
    const x = await api<CibleComplete>('/cibles', { corps: { nom: c.entreprise, site: c.offre ? '' : c.url } })
    rafraichir('candidature', 'cibles')
    dire(`${x.nom} est dans tes entreprises suivies.`, { lien: { vers: `/entreprises/${x.id}`, nom: 'Ouvrir' } })
  })
  const changer = (statut: Statut) => lancer('statut', async () => maj(await api<CandidatureComplete>(`/candidatures/${id}/statut`, { corps: { statut } })), `Statut : ${STATUTS[statut].nom.toLowerCase()}.`)
  return (
    <div className="page">
      <Link to="/candidatures" className="rang serre petit" style={{ marginBottom: 12 }}><ArrowLeft size={15} />Candidatures</Link>
      <header className="entete">
        {c.score !== null && <Score valeur={c.score} taille="grand" />}
        <div className="texte"><h1>{c.poste}</h1><p>{[c.entreprise, c.lieu, c.contrat].filter(Boolean).join(' · ')}</p><div className="rang serre" style={{ marginTop: 9 }}><PastilleStatut statut={c.statut} />{c.spontanee && <Pastille>Candidature spontanée</Pastille>}{c.offre && !c.offre.active && <Pastille ton="orange">Offre fermée</Pastille>}{c.prochain_entretien && <Pastille ton="vert" icone={CalendarDays}>Entretien {quand(c.prochain_entretien)}</Pastille>}</div></div>
        <div className="actions">
          <select aria-label="Changer le statut" style={{ width: 'auto' }} value={c.statut} disabled={!!occupe} onChange={(e) => changer(e.target.value as Statut)}>{Object.entries(STATUTS).map(([k, s]) => <option key={k} value={k}>{s.nom}</option>)}</select>
          {c.offre ? <Link className="bouton" to={`/offres/${c.offre.id}`}><BriefcaseBusiness />L'offre</Link> : c.url && <a className="bouton" href={c.url} target="_blank" rel="noreferrer"><ExternalLink />{c.spontanee ? 'Leur site' : "L'annonce"}</a>}
          <Bouton icone={Building2} nom={c.cible ? `Ouvrir le suivi : ${c.entreprise}` : `Suivre ${c.entreprise}`} actif={!!c.cible} occupe={occupe === 'cible'} onClick={suivre} />
          <Bouton icone={Trash2} nom="Supprimer cette candidature" onClick={() => setSupprimer(true)} />
        </div>
      </header>
      <div className="carte" style={{ marginBottom: 18, padding: '18px 10px 14px' }}><Etapes c={c} /></div>
      {c.statut === 'proposition' && <div style={{ marginBottom: 18 }}><Bandeau ton="vert" action={<Bouton petit variante="plein" onClick={() => changer('acceptee')}>J'accepte</Bouton>}>Tu as une proposition. Prends le temps de comparer le salaire, le contrat et la date de début.</Bandeau></div>}
      <Onglets valeur={onglet} changer={(v) => setParams(v === 'dossier' ? {} : { onglet: v }, { replace: true })} options={[{ cle: 'dossier', nom: 'Dossier', icone: FilePenLine }, { cle: 'messages', nom: 'Messages', icone: Mail, n: attendus }, { cle: 'entretien', nom: 'Entretien', icone: CalendarDays }, { cle: 'journal', nom: 'Journal', icone: History }]} />
      <div style={{ marginTop: 18 }} key={c.id + onglet}>
        {onglet === 'dossier' && <OngletDossier c={c} maj={maj} />}{onglet === 'messages' && <OngletMessages c={c} maj={maj} />}{onglet === 'entretien' && <OngletEntretien c={c} maj={maj} />}{onglet === 'journal' && <OngletJournal c={c} maj={maj} />}
      </div>
      {supprimer && (
        <Modale titre="Supprimer cette candidature ?" fermer={() => setSupprimer(false)} pied={<><Bouton onClick={() => setSupprimer(false)}>Garder</Bouton><Bouton variante="danger" icone={Trash2} occupe={occupe === 'supprimer'} onClick={() => lancer('supprimer', async () => { await api(`/candidatures/${id}`, { methode: 'DELETE' }); suiviChange(); dire(`${c.entreprise} : candidature supprimée.`); aller('/candidatures') })}>Supprimer</Bouton></>}>
          <p>L'historique, les notes, les contacts et {pluriel(c.entretiens.length, 'rendez-vous', 'rendez-vous')} seront effacés définitivement. Si tu renonces au poste, choisis plutôt le statut « Retirée ».</p>
        </Modale>
      )}
    </div>
  )
}
