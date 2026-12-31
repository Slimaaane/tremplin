// Chargé avant l'affichage pour éviter un flash clair en thème sombre.
(function () {
  var choix = null
  try { choix = localStorage.getItem('theme') } catch (e) { /* stockage bloqué */ }
  var sombre = choix ? choix === 'sombre' : matchMedia('(prefers-color-scheme: dark)').matches
  document.documentElement.dataset.theme = sombre ? 'sombre' : 'clair'
})()
