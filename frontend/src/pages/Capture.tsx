import { ExternalLink, Import } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Bandeau, Bouton, Champ, Entete, Score, useAction } from '../composants/base'

/** Page ouverte par le favori « Envoyer à Tremplin ». Rien n'est enregistré avant ton clic. */
export default function Capture() {
  const { occupe, lancer } = useAction()
  const recu = useMemo(() => { try { return JSON.parse(decodeURIComponent(location.hash.slice(1))) as Record<string, unknown> } catch { return {} } }, [])
  const champ = (k: string, n: number) => (typeof recu[k] === 'string' ? (recu[k] as string).slice(0, n) : '')
  const [f, setF] = useState({ titre: champ('titre', 300), entreprise: champ('entreprise', 200), lieu: champ('lieu', 200), url: /^https?:\/\//.test(champ('url', 2000)) ? champ('url', 2000) : '', texte: champ('texte', 60_000) })
  const [fait, setFait] = useState<{ id: number; nouvelle: boolean; titre: string; entreprise: string; score: number } | null>(null)
  const ajouter = () => lancer('ajout', async () => setFait(await api('/offres/import', { corps: f })))
  return (
    <div className="page" style={{ maxWidth: 760 }}>
      <Entete titre="Envoyer à Tremplin" texte="Vérifie ce qui a été lu sur la page, puis ajoute l'offre." />
      {fait ? (
        <div className="carte rang fixe" style={{ gap: 16 }}><Score valeur={fait.score} taille="grand" /><div className="etire"><h2>{fait.titre}</h2><p className="doux">{fait.entreprise}{!fait.nouvelle && ' (déjà dans Tremplin, mise à jour)'}</p></div><Link className="bouton plein" to={`/offres/${fait.id}?etat=importees`}>Voir l'offre</Link></div>
      ) : f.texte.length < 80 ? (
        <Bandeau ton="orange" action={<Link className="bouton s" to="/offres">Offres</Link>}>Aucun texte reçu. Ouvre l'annonce dans ton navigateur, sélectionne sa description, puis clique sur le favori « Envoyer à Tremplin ».</Bandeau>
      ) : (
        <div className="carte formulaire">
          <Champ libelle="Poste"><input value={f.titre} onChange={(e) => setF({ ...f, titre: e.target.value })} /></Champ>
          <div className="colonnes"><Champ libelle="Entreprise"><input value={f.entreprise} placeholder="À préciser si besoin" onChange={(e) => setF({ ...f, entreprise: e.target.value })} /></Champ><Champ libelle="Lieu"><input value={f.lieu} placeholder="À préciser si besoin" onChange={(e) => setF({ ...f, lieu: e.target.value })} /></Champ></div>
          <Champ libelle="Texte de l'annonce"><textarea rows={14} value={f.texte} onChange={(e) => setF({ ...f, texte: e.target.value })} /></Champ>
          {f.url && <p className="petit doux coupe"><ExternalLink size={13} /> {f.url}</p>}
          <div><Bouton variante="plein" icone={Import} occupe={!!occupe} onClick={ajouter}>Ajouter l'offre</Bouton></div>
        </div>
      )}
    </div>
  )
}
