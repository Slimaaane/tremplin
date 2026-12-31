import type { Categorie, Statut } from './types'

const relatif = new Intl.RelativeTimeFormat('fr', { numeric: 'auto', style: 'long' })
const JOUR = 86_400_000

function debutJour(d: Date) {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
}

/** « aujourd'hui », « hier », « il y a 3 jours », « dans 2 jours », puis la date. */
export function quand(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  const jours = Math.round((debutJour(d) - debutJour(new Date())) / JOUR)
  return Math.abs(jours) <= 13 ? relatif.format(jours, 'day') : jour(iso)
}

/** Âge d'une annonce : au-delà de quinze jours, l'ordre de grandeur suffit. */
export function anciennete(iso: string | null | undefined): string {
  if (!iso) return ''
  const jours = Math.round((Date.now() - new Date(iso).getTime()) / JOUR)
  if (jours <= 13) return quand(iso)
  if (jours <= 45) return relatif.format(-Math.round(jours / 7), 'week')
  return jours < 345 ? relatif.format(-Math.round(jours / 30.4), 'month') : relatif.format(-Math.round(jours / 365), 'year')
}

export function ilya(iso: string | null | undefined): string {
  if (!iso) return ''
  const minutes = Math.round((new Date(iso).getTime() - Date.now()) / 60_000)
  if (Math.abs(minutes) < 1) return "à l'instant"
  if (Math.abs(minutes) < 60) return `${minutes < 0 ? 'il y a' : 'dans'} ${Math.abs(minutes)} min`
  if (Math.abs(minutes) < 60 * 20) return relatif.format(Math.round(minutes / 60), 'hour')
  return quand(iso)
}

/** Termine une phrase, sans doubler le point d'une abréviation (« 28 déc. »). */
export const phrase = (texte: string) => (texte.endsWith('.') ? texte : `${texte}.`)

export function jour(iso: string | null | undefined, avecAnnee = false): string {
  if (!iso) return ''
  const d = new Date(iso)
  const annee = avecAnnee || d.getFullYear() !== new Date().getFullYear()
  return d.toLocaleDateString('fr', { day: 'numeric', month: 'short', ...(annee ? { year: 'numeric' } : {}) })
}

export function jourHeure(iso: string): string {
  return new Date(iso).toLocaleString('fr', { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
}

export const jourSeul = (iso: string) => new Date(iso).toLocaleDateString('fr', { weekday: 'long', day: 'numeric', month: 'long' })
export const heure = (iso: string) => new Date(iso).toLocaleTimeString('fr', { hour: '2-digit', minute: '2-digit' })
export const pluriel = (n: number, mot: string, mots = mot + 's') => `${n.toLocaleString('fr')} ${n > 1 ? mots : mot}`
export const euros = (n: number) => `${Math.round(n / 1000)} k€`

/** Valeur d'un champ datetime-local, en heure locale. */
export function versChampDate(iso: string): string {
  const d = new Date(iso)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

export const TYPES_RDV = { telephone: 'Téléphone', visio: 'Visio', sur_place: 'Sur place', test: 'Test technique' }

export const STATUTS: Record<Statut, { nom: string; ton: Ton }> = {
  a_preparer: { nom: 'À préparer', ton: 'neutre' }, envoyee: { nom: 'Envoyée', ton: 'bleu' }, relancee: { nom: 'Relancée', ton: 'bleu' },
  entretien: { nom: 'Entretien', ton: 'vert' }, proposition: { nom: 'Proposition', ton: 'vert' }, acceptee: { nom: 'Acceptée', ton: 'vert' },
  refusee: { nom: 'Refusée', ton: 'rouge' }, sans_reponse: { nom: 'Sans réponse', ton: 'orange' }, retiree: { nom: 'Retirée', ton: 'neutre' },
}
export type Ton = 'neutre' | 'bleu' | 'vert' | 'orange' | 'rouge'
export const CATEGORIES: Record<Categorie, { nom: string; ton: Ton }> = {
  proposition: { nom: 'Proposition', ton: 'vert' }, entretien: { nom: 'Entretien', ton: 'vert' }, test: { nom: 'Test à passer', ton: 'vert' }, infos: { nom: 'Réponse attendue', ton: 'orange' },
  refus: { nom: 'Refus', ton: 'rouge' }, accuse: { nom: 'Accusé de réception', ton: 'neutre' }, autre: { nom: 'Autre', ton: 'neutre' },
}
export const TELETRAVAIL = { total: 'Télétravail total', hybride: 'Télétravail partiel', sur_site: 'Sur site' }
export const CANAUX: Record<string, string> = { email: 'E-mail', site: "Site de l'entreprise", linkedin: 'LinkedIn', indeed: 'Indeed', wttj: 'Welcome to the Jungle', cooptation: 'Cooptation', autre: 'Autre' }

export function experience(ans: number | null): string {
  if (ans === null) return ''
  if (ans === 0) return 'Débutant accepté'
  if (ans < 1) return 'Première expérience'
  return `${ans.toLocaleString('fr')} an${ans > 1 ? 's' : ''} d'exp.`
}

/** « de Kafka », mais « d'Airflow » */
export const de = (nom: string) => (/^[aeiouàâéèêëîïôöùûü]/i.test(nom) ? `d'${nom}` : `de ${nom}`)
