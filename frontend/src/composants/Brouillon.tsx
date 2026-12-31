import { useQuery } from '@tanstack/react-query'
import { Check, ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Modele, ModeleResume } from '../types'
import { Bouton, Champ, Chargement, Copier, Probleme } from './base'

/** Passages entre crochets : ce que Tremplin ne peut pas savoir à ta place. */
export const aCompleter = (texte: string) => [...new Set(texte.match(/\[[^\]\n]{2,60}\]/g) ?? [])]

const prenom = (texte: string, nom: string) => (nom ? texte.replace(/\[(prénom|first name)\]/g, nom.trim().split(/\s+/)[0]) : texte)

function Edition({ m, noms, lien, envoye, occupe }: { m: Modele; noms: string[]; lien?: string; envoye?: (a: string) => void; occupe?: boolean }) {
  const [a, setA] = useState(noms[0] ?? '')
  const [texte, setTexte] = useState(prenom(m.corps, noms[0] ?? ''))
  const reste = aCompleter(texte), trop = m.limite !== null && texte.length > m.limite
  const choisir = (nom: string) => {
    setTexte(texte === prenom(m.corps, a) ? prenom(m.corps, nom) : prenom(texte, nom)) // un texte déjà retouché est gardé
    setA(nom)
  }
  return (
    <div className="formulaire">
      {noms.length > 0 && <Champ libelle="Pour"><select value={a} onChange={(e) => choisir(e.target.value)}>{noms.map((n) => <option key={n}>{n}</option>)}<option value="">Quelqu'un d'autre</option></select></Champ>}
      <Champ libelle="Message" aide={m.limite ? <span style={trop ? { color: 'var(--rouge)', fontWeight: 600 } : undefined}>{texte.length} caractères sur {m.limite}, la limite d'une invitation sur un compte gratuit.</span> : reste.length ? `À compléter avant d'envoyer : ${reste.join(', ')}` : undefined}>
        <textarea rows={m.limite ? 4 : 11} value={texte} onChange={(e) => setTexte(e.target.value)} />
      </Champ>
      <div className="rang">
        <Copier texte={texte} libelle="Copier le message" />
        {lien && <a className="bouton s" href={lien} target="_blank" rel="noreferrer"><ExternalLink />Chercher la personne sur LinkedIn</a>}
        {envoye && <Bouton petit icone={Check} occupe={occupe} onClick={() => envoye(a)}>Je l'ai envoyé</Bouton>}
      </div>
    </div>
  )
}

/** Message à copier : relu, complété, puis collé par toi dans LinkedIn ou ailleurs. */
export function Brouillon({ adresse, noms = [], lien, envoye, occupe }: { adresse: string; noms?: string[]; lien?: string; envoye?: (m: Modele, a: string) => void; occupe?: boolean }) {
  const { data: m, error } = useQuery({ queryKey: ['modele', adresse], queryFn: () => api<Modele>(adresse), staleTime: 0 })
  if (error) return <Probleme erreur={error} />
  return m ? <Edition key={adresse + m.corps} m={m} noms={noms} lien={lien} occupe={occupe} envoye={envoye && ((a) => envoye(m, a))} /> : <Chargement />
}

/** Les modèles utiles à ce stade, un bouton chacun. Un second clic referme. */
export function ChoixModele({ modeles, choisi, choisir }: { modeles: ModeleResume[]; choisi: string | null; choisir: (genre: string | null) => void }) {
  const actuel = modeles.find((m) => m.genre === choisi)
  useEffect(() => { if (choisi && !actuel) choisir(null) }, [choisi, actuel])
  return (
    <div className="pile s">
      <div className="rang serre">{modeles.map((m) => <Bouton key={m.genre} petit actif={m.genre === choisi} aria-expanded={m.genre === choisi} onClick={() => choisir(m.genre === choisi ? null : m.genre)}>{m.nom}</Bouton>)}</div>
      {actuel && <p className="doux petit">{actuel.aide}</p>}
    </div>
  )
}
