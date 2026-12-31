import type { Profil } from './types'

const favori = (code: string) => 'javascript:' + encodeURIComponent(code)

/** Lit l'annonce affichée et ouvre la page de vérification. Rien n'est envoyé ailleurs que sur cet ordinateur. */
export const FAVORI_ENVOYER = favori(`(()=>{
const lire=q=>{const e=document.querySelector(q);return e?e.innerText.trim():''};
const texte=h=>new DOMParser().parseFromString(String(h||'').replace(/<\\/(p|li|div|ul|h\\d)>|<br[^>]*>/gi,'\\n$&'),'text/html').body.textContent.trim();
const fiches=[...document.querySelectorAll('script[type="application/ld+json"]')].flatMap(s=>{try{return [].concat(JSON.parse(s.textContent))}catch(e){return []}}).flatMap(x=>x&&x['@graph']||[x]);
const j=fiches.find(x=>x&&[].concat(x['@type']).includes('JobPosting'))||{};
let d=texte(j.description);if(/<\\w+[^>]*>/.test(d))d=texte(d);
const choix=String(getSelection());
const corps=choix.length>200?choix:d.length>200?d:lire('#job-details')||lire('#jobDescriptionText')||lire('[class*=description i]')||lire('main')||document.body.innerText;
const l=[].concat(j.jobLocation||[])[0];
const o={url:location.href.split('#')[0],titre:j.title||lire('h1')||document.title,
entreprise:j.hiringOrganization&&j.hiringOrganization.name||lire('[class*=company-name i],[data-company-name],[data-testid*=companyName i]')||'',
lieu:l&&l.address&&l.address.addressLocality||'',texte:corps.slice(0,40000)};
window.open('${location.origin}/capture#'+encodeURIComponent(JSON.stringify(o)))})()`)

const https = (u: string) => (u && !/^https?:/.test(u) ? 'https://' + u : u)

/** Remplit les champs courants d'un formulaire de candidature.
 *  Ne touche ni aux fichiers, ni aux cases, ni à un champ déjà rempli, et n'envoie rien. */
export function favoriRemplir({ identite: i, reponses }: Profil): string {
  const reponse = (id: string) => reponses.find((r) => r.id === id)?.reponse ?? ''
  const valeurs = {
    prenom: i.prenom, nom: i.nom, complet: `${i.prenom} ${i.nom}`.trim(), email: i.email, tel: i.telephone, linkedin: https(i.linkedin), github: https(i.github),
    site: https(i.site || i.github), ville: i.ville.replace(/\s*\(.*$/, ''), dispo: reponse('disponibilite'), salaire: reponse('salaire'),
  }
  return favori(`(()=>{
const V=${JSON.stringify(valeurs)};
const AUTO={'given-name':'prenom','family-name':'nom',name:'complet',email:'email',tel:'tel','tel-national':'tel','address-level2':'ville'};
const REGLES=[['linkedin',/linked ?in/],['github',/git ?hub/],['email',/e ?mail|courriel/],['tel',/\\btel\\b|phone|mobile|portable/],
['complet',/full ?name|nom complet|nom et prenom|prenom et nom|nom prenom|your name|^name$/],['prenom',/first ?name|given ?name|prenom|forename/],['nom',/last ?name|family ?name|sur ?name|nom de famille|\\bnom\\b/],
['site',/portfolio|web ?site|site web|site personnel|personal site/],['ville',/\\bcity\\b|\\bville\\b|location|localisation|lieu de residence/],
['dispo',/availab|disponib|notice period|start date|preavis|date de debut/],['salaire',/salar|remuneration|pretention|compensation/]];
const AUTRUI=/company|entreprise|societe|employeur|employer|\\borg|school|ecole|universit|etablissement|diplom|refer|recommand|urgence|emergency|user|utilisateur|login|manager|recherche|search|file|fichier|office|relocat|offre|poste\\b|\\?/;
const plat=t=>String(t||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/([a-z])([A-Z])/g,'$1 $2').toLowerCase().replace(/[^a-z0-9?]+/g,' ').trim();
const tous=r=>[...r.querySelectorAll('*')].flatMap(e=>{let d=e.shadowRoot;if(e.tagName==='IFRAME')try{d=e.contentDocument}catch(_){d=null}return d?[e,...tous(d)]:[e]});
const nommer=e=>{const r=e.getRootNode(),h=r.host,par=(e.getAttribute('aria-labelledby')||'').split(' ').map(x=>x&&r.getElementById&&r.getElementById(x)).filter(Boolean).map(x=>x.textContent).join(' ');
const l=e.labels&&e.labels[0]||e.closest('label');
return [e.getAttribute('aria-label'),par,l&&l.textContent,h&&h.getAttribute&&h.getAttribute('label'),e.placeholder,e.name,e.id].map(plat).filter(Boolean)};
const cle=e=>{for(const a of (e.autocomplete||'').split(' '))if(AUTO[a])return AUTO[a];if(e.type==='email')return 'email';if(e.type==='tel')return 'tel';
for(const t of nommer(e)){if(t.length>90)continue;const x=REGLES.find(x=>x[1].test(t));if(!x)continue;if(/^(prenom|nom|complet|ville|site)$/.test(x[0])&&AUTRUI.test(t))return null;return x[0]}return null};
let n=0;
for(const e of tous(document)){
if(!/^(INPUT|TEXTAREA)$/.test(e.tagName)||e.disabled||e.readOnly||e.value||!e.getClientRects().length)continue;
if(e.tagName==='INPUT'&&!/^(text|email|tel|url)$/.test(e.type))continue;
const k=cle(e),v=V[k];if(!v||e.tagName==='TEXTAREA'&&!/^(dispo|salaire)$/.test(k))continue;
const w=e.ownerDocument.defaultView,P=(e.tagName==='INPUT'?w.HTMLInputElement:w.HTMLTextAreaElement).prototype;
Object.getOwnPropertyDescriptor(P,'value').set.call(e,v);
for(const x of ['input','change'])e.dispatchEvent(new w.Event(x,{bubbles:true,composed:true}));
e.style.outline='2px solid #7AA32B';n++}
const m=document.createElement('div');m.setAttribute('role','status');
m.textContent=n?'Tremplin : '+n+(n>1?' champs remplis.':' champ rempli.')+" Relis, ajoute ton CV, puis envoie toi-même.":"Tremplin n'a reconnu aucun champ vide ici. Si le formulaire est dans un cadre, ouvre-le dans son propre onglet.";
m.style.cssText='position:fixed;right:24px;bottom:24px;z-index:2147483647;max-width:320px;padding:14px 18px;border-radius:10px;background:#101B2D;color:#fff;font:15px/1.45 system-ui,sans-serif;box-shadow:0 8px 30px rgba(16,27,45,.35)';
document.body.append(m);setTimeout(()=>m.remove(),7000)})()`)
}
