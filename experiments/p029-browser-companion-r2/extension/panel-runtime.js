'use strict';
const guide=document.getElementById('panel-workspace');
const localeControl=document.getElementById('locale');
function panelLocale(){
 const ru=localeControl.value==='ru';
 guide.textContent=ru?'Подключить свой ИИ · инструкция':'Connect your AI · setup guide';
 guide.href='https://luch.lenarsalimov.ru/'+(ru?'ru':'en')+'/connect/';
 const copy={
  'quick-title':ru?'Начните с поручения':'Delegate a task',
  'quick-message':ru?'Отправьте задачу агенту в Telegram: текст, голос или файл.':'Send a task to the Agent in Telegram: text, voice or a file.',
  'quick-public':ru?'Погода, курсы валют и публичная информация — интернет-поиск.':'Weather, exchange rates and public information — web search.',
  'quick-connect':ru?'Подключить аккаунт LUCH':'Link your LUCH account',
  'quick-devices':ru?'Проверить подключённые устройства':'Check connected devices',
  'quick-account':ru?'Проверить бесплатный баланс':'Check your free beta balance',
  'quick-note':ru?'Для действий с личным компьютером необходимо подключённое устройство. Новая регистрация ещё проверяется.':'Personal computer actions require a connected device. New-account onboarding is still being verified.'
 };
 for(const [id,value] of Object.entries(copy))document.getElementById(id).textContent=value;
}
localeControl.addEventListener('change',panelLocale);
panelLocale();
