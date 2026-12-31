export type Statut = 'a_preparer' | 'envoyee' | 'relancee' | 'entretien' | 'proposition' | 'acceptee' | 'refusee' | 'sans_reponse' | 'retiree'
export type Categorie = 'accuse' | 'refus' | 'entretien' | 'test' | 'proposition' | 'infos' | 'autre'

export interface Offre {
  id: number; titre: string; titre_original: string; entreprise: string; ville: string | null; lieu: string; departement: string | null
  distance_km: number | null; teletravail: 'sur_site' | 'hybride' | 'total' | null; contrat: string | null; experience_min: number | null; niveau: string | null
  salaire_min: number | null; salaire_max: number | null; salaire_texte: string | null; langue: string; famille: string | null; famille_nom: string | null
  debut: { dire: string; vite: boolean; etat: 'ok' | 'tot' | 'inconnu' } | null; jeunes: string | null
  score: number; acquises: string[]; manquantes: string[]; nb_competences: [number, number]; publiee_le: string | null; collectee_le: string
  active: boolean; etat: 'nouvelle' | 'vue' | 'favorite' | 'masquee'; source: string; incomplete: boolean; importee: boolean; supprimable: boolean; candidature: { id: number; statut: Statut } | null
}
export interface BlocScore { points: number; max: number; texte: string; trouvees?: CompetenceNotee[]; manquantes?: CompetenceNotee[] }
export interface CompetenceNotee { nom: string; force: number; poids: number; souhaite: boolean }
export interface OffreComplete extends Offre {
  disponible: string | null
  description_html: string; url: string; url_postuler: string; email_contact: string | null; competences: { nom: string; categorie: string; forme: string; souhaite: boolean }[]
  score_detail: { competences: BlocScore; metier: BlocScore; experience: BlocScore; lieu: BlocScore; contrat: BlocScore; plafond?: { valeur: number; raison: string; avant: number } }
  autres_sources: { id: number; source: string; url: string }[]; documents: DocumentResume[]; cible: number | null
}
export interface ListeOffres { total: number; page: number; par_page: number; offres: Offre[] }

export interface DocumentResume {
  id: number; type: 'cv' | 'lettre'; nom: string; offre_id: number | null; candidature_id: number | null; gabarit: string; couleur: string; langue: 'fr' | 'en'
  pages: number; moteur: string; latex_manuel: boolean; couverture: number | null; fichier: string | null; cree_le: string; maj_le: string
}
export interface Mot { nom: string; forme: string; poids: number; souhaite: boolean; douce?: boolean }
export interface Entree { id: string; titre: string; sous_titre: string; dates: string; dates_courtes?: string; points: { id: string; texte: string }[] }
export interface ContenuCV {
  titre: string; accroche: string; ordre: string[]; competences: { libelle: string; elements: string[] }[]; experiences: Entree[]; projets: Entree[]
  formations: { id: string; titre: string; sous_titre: string; dates: string }[]; langues: { libelle: string; elements: string[] }[]
}
export interface ContenuLettre { destinataire: string[]; lieu_date: string; objet: string; salutation: string; blocs: { texte?: string; liste?: string[] }[]; politesse: string }
export interface DocumentComplet extends DocumentResume {
  contenu: ContenuCV & ContenuLettre; latex: string; offre: { id: number; titre: string; entreprise: string; langue: string } | null
  analyse: {
    mots: number; pages: number; couverture?: number | null; atteignable?: number | null; couvertes?: Mot[]; oubliees?: Mot[]; absentes?: Mot[]
    controles?: { texte: string; ok: boolean; conseil: string }[]; conseils?: string[]; refus?: { texte: string; raisons: string[] }[]
    options?: { ordre: string; projets_imposes: string[]; projets_exclus: string[]; disponibilite: boolean }
  }
}

export interface Candidature {
  id: number; offre_id: number | null; entreprise: string; poste: string; lieu: string; url: string; email_contact: string | null; statut: Statut; canal: string | null
  envoyee_le: string | null; premiere_reponse_le: string | null; relance_le: string | null; nb_relances: number; close_le: string | null; cv_id: number | null; lettre_id: number | null
  creee_le: string; maj_le: string; score: number | null; contrat: string | null; offre_active: boolean | null; langue: 'fr' | 'en'; prochain_entretien: string | null; nb_entretiens: number; a_lire: boolean; spontanee: boolean
}
export interface Rdv {
  id: number; candidature_id: number; entreprise: string; poste: string; type: 'telephone' | 'visio' | 'sur_place' | 'test'; debut: string; duree_min: number
  lieu: string; notes: string; bilan: string; passe: boolean
}
export interface CourrielResume {
  id: number; sens: 'recu' | 'envoye'; de_nom: string; de_adresse: string; a_adresse: string; sujet: string; quand: string; categorie: Categorie; categorie_nom: string
  confiance: number; traite: boolean; statut_propose: Statut | null; extrait: string; candidature: { id: number; entreprise: string; poste: string; statut: Statut } | null
}
export interface CourrielComplet extends CourrielResume {
  corps: string; indices: string[]; rattachement: { points?: number; raisons?: string[] }; suggestions?: { id: number; entreprise: string; poste: string }[]
  rendez_vous?: { debut: string; heure_sure: boolean; duree_min: number; type: Rdv['type']; lieu: string; note: boolean } | null
}
export interface Fiche {
  poste?: string; entreprise?: string; preuves?: { competence: string; texte: string; ou: string }[]; ecarts?: { nom: string; souhaite: boolean; proche: string | null }[]
  questions?: { id: string; theme: string; question: string; reponse: string }[]; a_demander?: string[]; a_verifier?: string[]; genere_le?: string; moteur?: string
  resume?: string; points_forts?: string[]; points_faibles?: string[]; questions_ia?: { question: string; pourquoi: string; piste: string }[]
}
export interface CandidatureComplete extends Candidature {
  notes: string; message: { sujet?: string; corps?: string }; fiche: Fiche; offre: (Offre & { url: string; url_postuler: string; disponible: string | null }) | null
  evenements: { id: number; type: string; quand: string; titre: string; detail: string }[]
  contacts: { id: number; nom: string; role: string; email: string; telephone: string; lien: string }[]
  entretiens: Rdv[]; courriels: CourrielComplet[]; documents: DocumentResume[]; reponses: { id: string; question: string; reponse: string }[]
  modeles: ModeleResume[]; cible: number | null
}

export interface Tableau {
  compteurs: Record<'offres_pertinentes' | 'offres_nouvelles' | 'envoyees' | 'en_attente' | 'en_cours' | 'reponses' | 'entretiens' | 'propositions' | 'refus', number> & { taux_reponse: number | null; delai_median: number | null }
  plan: { phase: string; faites: number; total: number; fin: string; prochaines: { id: string; titre: string; lien: string; echeance: string | null }[]; mois: number; disponible: string; dite: boolean }
  entonnoir: { etape: string; nb: number }[]; semaines: { debut: string; envoyees: number; reponses: number }[]; objectif: { cible: number; fait: number }
  a_faire: { type: string; titre: string; detail: string; quand: string | null; lien: string }[]
  meilleures: { id: number; titre: string; entreprise: string; ville: string; score: number; contrat: string | null; publiee_le: string | null }[]
  collecte: { fin: string; nouvelles: number; retenues: number } | null; manques_profil: { section: string; texte: string }[]; questionnaire: { faites: number; total: number }
  courriel: { actif: boolean; bilan: { quand: string; erreur: string | null } | null }; non_lues: number
}
export interface Marche {
  total: number; competences: { nom: string; nb: number; part: number; force: number; categorie: string }[]; a_apprendre: { nom: string; nb: number; part: number; gain: number }[]
  entreprises: Compte[]; villes: Compte[]; experience: Compte[]; teletravail: Compte[]
  salaires: { nb: number; median: number | null; familles: { nom: string; nb: number; median: number }[] }; familles: { cle: string; nom: string; nb: number }[]
}
export interface Compte { nom: string; nb: number }
export interface NotificationT { id: number; genre: string; titre: string; texte: string; lien: string; niveau: 'info' | 'succes' | 'alerte'; creee_le: string; lue: boolean }
export interface Collecte {
  en_cours: boolean; fait: number; total: number
  passages: { id: number; debut: string; fin: string; lues: number; retenues: number; nouvelles: number; detail: { nom: string; lues: number; retenues: number; nouvelles: number; erreur: string | null; duree: number }[] | null }[]
}

export interface ModeleResume { genre: string; nom: string; aide: string; canal: 'linkedin' | 'email' }
export interface Modele extends ModeleResume { sujet: string; corps: string; limite: number | null }

export type EtatCible = 'a_contacter' | 'contactee' | 'echange' | 'ecartee'
export interface Cible {
  id: number; nom: string; etat: EtatCible; site: string; action: string; relance_le: string | null; echue: boolean; offres: number; dans_criteres: number; score: number | null
  candidatures: number; contacts: number; ville: string | null; effectif: string | null; activite: string | null; dernier: { quand: string; texte: string } | null; maj_le: string
}
export interface Programme {
  id: string; entreprise: string; nom: string; url: string; ouvre: string | null; ferme: string | null; cadre: string; etapes: string[]; conditions: string[]; attention: string
  etat: 'ouvert' | 'bientot' | 'surveiller' | 'ferme'; jours: number | null; cible: number | null
}
export interface ListeCibles {
  cibles: Cible[]; programmes: Programme[]; a_surveiller: { entreprise: string; url: string; note: string }[]; releve_le: string
  suggestions: { nom: string; offres: number; score: number; meilleure: { id: number; titre: string }; metiers: string[]; ville: string | null }[]
}
export interface PersonneCible { nom: string; role: string; email: string; lien: string; note: string }
export interface FicheRegistre {
  siren: string; nom: string; adresse: string; code_postal: string | null; ville: string; effectif: string | null; categorie: string | null; activite: string | null; creation: string | null
  ca: { annee: string; montant: number } | null; url: string
}
export interface CibleComplete extends Cible {
  notes: string; contacts_liste: PersonneCible[]; journal: { quand: string; texte: string }[]; fiche: FicheRegistre | null; liens: { nom: string; url: string }[]; creee_le: string
  offres_liste: (Offre & { dans_criteres: boolean })[]; candidatures_liste: { id: number; poste: string; statut: Statut; envoyee_le: string | null; spontanee: boolean }[]
  messages: ModeleResume[]; postes: string[]; programmes: Programme[]
}

export interface AlertesMail { actif: boolean; boite: boolean; recues: Record<string, number>; total: number; recherches: { site: string; aide: string; liens: { nom: string; url: string }[] }[] }

export interface LotDossiers { en_cours: boolean; fait: number; total: number; nom: string; echecs: string[]; possibles: number; resumes: number }

export interface TextesLinkedIn {
  titres: string[]; infos: string; experiences: { id: string; poste: string; entreprise: string; lieu: string; periode: string; texte: string; competences: string[] }[]
  projets: { id: string; nom: string; lien: string; texte: string }[]; competences: string[]; notions: string[]; metiers: string[]; profil: string; email: boolean
  limites: { titre: number; infos: number; experience: number; poste: number; competences: number }
}
export interface FicheProjet { id: string; question: string; resultat: string; legende: string }
export interface ReglagesPortfolio { langue: 'fr' | 'en'; couleur: string; intro: string; email: boolean; fiches: FicheProjet[] }
export interface PortfolioLu {
  reglages: ReglagesPortfolio; intro_profil: string; conseils: string[]; depot: string; site: string; github: string; email: boolean; couleurs: Record<string, string>
  projets: { id: string; nom: string; outils: string; lien: string; image: boolean }[]
}

export type ClePhase = 'bases' | 'reseau' | 'vague' | 'signer'
export interface TachePlan { id: string; titre: string; detail: string; lien: string; auto: boolean; n: number | null; sur: number; echeance: string | null; compte: boolean; fait: boolean; ecartee: boolean; perso: boolean }
export interface PhasePlan { cle: ClePhase; nom: string; but: string; debut: string; fin: string; etat: 'en_cours' | 'passee' | 'a_venir'; taches: TachePlan[]; faites: number; total: number }
export interface PlanComplet {
  disponible: { date: string; dire: string; mois: number; dite: boolean }; phase: ClePhase; phases: PhasePlan[]; prochaines: (TachePlan & { phase_nom: string })[]
  semaine: { mesures: { cle: 'candidatures' | 'contacts' | 'simulations'; fait: number; conseil: number }[]; objectif: number; conseil: number }
  source: { nom: string; url: string }; faites: number; total: number
}

export type PartieRecit = 'situation' | 'tache' | 'action' | 'resultat'
export interface Histoire extends Record<PartieRecit, string> { id: number; titre: string; source: string; themes: string[]; manque: PartieRecit[]; mots: number; duree_s: number; maj_le: string }
export interface Histoires {
  histoires: Histoire[]; pretes: number; themes: { cle: string; nom: string; n: number }[]
  propositions: { source: string; titre: string; ou: string; action: string; themes: string[] }[]
  presentation: { texte: string; a_ecrire: boolean; mots: number; duree_s: number }
}

export interface TexteBi { fr: string; en: string }
export interface PointP { id: string; fr: string; en: string; tags: string[] }
export interface Profil {
  identite: Record<'prenom' | 'nom' | 'telephone' | 'email' | 'linkedin' | 'github' | 'site' | 'ville' | 'permis', string>
  situation: TexteBi
  accroches: { id: string; familles: string[]; titre: TexteBi; texte: TexteBi }[]; groupes: { cle: string; libelle: TexteBi }[]
  competences: { nom: string; nom_en: string; groupe: string; niveau: number; cles: string[] | null }[]
  experiences: { id: string; poste: TexteBi; entreprise: string; lieu: string; debut: string; fin: string; optionnel: boolean; points: PointP[] }[]
  projets: { id: string; nom: TexteBi; contexte: TexteBi; stack: string; lien: string; familles: string[]; actif: boolean; points: PointP[] }[]
  formations: { id: string; diplome: TexteBi; etablissement: string; lieu: string; debut: string; fin: string; optionnel: boolean }[]
  certifications: Certification[]; langues: { nom: TexteBi; niveau: TexteBi }[]; interets: TexteBi; motivation: TexteBi; reponses: { id: string; question: string; reponse: string }[]
}
export interface Certification { id: string; nom: string; organisme: string; date: string; lien: string; en_cours: boolean }
export interface ReponseProfil { profil: Profil; manques: { section: string; texte: string }[]; niveaux: Record<string, number>; exemple: boolean; referentiel?: { nom: string; categorie: string }[] }

export interface Reglages {
  recherche: {
    familles: string[]; contrats: string[]; regions: string[]; teletravail_ok: boolean; domicile: string; experience_ans: number; mots_cles: string[]; mots_exclus: string[]
    entreprises_exclues: string[]; seuil_alerte: number; salaire_min: number; salaire_cible: number
  }
  sources: Record<string, boolean>; collecte: { auto: boolean; intervalle_h: number }
  courriel: {
    actif: boolean; adresse: string; nom: string; imap_hote: string; imap_port: number; smtp_hote: string; smtp_port: number; securite: string; dossier: string
    intervalle_min: number; historique_jours: number; maj_auto: boolean; alertes: boolean
  }
  suivi: { relance_jours: number; relance2_jours: number; sans_reponse_jours: number; objectif_semaine: number }
  notifications: { macos: boolean; discord: boolean; resume_mail: boolean; heure_resume: string }
  ia: { moteur: string; modele: string; courriels: boolean }; cv: { gabarit: string; couleur: string; langue: 'fr' | 'offre' }
  entreprises: Entreprise[]
}
export interface Entreprise { nom: string; type: string; slug: string; actif: boolean }
export interface ReponseReglages {
  systeme: { coffre: string; lanceur: string; demarrage: { activer: string; arreter: string }; notifications: string }
  reglages: Reglages; secrets: Record<string, boolean>; noms_secrets: Record<string, string>
  ia: { moteur: string; actif: boolean; modele: string; claude_code: boolean; cle_api: boolean }; latex: boolean; taches: Record<string, string | null>
  familles: { cle: string; nom: string }[]; contrats: string[]; regions: { cle: string; nom: string }[]
}
