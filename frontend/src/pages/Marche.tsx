import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ChartColumn, Download, Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, rafraichir, requete } from '../api'
import { Bouton, Chargement, Entete, Probleme, Segments, useAction, useMessage, Vide } from '../composants/base'
import { Barres, CarteGraphique } from '../composants/Graphiques'
import { euros, pluriel } from '../outils'
import type { Compte, Marche } from '../types'

export default function PageMarche() {
  const aller = useNavigate()
  const dire = useMessage()
  const { occupe, lancer } = useAction()
  const [famille, setFamille] = useState('')
  const [region, setRegion] = useState<'region' | 'france'>('region')
  const { data: m, error, isPlaceholderData } = useQuery({ queryKey: ['marche', famille, region], placeholderData: keepPreviousData, queryFn: () => api<Marche>('/marche' + requete({ familles: famille || undefined, region: region === 'region' ? 'true' : 'false' })) })
  if (error) return <div className="page"><Probleme erreur={error} /></div>
  if (!m) return <Chargement />
  const comptes = (l: Compte[]) => l.map((x) => ({ nom: x.nom, valeur: x.nb, detail: `${pluriel(x.nb, 'offre')}, ${Math.round((100 * x.nb) / Math.max(1, m.total))} %` }))
  const lignes = (l: Compte[]) => l.map((x) => [x.nom, x.nb, `${Math.round((100 * x.nb) / Math.max(1, m.total))} %`])
  const maitriser = (nom: string) => lancer(nom, async () => { await api('/profil/competences', { corps: { nom, niveau: 2 } }); rafraichir('marche', 'offres', 'profil', 'tableau'); dire(`${nom} est dans ton profil.`) })
  return (
    <div className="page">
      <Entete titre="Marché" texte={`Ce que demandent les ${pluriel(m.total, 'offre active', 'offres actives')} que Tremplin a trouvées. Ce n'est pas tout le marché, seulement tes sources.`}>
        <a className="bouton" href="/api/export/powerbi.zip" download><Download />Données pour Power BI</a>
      </Entete>
      <div className="filtres">
        <select aria-label="Métier" value={famille} onChange={(e) => setFamille(e.target.value)}><option value="">Les métiers que je cherche</option>{m.familles.map((f) => <option key={f.cle} value={f.cle}>{f.nom} ({f.nb})</option>)}</select>
        <Segments nom="Zone" valeur={region} changer={setRegion} options={[{ cle: 'region', nom: 'Mes régions' }, { cle: 'france', nom: 'Toute la France' }]} />
      </div>
      {!m.total ? <div className="carte"><Vide icone={ChartColumn} titre="Pas assez d'offres ici">Change de métier ou élargis à toute la France.</Vide></div> : (
        <div className="grille deux" style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
          <CarteGraphique titre="Compétences les plus demandées" entetes={['Compétence', 'Offres', 'Part', 'Dans ton profil']} lignes={m.competences.map((c) => [c.nom, c.nb, `${c.part} %`, c.force >= 0.8 ? 'oui' : c.force ? 'notions' : 'non'])}
            note="Clique sur une compétence pour voir les offres qui la demandent.">
            <div className="legende" style={{ marginBottom: 8 }}><span><i />Dans ton profil</span><span><i className="hachure" />Pas dans ton profil</span></div>
            <Barres etiquette={160} donnees={m.competences.slice(0, 18).map((c) => ({ nom: c.nom, valeur: c.part, affiche: `${c.part} %`, pale: !c.force, detail: `${pluriel(c.nb, 'offre')} sur ${m.total}${c.force ? '' : ', absente de ton profil'}` }))} choisir={(b) => aller(`/offres?q=${encodeURIComponent(b.nom)}`)} />
          </CarteGraphique>
          <div className="pile" style={{ gap: 18 }}>
            <CarteGraphique titre="Ce qui t'ouvrirait le plus d'offres" entetes={['Compétence', 'Offres', 'Part']} lignes={m.a_apprendre.map((c) => [c.nom, c.nb, `${c.part} %`])} note="Classé selon le poids de la compétence dans les offres où elle te manque.">
              {m.a_apprendre.length ? <div>{m.a_apprendre.slice(0, 6).map((c) => <div key={c.nom} className="tache"><span className="etire"><span className="fort">{c.nom}</span><span className="doux petit" style={{ display: 'block' }}>demandée par {pluriel(c.nb, 'offre')}, {c.part} %</span></span><Bouton petit icone={Plus} occupe={occupe === c.nom} onClick={() => maitriser(c.nom)}>Je maîtrise</Bouton></div>)}</div> : <p className="doux">Ton profil couvre tout ce qui est demandé.</p>}
            </CarteGraphique>
            <CarteGraphique titre="Expérience demandée" entetes={['Expérience', 'Offres', 'Part']} lignes={lignes(m.experience)}><Barres etiquette={130} donnees={comptes(m.experience)} /></CarteGraphique>
          </div>
          <div className="pile" style={{ gap: 18 }}>
            <CarteGraphique titre="Entreprises qui recrutent" entetes={['Entreprise', 'Offres', 'Part']} lignes={lignes(m.entreprises)}><Barres etiquette={150} donnees={comptes(m.entreprises).slice(0, 12)} choisir={(b) => aller(`/offres?q=${encodeURIComponent(b.nom)}`)} /></CarteGraphique>
            <CarteGraphique titre="Salaires affichés" entetes={['Métier, toute la France', 'Offres', 'Médiane']} lignes={m.salaires.familles.map((f) => [f.nom, f.nb, euros(f.median)])}>
              {m.salaires.median ? <p><b style={{ font: '650 1.9rem/1.1 var(--titre)' }}>{euros(m.salaires.median)}</b> <span className="doux">brut par an, médiane des {m.salaires.nb} offres qui l'affichent</span></p>
                : <p className="doux">{m.salaires.nb ? `Seulement ${pluriel(m.salaires.nb, 'offre affiche', 'offres affichent')} un salaire dans cette sélection.` : "Aucune offre de cette sélection n'affiche de salaire."}</p>}
              {m.salaires.familles.length > 0 && <><p className="petit" style={{ margin: '14px 0 8px' }}>Médiane par métier, toute la France</p><Barres etiquette={150} donnees={m.salaires.familles.map((f) => ({ nom: f.nom, valeur: f.median, affiche: euros(f.median), detail: pluriel(f.nb, 'offre') }))} /></>}
            </CarteGraphique>
          </div>
          <div className="pile" style={{ gap: 18 }}>
            <CarteGraphique titre="Villes" entetes={['Ville', 'Offres', 'Part']} lignes={lignes(m.villes)}><Barres etiquette={130} donnees={comptes(m.villes).slice(0, 8)} /></CarteGraphique>
            <CarteGraphique titre="Télétravail" entetes={['Organisation', 'Offres', 'Part']} lignes={lignes(m.teletravail)}><Barres etiquette={130} donnees={comptes(m.teletravail)} /></CarteGraphique>
          </div>
        </div>
      )}
    </div>
  )
}
