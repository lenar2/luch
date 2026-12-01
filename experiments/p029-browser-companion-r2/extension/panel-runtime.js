'use strict';
// This runs on the same extension origin as the popup; no additional account or API key.
const workspace=document.getElementById('panel-workspace');
const localeControl=document.getElementById('locale');
function panelLocale(){
 const ru=(localeControl.value==='ru');
 workspace.textContent=ru?'Открыть рабочее пространство LUCH':'Open LUCH workspace';
}
localeControl.addEventListener('change',panelLocale);
panelLocale();
