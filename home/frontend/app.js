'use strict';
/* LUCH Home R7 — browser UI for a real account-scoped, read-only website workflow.
 * No AI inference, no mock tool results, no private conversation URL, no paid API.
 */
(()=>{
const RU={
skip:'Перейти к содержимому',yourWorkspace:'ВАШЕ ПРОСТРАНСТВО',overview:'Обзор',
websiteCheck:'Проверка сайта',permissions:'Разрешения',activity:'История',assistants:'Помощники',
soon:'Скоро',controlLabel:'Ваш выбор. Ваши разрешения. Проверяемые результаты.',
backSite:'← На сайт LUCH',signOut:'Выйти',
heroEyebrow:'LUCH HOME · ВАШЕ ПРОСТРАНСТВО',heroOne:'Ваш ИИ.',
heroTwo:'Ваша работа.',
heroLead:'Одно пространство для помощников, задач, инструментов и проверяемых результатов. Подключайте привычный ИИ через LUCH Core и используйте доступные инструменты Home.',
guestSiteLabel:'Какой сайт хотите проверить?',guestContinue:'Продолжить',
guestIntentExplainer:'Сначала выберите сайт. Затем войдите или создайте пространство и разрешите проверку только для чтения. Пока запрос не выполняется.',
taskNow:'ДОСТУПНО СЕЙЧАС',taskCheckTitle:'Проверить публичный сайт',
taskCheckDesc:'Поймите результат проверки, получите конкретные следующие шаги и сохраните отчёт для разработчика.',
taskLater:'НЕ ПОДКЛЮЧЕНО',taskAiTitle:'Поручить задачу ИИ',
taskAiDesc:'Agent 001 ранее отвечал через ChatGPT в закрытом тесте. Личный чат и SO 6.2 не подключены к публичному Home.',
platformNav:'ПЛАТФОРМА LUCH',openWorkspace:'Открыть пространство',connectExisting:'Подключить свой ИИ ↗',quickWebsite:'Проверить публичный сайт',
workspacePreview:'ВАШЕ ПРОСТРАНСТВО',agentPrivateProof:'Ранее проверено в закрытом тесте',agentPrivateExplanation:'В предыдущем закрытом тесте помощник получил настоящий ответ ChatGPT. Этот личный маршрут недоступен в публичном пространстве. Ответы не имитируются.',
agentLearn:'О помощниках ↗',workspacePermission:'Ваши разрешения и действия',workspaceHistory:'Ваши сохранённые результаты',
openAssistants:'Открыть помощников ↗',agentUnavailable:'Чтобы отправлять сообщения, требуется личное подключение модели. Частная беседа владельца не передаётся публичным аккаунтам.',
agentMessage:'Сообщение помощнику',agentSend:'Отправить',agentUnavailableShort:'Отправка выключена до личного подключения.',
agentConnections:'ПОДКЛЮЧЕНИЯ И РАЗРЕШЕНИЯ',agentCoreDescription:'Совместимые ИИ-клиенты можно подключить отдельно через Core со своей авторизацией. Чат Home при этом не подключается автоматически.',soPlanned:'Подключение модели запланировано. Не подключена.',
previousSite:'Сейчас разрешён:',replaceGrantNote:'Разрешение на другой сайт заменит текущее. Запрос начнётся только после нажатия кнопки проверки.',
keepGrant:'Оставить текущий сайт',chooseOtherSite:'Выбрать другой сайт',
historyNotice:'Сохранённые наблюдения относятся к прошлым проверкам, а не к текущему состоянию сайта. Они доступны и после отзыва разрешения.',
historyEvents:'Журнал действий',
attemptHistory:'Ниже — наблюдение предыдущей проверки. Оно не подтверждает успех последней попытки.',
diagnosisEyebrow:'ЧТО ЭТО ЗНАЧИТ ДЛЯ ВАС',nextSteps:'Что делать дальше',
rulesDisclosure:'Вывод основан на сохранённом HTTPS-ответе и явных правилах, а не на ИИ. На сайте ничего не изменено.',
handoffLabel:'Подготовить отчёт для разработчика',handoffIntro:'Скопируйте или выделите отчёт. LUCH никуда его не отправляет.',
copyReport:'Скопировать отчёт',technicalDetails:'Технические доказательства',
samplePreviewLabel:'ЧТО ПОКАЖЕТ ПРОВЕРКА',sampleExampleTag:'ИЛЛЮСТРАТИВНЫЙ ПРИМЕР',
samplePreviewCaption:'Главная страница ответила на запрос. Далее откройте её на телефоне и проверьте важный сценарий клиента. Это пример, а не текущая проверка.',
sampleMetric1:'ОТВЕТ',sampleMetric2:'ЗАГОЛОВОК',
sampleBoundaries:'Настоящая проверка объяснит наблюдаемые факты и предложит следующие шаги. Без ИИ, редактирования и автоматических действий.',
benefit1:'01 · Выберите сайт',benefit2:'02 · Разрешите проверку',benefit3:'03 · Посмотрите доказательства',
aiComing:'ИИ-помощники пока не подключены. Позже сюда можно добавить SO 6.2, сохранив ваше пространство.',
getStarted:'НАЧАТЬ',publicBeta:'ПУБЛИЧНАЯ БЕТА',createTitle:'Сохраните свои проверки.',
createDesc:'Личное пространство хранит разрешения, результаты и данные восстановления отдельно от других пользователей.',
username:'Имя пользователя',password:'Пароль',
uniquePwd:'Используйте уникальный пароль. В бета-версии восстановление через email пока недоступно.',
createAccount:'Создать пространство',existingAccount:'Уже есть аккаунт? Войти',welcomeBack:'С возвращением.',
signInDesc:'Войдите, чтобы продолжить работу со своими разрешениями и проверками.',
signIn:'Войти',newAccount:'Нет аккаунта? Создать',
accountPrivacy:'Не нужны email, банковская карта или API. Храним имя пользователя, защищённый хеш пароля и ваши проверки.',
hello:'Рады видеть вас,',overviewIntro:'Здесь ваши помощники, доступные инструменты и сохранённые результаты. Используйте только подключения и разрешения своего пространства.',
firstRealTask:'ВАША ПЕРВАЯ РЕАЛЬНАЯ ЗАДАЧА',missionOne:'Проверьте сайт.',missionTwo:'Увидьте доказательства.',
missionDesc:'Настоящий ограниченный HTTPS-запрос. Без паролей от сайта, изменений файлов и скрытых действий ИИ.',
startWebsiteCheck:'Открыть проверку сайта',notGranted:'Разрешение не выдано',
brandWords:'ВАШ ИИ · ВАШ КОНТРОЛЬ · ВАШ РЕЗУЛЬТАТ',permissionStatus:'ДОСТУП К САЙТУ',
manageAccess:'Управление разрешениями ↗',checksRecorded:'ЗАПИСАННЫЕ ПРОВЕРКИ',viewActivity:'Посмотреть историю ↗',
aiConnection:'ПОДКЛЮЧЕНИЕ ИИ',notConnected:'Не подключён',comingLater:'SO 6.2 подключим позже ↗',
checkHeadOne:'Что показывает',checkHeadTwo:'ваш сайт?',
checkIntro:'Выберите публичный HTTPS-домен. LUCH проверит главную страницу, прочитает ограниченный объём метаданных и сохранит результат.',
source:'ИСТОЧНИК',readOnly:'ТОЛЬКО ЧТЕНИЕ',websiteAddress:'Адрес публичного сайта',
originOnly:'Только главная HTTPS-страница. Без паролей, локальных сетей и переходов по редиректам.',
consentCopy:'Разрешаю LUCH сделать запрос только для чтения к этому публичному сайту и сохранить результат в моём аккаунте.',
grantThisWebsite:'Разрешить проверку этого сайта',permissionActive:'АКТИВНОЕ РАЗРЕШЕНИЕ',
scopeDisclosure:'Только GET / по защищённому HTTPS. Без входа, записи, выполнения JavaScript и переходов по редиректам.',
runCheck:'Выполнить реальную проверку',changePermission:'Изменить или отозвать доступ ↗',
evidence:'НАБЛЮДАЕМЫЙ РЕЗУЛЬТАТ',notRun:'НЕ ЗАПУЩЕНО',
resultPlaceholder:'Ваш результат появится здесь.',
resultPlaceholderDesc:'Сначала разрешите проверку одного публичного сайта. Данные появятся после нового реального HTTPS-запроса.',
responseTime:'ВРЕМЯ',mobileViewport:'МОБИЛЬНАЯ ВЁРСТКА',checkedAt:'Время проверки',
sourceHash:'Начало SHA-256 содержимого',observations:'Наблюдения',
limitedCheck:'Это ограниченная проверка HTML и HTTPS, а не полноценный аудит доступности, SEO или безопасности.',
permissionHeadOne:'Ваши инструменты.',permissionHeadTwo:'Ваше решение.',
permissionIntro:'Доступ ограничен главной страницей выбранного публичного HTTPS-сайта. Вы можете немедленно остановить новые проверки.',
activeGrant:'РАЗРЕШЕНИЕ НА ПРОВЕРКУ САЙТА',noPermission:'Сайт ещё не выбран.',
permissionScope:'Разрешено: главная публичная HTTPS-страница, только чтение. Запрещено: пароли, локальные сети, внутренние сервисы, файлы и устройства.',
chooseWebsite:'Выбрать сайт',revoke:'Отозвать разрешение',
revokeNote:'После отзыва прежнее разрешение нельзя использовать для новой проверки.',
activityHeadOne:'Что произошло',activityHeadTwo:'и когда.',
activityIntro:'Здесь только ваши проверки и изменения разрешений, без событий других пользователей.',
recordedResults:'СОХРАНЁННЫЕ РЕЗУЛЬТАТЫ',yourAccount:'ТОЛЬКО ВАШ АККАУНТ',
noActivity:'Событий пока нет. После первой проверки результат появится здесь.',
assistantHeadOne:'Ваш ИИ.',assistantHeadTwo:'С вашего разрешения.',
assistantIntro:'Здесь будут работать ИИ-помощники с теми подключениями и правами, которые вы выберете.',
modelComing:'SO 6.2 · подключение запланировано',
modelExplainer:'В публичном Home пока нет API модели. Чат, доступ к файлам и автоматические действия выключены. Когда модель появится, она будет использовать ваши разрешения, а не чужую учётную запись.',
useAvailableTool:'Открыть доступную проверку сайта',accountControl:'Ваш аккаунт и данные',retention:'Проверки и история хранятся до 90 дней. Вы можете удалить учётную запись вместе со всеми данными.',
deleteAccount:'Удалить мой аккаунт и данные',privacy:'Конфиденциальность',terms:'Условия',
tryNow:'Бесплатно проверить сайт ↗',showPassword:'Показать пароль',hidePassword:'Скрыть пароль',
acceptPolicies:'Я ознакомился с Политикой конфиденциальности и Условиями использования LUCH Home.',
forgotPassword:'Забыли пароль? Восстановить по коду',recoveryTitle:'Восстановление аккаунта',
recoveryDesc:'Введите резервный код, сохранённый при регистрации. Пароль изменится, остальные сеансы завершатся.',
recoveryCode:'Резервный код',newPassword:'Новый пароль',resetPassword:'Сменить пароль',
backToLogin:'Вернуться ко входу',saveCodeTitle:'Сохраните резервный код',
saveCodeDesc:'Храните этот код в безопасном месте. LUCH показывает его только сейчас и не сможет восстановить. Знающий код и логин сможет сменить пароль.',
copyCode:'Скопировать код',savedCodeConfirm:'Я надёжно сохранил резервный код.',
continueToHome:'Продолжить в Home',recoverySettings:'Восстановление аккаунта',
recoverySettingsDesc:'Выпустите новый резервный код. Старый сразу перестанет работать.',
newRecoveryCode:'Выпустить новый код',
sampleHeading:'Посмотрите пример результата до регистрации',sampleDisclosure:'Только пример: это не текущая проверка вашего аккаунта.',
sampleDomain:'Пример сайта',sampleLimits:'LUCH проверяет метаданные публичной главной страницы и не изменяет сайт.'
};
const P={
en:{
waiting:'Checking connection…',grantActive:'Allowed',notGranted:'Not granted',yes:'Yes',no:'No',unknown:'Unknown',
noResult:'No website check yet.',permissionGranted:'Permission granted for this website.',permissionRevoked:'Permission revoked. A new check is now blocked.',
checked:'Website checked and saved to your account.',busy:'Working…',
error:'Could not complete this request.',sessionExpired:'Session expired. Please sign in again.',
signedIn:'You are signed in.',signedOut:'You have signed out.',
signupOK:'Workspace created.',badSite:'Enter a public HTTPS website address.',
confirmRevoke:'Revoke permission for this website? Further checks will be blocked.',
statusGood:'VERIFIED RESPONSE',statusOther:'RESPONSE RECEIVED',loginError:'Could not sign in. Please check your credentials.',
noTitle:'No HTML title found',savedAt:'Checked',scopeResult:'Read-only HTTPS result',viewResult:'View result',
eventCheck:'Website check',eventGrant:'Permission granted',eventRevoke:'Permission revoked',eventAccount:'Account created',eventLogin:'Signed in',
obs200:'Website responded successfully.',obs300:'Website returned a redirect; redirects were not followed.',
obsBad:'Website returned a non-success HTTP status.',obsViewport:'No mobile viewport meta tag was found in the inspected HTML.',
obsTitle:'No HTML title was found in the inspected content.',obsNotHTML:'Response was not HTML; page metadata was not inspected.',
siteLimit:'Only verified public HTTPS websites are supported. Paths, private IPs and redirects cannot be inspected.',
grantRequired:'Grant one website before running a check.',cannotConnect:'Connection unavailable. Please try again.',
resetDone:'Password reset. Sign in with the new password.',copyDone:'Recovery code copied.',recoveryNotSaved:'Please save and confirm the code first.',
errorSignup:'Please check your username, password and acceptance of the policies.',errorGrant:'Please choose a public HTTPS website.',
errorAuth:'Credentials or recovery code are incorrect.',errorRate:'Too many attempts. Try again later.',errorAccess:'This operation is not permitted.',
errorNetwork:'Cannot verify this website. Please try another public HTTPS site.'
},
ru:{
waiting:'Проверяем соединение…',grantActive:'Разрешено',notGranted:'Не разрешено',yes:'Есть',no:'Нет',unknown:'Неизвестно',
noResult:'Проверок сайта пока нет.',permissionGranted:'Разрешение для этого сайта выдано.',
permissionRevoked:'Разрешение отозвано. Новая проверка заблокирована.',
checked:'Сайт проверен, результат сохранён в вашем аккаунте.',busy:'Выполняется…',
error:'Не удалось выполнить запрос.',sessionExpired:'Сеанс истёк. Войдите снова.',
signedIn:'Вы вошли.',signedOut:'Вы вышли.',signupOK:'Пространство создано.',
badSite:'Укажите публичный HTTPS-адрес сайта.',
confirmRevoke:'Отозвать разрешение для сайта? Новые проверки станут недоступны.',
statusGood:'ОТВЕТ ПОДТВЕРЖДЁН',statusOther:'ОТВЕТ ПОЛУЧЕН',loginError:'Не удалось войти. Проверьте данные.',
noTitle:'Заголовок HTML не найден',savedAt:'Проверено',scopeResult:'Результат чтения HTTPS',viewResult:'Посмотреть результат',
eventCheck:'Проверка сайта',eventGrant:'Разрешение выдано',eventRevoke:'Разрешение отозвано',eventAccount:'Аккаунт создан',eventLogin:'Выполнен вход',
obs200:'Сайт ответил успешно.',obs300:'Сайт вернул перенаправление, переход по нему не выполнялся.',
obsBad:'Сайт вернул HTTP-статус ошибки.',obsViewport:'В проверенной части HTML не найден мобильный viewport.',
obsTitle:'В проверенной части HTML не найден заголовок title.',
obsNotHTML:'Ответ не является HTML; метаданные страницы не изучались.',
siteLimit:'Поддерживаются только публичные HTTPS-сайты. Пути, частные IP и редиректы не обрабатываются.',
grantRequired:'Сначала разрешите проверку одного сайта.',
cannotConnect:'Нет соединения. Повторите позже.',
resetDone:'Пароль изменён. Войдите с новым паролем.',copyDone:'Резервный код скопирован.',recoveryNotSaved:'Сначала сохраните код и подтвердите это.',
errorSignup:'Проверьте имя, пароль и согласие с условиями.',errorGrant:'Укажите публичный HTTPS-сайт.',
errorAuth:'Логин, пароль или резервный код неверны.',errorRate:'Слишком много попыток. Повторите позже.',
errorAccess:'Недостаточно прав для этого действия.',errorNetwork:'Не удалось проверить сайт. Попробуйте другой публичный HTTPS-адрес.'
}};
const $=id=>document.getElementById(id);
// Preserve original English DOM strings before translating an initial ?lang=ru request.
document.querySelectorAll('[data-i18n]').forEach(n=>{n.dataset.enOriginal=n.textContent});
const escapeText=value=>String(value??'');
function luchReadLanguage(){
 const q=new URLSearchParams(location.search).get('lang');
 try { if(q==='en'||q==='ru'){localStorage.setItem('luch.website.language',q);return q;} const saved=localStorage.getItem('luch.website.language');return saved==='ru'?'ru':'en'; } catch(_) { return q==='ru'?'ru':'en'; }
}
function luchChooseLanguage(value){
 try{localStorage.setItem('luch.website.language',value)}catch(_){}
 const u=new URL(location.href);u.searchParams.set('lang',value);history.replaceState(null,'',u.pathname+u.search+u.hash);
}
let lang=luchReadLanguage();
let state={authenticated:false}, page='overview', busy=false, lastResult=null, pendingGuestSite='', selectingOtherSite=false, failedAttempt=null;
Object.assign(RU,{"browserNav":"Браузер","browserGuestTitle":"Работайте в браузере вместе с LUCH","browserGuestCopy":"Подключите свой браузер или познакомьтесь с персональным облачным пилотом.","browserExplore":"Варианты подключения ↗","browserEyebrow":"ВАШ БРАУЗЕР","browserOverviewTitle":"Браузер, который работает вместе с вами.","browserOverviewCopy":"Подключите свой браузер, познакомьтесь с облачным пилотом или проверьте публичный сайт.","browserOpen":"Открыть браузер","browserHeading":"Работайте в интернете.","browserIntro":"Выберите удобный способ работы.","cloudPilot":"ЛИЧНЫЙ CHROME","cloudTitle":"Персональный облачный браузер","cloudCopy":"Откройте личный графический браузер через подключённый аккаунт LUCH.","cloudOpen":"Открыть личный Chrome","cloudLimit":"Используйте существующий аккаунт LUCH."});
Object.assign(RU,{"localMode":"НА ВАШЕМ УСТРОЙСТВЕ","localTitle":"Ваш браузер","localCopy":"Подключите поддерживаемый настольный браузер через LUCH Browser Companion и работайте с привычными сайтами.","localOpen":"Подключить мой браузер","localLimit":"Подключение аккаунта Core само по себе не подтверждает доступ к вкладке.","browserReady":"ДОСТУПНО СЕЙЧАС","browserCheckTitle":"Проверить публичный сайт","browserCheckCopy":"Получите фактические данные о главной HTTPS-странице и сохраните результат в своём пространстве.","browserCheckLimit":"Проверка только на чтение, а не интерактивный браузер с входом в аккаунты.","browserConnection":"ВАШЕ ПОДКЛЮЧЕНИЕ","browserAccountTitle":"Ваш аккаунт LUCH","browserCoreUnknown":"Проверяем подключение аккаунта…","browserManageConnection":"Управление подключением Core","browserCompare":"Сравнить варианты работы в браузере ↗"});
function tx(key){return P[lang][key]||key}
Object.assign(RU,{
 googleSignin:'Войти через Google',guestOpenBrowser:'Открыть браузер',
 googleTerms:'Продолжая вход через Google, вы принимаете',legacySignin:'Войти по паролю',
 twoEntryLead:'Войдите в свой аккаунт LUCH.',
 linkGoogle:'Подключить Google'
});
Object.assign(RU,{
 "setupTitle": "Подключите нужные инструменты",
 "setupIntro": "Начните с поручения. Для работы в личных аккаунтах или на компьютере подключите только то, что понадобится.",
 "setupBrowser": "Расширение для браузера",
 "setupBrowserNote": "Откройте Chrome Web Store на компьютере, установите LUCH Browser Companion и введите код в расширении. Получить код можно и с телефона.",
 "setupInstallChrome": "Установить для Chrome на компьютере",
 "setupPairBrowser": "Получить код в Telegram",
 "setupComputer": "Mac и другие устройства",
 "setupMacNote": "На Mac скачайте и установите LUCH Setup, затем откройте инструкцию по подключению в Telegram. С телефона можно продолжать работу в LUCH и подключить Mac позже.",
 "setupDownloadMac": "Скачать LUCH Setup для Mac",
 "setupPairMac": "Подключить мой Mac",
 "setupServices": "Приложения и сервисы",
 "setupServicesNote": "Выберите сервис, чтобы увидеть привязанный аккаунт и доступные разрешения. Для Instagram, Avito и почты действуют отдельные настройки.",
 "setupOpenServices": "Открыть мои интеграции"
});
Object.assign(RU,{
 sectionsLabel:'Меню', integrationsNav:'Подключения', connectionsIntro:'Подключите сервис к LUCH или измените доступ, который уже выдали.',
 browseServices:'Выбрать сервис', betaTelegram:'Открыть LUCH в Telegram', webTask:'Открыть веб-агента',
 workspaceTools:'Аккаунт и инструменты', deviceHeading:'Ваши устройства', mainSiteLabel:'Основной сайт',
 deviceIntro:'Подключите устройство, когда Лучу понадобятся ваш браузер или файлы.'
});
Object.assign(RU, {
 newTask: 'Новая задача', taskHistory: 'История', searchHistory: 'Поиск по истории', historySources: 'Источники задач',
 sourceAll: 'Все', sourceWeb: 'Веб', sourceExtension: 'Расширение', moreWorkspace: 'Ещё', savedFiles: 'Файлы',
 showOlder: 'Показать ещё', tryAgain: 'Повторить', openWebAgent: 'Открыть веб-агента', sourceTelegram: 'Telegram',
 workspacePrompt: 'Чем займёмся?', workspaceIntro: 'Составьте чек-лист или создайте задачу в GitHub.',
 fileIntro: 'Открывайте сохранённые файлы из задач LUCH.', recentFileTasks: 'Недавние задачи с файлами',
 workspaceAccount: 'Аккаунт', findConnectedApps: 'Найти приложение', refreshFiles: 'Обновить список', fileLookup: 'Поиск по ID задачи', workspaceConversations: 'Чаты подключённых помощников',
 fileLookupNote: 'Возьмите исходный ID задачи в приложении, где сохранили файл.',
 openAgentCredits: 'Посмотреть кредиты в веб-агенте',
 appSearchLabel: 'Название приложения', appExamples: 'Что можно сделать с приложениями?',
 appExamplesIntro: 'Откройте карточку приложения, чтобы увидеть доступные действия для своего аккаунта.',
 exampleGithub: 'Прочитай README в выбранном репозитории GitHub.',
 exampleGetCourse: 'Посмотреть доступные функции GetCourse.',
 exampleTelegram: 'Посмотреть в Telegram события подключённых сервисов.',
});
const taskIdPattern = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const chatIdPattern = /^[a-f0-9]{32}$/;
const chatRouteKey = (device,provider,thread) => JSON.stringify([device,provider,thread]);
const workspace = (() => {
 const menuButton = $('workspace-menu-button'), drawer = $('workspace-sidebar'), menuNav = $('side-nav');
 const scrim = $('workspace-scrim'), closeButton = $('workspace-sidebar-close'), search = $('workspace-search');
 const list = $('workspace-history-list'), status = $('workspace-history-status'), more = $('workspace-history-more');
 const retry = $('workspace-history-retry'), sourceLink = $('workspace-history-surface');
 const conversations = $('workspace-conversations'), chatList = $('workspace-conversations-list');
 const compact = matchMedia('(max-width: 760px)');
 const batchSize = 6;
 let drawerOpen = false, collapsed = false, choice = 'all', shown = batchSize;
 let snapshot = null, pending = null, problem = '', selected = null, selectedChat = null, accountReady = null;
 let paged = null, pageEpoch = 0, pageTimer = null, pageBusy = false, pageProblem = false, detail = null;
 const inputQuery = () => search.value.trim();
 const wantsPage = () => snapshot?.workspace_history === true && choice !== 'telegram' && isExpanded();
 try { collapsed = localStorage.getItem('luch.home.sidebar-collapsed') === 'true'; } catch {}

 function labels() {
  const names = {
   openSidebar: al('Open sidebar','Открыть боковую панель'), closeSidebar: al('Close sidebar','Закрыть боковую панель'),
   newTask: al('New task','Новая задача'), historySources: al('Task sources','Источники задач'),
   searchHistory: al('Search history','Поиск по истории'),
   files: al('Files','Файлы'), integrations: al('Integrations','Подключения'),
  };
  for (const node of document.querySelectorAll('[data-workspace-label]')) node.setAttribute('aria-label',names[node.dataset.workspaceLabel]);
  search.placeholder = names.searchHistory;
  menuButton.setAttribute('aria-label', isExpanded() ? names.closeSidebar : names.openSidebar);
  menuNav.setAttribute('aria-label', al('Workspace','Рабочее пространство'));
 }
 function isExpanded() { return compact.matches ? drawerOpen : !collapsed; }
 function menu() {
  const signed = Boolean(coreIdentity());
  const modal = signed && compact.matches && drawerOpen;
  document.body.classList.toggle('workspace-sidebar-collapsed', signed && !compact.matches && collapsed);
  document.body.classList.toggle('workspace-drawer-open', modal);
  scrim.hidden = !modal;
  menuNav.classList.toggle('mobile-open', modal);
  document.querySelector('.canvas').inert = modal;
  drawer.inert = signed && compact.matches && !modal;
  if (modal) {
   drawer.setAttribute('role','dialog');
   drawer.setAttribute('aria-modal','true');
  } else {
   drawer.removeAttribute('role');
   drawer.removeAttribute('aria-modal');
  }
  menuButton.hidden = !signed;
  closeButton.hidden = !modal;
  menuButton.setAttribute('aria-expanded', String(isExpanded()));
  labels();
 }
 function closeDrawer(restore = false) {
  if (!drawerOpen) return;
  drawerOpen = false;
  menu();
  if (restore) menuButton.focus();
 }
 menuButton.addEventListener('click', () => {
  if (compact.matches) {
   drawerOpen = true;
   menu();
   closeButton.focus();
   if(!paged)void loadHistory();
  } else {
   collapsed = !collapsed;
   try { localStorage.setItem('luch.home.sidebar-collapsed',String(collapsed)); } catch {}
   menu();
   if(!paged)void loadHistory();
  }
 });
 closeButton.addEventListener('click', () => closeDrawer(true));
 scrim.addEventListener('click', () => closeDrawer(true));
 compact.addEventListener('change', () => {
  const hadDrawerFocus = drawer.contains(document.activeElement);
  closeDrawer();
  menu();
  if (compact.matches && hadDrawerFocus) menuButton.focus();
 });
 document.addEventListener('keydown', event => {
  if (!drawerOpen) return;
  if (event.key === 'Escape') {
   event.preventDefault();
   closeDrawer(true);
  }
  if (event.key !== 'Tab') return;
  const items = [...drawer.querySelectorAll('a[href],button:not(:disabled),input,summary')].filter(n => n.getClientRects().length);
  const first = items[0], last = items.at(-1);
  if (!first) return;
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
 });

 function title(task) {
  const line = task.intent.trim().split('\n').map(s => s.trim()).find(s => s && !/^(?:run workflow|выполни поручение|create a checklist|prepare a checklist|собери чек-лист|подготовь чек-лист):?$/i.test(s));
  const value = line?.replace(/^[-•]\s+/u,'') || al('Task','Задача');
  return value.length > 78 ? value.slice(0,77).trimEnd()+'…' : value;
 }
 function stateLabel(task) {
  const names = {
   SAVED: al('Saved','Сохранено'), ACCEPTED: al('Queued','В очереди'), PENDING: al('In progress','В работе'),
   WAITING_INPUT: al('Needs attention','Требуется ответ'), VERIFIED: al('Ready','Готово'), REJECTED: al('Could not complete','Не выполнено'),
   UNCONFIRMED: al('Checking submission','Проверяем отправку'),
  };
  return names[task.state] || al('Status unavailable','Статус недоступен');
 }
 function taskSource(task) { return task.surface === 'extension' ? 'extension' : 'web'; }
 function taskSourceLabel(task) {
  if(task.surface==='extension')return al('Extension','Расширение');
  if(task.surface==='agent_web')return al('Web Agent','Веб-агент');
  return task.surface==='home'||!task.surface?'Home':al('Source unavailable','Источник недоступен');
 }
 function taskGroup(sectionTitle, tasks) {
  const group = document.createElement('section'), heading = document.createElement('h3');
  heading.textContent = sectionTitle;
  group.append(heading);
  for (const task of tasks) {
   const link = document.createElement('a'), label = document.createElement('span'), meta = document.createElement('small');
   link.href = '#task=' + task.id;
   link.className = 'workspace-history-item';
   if (selected === task.id && page === 'task') link.setAttribute('aria-current','page');
   label.textContent = title(task);
   meta.textContent = taskSourceLabel(task) + ' · ' + stateLabel(task);
   link.append(label,meta);
   link.addEventListener('click', event => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openTask(task.id, true);
   });
   group.append(link);
  }
  list.append(group);
 }
 function tasks() {
  const entries = Array.isArray(snapshot?.tasks) ? snapshot.tasks.filter(task =>
   taskIdPattern.test(task?.id) && typeof task.intent === 'string') : [];
  if (pending && !entries.some(task => task.id === pending.id)) {
   return [{id:pending.id,intent:pending.text,state:'UNCONFIRMED'}, ...entries];
  }
  return entries;
 }
 async function loadHistory(append = false) {
  if (!wantsPage() || (append && (!paged?.next_cursor || pageBusy))) return;
  const epoch = ++pageEpoch;
  const scope = snapshot.scope;
  const query = {view:'workspace-history',source:choice,q:inputQuery()};
  if (append) query.cursor = paged.next_cursor;
  pageBusy = true; pageProblem = false;
  renderHistory();
  try {
   const data = await request('core/tasks/history',query);
   if (epoch !== pageEpoch || snapshot?.scope !== scope) return;
   if (data.scope !== scope || !Array.isArray(data.tasks)) throw new Error('History scope changed');
   const incoming = data.tasks.filter(task=>taskIdPattern.test(task?.id) && typeof task.intent === 'string');
   const tasks = append ? [...paged.tasks,...incoming.filter(task=>!paged.tasks.some(item=>item.id===task.id))] : incoming;
   paged = {tasks,next_cursor:data.next_cursor};
  } catch (error) {
   if (epoch !== pageEpoch || snapshot?.scope !== scope) return;
   if (error.status === 401 || error.status === 403) { paged = null; recoveryTasks?.refresh(); }
   pageProblem = true;
  } finally {
   if (epoch === pageEpoch) { pageBusy = false; renderHistory(); }
  }
 }
 function queryHistory() {
  clearTimeout(pageTimer);
  pageEpoch++; pageBusy = pageProblem = false; paged = null; shown = batchSize;
  if (wantsPage()) pageTimer = setTimeout(loadHistory, 220);
  renderHistory();
 }
 function renderHistory() {
  const focused = list.contains(document.activeElement) ? document.activeElement.getAttribute('href') : null;
  list.replaceChildren();
  more.hidden = true;
  retry.hidden = !problem && !pageProblem;
  sourceLink.hidden = true;
  document.querySelectorAll('#workspace-filters [data-source]').forEach(button => {
   button.setAttribute('aria-pressed',String(button.dataset.source === choice));
  });
  const query = inputQuery().toLocaleLowerCase(lang);
  const localTasks = tasks();
  const matches = task => (choice === 'all' || choice === taskSource(task)) &&
   (!query || `${task.intent}\n${task.result || ''}`.toLocaleLowerCase(lang).includes(query));
  const matching = paged ? paged.tasks.map(task => localTasks.find(row=>row.id===task.id) || task) : localTasks.filter(matches);
  if (paged && pending && !matching.some(task=>task.id===pending.id) && localTasks[0]?.id===pending.id && matches(localTasks[0])) {
   matching.unshift(localTasks[0]);
  }
  const visible = matching.slice(0,shown);
  const isRecent = task => ['VERIFIED','REJECTED'].includes(task.state);
  const active = visible.filter(task => !isRecent(task)), recent = visible.filter(isRecent);
  if (active.length) taskGroup(al('In progress','Текущие'),active);
  if (recent.length) taskGroup(al('Recent','Недавние'),recent);
  more.hidden = matching.length <= shown && !paged?.next_cursor;
  more.disabled = pageBusy && matching.length <= shown;
  let message = pageProblem ? al('Could not load more task history.','Не удалось загрузить историю задач.') : problem;
  if (!matching.length && !message) {
   if (choice === 'telegram') {
    message = al('Open your Telegram conversation to find its tasks.','Задачи из Telegram доступны в вашем чате.');
    sourceLink.href = 'https://t.me/LuchAgentBot';
    sourceLink.textContent = al('Open Telegram','Открыть Telegram');
    sourceLink.hidden = false;
   } else if (choice === 'extension' && !snapshot?.workspace_history) {
    message = al('Open the browser workspace for extension activity.','Действия расширения доступны в рабочем пространстве браузера.');
    sourceLink.href = '#browser';
    sourceLink.textContent = al('Open browser workspace','Открыть браузер');
    sourceLink.hidden = false;
   } else if (accountReady === false) message = al('Connect your LUCH account to see saved tasks.','Подключите аккаунт LUCH, чтобы увидеть сохранённые задачи.');
   else if (!snapshot || pageBusy || (wantsPage() && !paged)) message = al('Loading task history…','Загружаем историю задач…');
   else message = query ? al('No matching tasks.','Ничего не найдено.') : al('No tasks yet.','Задач пока нет.');
  }
  status.hidden = !message;
  if (status.textContent !== message) status.textContent = message;
  if (focused) [...list.querySelectorAll('a')].find(link => link.getAttribute('href') === focused)?.focus({preventScroll:true});
  conversations.hidden = choice!=='all' && choice!=='web';
  if(conversations.open)renderChats();
 }
 function renderChats() {
  if (!conversations.open) return;
  const query = inputQuery().toLocaleLowerCase(lang);
  const unique = new Map();
  const supported = accountChatRows.filter(job=>chatIdPattern.test(job.id) && typeof job.device==='string' &&
   typeof job.thread==='string' && typeof job.message==='string');
  for(const job of [...supported].sort((a,b)=>b.created-a.created)){
   if(query && !`${job.provider} ${job.thread} ${job.message} ${job.reply||''}`.toLocaleLowerCase(lang).includes(query))continue;
   const key = chatRouteKey(job.device,job.provider,job.thread);
   if(!unique.has(key))unique.set(key,job);
  }
  const focused=chatList.contains(document.activeElement)?document.activeElement.getAttribute('href'):null;
  chatList.replaceChildren();
  for(const job of [...unique.values()].slice(0,8)){
   const link=document.createElement('a'), label=document.createElement('span'), meta=document.createElement('small');
   link.className='workspace-history-item';link.href='#chat='+job.id;
   if(selectedChat===job.id && page==='conversation')link.setAttribute('aria-current','page');
   label.textContent=title({intent:job.message});
   meta.textContent=job.provider==='chatgpt' ? 'ChatGPT' : job.provider==='claude' ? 'Claude' : al('Connected assistant','Подключённый помощник');
   link.append(label,meta);chatList.append(link);
  }
  const status=$('workspace-conversations-status');
  const message=!accountChatReady ? al('Connect your account to see these conversations.','Подключите аккаунт, чтобы увидеть эти чаты.') :
   accountChatReadFailed ? al('Could not refresh conversations.','Не удалось обновить чаты.') :
   accountChatReading ? al('Loading conversations…','Загружаем чаты…') :
   !unique.size ? (query ? al('No matching conversations.','Подходящих чатов нет.') : al('No saved conversations.','Сохранённых чатов нет.')) : '';
  status.hidden=!message;
  status.textContent=message;
  if(focused)[...chatList.querySelectorAll('a')].find(link=>link.getAttribute('href')===focused)?.focus({preventScroll:true});
 }
 conversations.addEventListener('toggle',()=>{
  if(conversations.open){renderChats();void accountChatHistory();}
 });
 chatList.addEventListener('click',event=>{
  if(event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  const link=event.target.closest('a[href^="#chat="]');
  if(!link)return;
  event.preventDefault();
  selectedChat=link.hash.slice(6);selected=null;
  closeDrawer();
  history.pushState(null,'',link.hash);
  showPage('conversation',false);
  ac('title').setAttribute('tabindex','-1');ac('title').focus();
 });
 function render() {
  const item = selected && (tasks().find(task=>task.id===selected) || (detail?.id===selected ? detail : null) || paged?.tasks.find(task=>task.id===selected));

  if (selected) {
   text('workspace-result-title', item ? title(item) : al('Task','Задача'));
   text('workspace-result-meta', item ? taskSourceLabel(item)+' · '+stateLabel(item) : '');
  }
  const note = accountReady === false && !selected ? al('Connect your LUCH account in Integrations to start a task.',
   'Подключите аккаунт LUCH в разделе «Подключения», чтобы начать задачу.') : '';
  $('workspace-link-note').hidden = !note;
  text('workspace-link-note',note);
  renderHistory();
 }
 function openTask(id, focus = false) {
  if (!coreIdentity() || (id && !taskIdPattern.test(id))) return;
  selected = id;selectedChat = null;
  if(detail?.id!==id)detail=null;
  closeDrawer();
  const url = new URL(location.href);
  url.hash = id ? 'task='+id : '';
  if (url.href !== location.href) history.pushState(null,'',url.pathname+url.search+url.hash);
  showPage(id?'task':'overview', false);
  if (focus) {
   const input = $('core-task-lines');
   (id ? $('workspace-result-title') : input.disabled || $('core-task-panel').hidden ? $('workspace-title') : input).focus();
  }
 }
 $('workspace-new').addEventListener('click', () => openTask(null,true));
 function openAccount() {
  openTask(null);
  const card=$('workspace-account-card');
  card.scrollIntoView({block:'start'});
  card.querySelector('h2').setAttribute('tabindex','-1');card.querySelector('h2').focus({preventScroll:true});
 }
 $('user-chip').addEventListener('click',openAccount);
 $('workspace-account-mobile').addEventListener('click',openAccount);
 search.addEventListener('input',queryHistory);
 $('workspace-filters').addEventListener('click', event => {
  const source = event.target.closest('button[data-source]');
  if (!source) return;
  choice = source.dataset.source;
  queryHistory();
 });
 more.addEventListener('click', async () => {
  const before = list.querySelectorAll('a').length;
  if (paged?.next_cursor && before >= paged.tasks.length) await loadHistory(true);
  shown = Math.max(shown, before) + batchSize;
  renderHistory();
  const firstNew = list.querySelectorAll('a')[before];
  if (firstNew) firstNew.focus({preventScroll:true});
 });
 retry.addEventListener('click', () => { recoveryTasks?.refresh(); if(wantsPage())void loadHistory(); });
 window.addEventListener('focus',()=>{ if(wantsPage())void loadHistory(); });
 return {
  menu, render, closeDrawer, openTask, renderChats,
  selected: () => selected,
  selectedChat: () => selectedChat,
  showingChats: () => conversations.open,
  readHash: (value,chat) => {
   selected = taskIdPattern.test(value) ? value : null;
   selectedChat = chatIdPattern.test(chat) ? chat : null;
   if(detail?.id!==selected)detail=null;
  },
  update: (data, unconfirmed, error, ready, inspected) => {
   const feedChanged = snapshot?.scope!==data?.scope || snapshot?.workspace_history!==data?.workspace_history;
   const latest = data?.tasks?.[0]?.id;
   const newTask = Boolean(latest && latest!==snapshot?.tasks?.[0]?.id);
   snapshot = data; pending = unconfirmed; problem = error; accountReady = ready; detail = inspected;
   if (feedChanged) {
    clearTimeout(pageTimer); pageEpoch++; paged=null; pageBusy=pageProblem=false;
   }
   if (state.authenticated) {
    render();
    if((feedChanged||newTask)&&wantsPage())void loadHistory();
   }
  },
  clear: () => {
   snapshot = pending = accountReady = detail = paged = null; problem = '';
   clearTimeout(pageTimer); pageEpoch++; pageBusy=pageProblem=false;
   search.value = ''; choice = 'all'; shown = batchSize;
   list.replaceChildren();chatList.replaceChildren();
   closeDrawer();
  },
 };
})();
function updateLocation(){
 const locationLabel=$('workspace-location');
 if(!locationLabel)return;
 const current=page==='overview'?null:document.querySelector(`#side-nav [data-go="${page}"] [data-i18n]`);
 locationLabel.textContent=state.authenticated ? (current?.textContent || (page==='conversation'?al('Conversation','Чат'):page==='task'?al('Task','Задача'):al('Workspace','Рабочее пространство'))) : al('Account sign-in','Вход в аккаунт');
}
function translate(){
 document.documentElement.lang=lang;
 document.title=lang==='ru'?'LUCH Home — ваше пространство':'LUCH Home — your workspace';
 document.querySelectorAll('[data-i18n]').forEach(n=>{
  let key=n.dataset.i18n;
  const original=n.dataset.enOriginal ??= n.textContent;
  n.textContent=lang==='ru' && RU[key]!==undefined?RU[key]:original;
 });
 document.querySelectorAll('[data-language]').forEach(b=>{
  b.textContent=lang==='en'?'РУ':'EN';
  b.setAttribute('aria-label',lang==='en'?'Switch to Russian':'Переключить на английский');
 });
 document.querySelectorAll('[data-main-site]').forEach(a=>a.href=lang==='ru'?'/ru/':'/');
 document.querySelectorAll('[data-web-agent]').forEach(a=>a.href='/home/telegram/oauth/agent/app/?lang='+lang);
 updateLocation();
 document.querySelectorAll('[data-platform-path]').forEach(a=>a.href='/'+lang+'/'+a.dataset.platformPath+'/');
 document.querySelectorAll('[data-studio-entry]').forEach(a=>a.href='/home/studio?lang='+lang);
 document.querySelectorAll('[data-personal-cloud-entry]').forEach(a=>a.href='/home/telegram/oauth/agent/personal/?mode=login&entry=home&lang='+lang);
 const loginStatus=$('home-login-status');
 if(new URLSearchParams(location.search).get('login')==='failed'){
  loginStatus.hidden=false;loginStatus.textContent=lang==='ru'?'Не удалось завершить вход. Попробуйте снова.':'Could not complete sign-in. Please try again.';
 }

 $('agent-input').placeholder=lang==='ru'?'Чат недоступен':'Chat unavailable';
 document.querySelector('[data-privacy]').href=lang==='ru'?'/ru/privacy/':'/en/privacy/';
 document.querySelector('[data-terms]').href=lang==='ru'?'/ru/terms/':'/en/terms/';
 if(state.authenticated){
  workspace.menu();
  workspace.render();
  recoveryTasks?.repaint();
  if(filesView)paintFileTasks();
  render();
 }
}
function switchLanguage(){
 lang=lang==='en'?'ru':'en';
 luchChooseLanguage(lang);
 translate();
}
async function request(path,payload=null,needsCsrf=true){
 const options={method:payload===null?'GET':'POST',credentials:'same-origin',cache:'no-store',
 headers:{'Accept':'application/json'}};
 if(payload!==null){
  options.headers['Content-Type']='application/json';
  if(needsCsrf)options.headers['X-LUCH-CSRF']=state.csrf||'';
  options.body=JSON.stringify(payload);
 }
 let response;
 try{response=await fetch('/home/api/'+path,options)}
 catch{throw new Error(tx('cannotConnect'))}
 let json={};
 try{json=await response.json()}catch{}
 if(!response.ok) {
  const e=new Error(json.error || tx('error'));e.status=response.status;e.code=json.error_code||'';throw e;
 }
 return json;
}
const extensionConsent=window.createExtensionConsent?.(request,al,coreIdentity,()=>coreAction('link',{}),showToast,()=>showPage('assistants'));
const recoveryTasks=window.createHomeRecoveryTasks?.(request, al, coreIdentity, workspace);
const directoryIntentKey='luch.home.integration-return.v1';
function clearDirectoryIntent(){
 try{sessionStorage.removeItem(directoryIntentKey)}catch{}
}
async function directorySession(identity){
 const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(identity));
 return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
}
async function rememberDirectory(identity){
 try{
   const session=await directorySession(identity);
   if(coreIdentity()===identity){
     sessionStorage.setItem(directoryIntentKey,JSON.stringify({session,lang,expires:Date.now()+600000}));
   }
 }catch{}
}
async function resumeDirectory(){
 const url=new URL(location.href),outcome=url.searchParams.get('core'),identity=coreIdentity();
 if(!identity||url.pathname!=='/home/'||url.searchParams.getAll('core').length!==1||
    !['linked','not-connected'].includes(outcome))return;
 let saved;
 try{
   const raw=sessionStorage.getItem(directoryIntentKey);
   if(!raw)return;
   clearDirectoryIntent();
   saved=JSON.parse(raw);
   const now=Date.now();
   if(!saved||!['ru','en'].includes(saved.lang)||!Number.isFinite(saved.expires)||
      saved.expires<=now||saved.expires>now+600000||saved.session!==await directorySession(identity)||
      coreIdentity()!==identity)return;
 }catch{return}
 url.searchParams.delete('core');
 url.searchParams.set('lang',saved.lang);
 url.hash='permissions';
 history.replaceState(null,'',url.pathname+url.search+url.hash);
 if(lang!==saved.lang){lang=saved.lang;luchChooseLanguage(lang);translate();}
 showPage('permissions');
 corePanel.resumeDirectory(outcome);
}
const corePanel=window.createCoreSettingsPanel($('core-settings-panel'),request,
 ()=>coreAction('link',{},true),()=>coreAction('link',{unified:true}));
function text(id,value){$(id).textContent=escapeText(value)}
function showToast(message){
 const el=$('toast');el.textContent=message;el.hidden=false;
 clearTimeout(showToast.timer);showToast.timer=setTimeout(()=>{el.hidden=true},4600);
}
function reportError(where,error){
 const status=error?.status;
 const msg=status===401?tx('sessionExpired'):
  lang==='en'?(error?.message||tx('error')):
  status===429?tx('errorRate'):status===403?tx('errorAccess'):
  status===422?tx('errorNetwork'):
  where==='check-feedback'?tx('errorGrant'):
  where==='auth-feedback'?tx('errorAuth'):tx('error');
 text(where,msg);
 if(error?.status===401)refresh();
}
function setBusy(on){
 busy=on;
 document.querySelectorAll('form button[type=submit], #run-check, #revoke-grant, #rotate-recovery').forEach(x=>x.disabled=on);
 showCoreArtifact();
}
function showPage(next, writeHash=true){
 if(!state.authenticated)return;
 const previous=page;
 page=next;
 const chatHost=$(next==='conversation'?'workspace-open-conversation':'workspace-assistant-conversation');
 const chat=$('account-chat-panel');
 if(chat.parentElement!==chatHost)chatHost.append(chat);
 const fileHost=$(next==='files'?'workspace-file-lookup':'workspace-assistant-file-lookup');
 const feedbackHost=next==='files'?$('workspace-files-feedback'):fileHost;
 if(coreArtifactForm.parentElement!==fileHost){feedbackHost.append(coreArtifactState);fileHost.append(coreArtifactForm);}
 updateLocation();
 if(next==='permissions')corePanel.enter();
 document.querySelectorAll('[data-page]').forEach(n=>n.hidden=n.dataset.page!==next);
 document.querySelectorAll('[data-go]').forEach(n=>{
   let active=n.dataset.go===next && n.classList.contains('nav-link');
   n.classList.toggle('active',active);
   if(active)n.setAttribute('aria-current','page');else n.removeAttribute('aria-current');
 });
 if(writeHash){
  const u=new URL(location.href);u.hash=next==='overview'?'':next;
  if(u.href!==location.href)history.pushState(null,'',u.pathname+u.search+u.hash);
  workspace.readHash('');
 }
 workspace.render();
 if(next==='overview'||next==='task'||previous==='task')recoveryTasks?.repaint();
 if(next==='files'||previous==='files')showCoreArtifact();
 if(next==='files'&&!linkedFileId()&&!filesRequested&&!coreJobsRefresh.hidden)void refreshCoreJobs();
 if(next==='assistants'&&previous!==next)refreshAgent();
 if((next==='assistants'||next==='conversation')&&previous!==next&&accountChatReady)accountChatHistory();
 accountChatViewChanged();
 if(next==='assistants'||next==='conversation')accountChatRender();
 window.LUCHDirectBrowser?.sync(true,lang,page,coreIdentity());
 window.scrollTo({top:0,behavior:'instant'});
}
function formatDate(n){
 return new Intl.DateTimeFormat(lang==='ru'?'ru-RU':'en-US',{dateStyle:'medium',timeStyle:'short'}).format(new Date(n*1000))
}
// BEGIN R83 DIAGNOSIS (pure; no I/O or model calls).
function diagnoseWebsite(r,locale='en'){
 const ru=locale==='ru', L=(en,rs)=>ru?rs:en;
 const status=Number.isInteger(r?.http_status)?r.http_status:null;
 const html=['text/html','application/xhtml+xml'].includes(String(r?.content_type||'').split(';')[0].trim().toLowerCase());
 const out={code:'unknown',title:'',summary:'',actions:[],limits:L('One HTTPS GET of the homepage; at most 96 KiB, no redirects or JavaScript. Not a full uptime, security, mobile, SEO or checkout test.','Один HTTPS GET главной страницы, до 96 КиБ, без переходов и JavaScript. Это не полная проверка доступности, безопасности, мобильной версии, SEO или оплаты.')};
 const add=(code,en,rs,ev)=>out.actions.push({code,text:L(en,rs),evidence:ev});
 const set=(code,en,rs,es,ss)=>Object.assign(out,{code,title:L(en,rs),summary:L(es,ss)});
 if(status>=200&&status<300){
  set('responded','Your homepage answered this request.','Главная страница ответила на запрос.','The HTTPS server returned HTTP '+status+'. This confirms a response at the recorded time, not that the whole website works.','HTTPS-сервер вернул HTTP '+status+'. Это подтверждает ответ в момент проверки, но не работу всего сайта.');
  if(html&&status!==204&&status!==205&&status!==206){
   if(r.page_title===null||r.page_title==='')add('title','No title was found in the inspected HTML. Ask your developer to check the homepage HTML title. A missing title can make the page harder to identify in browser tabs and search previews.','В проверенной части HTML не найден заголовок. Попросите разработчика проверить HTML-заголовок главной страницы. Без него страницу труднее распознать во вкладках и поисковых превью.','title_not_found_in_examined_html');
   if(r.mobile_viewport===false)add('viewport','No viewport tag was found in the inspected HTML. Ask your developer to verify the viewport meta tag and test the page on a real phone. This tag alone does not establish mobile usability.','В проверенной части HTML не найден тег viewport. Попросите разработчика проверить тег viewport и протестировать страницу на настоящем телефоне. Сам тег не доказывает удобство мобильной версии.','viewport_not_found_in_examined_html');
   if(r.meta_description===false)add('description','No meta description was found in the inspected HTML. If this is a public landing page, ask whether a descriptive meta description is useful. It may help communicate the page topic; search engines may use other text.','В проверенной части HTML не найден meta description. Если это публичный лендинг, уточните, нужен ли описательный meta description. Он может помочь передать тему страницы; поисковики могут выбрать другой текст.','description_not_found_in_examined_html');
  }else if(!html||status===204||status===205||status===206)add('content','Open the intended customer-facing page in a browser and ask the developer whether this response or content type is expected.','Откройте нужную клиентскую страницу в браузере и уточните у разработчика, ожидается ли такой ответ или тип содержимого.','content_not_fully_inspectable');
  add('journey','On a phone and desktop, open the site and try one important customer action (for example, find contact details or start an order). LUCH has not tested that action.','Откройте сайт на телефоне и компьютере и попробуйте важное действие клиента (например, найти контакты или начать оформление заказа). LUCH это действие не проверял.','customer_journey_not_tested');
 }else if(status===304){
  set('not_modified','The server returned Not Modified.','Сервер вернул Not Modified.','HTTP 304 was observed. A fresh page body was not established; this is not a successful inspection of its content.','Получен HTTP 304. Свежий HTML не подтверждён; это не успешная проверка содержимого.');
  add('verify','Open the homepage in a regular browser and verify the expected content.','Откройте главную страницу в обычном браузере и проверьте ожидаемое содержимое.','observed_304');
 }else if(status>=300&&status<400){
  set('redirect','The homepage returned a redirect.','Главная страница вернула перенаправление.','HTTP '+status+' was observed. LUCH did not follow it; the destination and final page are unknown.','Получен HTTP '+status+'. LUCH не переходил по перенаправлению; конечная страница неизвестна.');
  add('redirect_target','Open the address in your browser. Verify it ends at the intended public page, not a login screen, error or redirect loop.','Откройте адрес в браузере. Убедитесь, что он ведёт на нужную публичную страницу, а не на вход, ошибку или цикл перенаправлений.','redirect_not_followed');
 }else if(status>=500&&status<600){
  set('server_error','The server returned an error.','Сервер вернул ошибку.','HTTP '+status+' indicates a server-side or upstream error for this request. The cause and impact on other visitors are not established.','HTTP '+status+' указывает на ошибку сервера или вышестоящего сервиса для этого запроса. Причина и влияние на других посетителей не установлены.');
  add('retry','Try the homepage in a normal browser and repeat the check later if you have permission. If the error persists, send this report to the site operator.','Откройте главную страницу в обычном браузере и повторите проверку позже при наличии разрешения. Если ошибка сохраняется, передайте отчёт оператору сайта.','observed_5xx');
  add('operator','If you manage the site, ask your developer to compare server or hosting logs around the recorded time.','Если вы управляете сайтом, попросите разработчика сверить журналы сервера или хостинга на указанное время.','cause_not_verified');
 }else if(status>=400&&status<500){
  set('client_response','The server did not return a successful page.','Сервер не вернул успешную страницу.','HTTP '+status+' was observed. It can reflect access policy, a missing page or request filtering; it is not proof that the website is down.','Получен HTTP '+status+'. Возможны правила доступа, отсутствующая страница или фильтрация запросов; это не доказательство недоступности всего сайта.');
  if(status===401||status===403)add('access','Check the public address in a normal browser. If it is supposed to be public, ask the owner whether automated requests are intentionally restricted. Do not bypass access controls.','Проверьте публичный адрес в обычном браузере. Если страница должна быть публичной, уточните у владельца, не ограничены ли автоматические запросы. Не обходите ограничения доступа.','observed_access_status');
  else if(status===404||status===410)add('missing','Confirm that the intended homepage address still exists. If you manage it, send the observed status and URL to your developer.','Уточните, существует ли нужный адрес главной страницы. Если вы управляете сайтом, отправьте статус и адрес разработчику.','observed_missing_status');
  else if(status===429)add('rate','Wait before trying again; the server may be rate limiting requests. Do not repeatedly retry.','Подождите перед повторной проверкой: сервер может ограничивать частоту запросов. Не повторяйте запросы многократно.','observed_rate_status');
  else add('check_address','Verify the address in a normal browser. Ask the site operator to investigate the recorded HTTP status if unexpected.','Проверьте адрес в обычном браузере. Если статус неожиданен, попросите оператора сайта разобраться.','observed_4xx');
 }else{
  set('unknown','The response cannot be interpreted reliably.','Ответ нельзя надёжно интерпретировать.','No supported final HTTP status was recorded. Do not infer website health or a cause.','Нет поддерживаемого итогового HTTP-статуса. Нельзя делать вывод о состоянии сайта или причине.');
  add('verify','Check the intended address manually and ask the operator if the unexpected response persists.','Проверьте нужный адрес вручную и обратитесь к оператору, если необычный ответ сохраняется.','unsupported_status');
 }
 // Practical customer-journey verification precedes optional search metadata.
 if(out.code==='responded'){
  const priorities={content:0,title:1,viewport:2,journey:3,description:4};
  out.actions.sort((a,b)=>(priorities[a.code]??9)-(priorities[b.code]??9));
 }
 return out;
}
// END R83 DIAGNOSIS
// BEGIN R832 COMPARISON (pure; stored observations only).
function compareObservations(current,checks,locale='en'){
 const L=(en,ru)=>locale==='ru'?ru:en;
 if(!current||!current.origin||!Number.isInteger(current.checked_at)||!Number.isInteger(current.http_status))return null;
 const candidates=(checks||[]).map(c=>c.result).filter(r=>r&&r.origin===current.origin&&Number.isInteger(r.checked_at)&&r.checked_at<current.checked_at&&Number.isInteger(r.http_status)).sort((a,b)=>b.checked_at-a.checked_at);
 const prior=candidates[0];
 // An ambiguous same-second prior cannot be ordered reliably.
 if(!prior||candidates.filter(r=>r.checked_at===prior.checked_at).length!==1)return null;
 const changes=[];
 const add=(key,label,before,after)=>{if(before!==after)changes.push({key,label,before,after})};
 add('http',L('HTTP response','HTTP-ответ'),String(prior.http_status),String(current.http_status));
 const html200=r=>r.http_status===200&&['text/html','application/xhtml+xml'].includes(String(r.content_type||'').split(';')[0].trim().toLowerCase());
 const title=r=>typeof r.page_title==='string'?r.page_title:r.page_title===null?L('Not found','Не найден'):null;
 const flag=x=>x===true?L('Found','Найден'):x===false?L('Not found','Не найден'):null;
 if(html200(prior)&&html200(current)){
  for(const [key,label,b,a] of [
    ['title',L('Page title','Заголовок'),title(prior),title(current)],
    ['viewport',L('Viewport tag','Тег viewport'),flag(prior.mobile_viewport),flag(current.mobile_viewport)],
    ['description',L('Description tag','Тег description'),flag(prior.meta_description),flag(current.meta_description)]]){
   if(b!==null&&a!==null)add(key,label,b,a);
  }
 }
 const hashValid=x=>typeof x==='string'&&/^[a-f0-9]{24}$/.test(x);
 const bytesComparable=html200(prior)&&html200(current)&&hashValid(prior.sha256_prefix)&&hashValid(current.sha256_prefix);
 const content=bytesComparable?(prior.sha256_prefix===current.sha256_prefix?L('The recorded content hash prefixes match.','Зафиксированные префиксы хеша совпадают.'):L('The recorded content hash prefixes differ. Dynamic content may change without any repair.','Зафиксированные префиксы хеша отличаются. Динамическое содержимое может меняться без исправлений.')):'';
 return {priorAt:prior.checked_at,currentAt:current.checked_at,title:L('What changed since the previous check?','Что изменилось с прошлой проверки?'),
 summary:changes.length?L('The following recorded observations differ.','Следующие зафиксированные наблюдения отличаются.'):L('No differences were found in the comparable status and metadata.','В сравнимых статусе и метаданных отличий не найдено.'),changes,content,
 limits:L('Same website, two recorded requests only. This does not prove a repair, continuous uptime, or customer journey success.','Один сайт, два зафиксированных запроса. Это не доказывает исправление, непрерывную доступность или успех клиентского сценария.')};
}
// END R832 COMPARISON
function showComparison(target,r){
 target.replaceChildren();
 const c=compareObservations(r,state.checks,lang);
 target.hidden=!c;if(!c)return;
 const h=document.createElement('h4');h.textContent=c.title;
 const dates=document.createElement('p');dates.className='field-note';dates.textContent=formatDate(c.priorAt)+' → '+formatDate(c.currentAt);
 const summary=document.createElement('p');summary.textContent=c.summary;
 target.append(h,dates,summary);
 for(const change of c.changes){const p=document.createElement('p');p.className='comparison-change';p.textContent=change.label+': '+change.before+' → '+change.after;target.append(p)}
 if(c.content){const p=document.createElement('p');p.textContent=c.content;target.append(p)}
 const limits=document.createElement('p');limits.className='field-note';limits.textContent=c.limits;target.append(limits);
}
function diagnosisReport(r,d){
 const tr=(en,rs)=>lang==='ru'?rs:en;
 return [tr('LUCH website observation (not a complete audit)','Наблюдение LUCH (не полный аудит)'),
 r.origin,formatDate(r.checked_at),'HTTP '+r.http_status,
 tr('Page title: ','Заголовок страницы: ')+String(r.page_title??'—'),
 tr('Content type: ','Тип содержимого: ')+String(r.content_type??'—'),
 tr('Observed response time: ','Наблюдаемое время ответа: ')+String(r.elapsed_ms??'—')+' ms',
 tr('Examined bytes: ','Проверено байт: ')+String(r.bytes_examined??'—'),
 'SHA-256: '+String(r.sha256_prefix||'—'),'',d.title,d.summary,'',
 tr('Suggested next steps:','Предлагаемые следующие шаги:'),
 ...d.actions.map((a,i)=>(i+1)+'. '+a.text),'',d.limits,
 tr('Rule-based explanation. No AI or website changes.','Объяснение по правилам. Без ИИ и изменений сайта.')].join('\n');
}
function renderDiagnosis(r){
 const actions=$('diagnosis-actions');actions.replaceChildren();
 text('copy-diagnosis-status','');
 if(!r){delete $('result-diagnosis').dataset.outcome;text('diagnosis-title','');text('diagnosis-summary','');text('diagnosis-limits','');$('diagnosis-report').value='';return}
 const d=diagnoseWebsite(r,lang);
 text('diagnosis-title',d.title);text('diagnosis-summary',d.summary+' '+(lang==='ru'?'Последнее сохранённое наблюдение: ':'Last saved observation: ')+formatDate(r.checked_at)+'.');
 text('diagnosis-limits',d.limits);
 $('result-diagnosis').dataset.outcome=d.code;
 for(const a of d.actions){const li=document.createElement('li');li.dataset.action=a.code;li.textContent=a.text;actions.append(li)}
 $('diagnosis-report').value=diagnosisReport(r,d);
}
// BEGIN R83 ATTEMPT STATUS (not a site diagnosis).
function describeCheckFailure(status,locale='en'){
 const L=(en,ru)=>locale==='ru'?ru:en;
 const title=L('No new result was confirmed.','Новый результат не подтверждён.');
 if(status===422)return {title,detail:L('LUCH could not establish a verified HTTPS response. This does not establish that the website is down.','LUCH не удалось получить подтверждённый HTTPS-ответ. Это не доказывает, что сайт недоступен.'),next:L('Open the address in a normal browser. If the issue persists, ask the site operator to check DNS, TLS and hosting; the cause is not established.','Откройте адрес в обычном браузере. Если проблема сохраняется, попросите оператора сайта проверить DNS, TLS и хостинг; причина не установлена.')};
 if(status===403||status===401)return {title,detail:L('The check was not authorized by LUCH. This is not an HTTP status returned by the website.','LUCH не разрешил проверку. Это не HTTP-статус самого сайта.'),next:L('Review your session and current permission before starting another check.','Проверьте состояние входа и текущее разрешение перед новой проверкой.')};
 if(status===429)return {title,detail:L('LUCH limited this request. No new website observation was confirmed.','LUCH ограничил частоту запросов. Новое наблюдение сайта не подтверждено.'),next:L('Wait before trying again; do not repeatedly retry.','Подождите перед повторной попыткой; не повторяйте запросы многократно.')};
 return {title,detail:L('The check could not be completed or confirmed by LUCH. No conclusion about current website health follows.','LUCH не смог завершить или подтвердить проверку. Делать вывод о текущем состоянии сайта нельзя.'),next:L('Check your connection and try again later if needed; you can also open the address in a normal browser.','Проверьте соединение и при необходимости повторите позже; можно также открыть адрес в обычном браузере.')};
}
// END R83 ATTEMPT STATUS
function renderAttemptNotice(){
 const note=$('check-attempt-notice');
 const visible=Boolean(failedAttempt&&state.authenticated&&state.grant?.origin===failedAttempt.origin&&!selectingOtherSite);
 note.hidden=!visible;
 if(!visible){
  ['check-attempt-title','check-attempt-detail','check-attempt-next'].forEach(id=>text(id,''));
  $('check-attempt-history').hidden=true;
  return;
 }
 const d=describeCheckFailure(failedAttempt.status,lang);
 text('check-attempt-title',d.title);
 text('check-attempt-detail',d.detail);
 text('check-attempt-next',d.next);
 $('check-attempt-history').hidden=$('site-result').hidden;
}
function displayResult(r){
 renderDiagnosis(r);showComparison($('result-comparison'),r);
 if(!r){$('site-result').hidden=true;$('empty-result').hidden=false;
  ['result-title','result-http','result-time','result-mobile','result-origin','result-checked','result-hash'].forEach(id=>text(id,''));
  $('result-observations').replaceChildren();
  text('result-badge',lang==='ru'?'НЕ ЗАПУЩЕНО':'NOT RUN');
  $('result-badge').className='result-badge';return;
 }
 lastResult=r;
 $('site-result').hidden=false;$('empty-result').hidden=true;
 const good=r.http_status>=200&&r.http_status<300;
 text('result-badge',good?tx('statusGood'):tx('statusOther'));
 $('result-badge').className='result-badge'+(good?' good':'');
 text('result-title',r.page_title||tx('noTitle'));
 text('result-http',r.http_status);
 text('result-time',r.elapsed_ms+' ms');
 text('result-mobile',r.mobile_viewport===null?tx('unknown'):r.mobile_viewport?tx('yes'):tx('no'));
 text('result-origin',r.origin);
 text('result-checked',formatDate(r.checked_at));
 text('result-hash',r.sha256_prefix);
 const list=$('result-observations');list.replaceChildren();
 const obs={
  'Website responded successfully.':'obs200',
  'Website returned a redirect; redirects were not followed.':'obs300',
  'Website returned a non-success HTTP status.':'obsBad',
  'No mobile viewport meta tag was found in the inspected HTML.':'obsViewport',
  'No HTML title was found in the inspected content.':'obsTitle',
  'Response was not HTML; page metadata was not inspected.':'obsNotHTML'
 };
 for(let v of r.observations||[]){const li=document.createElement('li');
  if(r.http_status===304&&v==='Website returned a redirect; redirects were not followed.')li.textContent=lang==='ru'?'Сервер вернул HTTP 304, свежий HTML не подтверждён.':'The server returned HTTP 304; a fresh HTML body was not established.';
  else li.textContent=tx(obs[v]||v);list.append(li)}

}
function renderSavedResults(){
 const target=$('saved-results');target.replaceChildren();
 const checks=state.checks||[];
 if(!checks.length){const p=document.createElement('p');p.className='field-note';p.textContent=tx('noResult');target.append(p);return}
 for(const check of checks){
  const r=check.result||{};
  const card=document.createElement('details');card.className='saved-result';
  const summary=document.createElement('summary');
  const label=document.createElement('strong');label.textContent=r.origin||check.origin||'';
  const status=document.createElement('span');status.textContent='HTTP '+String(r.http_status??tx('unknown'));
  summary.append(label,status);card.append(summary);
  const date=document.createElement('p');date.className='field-note';date.textContent=formatDate(r.checked_at||check.at);
  const dl=document.createElement('dl');dl.className='result-details';
  for(const [name,value] of [
    [lang==='ru'?'Заголовок страницы':'Page title',r.page_title||tx('noTitle')],
    [lang==='ru'?'Время ответа':'Response time',r.elapsed_ms+' ms'],
    [lang==='ru'?'Мобильная разметка':'Mobile viewport',r.mobile_viewport===null?tx('unknown'):r.mobile_viewport?tx('yes'):tx('no')],
    ['SHA-256',r.sha256_prefix||'—']]){
   const dt=document.createElement('dt'),dd=document.createElement('dd');
   dt.textContent=name;dd.textContent=String(value);dl.append(dt,dd);
  }
  const d=diagnoseWebsite(r,lang);
  const explanation=document.createElement('p');explanation.className='saved-diagnosis';explanation.textContent=d.title+' '+d.summary;
  const next=document.createElement('ol');next.className='diagnosis-actions';
  for(const a of d.actions){const li=document.createElement('li');li.textContent=a.text;next.append(li)}
  const limits=document.createElement('p');limits.className='field-note';limits.textContent=d.limits;
  const comparison=document.createElement('section');comparison.className='observation-comparison';showComparison(comparison,r);
  card.append(date,explanation,next,limits,comparison,dl);target.append(card);
 }
}
function renderActivity(){
 const el=$('activity-list');el.replaceChildren();
 const recent=(state.events||[]);
 if(!recent.length){const p=document.createElement('p');p.textContent=lang==='ru'?RU.noActivity||'Событий пока нет.':tx('noResult');el.append(p);return}
 const names={WEBSITE_CHECK:'eventCheck',CONSENT_GRANTED:'eventGrant',ACCESS_REVOKED:'eventRevoke',ACCOUNT_CREATED:'eventAccount',SIGNED_IN:'eventLogin'};
 for(const evt of recent){
  const row=document.createElement('div');row.className='activity-row';
  const icon=document.createElement('span');icon.textContent=evt.event==='WEBSITE_CHECK'?'◇':'◈';
  const wrap=document.createElement('div');
  const title=document.createElement('strong');title.textContent=tx(names[evt.event]||evt.event);
  const detail=document.createElement('p');detail.textContent=evt.detail||'';
  const time=document.createElement('time');time.textContent=formatDate(evt.at);
  wrap.append(title,detail,time);row.append(icon,wrap);el.append(row);
 }
}
let agentEpoch=0,agentTimer=null,agentBusy=false,agentRetry=null;
function al(en,ru){return lang==='ru'?ru:en}
function clearAgent(){
 $('agent-core-status').hidden=true;
 agentEpoch++;clearTimeout(agentTimer);agentRetry=null;agentBusy=false;
 $('agent-dialogue').replaceChildren();$('agent-input').value='';$('agent-input').disabled=true;
 $('agent-send').disabled=true;$('agent-grant').hidden=true;$('agent-revoke').hidden=true;
}
async function refreshAgent(){
 const epoch=++agentEpoch;clearTimeout(agentTimer);
 if(!state.authenticated){clearAgent();return;}
 const user=state.username;
 let a;
 try{a=await request('agent')}catch{a={configured:false,authorized:false,jobs:[]}}
 if(epoch!==agentEpoch||!state.authenticated||state.username!==user)return;
 const pending=a.jobs.some(j=>j.state==='pending'),ready=a.configured&&a.authorized;
 const statusReady=a.status_configured&&a.authorized;
 $('agent-core-status').hidden=!statusReady;
 $('agent-core-status').disabled=pending||agentBusy;
 text('agent-core-status',al('Check Agent 001 connection','Проверить подключение Agent 001'));
 $('agent-input').disabled=!ready||pending||agentBusy;$('agent-send').disabled=$('agent-input').disabled;
 $('agent-grant').hidden=!(a.configured||a.status_configured)||a.authorized;$('agent-revoke').hidden=!a.authorized;
 text('agent-grant',al('Authorize personal agent','Разрешить личного помощника'));
 text('agent-revoke',al('Revoke agent access','Отозвать доступ'));
 text('agent-state-label',ready?al('Chat authorized · reply not guaranteed','Чат разрешён · ответ не гарантирован'):statusReady?al('Status check available · chat unavailable','Проверка доступна · чат недоступен'):a.authorized?al('Authorized · connection unavailable','Доступ разрешён · подключения нет'):al('Not connected','Не подключён'));
 text('agent-blocked',ready?al('Only verified replies are shown. No automatic resend.','Показываются только подтверждённые ответы. Без автоматического повтора.'):statusReady?al('You can check your route with separate consent. Messages are unavailable.','Можно проверить свой маршрут с отдельного согласия. Отправка сообщений недоступна.'):a.authorized?al('Your access remains authorized. You can revoke it even when disconnected.','Разрешение действует. Его можно отозвать даже без подключения.'):al('Personal connection required.','Требуется личное подключение.'));
 $('agent-input').placeholder=ready?al('Message Agent 001','Сообщение Agent 001'):al('Chat unavailable','Чат недоступен');
 const panel=$('agent-dialogue');panel.replaceChildren();
 const latestStatusJob=[...a.jobs].reverse().find(j=>j.tool);
 if(!ready){
  const p=document.createElement('p');
  p.textContent=a.authorized
   ?(a.status_configured
     ?al('The Agent 001 chat is unavailable. Route checks are separate observations.','Чат Agent 001 недоступен. Проверки маршрута показываются как отдельные наблюдения.')
     :al('The chat connection is unavailable. Saved results below are previous observations.','Чат сейчас недоступен. Ниже показаны предыдущие результаты.'))
   :al('Private conversation is not available to public accounts.','Личный чат недоступен публичным аккаунтам.');
  panel.append(p);
 }
 for(const j of a.jobs){
  const u=document.createElement('p');u.textContent=al('You: ','Вы: ')+j.message;panel.append(u);
  const r=document.createElement('p');
  if(j.tool){
   const when=j.created?new Date(j.created*1000).toLocaleString(lang==='ru'?'ru-RU':'en-GB',{dateStyle:'medium',timeStyle:'short'}):'';
   const label=latestStatusJob&&latestStatusJob.id===j.id
    ?al('Latest route observation','Последнее наблюдение маршрута')
    :al('Earlier route observation','Предыдущее наблюдение маршрута');
   const stamp=when?' · '+when:'';
   r.textContent=j.state==='done'
    ?(j.receipt?label+stamp+' · '+al('Observed route status: ','Наблюдавшийся статус маршрута: ')+(j.receipt.ready?al('Ready','Готов'):al('Unavailable','Недоступен'))+' · '+j.receipt.request_id:label+stamp+' · '+al('Receipt revoked','Доступ к квитанции отозван'))
    :j.state==='pending'?al('Checking route status…','Проверяется статус маршрута…')
    :label+stamp+' · '+al('No verified route status.','Нет подтверждённого статуса маршрута.');
  }else{
   r.textContent=j.state==='done'?'ChatGPT: '+j.reply:j.state==='pending'?al('Awaiting real response…','Ожидается настоящий ответ…'):al('No verified reply. Check before sending again.','Нет подтверждённого ответа. Проверьте перед новой отправкой.');
  }
  panel.append(r);
 }
 if(pending)agentTimer=setTimeout(refreshAgent,2000);
}
$('agent-core-status').addEventListener('click',async()=>{
 if(agentBusy||!confirm(al('Allow one read of your Agent 001 connection status?', 'Разрешить один раз прочитать состояние подключения Agent 001?')))return;
 const epoch=agentEpoch;
 agentBusy=true;$('agent-core-status').disabled=true;
 try{
  const id=crypto.randomUUID().replaceAll('-','');
  await request('agent/core-status',{id,tool:'chat_bridge_status',consent:true});
 }catch(e){if(epoch===agentEpoch)showToast(e.message)}
 finally{if(epoch===agentEpoch){agentBusy=false;await refreshAgent()}}
});
$('agent-grant').addEventListener('click',async()=>{
 if(!confirm(al('Authorize this workspace to use your bound private Agent 001 chat when available, and check its route only with separate consent?','Разрешить этому пространству использовать привязанный личный чат Agent 001, когда он доступен, и проверять его маршрут только с отдельного согласия?')))return;
 try{await request('agent/grant',{consent:true});await refreshAgent()}catch(e){showToast(e.message)}
});
$('agent-revoke').addEventListener('click',async()=>{
 try{await request('agent/revoke',{});clearAgent();await refreshAgent()}catch(e){showToast(e.message)}
});
$('agent-send').addEventListener('click',async()=>{
 if(agentBusy||$('agent-send').disabled)return;
 const message=$('agent-input').value.trim();
 if(!message||message.length>450)return;
 if(agentRetry&&agentRetry.message!==message){showToast(al('Check the previous send first.','Сначала проверьте предыдущую отправку.'));return;}
 const id=agentRetry?.id||Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 const user=state.username;const csrf=state.csrf;
 agentRetry={id,message};agentBusy=true;$('agent-send').disabled=true;
 try{await request('agent/send',{id,message});if(state.username===user&&state.csrf===csrf&&state.authenticated){$('agent-input').value='';agentRetry=null;}}
 catch(e){showToast(e.message)}
 finally{if(state.username===user&&state.csrf===csrf&&state.authenticated){agentBusy=false;await refreshAgent()}}
});

const corePollInterval=1800;
const nativeCoreJobId=/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i;
const coreArtifactForm=$('home-core-artifact'),coreArtifactId=$('home-core-artifact-id');
const coreArtifactDownload=$('home-core-artifact-download');
const coreArtifactState=$('home-core-artifact-state');
const coreJobsRefresh=$('home-core-jobs-refresh'),coreJobs=$('home-core-jobs');
const filesRefresh=$('workspace-files-refresh'),filesList=$('workspace-files-list'),filesStatus=$('workspace-files-status');
const filesLookup=$('workspace-file-lookup');
let filesRequested=false, filesView=null;
let offeredFileId='';
function linkedFileId(){
 const id=location.hash.startsWith('#files=')?location.hash.slice(7):'';
 return nativeCoreJobId.test(id)?id.toLowerCase():'';
}
function paintFileTasks() {
 const identity=coreIdentity();
 filesList.replaceChildren();
 for(const job of filesView?.jobs||[]){
  if(job.tool!=='files_read'||job.state!=='DONE'||job.error||job.outcomeUnknown||!nativeCoreJobId.test(job.id))continue;
  const taskId=job.id.toLowerCase();
  const row=document.createElement('li'),check=document.createElement('button');
  check.type='button';check.className='button secondary';check.dataset.coreArtifactCheck='';
  check.textContent=al('Download if saved','Скачать, если файл сохранён');
  const summary=document.createElement('p'),id=document.createElement('code'),link=document.createElement('a');
  summary.textContent=al('Core file task','Задача с файлом в Core');id.textContent=taskId;
  link.href='#files='+taskId;
  link.setAttribute('aria-label',al('Open file task ','Открыть задачу с файлом ')+taskId);
  link.append(id);
  check.addEventListener('click',()=>downloadCoreArtifact(taskId,identity));
  row.append(summary,link,check);filesList.append(row);
 }
 filesList.hidden=!filesList.childElementCount;
 if(filesView)filesStatus.textContent=filesView.partial?al('Only part of your file activity is available.','Доступна только часть истории файлов.'):
  filesList.hidden?al('No recent file tasks.','Недавних задач с файлами нет.'):'';
 if(filesView&&(filesView.partial||filesList.hidden)&&!coreArtifactForm.hidden)filesLookup.open=true;
 showCoreArtifact();
}
let coreArtifactRequest=null;
let coreJobsEpoch=0;
let coreEpoch=0,coreTimer=null,coreBusy=false,coreRetry=null;
let coreAwaitingResult=false,corePollDelay=corePollInterval;
function setCoreArtifactState(message){
 coreArtifactState.hidden=!message;coreArtifactState.textContent=message;
}
function showCoreArtifact(available=!coreArtifactForm.hidden){
 coreArtifactForm.hidden=!available;
 filesLookup.hidden=!available;
 if(!available){
  coreArtifactRequest?.abort();coreArtifactRequest=null;
  setCoreArtifactState('');
 }
 const linked=page==='files'?linkedFileId():'';
 if(linked!==offeredFileId&&(!linked||available)){
  if(coreArtifactId.value===offeredFileId)coreArtifactId.value='';
  offeredFileId=linked;
  if(linked){
   coreArtifactRequest?.abort();coreArtifactRequest=null;
   coreArtifactId.value=linked;
   filesLookup.open=true;
   setCoreArtifactState('');
  }
 }
 const disabled=!available||busy||coreBusy||Boolean(coreArtifactRequest);
 coreArtifactDownload.disabled=disabled||!nativeCoreJobId.test(coreArtifactId.value.trim());
 for(const button of document.querySelectorAll('[data-core-artifact-check]')){
  button.hidden=!available;button.disabled=disabled;
 }
}
function clearCoreArtifact(){
 offeredFileId='';
 coreArtifactId.value='';
 showCoreArtifact(false);
}
async function downloadCoreArtifact(id,identity){
 if(!identity||coreIdentity()!==identity||coreArtifactForm.hidden||busy||coreBusy||coreArtifactRequest||!nativeCoreJobId.test(id))return;
 const controller=new AbortController();
 coreArtifactRequest=controller;
 const current=()=>coreArtifactRequest===controller&&coreIdentity()===identity;
 showCoreArtifact();
 setCoreArtifactState(al('Checking for a saved file…','Проверяем сохранённый файл…'));
 try{
  const response=await fetch('/home/api/core/artifacts/'+id,{
   credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,
  });
  if(!current())return;
  if(response.status===404){
   setCoreArtifactState(al('No verified file is available for this job.','Для этого задания нет доступного проверенного файла.'));
   return;
  }
  if(response.status===401||response.status===403){
   clearCoreArtifact();
   setCoreArtifactState(response.status===401?tx('sessionExpired'):
    al('Reconnect your Core account to download saved files.','Подключите аккаунт Core заново, чтобы скачивать сохранённые файлы.'));
   return;
  }
  const attachment=/^attachment; filename="([A-Za-z0-9._ -]{1,180})"(?:; filename\*=UTF-8''((?:[A-Za-z0-9._-]|%[0-9A-F]{2}){1,180}))?$/.exec(response.headers.get('Content-Disposition')||'');
  if(!response.ok||response.headers.get('Content-Type')!=='application/octet-stream'||!attachment)throw new Error('Artifact unavailable');
  const filename=attachment[2]?decodeURIComponent(attachment[2]):attachment[1];
  if(!/^[\p{L}\p{M}\p{N}._ -]+$/u.test(filename)||/^[ .]|[ .]$/.test(filename))throw new Error('Artifact filename unavailable');
  const blob=await response.blob();
  if(!current())return;
  const active=await request('state');if(!current())return;
  if(coreIdentity(active)!==identity){applyWorkspaceState(active);return;}
  const link=document.createElement('a'),url=URL.createObjectURL(blob);
  link.href=url;link.download=filename;
  document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
  setCoreArtifactState(al('Saved file download started.','Скачивание сохранённого файла началось.'));
 }catch{
  if(current())setCoreArtifactState(al('The saved file is unavailable right now.','Сохранённый файл сейчас недоступен.'));
 }finally{
  if(current()){coreArtifactRequest=null;showCoreArtifact();}
 }
}
function showCoreJobs(available){
 const becameAvailable=available&&coreJobsRefresh.hidden;
 coreJobsRefresh.hidden=!available;
 filesRefresh.disabled=!available||coreJobsRefresh.disabled;
 text('home-core-jobs-refresh',al('Check recent Core jobs','Проверить недавние задания Core'));
 if(!available){
  coreJobsEpoch++;coreJobsRefresh.disabled=false;coreJobs.replaceChildren();coreJobs.hidden=true;
  filesRequested=false;filesView=null;filesList.replaceChildren();filesList.hidden=true;
  filesStatus.textContent=al('Connect your LUCH account to see recent file tasks.','Подключите аккаунт LUCH, чтобы увидеть недавние задачи с файлами.');
  $('home-core-jobs-state').hidden=true;text('home-core-jobs-state','');
 }
 if(becameAvailable)filesStatus.textContent=al('Check this account for recent file tasks.','Проверьте недавние задачи с файлами в этом аккаунте.');
}
function renderCoreJobs(view){
 const identity=coreIdentity();
 const descriptions={PENDING:al('Waiting','В очереди'),CLAIMED:al('Dispatched','Передано исполнителю'),DONE:al('Completed','Выполнено')};
 filesView=view;paintFileTasks();
 coreJobs.replaceChildren();
 for(const job of view.jobs){
  if(!nativeCoreJobId.test(job.id))continue;
  const status=job.error==='RESOURCE_GRANT_REVOKED_BEFORE_CLAIM'?al('Access revoked before dispatch','Доступ отозван до передачи')
   :job.error==='CANCELLED_BY_USER'?al('Cancelled','Отменено')
   :job.error?al('Unavailable','Недоступно')
   :job.outcomeUnknown?al('Outcome not verified','Итог не подтверждён'):descriptions[job.state];
  if(!status)continue;
  const row=document.createElement('li'),summary=document.createElement('p'),id=document.createElement('code');
  summary.textContent=(job.tool?job.tool+' · ':'')+status;
  id.textContent=job.id;
  row.append(summary,id);
  if(job.tool==='files_read'&&job.state==='DONE'&&!job.error&&!coreArtifactForm.hidden){
   const check=document.createElement('button');check.type='button';check.className='button secondary';
   check.dataset.coreArtifactCheck='';check.disabled=busy||coreBusy||Boolean(coreArtifactRequest);
   check.textContent=al('Check for saved file','Проверить сохранённый файл');
   check.addEventListener('click',()=>downloadCoreArtifact(job.id.toLowerCase(),identity));
   row.append(check);
  }
  if(view.canCancel===true&&job.state==='PENDING'){
   const cancel=document.createElement('button');cancel.type='button';cancel.className='button secondary';
   cancel.textContent=al('Cancel waiting job','Отменить задание в очереди');
   cancel.addEventListener('click',()=>cancelCoreJob(job.id,view,cancel));
   row.append(cancel);
  }
  coreJobs.append(row);
 }
 coreJobs.hidden=!coreJobs.childElementCount;
 text('home-core-jobs-state',view.partial?al('Core reports a partial list.','Core вернул неполный список.')
  :coreJobs.hidden?al('No recent native jobs.','Недавних заданий Core нет.'):'');
}
async function cancelCoreJob(id,view,button){
 const identity=coreIdentity();
 if(!identity||coreJobsRefresh.disabled||button.disabled||!nativeCoreJobId.test(id))return;
 const epoch=++coreJobsEpoch;
 const current=()=>epoch===coreJobsEpoch&&coreIdentity()===identity;
 button.disabled=true;coreJobsRefresh.disabled=true;filesRefresh.disabled=true;
 $('home-core-jobs-state').hidden=false;text('home-core-jobs-state',al('Cancelling…','Отменяем…'));
 try{
  const result=await request('core/native-jobs/cancel',{jobId:id});if(!current())return;
  if(result.job?.id!==id||result.job.state!=='DONE')throw new Error('Cancel outcome unavailable');
  renderCoreJobs({...view,jobs:view.jobs.map(job=>job.id===id?{...job,...result.job}:job)});
  text('home-core-jobs-state',result.cancelled||result.job.error==='CANCELLED_BY_USER'
   ?al('Job cancelled.','Задание отменено.') :al('Job had already finished.','Задание уже завершилось.'));
 }catch(e){
  if(!current())return;
  text('home-core-jobs-state',e.status===409?al('Already dispatched. Check saved status.','Уже передано исполнителю. Проверьте статус.')
   :al('Cancellation was not confirmed. Check saved status.','Отмена не подтверждена. Проверьте статус.'));
 }finally{if(current()){coreJobsRefresh.disabled=false;filesRefresh.disabled=false;}}
}
async function refreshCoreJobs(){
 const identity=coreIdentity();
 if(!identity||coreJobsRefresh.hidden||coreJobsRefresh.disabled)return;
 const epoch=++coreJobsEpoch;
 const current=()=>epoch===coreJobsEpoch&&coreIdentity()===identity;
 filesRequested=true;coreJobsRefresh.disabled=true;filesRefresh.disabled=true;
 $('home-core-jobs-state').hidden=false;text('home-core-jobs-state',al('Checking saved status…','Проверяем сохранённый статус…'));
 filesStatus.textContent=al('Loading file tasks…','Загружаем задачи с файлами…');
 try{
  const view=await request('core/native-jobs');if(!current())return;
  const active=await request('state');if(!current())return;
  if(coreIdentity(active)!==identity){applyWorkspaceState(active);return;}
  if(!Array.isArray(view.jobs))throw new Error('Invalid job list');
  if(coreArtifactForm.hidden&&workspaceConnectionView?.session_ready)showCoreArtifact(true);
  renderCoreJobs(view);
 }catch(e){
  if(!current())return;
  const denied=e.status===401||e.status===403;
  if(denied){clearCoreArtifact();filesView=null;paintFileTasks();coreJobs.replaceChildren();coreJobs.hidden=true;}
  else if(!coreArtifactForm.hidden)filesLookup.open=true;
  text('home-core-jobs-state',al('Recent Core jobs are unavailable.','Недавние задания Core недоступны.'));
  filesStatus.textContent=denied?al('File access could not be verified for this session.','Не удалось подтвердить доступ к файлам в этой сессии.'):
   !filesList.hidden?al('Could not refresh recent file tasks. Showing the last list.','Не удалось обновить список задач с файлами. Показан предыдущий список.'):
   coreArtifactForm.hidden?al('Recent file tasks are unavailable.','Список недавних задач недоступен.'):
   al('Recent file tasks are unavailable. You can still check a known task ID.','Список недавних задач недоступен. Можно проверить файл по известному ID задачи.');
 }finally{if(current()){coreJobsRefresh.disabled=false;filesRefresh.disabled=false;}}
}

let accountChatIdentity=null,accountChatConnection=null,accountChatReady=false,accountChatBusy=false,accountChatEpoch=0,accountChatRows=[],accountChatThreads=[];
let accountChatReading=false,accountChatReadFailed=false,accountChatThreadDevice=null;
let accountChatView='',accountChatViewEpoch=0,accountChatDraftRoute=null,accountChatReceiptRevision=0;
const accountChatDrafts=new Map(),accountChatReceipts=new Map(),accountChatTimers=new Map(),accountChatResultReads=new Set();
const accountChatHistoryLimit=20,accountChatAutoReads=6;
const ac=id=>$('account-chat-'+id);
function accountChatLabels(){
 for(const [id,en,ru] of [
 ['title','Your connected AI','Ваши подключённые ИИ'],['connect','Connect Core','Подключить CORE'],
 ['load','Load my connected devices','Загрузить мои подключённые устройства'],['device-label','Device','Устройство'],
 ['thread-label','Conversation','Чат'],['message-label','Message','Сообщение'],['send','Send to selected AI','Отправить выбранному ИИ'],
 ['note','Replies come from your selected conversation through Core.','Ответы поступают из выбранного чата через CORE.']
 ])text('account-chat-'+id,al(en,ru));
}
function accountChatSaved() {
 const id=workspace.selectedChat();
 return page==='conversation' && location.hash==='#chat='+id ? accountChatRows.find(job=>job.id===id) : null;
}
function accountChatDestination() {
 const device=ac('device').value;
 const index=ac('thread').value;
 const selected=index!=='' && accountChatThreads[Number(index)];
 if(!device||device!==accountChatThreadDevice||!selected)return null;
 const key=chatRouteKey(device,selected.provider,selected.thread);
 if(page==='conversation'){
  const saved=accountChatSaved();
  if(!saved||key!==chatRouteKey(saved.device,saved.provider,saved.thread))return null;
 }else if(page!=='assistants'||location.hash.startsWith('#chat='))return null;
 return {key,deviceId:device,provider:selected.provider,thread:selected.thread};
}
function accountChatViewChanged() {
 const view=JSON.stringify([page,workspace.selectedChat(),location.hash]);
 if(view!==accountChatView){
  accountChatView=view;
  accountChatViewEpoch++;
  if(page==='conversation')text('account-chat-state','');
 }
 accountChatControls();
}
function accountChatControls(){
 const savedView=page==='conversation', destination=accountChatDestination();
 const blocked=!accountChatReady||accountChatBusy;
 ac('connect').hidden=accountChatReady;
 ac('routing').hidden=savedView;
 ac('load').disabled=blocked||savedView;
 ac('device').disabled=blocked||savedView||ac('device').options.length===0;
 ac('thread').disabled=blocked||savedView||accountChatThreads.length===0;
 const key=destination?.key ?? null;
 if(key!==accountChatDraftRoute){
  accountChatDraftRoute=key;
  ac('message').value=accountChatDrafts.get(key)||'';
 }
 ac('composer').hidden=savedView&&!destination;
 ac('message').disabled=blocked||!destination;
 ac('send').disabled=ac('message').disabled||!ac('message').value.trim();
 const resume=ac('history').querySelector('[data-resume-conversation]');
 if(resume){resume.hidden=Boolean(destination);resume.disabled=blocked;}
}
function clearAccountChat(){
 accountChatEpoch++;accountChatIdentity=accountChatConnection=null;accountChatReady=false;accountChatBusy=false;accountChatRows=[];accountChatThreads=[];
 accountChatReading=accountChatReadFailed=false;accountChatThreadDevice=accountChatDraftRoute=null;
 accountChatDrafts.clear();accountChatReceipts.clear();accountChatReceiptRevision=0;
 for(const timer of accountChatTimers.values())clearTimeout(timer);
 accountChatTimers.clear();accountChatResultReads.clear();
 ac('device').replaceChildren();ac('thread').replaceChildren();ac('message').value='';ac('history').replaceChildren();
 workspace.renderChats();
 accountChatLabels();text('account-chat-state',al('Connect your Core account first.','Сначала подключите свой аккаунт CORE.'));accountChatControls();
}
function accountChatCurrent(epoch){return epoch===accountChatEpoch&&coreIdentity()===accountChatIdentity&&accountChatReady}
function accountChatRender(){
 const panel=ac('history');panel.replaceChildren();
 const selected=accountChatSaved();
 let rows=accountChatRows;
 if(page==='conversation'){
  if(!selected){
   const feedback=document.createElement('p');
   feedback.textContent=accountChatReading?al('Opening conversation…','Открываем чат…'):al('This saved conversation is unavailable.','Этот сохранённый чат недоступен.');
   panel.append(feedback);accountChatControls();return;
  }
  const key=chatRouteKey(selected.device,selected.provider,selected.thread);
  rows=accountChatRows.filter(job=>chatRouteKey(job.device,job.provider,job.thread)===key).sort((a,b)=>a.created-b.created);
  const continueButton=document.createElement('button');
  continueButton.type='button';continueButton.className='button secondary';continueButton.dataset.resumeConversation='';
  continueButton.textContent=al('Use this conversation','Продолжить в этом чате');
  continueButton.addEventListener('click',()=>continueAccountChat(selected));
  panel.append(continueButton);
 }
 for(const j of rows){
  const row=document.createElement('div');row.className='agent-history-row';
  const label=document.createElement('strong');label.textContent=j.provider+' · '+j.thread;row.append(label);
  const u=document.createElement('p');u.style.whiteSpace='pre-wrap';u.style.overflowWrap='anywhere';u.textContent=al('You: ','Вы: ')+j.message;row.append(u);
  const answer=document.createElement('p');answer.style.whiteSpace='pre-wrap';answer.style.overflowWrap='anywhere';
  answer.textContent=j.state==='done'&&j.reply?j.reply:j.state==='pending'||j.state==='admitting'?al('Awaiting response…','Ожидается ответ…'):al('Outcome not confirmed. No automatic resend.','Результат не подтверждён. Автоматического повтора нет.');
  row.append(answer);
  if(((j.state==='pending'||j.state==='unknown')&&j.job_id)||accountChatReceipts.get(j.id)?.attempt){
   const b=document.createElement('button');b.type='button';b.className='button secondary';b.textContent=al('Read result','Получить ответ');b.addEventListener('click',()=>accountChatResult(j.id));row.append(b);
  }
  panel.append(row);
 }
 accountChatControls();
}
function sameChatMessage(saved,received){
 return received && received.id===saved.id && received.device===saved.device &&
  received.provider===saved.provider && received.thread===saved.thread && received.message===saved.message &&
  (!saved.job_id || !received.job_id || received.job_id===saved.job_id);
}
function chatReceiptIncludes(known,received){
 if(!sameChatMessage(known,received)||(known.job_id&&!received.job_id))return false;
 if(known.state==='done'){
  return received.state==='done'&&known.reply===received.reply&&(!known.receipt||known.receipt===received.receipt);
 }
 return received.state!=='admitting'||known.state==='admitting';
}
function stopChatRead(id){
 clearTimeout(accountChatTimers.get(id));accountChatTimers.delete(id);
}
function scheduleChatRead(id, remaining, delay){
 stopChatRead(id);
 if(!remaining||document.hidden)return;
 accountChatTimers.set(id,setTimeout(()=>{
  accountChatTimers.delete(id);
  if(!document.hidden)void accountChatResult(id,remaining-1);
 },delay));
}
function accountChatRemember(job,attempt=false){
 const i=accountChatRows.findIndex(x=>x.id===job.id);
 const previous=accountChatRows[i];
 if(previous&&!accountChatReceipts.get(job.id)?.attempt&&!chatReceiptIncludes(previous,job))return previous;
 if(i>=0)accountChatRows[i]=job;
 else accountChatRows.push(job);
 accountChatReceipts.delete(job.id);
 accountChatReceipts.set(job.id,{job,attempt,revision:++accountChatReceiptRevision});
 if(accountChatReceipts.size>accountChatHistoryLimit){
  const oldest=[...accountChatReceipts.keys()].find(id=>id!==workspace.selectedChat());
  accountChatReceipts.delete(oldest);
 }
 if(job.state!=='pending')stopChatRead(job.id);
 accountChatRender();workspace.renderChats();
 return job;
}
function mergeAccountChatHistory(history,since){
 const received=new Map(history.map(job=>[job.id,job]));
 const previous=new Map(accountChatRows.map(job=>[job.id,job]));
 const oldest=history.length>=accountChatHistoryLimit?Math.min(...history.map(job=>job.created)):-Infinity;
 let refresh=false;
 for(const [id,job] of received){
  const known=previous.get(id), receipt=accountChatReceipts.get(id);
  if(!known)continue;
  const compatible=chatReceiptIncludes(known,job)||(receipt?.attempt&&sameChatMessage(known,job));
  const newer=receipt?.revision>since && known.state!==job.state && job.state!=='done';
  if(compatible&&!newer){
   accountChatReceipts.delete(id);
   if(job.state!=='pending')stopChatRead(id);
  }else{
   received.set(id,known);
   if(receipt?.revision>since)refresh=true;
  }
 }
 for(const [id,receipt] of accountChatReceipts){
  if(received.has(id))continue;
  // The server lists the most recent 20. An older settled receipt can leave that window.
  if(!receipt.attempt&&receipt.revision<=since&&receipt.job.state==='done'&&receipt.job.created<oldest&&id!==workspace.selectedChat()){
   accountChatReceipts.delete(id);
   continue;
  }
  received.set(id,receipt.job);
  if(receipt.revision>since)refresh=true;
 }
 const anchor=previous.get(workspace.selectedChat());
 if(anchor&&!received.has(anchor.id)){
  const route=chatRouteKey(anchor.device,anchor.provider,anchor.thread);
  if([...received.values()].some(job=>chatRouteKey(job.device,job.provider,job.thread)===route))received.set(anchor.id,anchor);
 }
 accountChatRows=[...received.values()].sort((a,b)=>a.created-b.created);
 return refresh;
}
async function accountChatHistory(retry=true){
 const epoch=accountChatEpoch, identity=accountChatIdentity;
 if(!accountChatCurrent(epoch)||accountChatReading)return;
 const since=accountChatReceiptRevision;
 let refresh=false;
 accountChatReading=true;accountChatReadFailed=false;workspace.renderChats();
 try{
  const result=await request('core/chats');if(!accountChatCurrent(epoch))return;
  const active=await request('state');if(!accountChatCurrent(epoch))return;
  if(coreIdentity(active)!==identity){applyWorkspaceState(active);return;}
  if(!Array.isArray(result.jobs))throw new Error('Invalid conversation history');
  refresh=mergeAccountChatHistory(result.jobs,since);
 }catch(error){
  if(!accountChatCurrent(epoch))return;
  if(error.status===401||error.status===403){clearAccountChat();return;}
  accountChatReadFailed=true;
  if(page==='assistants'||page==='conversation')text('account-chat-state',al('Saved conversations are unavailable.','Не удалось открыть сохранённые чаты.'));
 }finally{
  if(accountChatCurrent(epoch)){
   accountChatReading=false;accountChatRender();workspace.renderChats();
   if(retry&&refresh)void accountChatHistory(false);
  }
 }
}
function syncAccountChat(v){
 const identity=coreIdentity(),connection=v.connection?.account??null;
 if(identity!==accountChatIdentity||connection!==accountChatConnection||accountChatReady!==Boolean(v.session_ready)){
  clearAccountChat();accountChatIdentity=identity;accountChatConnection=connection;accountChatReady=Boolean(v.session_ready);
  text('account-chat-state',accountChatReady&&page==='conversation'?'':accountChatReady?al('Choose one of your connected devices.','Выберите одно из подключённых устройств.'):al('Connect your Core account first.','Сначала подключите свой аккаунт CORE.'));
  accountChatControls();if(accountChatReady&&(page==='assistants'||page==='conversation'||workspace.showingChats()))accountChatHistory();
 }else{accountChatLabels();accountChatRender();accountChatControls();}
}
ac('connect').addEventListener('click',()=>coreAction('link',{}));
function accountChatOption(select,label,value){const opt=document.createElement('option');opt.value=value;opt.textContent=label;select.append(opt);}
async function accountChatLoad(saved=null){
 if(!accountChatReady||accountChatBusy)return;
 const epoch=accountChatEpoch,view=accountChatViewEpoch,hash=location.hash;
 const current=()=>accountChatCurrent(epoch)&&view===accountChatViewEpoch&&hash===location.hash;
 accountChatBusy=true;
 ac('device').replaceChildren();ac('thread').replaceChildren();accountChatThreads=[];accountChatThreadDevice=null;
 accountChatControls();
 if(saved)text('account-chat-state',al('Checking this conversation…','Проверяем этот чат…'));
 try{
  const x=await request('core/chats/options',{});
  if(!current())return;
  accountChatOption(ac('device'),al('Choose a device','Выберите устройство'),'');
  for(const d of x.devices||[])accountChatOption(ac('device'),d.name,d.id);
  if(saved){
   if(!(x.devices||[]).some(device=>device.id===saved.device)){
    text('account-chat-state',al('The device for this conversation is unavailable.','Устройство с этим чатом сейчас недоступно.'));
    return;
   }
   ac('device').value=saved.device;
   await accountChatLoadThreads(current,saved);
  }else text('account-chat-state',(x.devices||[]).length?al('Choose a device to load its conversations.','Выберите устройство, чтобы загрузить его чаты.'):al('No online devices. Connect your Companion.','Нет устройств в сети. Подключите Companion.'));
 }catch(error){
  if(accountChatCurrent(epoch)&&(error.status===401||error.status===403))clearAccountChat();
  else if(current())text('account-chat-state',error.message);
 }finally{if(accountChatCurrent(epoch)){accountChatBusy=false;accountChatControls();}}
 if(saved&&current()&&accountChatDestination())ac('message').focus();
}
async function accountChatLoadThreads(current,saved=null){
 const device=ac('device').value;
 accountChatThreads=[];accountChatThreadDevice=null;ac('thread').replaceChildren();accountChatControls();
 if(!device)return;
 const x=await request('core/chats/options',{deviceId:device});
 if(!current()||ac('device').value!==device)return;
 accountChatThreads=x.ready?x.threads||[]:[];
 accountChatThreadDevice=device;
 accountChatOption(ac('thread'),al('Choose a conversation','Выберите чат'),'-1');
 accountChatThreads.forEach((t,i)=>accountChatOption(ac('thread'),t.provider+' · '+t.thread,String(i)));
 if(saved){
  const active=accountChatSaved();
  if(active?.id!==saved.id||chatRouteKey(active.device,active.provider,active.thread)!==chatRouteKey(saved.device,saved.provider,saved.thread))return;
  const index=accountChatThreads.findIndex(route=>route.provider===saved.provider&&route.thread===saved.thread);
  if(index>=0){ac('thread').value=String(index);text('account-chat-state','');}
  else text('account-chat-state',al('This conversation is unavailable on the device.','Этот чат недоступен на устройстве.'));
 }else text('account-chat-state',accountChatThreads.length?al('Choose a conversation.','Выберите чат.'):al('No ready AI conversations on this device.','На этом устройстве нет готовых чатов ИИ.'));
}
function continueAccountChat(saved){
 if(accountChatSaved()===saved)void accountChatLoad(saved);
}
async function accountChatResult(id,remaining=0){
 const epoch=accountChatEpoch,view=accountChatViewEpoch;
 const source=accountChatRows.find(job=>job.id===id);
 if(!accountChatCurrent(epoch)||!source||source.state==='done'||accountChatResultReads.has(id))return;
 accountChatResultReads.add(id);
 try{
  const x=await request('core/chats/result',{id});if(!accountChatCurrent(epoch))return;
  if(!sameChatMessage(source,x.job))throw new Error('Unconfirmed chat receipt');
  const job=accountChatRemember(x.job);
  if(job.state==='pending'&&remaining)scheduleChatRead(id,remaining,3000);
 }catch(error){
  if(!accountChatCurrent(epoch))return;
  if(error.status===401||error.status===403)clearAccountChat();
  else{
   const receipt=accountChatReceipts.get(id);
   // The Home result handler reports this after checking the exact ID under the current binding.
   const missing=error.status===404&&error.message==='Message not found.';
   if(missing&&!receipt?.attempt&&accountChatRows.find(job=>job.id===id)===source){
    accountChatReceipts.delete(id);stopChatRead(id);
    accountChatRows=accountChatRows.filter(job=>job.id!==id);
    accountChatRender();workspace.renderChats();
   }else if(error.status===404&&!missing&&source.state==='pending'&&remaining){
    scheduleChatRead(id,remaining,3000);
   }
   if(view===accountChatViewEpoch)text('account-chat-state',missing
    ?al('This saved message is unavailable.','Это сохранённое сообщение недоступно.')
    :al('Could not read the saved reply. Check again.','Не удалось получить сохранённый ответ. Проверьте ещё раз.'));
  }
 }finally{
  if(accountChatCurrent(epoch))accountChatResultReads.delete(id);
 }
}
async function accountChatSend(){
 const destination=accountChatDestination();
 const raw=ac('message').value,message=raw.trim();
 const epoch=accountChatEpoch,view=accountChatViewEpoch;
 if(!accountChatCurrent(epoch)||accountChatBusy||!destination||!message||accountChatDraftRoute!==destination.key)return;
 const {key,deviceId,provider,thread}=destination;
 const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 const payload={id,deviceId,provider,thread,message};
 if(new TextEncoder().encode(JSON.stringify(payload)).length>2048){text('account-chat-state',al('Message exceeds the current Home request size. Shorten it.','Сообщение превышает текущий размер запроса Home. Сократите его.'));return;}
 const showStatus = value => {if(view===accountChatViewEpoch)text('account-chat-state',value);};
 function retireDraft(){
  if(accountChatDrafts.get(key)===raw)accountChatDrafts.delete(key);
  if(accountChatDraftRoute===key&&ac('message').value===raw)ac('message').value='';
 }
 accountChatBusy=true;accountChatControls();
 try{
  const x=await request('core/chats/send',payload);if(!accountChatCurrent(epoch))return;
  const job=x.job;
  if(!sameChatMessage({id,device:deviceId,provider,thread,message},job))throw new Error('Unconfirmed chat receipt');
  retireDraft();const saved=accountChatRemember(job);
  if(saved.state==='pending')scheduleChatRead(id,accountChatAutoReads,1000);
  showStatus(saved.state==='pending'?al('Accepted by Core. Awaiting response.','Принято CORE. Ожидается ответ.'):saved.state==='done'?'':al('Outcome not confirmed.','Результат не подтверждён.'));
 }catch(error){
  if(!accountChatCurrent(epoch))return;
  if(error.status===401||error.status===403){clearAccountChat();return;}
  if([400,413,429].includes(error.status)){showStatus(error.message);return;}
  retireDraft();
  const attempt={id,device:deviceId,provider,thread,message,created:Math.floor(Date.now()/1000),state:'unknown'};
  if(!accountChatRows.some(job=>job.id===id))accountChatRemember(attempt,true);
  showStatus(al('Submission not confirmed. Check this message in history.','Отправка не подтверждена. Проверьте это сообщение в истории.'));
  await accountChatHistory();
 }finally{if(accountChatCurrent(epoch)){accountChatBusy=false;accountChatControls();}}
}
ac('load').addEventListener('click',()=>accountChatLoad());
ac('device').addEventListener('change',async()=>{
 if(page!=='assistants'||!accountChatReady||accountChatBusy)return;
 const epoch=accountChatEpoch,view=accountChatViewEpoch,hash=location.hash;
 const current=()=>accountChatCurrent(epoch)&&view===accountChatViewEpoch&&hash===location.hash;
 accountChatBusy=true;
 try{await accountChatLoadThreads(current);}
 catch(error){
  if(accountChatCurrent(epoch)&&(error.status===401||error.status===403))clearAccountChat();
  else if(current())text('account-chat-state',error.message);
 }finally{if(accountChatCurrent(epoch)){accountChatBusy=false;accountChatControls();}}
});
ac('thread').addEventListener('change',accountChatControls);
ac('message').addEventListener('input',()=>{
 const key=accountChatDestination()?.key;
 if(key&&key===accountChatDraftRoute)accountChatDrafts.set(key,ac('message').value);
 accountChatControls();
});
ac('send').addEventListener('click',accountChatSend);


let workspaceConnectionView=null;
let creditsEpoch=0,creditsSnapshot=null,creditsBusy=false,creditsProblem='';
function creditAmount(raw){
 if(!Number.isSafeInteger(raw)||raw<0)return null;
 const n=BigInt(raw),fraction=String(n%10000n).padStart(4,'0').replace(/0+$/,'');
 return String(n/10000n)+(fraction?(lang==='ru'?',':'.')+fraction:'');
}
function paintCredits(){
 const v=creditsSnapshot?.identity===coreIdentity()?creditsSnapshot:null,remain=creditAmount(v?.remaining_microusd),allowance=creditAmount(v?.allowance_microusd);
 const available=remain!==null&&allowance!==null;
 const linked=Boolean(workspaceConnectionView?.session_ready),same=workspaceConnectionView?.connection?.same_account!==false;
 let status='';
 if(creditsBusy)status=al('Checking credits…','Проверяем кредиты…');
 else if(!workspaceConnectionView)status=al('Checking account connection…','Проверяем подключение аккаунта…');
 else if(!linked)status=al('Connect your LUCH account to check credits.','Подключите аккаунт LUCH, чтобы проверить кредиты.');
 else if(!same||creditsProblem==='account_mismatch')status=al('Balance unavailable. Home and Web Agent need the same LUCH account.','Баланс недоступен. В Home и веб-агенте нужен один аккаунт LUCH.');
 else if(creditsProblem==='personal_sign_in_required')status=al('Balance unavailable in Home. Check your account in Web Agent.','Баланс недоступен в Home. Проверьте аккаунт в веб-агенте.');
 else if(creditsProblem&&available)status=al('Could not refresh the balance.','Не удалось обновить баланс.');
 else if(!available)status=al('Balance unavailable in Home.','Баланс недоступен в Home.');
 const balance=available?al('LUCH Credits remaining: ','Осталось кредитов LUCH: ')+remain+' / '+allowance:'';
 const checked=available?al('Checked: ','Проверено: ')+new Date(v.checkedAt).toLocaleTimeString(lang==='ru'?'ru-RU':'en-GB'):'';
 const checkout=available&&v.checkout_status==='unavailable'?al('Paid top-ups are not available yet.','Платное пополнение пока недоступно.'):'';
 const msg=[balance,checked,checkout,status].filter(Boolean).join(' · ');
 const diagnostic=creditsBusy?'checking':creditsProblem||(!same?'account_mismatch':available?'available':linked?'unavailable':'unlinked');
 for(const el of document.querySelectorAll('[data-credit-balance]')){
  el.textContent=msg;
  el.dataset.creditStatus=diagnostic;
 }
 for(const el of document.querySelectorAll('[data-credit-refresh]')){el.textContent=al('Refresh credits','Обновить кредиты');el.disabled=creditsBusy||!state.authenticated||!linked||!same;}
 for(const el of document.querySelectorAll('[data-credit-agent]'))el.hidden=!linked||available;
}
function clearCredits(){creditsEpoch++;creditsSnapshot=null;creditsBusy=false;creditsProblem='';paintCredits()}
async function refreshCredits(){
 const identity=coreIdentity();
 if(!identity||!workspaceConnectionView?.session_ready||workspaceConnectionView.connection?.same_account===false||creditsBusy)return;
 const epoch=++creditsEpoch;creditsBusy=true;creditsProblem='';paintCredits();
 const current=()=>epoch===creditsEpoch&&coreIdentity()===identity&&workspaceConnectionView?.session_ready&&
  workspaceConnectionView.connection?.same_account!==false;
 const read=()=>fetch('/home/telegram/oauth/agent/personal/home-browser/credits',{method:'POST',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{'Content-Type':'application/json'},body:'{}'});
 let phase='network_error';
 try{
  let r=await read().catch(()=>null);
  if(!current())return;
  if(!r||[502,503,504].includes(r.status)){
   await new Promise(resolve=>setTimeout(resolve,350));
   if(!current())return;
   r=await read();
  }
  const v=await r.json().catch(()=>null);
  if(!current())return;
  if([401,403].includes(r.status)){
   creditsSnapshot=null;
   creditsProblem=['account_mismatch','personal_sign_in_required'].includes(v?.error)?v.error:'http_'+r.status;
  }else if(!r.ok)creditsProblem='http_'+r.status;
  else if(v?.ok!==true||v.microusd_per_credit!==10000||!Number.isSafeInteger(v.spent_microusd)||v.spent_microusd<0||
   creditAmount(v.allowance_microusd)===null||creditAmount(v.remaining_microusd)===null||
   v.remaining_microusd!==Math.max(0,v.allowance_microusd-v.spent_microusd)){
   creditsProblem='invalid_response';
  }else{
   phase='state_unavailable';
   const next=await request('state');if(!current())return;
   if(coreIdentity(next)!==identity){applyWorkspaceState(next);return;}
   creditsSnapshot={...v,identity,checkedAt:Date.now()};
  }
 }catch{if(current())creditsProblem=phase;}
 finally{if(current()){creditsBusy=false;paintCredits();}}
}
for(const el of document.querySelectorAll('[data-credit-refresh]'))el.addEventListener('click',refreshCredits);
window.addEventListener('pageshow',async event=>{
 const identity=coreIdentity();
 if(!event.persisted||!identity||!workspaceConnectionView?.session_ready)return;
 clearCredits();
 try{
  const active=await request('state');
  if(coreIdentity()!==identity)return;
  if(coreIdentity(active)!==identity)applyWorkspaceState(active);
  else void refreshCredits();
 }catch{
  if(coreIdentity()===identity){creditsProblem='state_unavailable';paintCredits();}
 }
});

function requestedService(params){
 const values=params.getAll('service');
 if(!values.length)return null;
 return values.length===1&&/^[a-z][a-z0-9_-]{0,63}$/.test(values[0])?values[0]:'!';
}
function openSetupServices(service=null,search=''){
 if(!state.authenticated)return;
 showPage('permissions');
 corePanel.resumeDirectory(undefined,service);
 if(service!==null)return;
 const query=document.querySelector('.integrations-dialog[open] .integration-controls input[type="search"]');
 if(query){
  if(search){query.value=search;query.dispatchEvent(new Event('input',{bubbles:true}));}
  query.focus();
 }
}
const serviceSearch=$('setup-service-search');
serviceSearch?.addEventListener('submit',event=>{
 event.preventDefault();
 openSetupServices(null,$('setup-service-query').value.trim());
});
if(!serviceSearch)$('setup-open-services')?.addEventListener('click',()=>openSetupServices());
for(const example of document.querySelectorAll('[data-service-id]')){
 example.addEventListener('click',()=>openSetupServices(example.dataset.serviceId));
}
$('setup-check-devices')?.addEventListener('click',()=>{
 const view=workspaceConnectionView;
 if(!state.authenticated||!view||coreBusy)return;
 if(!view.session_ready){if(view.configured)coreAction('link',{});return;}
 const read=$('home-core-read');
 if(!read.disabled)read.click();
});
function showSetupInventory(view){
 const check=$('setup-check-devices'), label=$('setup-inventory');
 if(!check||!label)return;
 const jobs=Array.isArray(view?.jobs)?view.jobs:[];
 const latest=jobs.reduce((last,job)=>!last||job.created>=last.created?job:last,null);
 const lastResult=jobs.filter(job=>job.state==='done'&&Array.isArray(job.result?.devices)&&Number.isFinite(job.result?.observed_at))
   .reduce((last,job)=>!last||job.result.observed_at>=last.observed_at?job.result:last,null);
 const pending=jobs.some(job=>job.state==='pending');
 check.disabled=!view||coreBusy||pending||(!view.session_ready&&!view.configured);
 check.textContent=view?.session_ready?al('Check my devices','Проверить мои устройства'):al('Connect my LUCH account','Подключить мой аккаунт LUCH');
 if(!view?.session_ready){
  label.textContent=view&&!view.configured?al('Device check is unavailable.','Проверка устройств сейчас недоступна.'):al('Connect your LUCH account to check its devices.','Подключите аккаунт LUCH, чтобы проверить его устройства.');
 }else if(pending){label.textContent=al('Checking your devices…','Проверяем ваши устройства…');}
 else if(latest&&['failed','unknown'].includes(latest.state)){
  label.textContent=al('Could not verify the latest device check.','Последнюю проверку устройств подтвердить не удалось.');
 }else if(lastResult){
  const devices=lastResult.devices;
  const online=devices.filter(d=>d.online===true).length;
  label.textContent=al('Devices at last check: ','Устройств при последней проверке: ')+devices.length+' · '+al('online: ','в сети: ')+online+' · '+formatDate(lastResult.observed_at);
 }else{label.textContent=al('Your devices have not been checked yet.','Устройства этого аккаунта ещё не проверяли.');}
}
function resumeSetupServices(){
 if(!state.authenticated)return;
 const url=new URL(location.href);
 let requested=url.searchParams.get('connections')==='services';
 let service=requested?requestedService(url.searchParams):null;
 try{
  const key='luch.home.open-services.v1';
  const saved=Number(sessionStorage.getItem(key));
  const serviceKey='luch.home.open-service-id.v1';
  const savedService=sessionStorage.getItem(serviceKey);
  sessionStorage.removeItem(key);sessionStorage.removeItem(serviceKey);
  if(!requested&&page==='permissions'&&saved>Date.now()&&saved<=Date.now()+900000){
   requested=true;
   service=savedService;
  }
 }catch{}
 if(!requested)return;
 url.searchParams.delete('connections');url.searchParams.delete('service');
 history.replaceState(null,'',url.pathname+url.search+url.hash);
 openSetupServices(service);
}

function paintWorkspaceConnection(){
 showSetupInventory(workspaceConnectionView);
 paintCredits();
 const v=workspaceConnectionView,c=v?.connection;
 const task=Boolean(v?.session_ready),configured=Boolean(v?.configured),stage=c?.settings_stage;
 const linked=stage==='LINKED',match=c?.same_account;
 const settingsState=corePanel.connectionState(),same=task&&linked&&match===true;
 const taskText=!v?al('Status unavailable','Состояние недоступно'):task?al('Connected','Подключён'):v.linked?al('Reconnect','Переподключить'):configured?al('Not connected','Не подключён'):al('Unavailable','Недоступен');
 const settingText=!v?al('Status unavailable','Состояние недоступно'):c?.settings_configured===false?al('Unavailable','Недоступно'):
   match===false?al('Different account','Другой аккаунт'):
   stage==='AUTHORIZED'?al('Confirm account','Подтвердите аккаунт'):
   linked?(settingsState.unavailable?al('Authorized · settings unavailable','Авторизован · настройки недоступны'):settingsState.loaded?al('Functions loaded','Функции загружены'):al('Account linked','Аккаунт связан')):al('Not connected','Не подключено');
 const explanation=!v?al('Connection status is being loaded or is temporarily unavailable.','Состояние подключения загружается или временно недоступно.'):
   match===false?al('Use the same LUCH account for both connections.','Используйте один аккаунт LUCH для обоих подключений.'):
   !task?al('Connect Core first to use your own AI and devices.','Сначала подключите CORE для работы со своими ИИ и устройствами.'):
   !linked?al('Finish connecting the same account. Your existing Core connection is kept.','Завершите подключение того же аккаунта. Подключение CORE сохраняется.'):
   same?(settingsState.unavailable?al('Both connections belong to one account; Core settings are not responding.','Оба подключения относятся к одному аккаунту, но CORE пока не выдаёт настройки.'):al('Both connections belong to the same LUCH account.','Оба подключения относятся к одному аккаунту LUCH.')):
   al('Account matching has not been confirmed.','Совпадение аккаунтов пока не подтверждено.');
 for(const root of document.querySelectorAll('[data-workspace-connection]')){
  const set=(key,value)=>{const n=root.querySelector('[data-connection-'+key+']');if(n)n.textContent=value};
  set('title',al('Your LUCH account','Ваш аккаунт LUCH'));
  set('task-label',al('CORE and connected AI','CORE и подключённые ИИ'));
  set('task',taskText);
  set('settings-label',al('Function settings','Управление функциями'));
  set('settings',settingText);
  set('summary',explanation);
  const a=root.querySelector('[data-connection-account]');a.hidden=!c?.account||match===false;a.textContent=c?.account||'';
  const next=root.querySelector('[data-connection-next]');
  next.textContent=match===false?al('Review linked account','Проверить привязанный аккаунт'):!task?al('Connect LUCH account','Подключить аккаунт LUCH'):!linked?al('Finish account connection','Завершить подключение аккаунта'):al('Manage functions','Управлять функциями');
  next.disabled=!v||coreBusy||(!task&&!configured)||(task&&c?.settings_configured===false);
  const ai=root.querySelector('[data-connection-ai]');ai.textContent=al('Open my AI','Открыть мои ИИ');ai.disabled=!task;
 }
 const status=$('overview-core-connection');if(status)status.textContent=task?al('Core connected','CORE подключён'):al('Not connected','Не подключён');
}
function setWorkspaceConnection(v){
 const previous=workspaceConnectionView;workspaceConnectionView=v;
 const changed=previous?.connection?.account!==v?.connection?.account||previous?.connection?.same_account!==v?.connection?.same_account;
 if(changed){
  clearCoreArtifact();
  showCoreJobs(false);
 }
 if(!v?.session_ready||changed||(creditsSnapshot&&coreIdentity()!==creditsSnapshot.identity))clearCredits();
 paintWorkspaceConnection();
 if(v?.session_ready&&(!previous?.session_ready||changed))void refreshCredits();
}
for(const root of document.querySelectorAll('[data-workspace-connection]')){
 root.querySelector('[data-connection-next]').addEventListener('click',async()=>{
  const v=workspaceConnectionView;
  if(!state.authenticated||!v||coreBusy)return;
  const c=v.connection;
  if(c?.same_account!==false&&(!v.session_ready||c?.settings_stage!=='LINKED')){
   await coreAction('link',{unified:true});return;
  }
  showPage('permissions');
  $('core-settings-panel').scrollIntoView({block:'start',behavior:'smooth'});
 });
 root.querySelector('[data-connection-ai]').addEventListener('click',()=>showPage('assistants'));
}
$('core-settings-panel').addEventListener('luch-connection-change',()=>{
 if(state.authenticated){paintWorkspaceConnection();refreshCore();}
});

function clearCore(){
 extensionConsent?.sync(null);
 recoveryTasks?.sync(null);
 setWorkspaceConnection(null);
 clearAccountChat();
 text('browser-core-status',al('Checking your account connection…','Проверяем подключение аккаунта…'));
 coreEpoch++;clearTimeout(coreTimer);coreBusy=false;coreRetry=null;
 coreAwaitingResult=false;corePollDelay=corePollInterval;
 $('home-core-link').hidden=true;$('home-core-read').hidden=true;$('home-core-revoke').hidden=true;
 $('home-core-catalog').hidden=true;$('home-core-tools').replaceChildren();$('home-core-history').replaceChildren();
 clearCoreArtifact();
 showCoreJobs(false);
 text('home-core-state',al('Not connected.','Не подключён.'));text('home-core-note','');
}
function coreIdentity(snapshot=state){return snapshot.authenticated?snapshot.username+':'+snapshot.csrf:null}
function coreArtifactAvailable(view){
 // Both existing file routes verify the current Core binding and discover tools on request.
 return Boolean(view.session_ready);
}
function renderCore(v){
 extensionConsent?.sync(v);
 recoveryTasks?.sync(v);
 const active=Boolean(v.session_ready), linked=Boolean(v.linked), configured=Boolean(v.configured);
 setWorkspaceConnection(v);
 syncAccountChat(v);
 text('browser-core-status',active?al('Core connected in this session. Browser access is separate.','Core подключён в этой сессии. Доступ к браузеру настраивается отдельно.'):linked?al('Reconnect your Core account to continue.','Чтобы продолжить, переподключите аккаунт Core.'):al('Core account is not connected.','Аккаунт Core не подключён.'));
 const catalog=v.catalog?.tools||[], jobs=v.jobs||[], processing=jobs.some(j=>j.state==='pending');
 const canRead=active;
 $('home-core-link').hidden=!configured||active;
 $('home-core-read').hidden=!canRead;
 $('home-core-revoke').hidden=!linked;
 $('home-core-link').disabled=coreBusy;$('home-core-read').disabled=coreBusy||processing;
 if(coreArtifactAvailable(v))showCoreArtifact(true);
 else clearCoreArtifact();
 showCoreJobs(active);
 if(page==='files'&&!linkedFileId()&&!filesRequested&&!coreJobsRefresh.hidden)void refreshCoreJobs();
 text('home-core-artifact-label',al('Task ID','ID задачи'));
 text('home-core-artifact-download',al('Download saved file','Скачать сохранённый файл'));
 text('home-core-link',linked?al('Reconnect my LUCH account','Переподключить мой аккаунт LUCH'):al('Connect my LUCH account','Подключить мой аккаунт LUCH'));
 text('home-core-read',al('Read my devices','Получить список моих устройств'));
 text('home-core-revoke',al('Disconnect from Home','Отключить от Home'));
 text('home-core-state',active?al('Account connected in this session.','Аккаунт подключён в этой сессии.'):linked?al('Account link saved; reconnect to use Core.','Связь с аккаунтом сохранена; подключитесь заново.'):configured?al('Connect your own LUCH account.','Подключите собственный аккаунт LUCH.'):al('Home OAuth client is not available yet.','OAuth-подключение Home пока недоступно.'));
 text('home-core-scope',al('Tools and function settings use separate grants to the same LUCH account. Manage function settings in Permissions.','Инструменты и настройки функций используют отдельные разрешения одного аккаунта LUCH. Настройки функций находятся в разделе «Разрешения».'));
 text('home-core-note',active?al('One explicit click reads your device inventory. The catalogue is a recorded observation, not permission to run every tool. Disconnect removes this Home session’s access and saved results. Model chat is separate.','Одно явное нажатие читает список ваших устройств. Каталог — наблюдение, а не разрешение на запуск всех инструментов. Отключение отзывает доступ Home и удаляет сохранённые результаты. Чат с моделью подключается отдельно.'):al('No owner credentials or shared ChatGPT session are used.','Учётные данные владельца платформы и общий чат ChatGPT не используются.'));
 $('home-core-catalog').hidden=!active||!v.catalog;
 const tools=$('home-core-tools');tools.replaceChildren();
 if(active&&v.catalog){
  text('home-core-count',catalog.filter(t=>t.available).length+'/'+catalog.length+' · '+al('available in observed catalogue','доступно в наблюдаемом каталоге')+' · '+formatDate(v.catalog.observed_at));
  for(const t of catalog){const li=document.createElement('li');li.textContent=t.name+' — '+(t.available?al('available','доступен'):al('not available','недоступен'));tools.append(li);}
 }
 const history=$('home-core-history');history.replaceChildren();
 for(const j of jobs){
  const row=document.createElement('div');row.className='agent-history-row';
  const p=document.createElement('p');p.textContent=formatDate(j.created)+' · '+al('Device inventory','Список устройств')+' · '+({pending:al('Running','Выполняется'),done:al('Completed','Выполнено'),unknown:al('Outcome not verified','Результат не подтверждён'),failed:al('Unavailable','Недоступно'),revoked:al('Access revoked','Доступ отозван')}[j.state]||j.state);
  row.append(p);
  if(j.result){
   const q=document.createElement('p');q.textContent=al('Recorded devices: ','Устройств в сохранённом результате: ')+j.result.count;row.append(q);
   const ul=document.createElement('ul');
   for(const device of j.result.devices){const li=document.createElement('li');li.textContent=device.name+' · '+(device.online?al('online','в сети'):al('offline','не в сети'));ul.append(li);}
   row.append(ul);
  }
  history.append(row);
 }
 return processing;
}
async function refreshCore(){
 const identity=coreIdentity();if(!identity){clearCore();return}
 const epoch=++coreEpoch;clearTimeout(coreTimer);
 const current=()=>epoch===coreEpoch&&coreIdentity()===identity;
 try{
  const v=await request('core');if(!current())return;
  if(coreArtifactForm.hidden&&(coreArtifactId.value||linkedFileId())&&coreArtifactAvailable(v)){
   // A login in another tab can replace the cookie while this form is suspended.
   const next=await request('state');if(!current())return;
   if(coreIdentity(next)!==identity){applyWorkspaceState(next);return;}
  }
  if(coreRetry&&v.jobs?.some(j=>j.id===coreRetry))coreRetry=null;
  coreAwaitingResult=renderCore(v);
  corePollDelay=corePollInterval;
  if(coreAwaitingResult)coreTimer=setTimeout(refreshCore,corePollInterval);
 }catch(e){
  if(!current())return;
  setWorkspaceConnection(null);
  $('home-core-read').disabled=true;
  text('browser-core-status',al('Connection could not be verified.','Не удалось проверить подключение.'));
  const interrupted=!e.status||e.status===408||e.status===429||e.status>=500;
  if(interrupted)showCoreArtifact(false);
  else clearCoreArtifact();
  showCoreJobs(false);
  if(coreAwaitingResult&&interrupted){
   text('home-core-state',al('Connection interrupted. Checking saved status again…','Связь прервалась. Повторно проверяем сохранённый статус…'));
   coreTimer=setTimeout(refreshCore,corePollDelay);
   corePollDelay=Math.min(corePollDelay*2,15000);
  }else{
   coreAwaitingResult=false;
   text('home-core-state',al('Unable to verify connection.','Не удалось проверить подключение.'));
  }
 }
}
function navigateHomeAuthorization(value){
  const u = new URL(value);
  const canonical = location.origin === 'https://luchone.com';
  const consent = canonical ? 'https://luchone.com/browser-bridge-v1/oauth/consent' : 'https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/oauth/authorize';
  const endpoint = u.origin + u.pathname;
  const rejected = canonical && ['https://luchone.com/home/api/core/callback','https://luchone.com/home/api/core-settings-callback'].includes(endpoint) && u.searchParams.has('error') && !u.searchParams.has('code');
  if (u.username || u.password || u.hash || (endpoint !== consent && !rejected)) throw new Error('Invalid authorization route');
  location.assign(u.href);
}
async function coreAction(action,body,returnToDirectory=false){
 if(coreBusy||!coreIdentity())return;
 if(action==='link')clearDirectoryIntent();
 const identity=coreIdentity();coreBusy=true;$('home-core-link').disabled=true;$('home-core-read').disabled=true;paintWorkspaceConnection();
 showCoreArtifact();
 try{
  const v=await request('core/'+action,body);
  if(coreIdentity()!==identity)return;
  if(action==='link'){
   if(v.already_linked===true){showPage('permissions');corePanel.enter();return;}
   if(returnToDirectory)await rememberDirectory(identity);
   if(coreIdentity()===identity)navigateHomeAuthorization(v.authorization_url);
   return;
  }
  if(action==='devices'){
   if(v.state)coreRetry=null;
   coreAwaitingResult=!v.state||v.state==='pending';
  }
  if(action==='revoke'){clearCore();}
 }catch(e){
  if(coreIdentity()!==identity)return;
  if(action==='link')clearDirectoryIntent();
  if(action==='devices'){
   // A lost submission response can still mean the request was accepted.
   coreAwaitingResult=!e.status||e.status===408||e.status>=500;
   if(!coreAwaitingResult)coreRetry=null;
  }
  showToast(e.message||tx('error'));
 }
 finally{if(coreIdentity()===identity){coreBusy=false;refreshCore();}}
}
$('home-core-link').addEventListener('click',()=>coreAction('link',{}));
$('home-core-read').addEventListener('click',()=>{
 if(coreBusy)return;
 const id=coreRetry||Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 coreRetry=id;coreAction('devices',{id,consent:true});
});
$('home-core-revoke').addEventListener('click',()=>coreAction('revoke',{}));
coreJobsRefresh.addEventListener('click',refreshCoreJobs);
filesRefresh.addEventListener('click',refreshCoreJobs);
coreArtifactId.addEventListener('input',()=>showCoreArtifact());
coreArtifactForm.addEventListener('submit',e=>{
 e.preventDefault();
 downloadCoreArtifact(coreArtifactId.value.trim().toLowerCase(),coreIdentity());
});

function render(){
 const signed=Boolean(state.authenticated);
 updateLocation();
 $('guest').hidden=signed;$('workspace').hidden=!signed;
 $('side-nav').hidden=!signed;$('user-chip').hidden=!signed;$('logout').hidden=!signed;
 document.body.classList.toggle('signed-in',signed);
 workspace.menu();
 corePanel.sync(signed,lang,signed?state.csrf:null);
 window.LUCHDirectBrowser?.sync(signed,lang,page,coreIdentity());
 if(!signed){
  if(new URLSearchParams(location.search).get('legacy')!=='1'){location.replace('/home/?lang='+lang);return}
  clearAgent();clearCore();
  $('guest').hidden=false;
  $('pre-auth-panel').hidden=true;$('auth-card').hidden=false;toggleAuth(true);
  $('activity-list').replaceChildren();$('saved-results').replaceChildren();
  ['user-chip','hello-name','current-origin','permission-title','permission-badge','stat-permission','mission-status','previous-origin','stat-checks'].forEach(id=>text(id,''));
  $('rotate-password').value='';
  failedAttempt=null;displayResult(null);lastResult=null;renderAttemptNotice();
  return;
 }
 const profileName=typeof state.display_name==='string'?state.display_name.trim():'';
 const knownName=profileName||(state.google_profile_linked?'':state.username);
 text('user-chip',knownName||(lang==='ru'?'Аккаунт Google':'Google account'));
 text('hello-greeting',knownName?tx('hello'):tx('hello').replace(/[,，]$/, ''));
 text('hello-name',knownName||'');
 const grant=state.grant;
 const choosing=Boolean(grant)&&selectingOtherSite;
 $('no-grant').hidden=Boolean(grant)&&!choosing;$('granted').hidden=!grant||choosing;
 $('replace-grant-note').hidden=!choosing;
 text('previous-origin',choosing?grant.origin:'');
 $('revoke-grant').hidden=!grant;
 text('current-origin',grant?.origin||'');
 text('permission-title',grant?.origin||(lang==='ru'?RU.noPermission:'No website selected.'));
 text('permission-badge',grant?tx('grantActive'):tx('notGranted'));
 text('stat-permission',grant?tx('grantActive'):tx('notGranted'));
 text('mission-status',grant?grant.origin:tx('notGranted'));
 text('stat-checks',(state.checks||[]).length);
 renderActivity();renderSavedResults();
 const activeOrigin=grant?.origin;
 const ownChecks=state.checks||[];
 const matchingResult=activeOrigin&&!choosing?ownChecks.find(c=>c.origin===activeOrigin)?.result:null;
 displayResult(matchingResult||null);renderAttemptNotice();
 showPage(page,false);
 if(page==='assistants')refreshAgent();
 refreshCore();
}
function applyWorkspaceState(next){
 if(!next.authenticated||coreIdentity()!==coreIdentity(next)){workspace.clear();clearAgent();clearCore();lastResult=null;selectingOtherSite=false;failedAttempt=null;}
 state=next;render();
 if(next.authenticated){
  resumeDirectory();resumeSetupServices();
  const u=new URL(location.href),outcome=u.searchParams.get('settings');
  if(['cancelled','failed','unavailable'].includes(outcome)){
   u.searchParams.delete('settings');history.replaceState(null,'',u.pathname+u.search+u.hash);
   showToast(outcome==='cancelled'?al('Function settings were not connected. Your existing account is unchanged.','Настройки функций не подключены. Действующий аккаунт сохранён.'):al('Could not complete the account connection. Try again when ready.','Не удалось завершить подключение аккаунта. Повторите при необходимости.'));
  }
 }else clearDirectoryIntent();
}
async function refresh(){
 try{applyWorkspaceState(await request('state'));}
 catch(e){showToast(tx('cannotConnect'))}
}
function revealAuth(preferLogin=false){
 $('pre-auth-panel').hidden=true;
 $('auth-card').hidden=false;
 toggleAuth(preferLogin);
 $('auth-card').scrollIntoView({behavior:'smooth',block:'start'});
}
function prepareGuestWebsite(e){
 e.preventDefault();
 const raw=$('guest-website-url').value.trim();
 let value='',valid=false;
 try{
  const u=new URL(raw.includes('://')?raw:'https://'+raw);
  valid=u.protocol==='https:' && Boolean(u.hostname) && u.hostname.includes('.') && !u.username && !u.password &&
    (u.pathname==='/' || u.pathname==='') && !u.search && !u.hash && !u.port;
  value='https://'+u.hostname.toLowerCase().replace(/\.$/,'');
 }catch{}
 if(!valid){
  text('guest-intent-feedback',lang==='ru'?'Укажите публичный HTTPS-домен без пути, порта и параметров.':'Enter a public HTTPS website address without a path, port or query.');
  return;
 }
 pendingGuestSite=value;
 $('website-url').value=value;
 text('guest-intent-feedback','');
 if(state.authenticated){pendingGuestSite='';showPage('check');return}
 revealAuth(false);
 const target=$('register-username');
 target.focus({preventScroll:true});
}
function toggleAuth(login){
 $('register-pane').hidden=login;$('login-pane').hidden=!login;$('recovery-pane').hidden=true;
 text('auth-feedback','');
}
function toggleRecovery(){
 $('register-pane').hidden=true;$('login-pane').hidden=true;$('recovery-pane').hidden=false;
 text('auth-feedback','');
}
let shownRecoveryCode='';
function presentRecoveryCode(code){
 shownRecoveryCode=code;
 text('recovery-code-display',code);
 $('recovery-saved').checked=false;
 $('close-recovery').disabled=true;
 $('recovery-dialog').showModal();
 $('recovery-saved').focus();
}

async function authenticate(mode,e){
 e.preventDefault();if(busy)return;
 const f=e.currentTarget;
 const uname=f.elements.username.value.trim();
 const pwd=f.elements.password.value;
 text('auth-feedback','');setBusy(true);
 try{
  const body=mode==='register'?{username:uname,password:pwd,accepted_terms:$('terms-agreement').checked}:{username:uname,password:pwd};
  const v=await request(mode,body,false);
  f.elements.password.value='';
  await refresh();
  if(v.authenticated){
   if(pendingGuestSite){
    $('website-url').value=pendingGuestSite;
    selectingOtherSite=Boolean(state.grant&&state.grant.origin!==pendingGuestSite);
    pendingGuestSite='';
    render();showPage('check');
   }
   showToast(mode==='register'?tx('signupOK'):tx('signedIn'));
   if(mode==='register'&&v.recovery_code)presentRecoveryCode(v.recovery_code);
  }
 }catch(e){reportError('auth-feedback',e)}
 finally{setBusy(false)}
}
async function consent(e){
 e.preventDefault();if(busy)return;
 const addr=$('website-url').value.trim();
 if(!$('consent-box').checked){text('check-feedback',tx('grantRequired'));return}
 text('check-feedback','');setBusy(true);
 try{
  await request('consent',{origin:addr});$('consent-box').checked=false;
  selectingOtherSite=false;lastResult=null;failedAttempt=null;
  await refresh();showPage('check');showToast(tx('permissionGranted'));
 }catch(e){reportError('check-feedback',e)}
 finally{setBusy(false)}
}
async function runCheck(){
 if(busy)return;
 const attemptedOrigin=state.grant?.origin;
 text('check-feedback',tx('busy'));setBusy(true);
 try{
  const response=await request('check',{});
  lastResult=response.result;failedAttempt=null;
  await refresh();showPage('check');showToast(tx('checked'));text('check-feedback','');
  if(!$('site-result').hidden){
   const result=$('result-diagnosis');
   result.scrollIntoView({behavior:'instant',block:'start'});
   result.focus({preventScroll:true});
  }
 }catch(e){
  failedAttempt={origin:attemptedOrigin,status:e?.status||null};
  reportError('check-feedback',e);
  renderAttemptNotice();
  if(!$('check-attempt-notice').hidden){
   $('check-attempt-notice').scrollIntoView({behavior:'instant',block:'start'});
   $('check-attempt-notice').focus({preventScroll:true});
  }
 }
 finally{setBusy(false)}
}
async function revoke(){
 if(busy||!state.grant)return;
 if(!window.confirm(tx('confirmRevoke')))return;
 text('permission-feedback','');setBusy(true);
 try{
  await request('revoke',{});
  await refresh();showPage('permissions');showToast(tx('permissionRevoked'));
 }catch(e){reportError('permission-feedback',e)}
 finally{setBusy(false)}
}
async function logout(){
 if(busy)return;setBusy(true);
 try{await request('logout',{});state={authenticated:false};workspace.clear();recoveryTasks?.sync(null);page='overview';lastResult=null;pendingGuestSite='';selectingOtherSite=false;$('guest-website-url').value='';$('website-url').value='';$('consent-box').checked=false;render();showToast(tx('signedOut'))}
 catch(e){showToast(tx('error'))}
 finally{setBusy(false)}
}
async function deleteAccount(){
 if(busy||!state.authenticated)return;
 const warning=lang==='ru'?'Удалить аккаунт и все данные без возможности восстановления?':'Permanently delete your account and all its data?';
 if(!window.confirm(warning))return;
 const answer=window.prompt(lang==='ru'?'Для удаления введите имя пользователя:':'Type your username to confirm deletion:');
 if(answer!==state.username)return;
 setBusy(true);
 try{
  await request('delete-account',{username:state.username});
  state={authenticated:false};lastResult=null;page='overview';pendingGuestSite='';selectingOtherSite=false;$('guest-website-url').value='';$('website-url').value='';$('consent-box').checked=false;render();
  showToast(lang==='ru'?'Аккаунт и данные удалены.':'Account and data deleted.');
 }catch(e){reportError('permission-feedback',e)}
 finally{setBusy(false)}
}
async function recoverPassword(e){
 e.preventDefault();if(busy)return;
 const f=e.currentTarget;setBusy(true);text('auth-feedback','');
 try{
  await request('recovery/reset',{username:f.elements.username.value.trim(),
    recovery_code:f.elements.recovery_code.value.trim(),password:f.elements.password.value},false);
  f.reset();toggleAuth(true);showToast(tx('resetDone'));
 }catch(e){reportError('auth-feedback',e)}
 finally{setBusy(false)}
}
async function rotateRecovery(){
 if(busy)return;
 const password=$('rotate-password').value;
 if(!password){text('permission-feedback',tx('errorAuth'));return}
 setBusy(true);text('permission-feedback','');
 try{
  const result=await request('recovery/rotate',{password});
  $('rotate-password').value='';
  presentRecoveryCode(result.recovery_code);
 }catch(e){reportError('permission-feedback',e)}
 finally{setBusy(false)}
}
$('guest-website-intent').addEventListener('submit',prepareGuestWebsite);
document.querySelectorAll('[data-language]').forEach(x=>x.addEventListener('click',switchLanguage));
document.querySelectorAll('[data-go]:not(#workspace-new)').forEach(control=>control.addEventListener('click',()=>{
 const insideDrawer=document.body.classList.contains('workspace-drawer-open') && control.closest('#workspace-sidebar');
 workspace.closeDrawer();
 showPage(control.dataset.go);
 if(insideDrawer){const heading=document.querySelector('[data-page]:not([hidden]) h1');heading?.setAttribute('tabindex','-1');heading?.focus();}
}));
$('show-login').addEventListener('click',()=>toggleAuth(true));
$('show-register').addEventListener('click',()=>toggleAuth(false));
$('show-recovery').addEventListener('click',toggleRecovery);
$('recovery-back').addEventListener('click',()=>toggleAuth(true));
$('recovery-form').addEventListener('submit',recoverPassword);
$('rotate-recovery').addEventListener('click',rotateRecovery);
document.querySelectorAll('[data-create-shortcut]').forEach(b=>b.addEventListener('click',()=>{revealAuth(false);$('register-username').focus({preventScroll:true})}));
document.querySelectorAll('[data-login-shortcut]').forEach(b=>b.addEventListener('click',()=>{
 revealAuth(true);$('login-username').focus({preventScroll:true})
}));
document.querySelectorAll('[data-toggle-password]').forEach(b=>b.addEventListener('click',()=>{
 const f=$(b.dataset.togglePassword);f.type=f.type==='password'?'text':'password';
 b.textContent=f.type==='password'?(lang==='ru'?RU.showPassword:'Show password'):(lang==='ru'?RU.hidePassword:'Hide password')
}));
$('copy-recovery').addEventListener('click',async()=>{
 try{await navigator.clipboard.writeText(shownRecoveryCode);showToast(tx('copyDone'))}
 catch{showToast(lang==='ru'?'Скопируйте код вручную.':'Select and copy the code manually.')}
});
$('recovery-dialog').addEventListener('cancel',e=>e.preventDefault());
$('recovery-saved').addEventListener('change',e=>$('close-recovery').disabled=!e.target.checked);
$('close-recovery').addEventListener('click',()=>{
 if(!$('recovery-saved').checked){showToast(tx('recoveryNotSaved'));return}
 $('recovery-dialog').close();shownRecoveryCode='';text('recovery-code-display','');
});
$('register-form').addEventListener('submit',e=>authenticate('register',e));
$('login-form').addEventListener('submit',e=>authenticate('login',e));
$('grant-form').addEventListener('submit',consent);
$('choose-other-site').addEventListener('click',()=>{
 if(!state.authenticated||busy)return;
 selectingOtherSite=true;$('website-url').value='';$('consent-box').checked=false;render();$('website-url').focus();
});
$('keep-grant').addEventListener('click',()=>{
 selectingOtherSite=false;$('consent-box').checked=false;render();
});
$('copy-diagnosis').addEventListener('click',async()=>{
 const field=$('diagnosis-report');
 if(!state.authenticated||!field.value)return;
 try{await navigator.clipboard.writeText(field.value);text('copy-diagnosis-status',lang==='ru'?'Отчёт скопирован.':'Report copied.')}
 catch{field.focus();field.select();text('copy-diagnosis-status',lang==='ru'?'Выделите и скопируйте отчёт вручную.':'Select and copy the report manually.')}
});
$('run-check').addEventListener('click',runCheck);
$('revoke-grant').addEventListener('click',revoke);
$('delete-account').addEventListener('click',deleteAccount);
$('logout').addEventListener('click',logout);
document.querySelectorAll('[data-google-signin]').forEach(button=>button.addEventListener('click',async()=>{
 if(button.disabled)return;
 button.disabled=true;
 try{
  const result=await request('login/google',{accepted_terms:true,lang});
  navigateHomeAuthorization(result.authorization_url);
 }catch(e){
  const n=$('home-login-status');n.hidden=false;n.textContent=lang==='ru'?'Не удалось открыть вход через Google. Попробуйте ещё раз.':'Could not open Google sign-in. Try again.';
  if(state.authenticated)showToast(n.textContent);
  button.disabled=false;
 }
}));
translate();
function readWorkspaceHash(){
 const hash=location.hash.slice(1);
 const id=hash.startsWith('task=') ? hash.slice(5) : '';
 const chat=hash.startsWith('chat=') ? hash.slice(5) : '';
 const next=taskIdPattern.test(id) ? 'task' : chatIdPattern.test(chat) ? 'conversation' : hash.startsWith('files=') ? 'files' : hash || 'overview';
 if(!['overview','browser','check','permissions','activity','assistants','files'].includes(next) && !taskIdPattern.test(id) && !chatIdPattern.test(chat))return;
 workspace.readHash(id,chat);
 if(!state.authenticated){page=next;return;}
 showPage(next,false);
 recoveryTasks?.repaint();
}
if(extensionConsent?.hasRequest())page='assistants';
else readWorkspaceHash();
window.addEventListener('hashchange',readWorkspaceHash);
window.addEventListener('focus',async()=>{
 const identity=coreIdentity();
 if(!identity)return;
 try {
  const active=await request('state');
  if(coreIdentity()!==identity)return;
  if(coreIdentity(active)!==identity)applyWorkspaceState(active);
  else if(accountChatReady&&(workspace.showingChats()||workspace.selectedChat()))void accountChatHistory();
 } catch {}
});
refresh();
})();
