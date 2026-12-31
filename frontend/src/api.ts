import { QueryClient, useQuery } from '@tanstack/react-query'

export class ErreurApi extends Error {
  constructor(message: string, public statut: number, public details: Record<string, unknown> = {}) {
    super(message)
  }
}

type Options = { methode?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'; corps?: unknown; fichier?: Blob }

export async function api<T>(chemin: string, { methode, corps, fichier }: Options = {}): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api' + chemin, {
      method: methode ?? (corps === undefined ? 'GET' : 'POST'),
      headers: { 'X-Tremplin': '1', ...(fichier ? { 'Content-Type': fichier.type || 'application/octet-stream' } : corps === undefined ? {} : { 'Content-Type': 'application/json' }) },
      body: fichier ?? (corps === undefined ? undefined : JSON.stringify(corps)),
    })
  } catch {
    throw new ErreurApi("Tremplin ne répond plus. Vérifie que la fenêtre du terminal est toujours ouverte.", 0)
  }
  const donnees = await r.json().catch(() => ({}))
  if (!r.ok) throw new ErreurApi(donnees.erreur ?? `Erreur ${r.status}`, r.status, donnees)
  return donnees as T
}

export function requete(parametres: Record<string, unknown>): string {
  const p = new URLSearchParams()
  for (const [cle, v] of Object.entries(parametres)) {
    if (v === undefined || v === null || v === '' || v === false) continue
    if (Array.isArray(v)) v.forEach((x) => p.append(cle, String(x)))
    else p.set(cle, String(v))
  }
  const texte = p.toString()
  return texte ? '?' + texte : ''
}

export const cache = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, retry: (n, e) => n < 1 && !(e instanceof ErreurApi && e.statut >= 400 && e.statut < 500) } },
})

/** Modèles LaTeX disponibles : la liste vient du serveur, jamais recopiée dans une page. */
export const useGabarits = () => useQuery({ queryKey: ['gabarits'], queryFn: () => api<{ gabarits: { cle: string; nom: string }[]; moteur: boolean; lanceur: string }>('/documents/gabarits'), staleTime: Infinity })

/** Après une action : relit tout ce que l'écran peut afficher. */
export function rafraichir(...cles: string[]) {
  for (const cle of cles) cache.invalidateQueries({ queryKey: [cle] })
}
