'use strict';
// This runs on the same extension origin as the popup; no additional account or API key.
const workspace=document.getElementById('panel-workspace');
const localeControl=document.getElementById('locale');
const account=document.getElementById('panel-account');
function panelLocale(){
 const ru=(localeControl.value==='ru');
 workspace.textContent=ru?'Открыть рабочее пространство LUCH':'Open LUCH workspace';
 if(account)account.textContent=ru?'Управление аккаунтом':'Manage account';
}
localeControl.addEventListener('change',panelLocale);
panelLocale();
