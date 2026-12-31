import { X } from 'lucide-react'
import { useState } from 'react'

/** Liste de mots : Entrée ou virgule pour ajouter, un clic pour retirer. */
export function Mots({ valeurs, changer, placeholder }: { valeurs: string[]; changer: (v: string[]) => void; placeholder: string }) {
  const [t, setT] = useState('')
  const ajouter = () => { const m = t.trim().replace(/,$/, ''); if (m && !valeurs.includes(m)) changer([...valeurs, m]); setT('') }
  return <div className="rang serre">{valeurs.map((m) => <button key={m} type="button" className="etiquette" title={`Retirer ${m}`} onClick={() => changer(valeurs.filter((x) => x !== m))}>{m}<X style={{ color: 'inherit' }} aria-hidden /></button>)}<input style={{ width: 210 }} value={t} placeholder={placeholder} onChange={(e) => (e.target.value.endsWith(',') ? ajouter() : setT(e.target.value))} onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); ajouter() } }} onBlur={ajouter} /></div>
}

export function Cases({ options, valeurs, changer }: { options: { cle: string; nom: string }[]; valeurs: string[]; changer: (v: string[]) => void }) {
  return <div className="rang" style={{ gap: '8px 18px' }}>{options.map((o) => <label key={o.cle} className="case"><input type="checkbox" checked={valeurs.includes(o.cle)} onChange={(e) => changer(e.target.checked ? [...valeurs, o.cle] : valeurs.filter((x) => x !== o.cle))} />{o.nom}</label>)}</div>
}

/** Choix multiples sous forme de pastilles à activer. */
export function Bascules({ options, valeurs, changer, nom }: { options: { cle: string; nom: string }[]; valeurs: string[]; changer: (v: string[]) => void; nom: string }) {
  return (
    <div className="rang serre" role="group" aria-label={nom}>
      {options.map((o) => {
        const choisi = valeurs.includes(o.cle)
        return <button key={o.cle} type="button" className={`bouton s ${choisi ? 'actif' : ''}`} aria-pressed={choisi} onClick={() => changer(choisi ? valeurs.filter((x) => x !== o.cle) : [...valeurs, o.cle])}>{o.nom}</button>
      })}
    </div>
  )
}
