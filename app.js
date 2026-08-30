let token = localStorage.getItem('kinnu_token');
let activeConversation = null;
let deferredInstall = null;
const $ = id => document.getElementById(id);

function authHeaders(){ return token ? {Authorization:`Bearer ${token}`} : {}; }
async function api(path, opts={}){
  const headers={...(opts.headers||{}),...authHeaders()};
  const res=await fetch(path,{...opts,headers});
  if(res.status===401){token=null;localStorage.removeItem('kinnu_token');showAuth();throw new Error('Session expired. Please log in again.');}
  if(!res.ok){let d={};try{d=await res.json()}catch{};throw new Error(d.detail||'Request failed');}
  const ct=res.headers.get('content-type')||'';
  return ct.includes('application/json') ? res.json() : res.blob();
}
function showApp(){ $('auth').classList.add('hidden'); $('app').classList.remove('hidden'); loadMe(); loadConversations(); addWelcome(); refreshStatus(); }
function showAuth(){ $('app').classList.add('hidden'); $('auth').classList.remove('hidden'); }
function addWelcome(){ if($('messages').children.length===0) addMessage('assistant','Hello. I’m Kinnu. I can chat, remember selected information, research the web, analyze files/images, and use voice features.'); }
function addMessage(role,text,sources=[]){
  const wrap=document.createElement('div');wrap.className=`msg ${role}`;
  wrap.innerHTML=`<div class="role">${role==='user'?'You':'Kinnu'}</div><div class="bubble"></div>`;
  wrap.querySelector('.bubble').textContent=text;
  if(sources.length){const s=document.createElement('div');s.className='sources';s.innerHTML='Sources: '+sources.map(x=>{const a=document.createElement('a');a.href=x.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=x.title;return a.outerHTML}).join(' · ');wrap.appendChild(s)}
  $('messages').appendChild(wrap);$('messages').scrollTop=$('messages').scrollHeight;
}
function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
async function loadMe(){try{const m=await api('/api/me');$('welcome').textContent=`Hi, ${m.username}`; const s=await api('/api/settings'); $('webToggle').checked=!!s.web_enabled;}catch{}}
async function loadConversations(){try{const rows=await api('/api/conversations');const box=$('conversationList');box.innerHTML='';rows.forEach(r=>{const d=document.createElement('div');d.className='conversation-item';d.textContent=r.title;d.onclick=()=>openConversation(r.id);box.appendChild(d)})}catch(e){console.warn(e)}}
async function openConversation(id){const c=await api(`/api/conversations/${id}`);activeConversation=id;$('messages').innerHTML='';c.messages.forEach(m=>addMessage(m.role,m.content));}
async function refreshStatus(){try{const s=await api('/api/status');$('statusBar').textContent=`AI: ${s.ollama?'ready':'not connected'} · Vision: ${s.vision?'ready':'not connected'} · Web: ${s.web_search?'on':'off'} · Onion proxy: ${s.onion_proxy?'configured':'not configured'}`;}catch{}}

$('loginBtn').onclick=async()=>{try{const f=new URLSearchParams();f.set('username',$('username').value);f.set('password',$('password').value);const r=await api('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:f});token=r.access_token;localStorage.setItem('kinnu_token',token);showApp();}catch(e){$('authMsg').textContent=e.message;}};
$('signupBtn').onclick=async()=>{try{const r=await api('/api/auth/signup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:$('username').value,password:$('password').value})});token=r.access_token;localStorage.setItem('kinnu_token',token);showApp();}catch(e){$('authMsg').textContent=e.message;}};
$('logoutBtn').onclick=()=>{token=null;localStorage.removeItem('kinnu_token');showAuth();};
$('newChat').onclick=()=>{activeConversation=null;$('messages').innerHTML='';addWelcome();};
$('chatForm').onsubmit=async e=>{e.preventDefault();const text=$('message').value.trim();if(!text)return;$('message').value='';addMessage('user',text);$('sendBtn').disabled=true;try{const r=await api('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({conversation_id:activeConversation,message:text,web_search:$('webToggle').checked})});activeConversation=r.conversation_id;addMessage('assistant',r.answer,r.sources||[]);loadConversations();}catch(err){addMessage('assistant',`Error: ${err.message}`)}finally{$('sendBtn').disabled=false;$('message').focus();}};

$('memoryBtn').onclick=async()=>{$('memoryModal').classList.remove('hidden');await loadMemory();};
$('closeMemory').onclick=()=>$('memoryModal').classList.add('hidden');
$('saveMemory').onclick=async()=>{const c=$('memoryInput').value.trim();if(!c)return;await api('/api/memory',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content:c})});$('memoryInput').value='';loadMemory();};
async function loadMemory(){const rows=await api('/api/memory');const box=$('memoryList');box.innerHTML='';rows.forEach(m=>{const d=document.createElement('div');d.className='memory-item';d.innerHTML=`<span>${escapeHtml(m.content)} <small>(${escapeHtml(m.category)})</small></span>`;const b=document.createElement('button');b.textContent='Delete';b.onclick=async()=>{await api(`/api/memory/${m.id}`,{method:'DELETE'});loadMemory()};d.appendChild(b);box.appendChild(d);});}

$('toolsBtn').onclick=()=>$('toolsModal').classList.remove('hidden');
$('closeTools').onclick=()=>$('toolsModal').classList.add('hidden');
$('attachBtn').onclick=()=>$('fileInput').click();
$('uploadDoc').onclick=()=>chooseFile(false); $('uploadImage').onclick=()=>chooseFile(true);
function chooseFile(imageOnly){const input=$('fileInput');input.accept=imageOnly?'.png,.jpg,.jpeg,.webp':'*/*';input.onchange=()=>handleFile(input.files[0],imageOnly);input.click();}
$('fileInput').onchange=()=>handleFile($('fileInput').files[0],false);
async function handleFile(file,imageOnly){if(!file)return; $('toolOutput').textContent=`Uploading ${file.name}…`; try{if(imageOnly || /^image\//.test(file.type)){const fd=new FormData();fd.append('file',file);const r=await fetch('/api/images/analyze?prompt='+encodeURIComponent('Analyze this image carefully. Explain visible text, objects, layout, important details, uncertainty, and anything useful.'),{method:'POST',headers:authHeaders(),body:fd});if(!r.ok)throw new Error((await r.json()).detail||'Image analysis failed');const j=await r.json();$('toolOutput').textContent=j.analysis;addMessage('assistant',j.analysis);}else{const fd=new FormData();fd.append('file',file);const r=await fetch('/api/files',{method:'POST',headers:authHeaders(),body:fd});if(!r.ok)throw new Error((await r.json()).detail||'Upload failed');const j=await r.json();$('toolOutput').textContent=`Uploaded ${j.filename}. Extracted ${j.extracted_chars} characters. Analyzing…`; const a=await api(`/api/files/${j.id}/analyze`,{method:'POST'}); $('toolOutput').textContent=a.analysis; addMessage('assistant',a.analysis);}}catch(e){$('toolOutput').textContent=e.message;}}

$('readUrl').onclick=async()=>{const url=prompt('Website URL:');if(!url)return;await readUrl(url,false);};
$('readOnion').onclick=async()=>{const url=prompt('Authorized .onion URL:');if(!url)return;await readUrl(url,true);};
async function readUrl(url,onion){$('toolOutput').textContent='Reading…';try{const j=await api('/api/url/read',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({url,onion})});$('toolOutput').textContent=`${j.title}\n\n${j.text}`;}catch(e){$('toolOutput').textContent=e.message;}}
$('refreshKnowledge').onclick=async()=>{$('toolOutput').textContent='Refreshing knowledge sources…';try{$('toolOutput').textContent=JSON.stringify(await api('/api/knowledge/refresh'),null,2);}catch(e){$('toolOutput').textContent=e.message;}};
$('showKnowledge').onclick=async()=>{try{$('toolOutput').textContent=JSON.stringify(await api('/api/knowledge/items'),null,2);}catch(e){$('toolOutput').textContent=e.message;}};

$('settingsBtn').onclick=async()=>{$('settingsModal').classList.remove('hidden');try{const s=await api('/api/settings');$('setWeb').checked=s.web_enabled;$('setRefresh').checked=s.auto_refresh;$('setVoice').checked=s.voice_enabled;$('setMemory').checked=s.memory_enabled;}catch(e){$('settingsMsg').textContent=e.message;}};
$('closeSettings').onclick=()=>$('settingsModal').classList.add('hidden');
$('saveSettings').onclick=async()=>{try{const r=await api('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({web_enabled:$('setWeb').checked,auto_refresh:$('setRefresh').checked,voice_enabled:$('setVoice').checked,memory_enabled:$('setMemory').checked})});$('webToggle').checked=r.web_enabled;$('settingsMsg').textContent='Saved.';}catch(e){$('settingsMsg').textContent=e.message;}};

let recognition=null;
if('SpeechRecognition' in window || 'webkitSpeechRecognition' in window){const C=window.SpeechRecognition||window.webkitSpeechRecognition;recognition=new C();recognition.lang='en-IN';recognition.interimResults=false;recognition.continuous=false;recognition.onstart=()=>{$('micBtn').textContent='⏹';};recognition.onend=()=>{$('micBtn').textContent='🎙';};recognition.onresult=e=>{$('message').value+=( $('message').value?' ':'')+e.results[0][0].transcript;$('message').focus();};recognition.onerror=e=>console.warn(e);}
$('micBtn').onclick=()=>{if(!recognition){alert('Voice recognition is not supported by this browser. Try Chrome or Edge.');return;}try{recognition.start();}catch{try{recognition.stop();}catch{}}};
$('message').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('chatForm').requestSubmit();}});

function prepareInstall(){if(deferredInstall){$('installBtn').classList.remove('hidden');$('installTop').classList.remove('hidden');}}
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();deferredInstall=e;prepareInstall();});
async function installKinnu(){if(!deferredInstall)return;deferredInstall.prompt();await deferredInstall.userChoice;deferredInstall=null;$('installBtn').classList.add('hidden');$('installTop').classList.add('hidden');}
$('installBtn').onclick=installKinnu;$('installTop').onclick=installKinnu;
if('serviceWorker' in navigator) window.addEventListener('load',()=>navigator.serviceWorker.register('/sw.js').catch(console.warn));
if(token) showApp();
