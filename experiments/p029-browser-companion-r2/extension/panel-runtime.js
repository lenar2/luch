'use strict';
const guide=document.getElementById('panel-workspace');
const localeControl=document.getElementById('locale');
function panelLocale(){
 const ru=localeControl.value==='ru';
 guide.textContent=ru?'Подключить свой ИИ · инструкция':'Connect your AI · setup guide';
 guide.href='https://luch.lenarsalimov.ru/'+(ru?'ru':'en')+'/connect/';
}
localeControl.addEventListener('change',panelLocale);
panelLocale();
