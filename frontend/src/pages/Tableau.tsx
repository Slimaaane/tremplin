import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BriefcaseBusiness, Building2, CalendarDays, FilePenLine, MessageSquareReply, PartyPopper, Send, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Cloche } from '../App'
import { Bandeau, Carte, Chargement, Entete, Probleme, Score, Vide } from '../composants/base'
import { Barres, CarteGraphique, Semaines } from '../composants/Graphiques'
import { anciennete, ilya, jour, phrase, pluriel, quand } from '../outils'
import type { ReponseProfil, Tableau } from '../types'

const TACHES: Record<string, [LucideIcon, string]> = {
  entretien: [CalendarDays, 'vert'], reponse: [MessageSquareReply, 'bleu'], relance: [Send, 'orange'], preparer: [FilePenLine, ''], offre: [BriefcaseBusiness, ''], entreprise: [Building2, 'orange'],
}

export default function PageTableau() {
  const { data: t, error, refetch } = useQuery({ queryKey: ['tableau'], queryFn: () => api<Tableau>('/tableau') })
  const { data: p } = useQuery({ queryKey: ['profil'], queryFn: () => api<ReponseProfil>('/profil') })
  if (error) return <div className="page"><Probleme erreur={error} reessayer={refetch} /></div>
  if (!t) return <Chargement />
  const c = t.compteurs
  const reste = Math.max(0, t.objectif.cible - t.objectif.fait)
  const conversion = (n: number) => (c.envoyees ? ` (${Math.round((100 * n) / c.envoyees)} %)` : '')
  return (
    <div className="page">
      <Entete titre={`Bonjour${p?.profil.identite.prenom ? ` ${p.profil.identite.prenom}` : ''}`} texte={
        t.collecte ? <>{pluriel(c.offres_pertinentes, 'offre correspond', 'offres correspondent')} à tes critères{c.offres_nouvelles && c.offres_nouvelles < c.offres_pertinentes ? `, dont ${pluriel(c.offres_nouvelles, 'arrivée', 'arrivées')} depuis hier` : ''}. Dernière collecte {phrase(ilya(t.collecte.fin))}</> : 'La première collecte démarre toute seule. Les offres arrivent en moins d’une minute.'
      }><Cloche /></Entete>
      <div className="pile l">
        {t.courriel.bilan?.erreur && <Bandeau ton="rouge" action={<Link className="bouton s" to="/reglages?section=courriel">Réglages</Link>}>Ta boîte mail n'est plus lue : {t.courriel.bilan.erreur}</Bandeau>}
        <div className="grille deux-tiers">
          <Carte titre="À faire maintenant">
            {t.a_faire.length ? <div>{t.a_faire.map((x, i) => {
              const [Icone, ton] = TACHES[x.type] ?? [ArrowRight, '']
              return (
                <Link key={i} to={x.lien} className="tache">
                  <span className={`rond ${ton}`}><Icone aria-hidden /></span>
                  <span className="etire"><span className="fort" style={{ display: 'block' }}>{x.titre}</span><span className="doux petit coupe" style={{ display: 'block' }}>{x.detail}</span></span>
                  {x.quand && <span className="doux petit">{quand(x.quand)}</span>}
                </Link>
              )
            })}</div> : c.envoyees ? <Vide icone={PartyPopper} titre="Tout est à jour" action={<Link className="bouton" to="/offres">Parcourir les offres</Link>} />
              : <Vide icone={Send} titre="Choisis ta première offre" action={<Link className="bouton plein" to="/offres">Voir les offres</Link>}>Tremplin adapte ton CV, écrit la lettre et suit la réponse.</Vide>}
          </Carte>
          <div className="pile" style={{ gap: 18 }}>
            <Carte titre="Objectif de la semaine">
              <div className="rang fixe" style={{ alignItems: 'baseline', gap: 8 }}>
                <b style={{ font: '650 2.3rem/1 var(--titre)', letterSpacing: '-.03em' }}>{t.objectif.fait}</b><span className="doux">sur {pluriel(t.objectif.cible, 'candidature')}</span>
              </div>
              <div style={{ height: 10, borderRadius: 6, background: 'var(--neutre-pale)', overflow: 'hidden', margin: '12px 0 8px' }}>
                <div style={{ width: `${Math.min(100, (100 * t.objectif.fait) / Math.max(1, t.objectif.cible))}%`, height: '100%', background: 'var(--s1)', borderRadius: '0 5px 5px 0' }} />
              </div>
              <p className="doux petit">{reste ? `Encore ${reste} pour l'atteindre avant dimanche.` : 'Objectif atteint, bravo.'}</p>
            </Carte>
            {t.questionnaire.faites < t.questionnaire.total && (
              <Carte titre="Compléter mon profil">
                <p className="petit">Salaire, chiffres de tes réalisations, outils, certifications : {t.questionnaire.faites ? `encore ${pluriel(t.questionnaire.total - t.questionnaire.faites, 'étape')}` : 'une dizaine de minutes'} pour des CV plus précis et de meilleurs scores.</p>
                <div style={{ height: 8, borderRadius: 6, background: 'var(--neutre-pale)', overflow: 'hidden', margin: '12px 0' }}><div style={{ width: `${(100 * t.questionnaire.faites) / t.questionnaire.total}%`, height: '100%', background: 'var(--s1)', borderRadius: '0 5px 5px 0' }} /></div>
                <Link className="bouton plein" to="/questionnaire">{t.questionnaire.faites ? 'Continuer' : 'Commencer'}</Link>
              </Carte>
            )}
            <Carte titre="Mon plan" action={<span className="doux petit">{t.plan.faites} sur {t.plan.total}</span>}>
              <p className="petit"><span className="fort">{t.plan.phase}</span> <span className="doux">jusqu'au {jour(t.plan.fin)}{t.plan.dite && `, disponible en ${t.plan.disponible}`}.</span></p>
              <ul className="pile s petit" style={{ margin: '10px 0 12px' }}>{t.plan.prochaines.filter((x) => x.id !== 'questionnaire' || t.questionnaire.faites >= t.questionnaire.total).map((x) => <li key={x.id}>{x.lien && !/^https?:/.test(x.lien) ? <Link to={x.lien}>{x.titre}</Link> : x.titre}{x.echeance && <span className="doux">, avant le {jour(x.echeance)}</span>}</li>)}</ul>
              <Link className="bouton s" to="/plan">Voir le plan</Link>
            </Carte>
          </div>
        </div>
        <div className="mesures">
          <div className="mesure"><b>{c.envoyees}</b><span>candidatures envoyées</span></div>
          <div className="mesure"><b>{c.en_attente}</b><span>en attente de réponse</span></div>
          <div className="mesure"><b>{c.taux_reponse === null ? '-' : `${c.taux_reponse} %`}</b><span>de réponses</span> {c.delai_median !== null && <small>en {pluriel(c.delai_median, 'jour')} (médiane)</small>}</div>
          <div className="mesure"><b>{c.entretiens}</b><span>{c.entretiens > 1 ? 'entretiens obtenus' : 'entretien obtenu'}</span></div>
        </div>
        <div className="grille deux-tiers">
          <CarteGraphique titre="Rythme des 8 dernières semaines" entetes={['Semaine du', 'Envoyées', 'Réponses']} lignes={t.semaines.map((s) => [jour(s.debut), s.envoyees, s.reponses])}>
            <Semaines semaines={t.semaines} cible={t.objectif.cible} />
          </CarteGraphique>
          <CarteGraphique titre="De l'envoi à la proposition" entetes={['Étape', 'Nombre']} lignes={t.entonnoir.map((e) => [e.etape, e.nb])}>
            <Barres etiquette={104} max={Math.max(1, c.envoyees)} donnees={t.entonnoir.map((e) => ({ nom: e.etape, valeur: e.nb, detail: <>{pluriel(e.nb, 'candidature')}{conversion(e.nb)}</> }))} />
            {c.refus > 0 && <p className="doux petit" style={{ marginTop: 12 }}>{pluriel(c.refus, 'refus', 'refus')} à ce jour.</p>}
          </CarteGraphique>
        </div>
        <Carte titre="Meilleures offres à regarder" action={<Link to="/offres">Toutes les offres</Link>} className="nue-bas">
          {t.meilleures.length ? <div className="grille deux" style={{ gap: '0 28px' }}>{t.meilleures.map((o) => (
            <Link key={o.id} to={`/offres/${o.id}`} className="tache" style={{ borderTop: 0 }}>
              <Score valeur={o.score} /><span className="etire"><span className="fort coupe" style={{ display: 'block' }}>{o.titre}</span><span className="doux petit coupe" style={{ display: 'block' }}>{[o.entreprise, o.ville, o.contrat].filter(Boolean).join(' · ')}</span></span>
              <span className="doux petit">{anciennete(o.publiee_le)}</span>
            </Link>
          ))}</div> : <p className="doux">Aucune offre nouvelle dans tes critères. Élargis-les dans <Link to="/reglages">Réglages</Link>.</p>}
        </Carte>
      </div>
    </div>
  )
}
