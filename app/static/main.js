'use strict';
let token=sessionStorage.getItem('bio_session')||'';
let currentArtist=null,artistOffset=0,artistQuery='',photos=[],photoIndex=0;
const $=id=>document.getElementById(id);
const fmtBytes=n=>Number(n||0)>1e9?(n/1e9).toFixed(2)+' GB':(Number(n||0)/1e6).toFixed(1)+' MB';
async function api(path,opt={}){
  const headers={'Content-Type':'application/json',...opt.headers};
  if(token)headers.Authorization='Bearer '+token;
  const response=await fetch(path,{...opt,headers});
  let data=await response.json().catch(()=>({error:'Invalid server response'}));
  if(response.status===401 && path!=='/api/login'){sessionStorage.removeItem('bio_session');token='';showLogin();throw Error('Session expired. Sign in again.');}
  if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:(data.error||'Request failed'));
  return data;
}
function showLogin(){$('login').classList.remove('hidden');$('app').classList.add('hidden');}
function showApp(){$('login').classList.add('hidden');$('app').classList.remove('hidden');navigate('overview');refresh();}
$('loginForm').onsubmit=async e=>{e.preventDefault();$('loginError').className='error';$('loginError').textContent='';try{const data=await api('/api/login',{method:'POST',body:JSON.stringify({password:$('password').value})});token=data.token;sessionStorage.setItem('bio_session',token);$('password').value='';showApp();}catch(err){$('loginError').textContent=err.message;}};
$('logout').onclick=async()=>{try{await api('/api/logout',{method:'POST'});}catch{}token='';sessionStorage.removeItem('bio_session');showLogin();};
const subtitles={overview:'Live collection, image storage and provider status',artists:'Search, verify and review artist galleries',settings:'Host detection, crawling schedule and storage',api:'Read-only API integration credentials'};
function navigate(tab){for(const node of document.querySelectorAll('.panel'))node.classList.toggle('hidden',node.id!==tab);for(const b of document.querySelectorAll('.nav'))b.classList.toggle('active',b.dataset.tab===tab);$('pageTitle').textContent={overview:'Overview',artists:'Artists',settings:'Connections & Settings',api:'API Access'}[tab];$('pageSubtitle').textContent=subtitles[tab];if(tab==='artists')loadArtists();if(tab==='api')loadConnection();}
for(const btn of document.querySelectorAll('.nav'))btn.onclick=()=>navigate(btn.dataset.tab);
async function refresh(){try{
 const s=await api('/api/admin/status');$('statArtists').textContent=s.artist_count.toLocaleString();$('statImages').textContent=s.images.n.toLocaleString();$('statStorage').textContent=fmtBytes(s.images.bytes);$('statQueued').textContent=String(s.jobs.queued||0);$('waspTarget').textContent=s.detected_origin||'Auto: local Docker host port 8080';$('serviceBadge').textContent=s.detected_origin?'WASP connected · '+(s.detected_version||''):'Waiting for WASP';$('syncError').textContent=s.last_wasp_error||s.collection_error||'';$('syncDetails').textContent='Last WASP scan: '+(Number(s.last_wasp_sync)>0?new Date(Number(s.last_wasp_sync)*1000).toLocaleString():'Not yet scanned')+' · revision: '+(s.catalogue_revision||'none');$('serverUrl').value=s.source_url||'';$('autoCollect').checked=s.auto_collect;$('maxImages').value=s.max_images;
 const j=await api('/api/admin/jobs');$('recentJobs').replaceChildren();if(!j.items.length)$('recentJobs').textContent='No jobs yet.';for(const job of j.items.slice(0,12)){const el=document.createElement('div');el.className='job';const left=document.createElement('span');left.textContent=job.name;const right=document.createElement('small');right.textContent=job.status+(job.error?' · '+job.error:'');el.append(left,right);$('recentJobs').append(el);}
}catch(e){$('syncError').textContent=e.message;}}
$('syncNow').onclick=async()=>{try{await api('/api/admin/sync',{method:'POST'});$('syncDetails').textContent='Scan requested. Results will appear shortly.';}catch(e){$('syncError').textContent=e.message;}};
$('saveSettings').onclick=async()=>{try{await api('/api/admin/config',{method:'PUT',body:JSON.stringify({server_url:$('serverUrl').value.trim(),auto_collect:$('autoCollect').checked,max_images:Number($('maxImages').value)})});$('settingsMessage').textContent='Saved. WASP discovery queued.';setTimeout(refresh,1300);}catch(e){$('settingsMessage').textContent=e.message;}};
$('changePasswordForm').onsubmit=async e=>{
 e.preventDefault();
 const oldPassword=$('currentAdminPassword').value;
 const newPassword=$('newAdminPassword').value;
 const confirmation=$('confirmAdminPassword').value;
 const message=$('passwordMessage');
 const button=$('changePasswordButton');
 message.className='small error';
 message.textContent='';
 if(newPassword.length<12){message.textContent='Use at least 12 characters.';return;}
 if(newPassword!==confirmation){message.textContent='The new passwords do not match.';return;}
 if(newPassword===oldPassword){message.textContent='Choose a different password.';return;}
 button.disabled=true;
 try{
  await api('/api/admin/password',{method:'PUT',body:JSON.stringify({old_password:oldPassword,new_password:newPassword})});
  $('changePasswordForm').reset();
  token='';
  sessionStorage.removeItem('bio_session');
  showLogin();
  $('loginError').className='notice';
  $('loginError').textContent='Password changed successfully. Sign in using your new password.';
  $('password').focus();
 }catch(err){message.textContent=err.message;}
 finally{button.disabled=false;}
};
async function loadArtists(){try{const resp=await api('/api/v1/artists?'+new URLSearchParams({query:artistQuery,offset:artistOffset,limit:50}));$('artistList').replaceChildren();for(const artist of resp.items){const btn=document.createElement('button');btn.className='artist-row'+(currentArtist?.id===artist.id?' selected':'');const name=document.createElement('span');name.textContent=artist.name;const info=document.createElement('small');info.textContent=artist.wasp_songs+' songs';btn.append(name,info);btn.onclick=()=>selectArtist(artist.id);$('artistList').append(btn);}$('artistPageLabel').textContent=`Showing ${artistOffset+1}–${artistOffset+resp.items.length}`;$('nextArtist').disabled=resp.items.length<50;$('prevArtist').disabled=artistOffset===0;}catch(e){$('artistList').textContent=e.message;}}
let timer=null;$('artistQuery').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{artistOffset=0;artistQuery=$('artistQuery').value.trim();loadArtists();},250);});$('nextArtist').onclick=()=>{artistOffset+=50;loadArtists();};$('prevArtist').onclick=()=>{artistOffset=Math.max(0,artistOffset-50);loadArtists();};
async function selectArtist(id){try{currentArtist=await api('/api/v1/artists/'+encodeURIComponent(id));$('artistEditor').classList.remove('hidden');$('editTitle').textContent=currentArtist.name;$('editSub').textContent=currentArtist.wasp_songs+' WASP songs · '+currentArtist.identity_status+' match';$('sourceName').value=currentArtist.source_name;$('sourceUrl').value=currentArtist.identity_status==='pinned'?currentArtist.source_url:'';$('bio').value=currentArtist.bio;$('bioSource').value=currentArtist.bio_source;$('identityMessage').textContent='';await loadGallery();$('artistEditor').scrollIntoView({behavior:'smooth',block:'start'});}catch(e){alert(e.message);}}
async function loadGallery(){const response=await api('/api/v1/artists/'+encodeURIComponent(currentArtist.id)+'/gallery');photos=response.items;$('galleryPreview').replaceChildren();if(!photos.length){$('galleryPreview').textContent='No saved photos for this identity yet. Collection may be queued, blocked or still running.';return;}for(let i=0;i<photos.length;i++){const img=document.createElement('img');img.src=photos[i].url;img.loading='lazy';img.alt='Artist gallery image '+(i+1);const btn=document.createElement('button');btn.className='thumb';btn.append(img);btn.onclick=()=>viewPhoto(i);$('galleryPreview').append(btn);}}
$('saveIdentity').onclick=async()=>{if(!currentArtist)return;try{const response=await api('/api/admin/artists/'+currentArtist.id+'/identity',{method:'PUT',body:JSON.stringify({source_name:$('sourceName').value,source_url:$('sourceUrl').value,bio:$('bio').value,bio_source:$('bioSource').value})});$('identityMessage').textContent='Saved, collection queued.';await selectArtist(currentArtist.id);}catch(e){$('identityMessage').textContent=e.message;}};
$('collectArtist').onclick=async()=>{if(!currentArtist)return;try{await api('/api/admin/artists/'+currentArtist.id+'/collect',{method:'POST'});$('identityMessage').textContent='Collection queued. Images will appear once ready.';}catch(e){$('identityMessage').textContent=e.message;}};
function viewPhoto(i){if(!photos.length)return;photoIndex=(i+photos.length)%photos.length;$('viewer').classList.remove('hidden');$('viewerImg').src=photos[photoIndex].url;$('viewerCount').textContent=`${photoIndex+1} / ${photos.length}`;$('viewerSource').href=photos[photoIndex].source_url;}
$('closeViewer').onclick=()=>$('viewer').classList.add('hidden');$('previousPhoto').onclick=()=>viewPhoto(photoIndex-1);$('nextPhoto').onclick=()=>viewPhoto(photoIndex+1);$('viewer').addEventListener('click',e=>{if(e.target===$('viewer'))$('viewer').classList.add('hidden');});document.addEventListener('keydown',e=>{if($('viewer').classList.contains('hidden'))return;if(e.key==='Escape')$('viewer').classList.add('hidden');if(e.key==='ArrowLeft')viewPhoto(photoIndex-1);if(e.key==='ArrowRight')viewPhoto(photoIndex+1);});
async function loadConnection(){try{const data=await api('/api/admin/connection');$('apiKey').value=data.api_key;}catch(e){$('apiKey').value=e.message;}}
$('showKey').onclick=()=>$('apiKey').type=$('apiKey').type==='password'?'text':'password';$('copyKey').onclick=()=>navigator.clipboard.writeText($('apiKey').value).catch(()=>{ $('apiKey').select();document.execCommand('copy');});
if(token)showApp();else showLogin();setInterval(()=>{if(token&&!document.hidden)refresh();},15000);
