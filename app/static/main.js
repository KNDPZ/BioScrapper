'use strict';
let token=sessionStorage.getItem('bio_session')||'';
let currentArtist=null,artistOffset=0,artistQuery='',photos=[],photoIndex=0;
let queueOffset=0,queueLimit=40,completedOffset=0,completedQuery='',completedFetchSequence=0;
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
const subtitles={overview:'Live collection, image storage and provider status',artists:'Search, verify and review artist galleries',completed:'Browse completed artist galleries and search by name',settings:'Host detection, crawling schedule and storage',api:'Read-only API integration credentials'};
function navigate(tab){for(const node of document.querySelectorAll('.panel'))node.classList.toggle('hidden',node.id!==tab);for(const b of document.querySelectorAll('.nav'))b.classList.toggle('active',b.dataset.tab===tab);$('pageTitle').textContent={overview:'Overview',artists:'Artists',completed:'Scraped Artists',settings:'Connections & Settings',api:'API Access'}[tab];$('pageSubtitle').textContent=subtitles[tab];if(tab==='artists')loadArtists();if(tab==='completed')loadCompleted();if(tab==='api')loadConnection();}
for(const btn of document.querySelectorAll('.nav'))btn.onclick=()=>navigate(btn.dataset.tab);
async function refresh(){try{
 const s=await api('/api/admin/status');$('statArtists').textContent=s.artist_count.toLocaleString();$('statImages').textContent=s.images.n.toLocaleString();$('statStorage').textContent=fmtBytes(s.images.bytes);$('statQueued').textContent=String(s.jobs.queued||0);$('waspTarget').textContent=s.detected_origin||'Auto: local Docker host port 8080';$('serviceBadge').textContent=s.detected_origin?'WASP connected · '+(s.detected_version||''):'Waiting for WASP';$('syncError').textContent=s.last_wasp_error||s.collection_error||'';$('syncDetails').textContent='Last WASP scan: '+(Number(s.last_wasp_sync)>0?new Date(Number(s.last_wasp_sync)*1000).toLocaleString():'Not yet scanned')+' · revision: '+(s.catalogue_revision||'none');$('serverUrl').value=s.source_url||'';$('autoCollect').checked=s.auto_collect;$('maxImages').value=s.max_images;$('lastfmConnectionStatus').textContent=s.lastfm_configured?'Last.fm API configured · metadata can be collected and reused.':'Last.fm API not configured · add LASTFM_API_KEY to Portainer environment variables, then redeploy.';
 await loadQueue();
 if(!$('completed').classList.contains('hidden'))await loadCompleted();
 if(currentArtist&&!$('artistEditor').classList.contains('hidden')&&!$('artists').classList.contains('hidden'))await loadArtistInfo();
 const j=await api('/api/admin/jobs');$('recentJobs').replaceChildren();if(!j.items.length)$('recentJobs').textContent='No jobs yet.';for(const job of j.items.slice(0,12)){const el=document.createElement('div');el.className='job';const left=document.createElement('span');left.textContent=job.name;const right=document.createElement('small');right.textContent=job.status+(job.error?' · '+job.error:'');el.append(left,right);$('recentJobs').append(el);}
}catch(e){$('syncError').textContent=e.message;}}
const readableTime=n=>n?new Date(Number(n)*1000).toLocaleString():'—';
async function loadQueue(){
 const q=await api('/api/admin/queue?'+new URLSearchParams({limit:queueLimit,offset:queueOffset}));
 if(queueOffset>0&&!q.queued.length&&q.total){queueOffset=Math.max(0,queueOffset-queueLimit);return loadQueue();}
 $('queueTotals').textContent=q.total.toLocaleString()+' queued · '+q.manual_count+' manual';
 $('queuePageLabel').textContent=q.total?`Showing ${queueOffset+1}–${queueOffset+q.queued.length} of ${q.total}`:'Queue is empty';
 $('queuePrev').disabled=queueOffset===0;
 $('queueNext').disabled=queueOffset+q.queued.length>=q.total;
 const discovery=q.discovery||{};
 $('activeScanState').textContent=discovery.state==='running'
  ?'WASP catalogue discovery is currently running · started '+readableTime(discovery.started_at)
  :'WASP catalogue discovery idle';
 $('runningStatus').textContent=q.active?'Collecting':discovery.state==='running'?'WASP scan':'Idle';
 $('activeJob').replaceChildren();
 if(q.active){
  const name=document.createElement('strong');name.textContent=q.active.name;
  const meta=document.createElement('span');meta.className='small muted';meta.textContent=`${q.active.job_type==='information'?'Artist information':'Images & information'} · ${q.active.queue_kind==='manual'?'manual request':q.active.queue_kind==='on_demand'?'WASP request':'automatic collection'} · started ${readableTime(q.active.started_at)}`;
  $('activeJob').append(name,meta);
 }else $('activeJob').textContent=discovery.state==='running'?'Discovering artists from WASP…':'No artist is being collected.';
 const cooldown=Number(q.cooldown_until||0);
 $('providerCooldown').classList.toggle('hidden',cooldown<=Date.now()/1000);
 if(cooldown>Date.now()/1000)$('providerCooldown').textContent='Provider requests paused until '+readableTime(cooldown)+'. Queued jobs are preserved.';
 $('queueList').replaceChildren();
 if(!q.queued.length)$('queueList').textContent='Nothing waiting to be scraped.';
 for(let i=0;i<q.queued.length;i++){
  const job=q.queued[i];const el=document.createElement('div');el.className='queue-row';
  const position=document.createElement('span');position.className='queue-position';position.textContent='#'+(queueOffset+i+1);
  const name=document.createElement('span');name.className='queue-artist';name.textContent=job.name;
  const badge=document.createElement('span');badge.className='queue-pill'+(job.queue_kind==='manual'?' manual':'');badge.textContent=job.queue_kind==='manual'?'Manual':job.queue_kind==='on_demand'?'WASP request':'Automatic';
  const age=document.createElement('small');age.className='muted';age.textContent='Queued '+readableTime(job.created_at);
  el.append(position,name,badge,age);$('queueList').append(el);
 }
}
$('queuePrev').onclick=()=>{queueOffset=Math.max(0,queueOffset-queueLimit);loadQueue().catch(e=>$('syncError').textContent=e.message);};
$('queueNext').onclick=()=>{queueOffset+=queueLimit;loadQueue().catch(e=>$('syncError').textContent=e.message);};
async function loadCompleted(){
 const requestId=++completedFetchSequence;
 try{
  const data=await api('/api/admin/completed?'+new URLSearchParams({query:completedQuery,limit:50,offset:completedOffset}));
  if(requestId!==completedFetchSequence)return;
  if(completedOffset>0&&!data.items.length&&data.total){completedOffset=Math.max(0,completedOffset-50);return loadCompleted();}
  $('completedTotal').textContent=data.total.toLocaleString()+' scraped artist'+(data.total===1?'':'s');
  $('completedPageLabel').textContent=data.total?`Showing ${completedOffset+1}–${completedOffset+data.items.length} of ${data.total}`:'No scraped artists';
  $('completedPrev').disabled=completedOffset===0;
  $('completedNext').disabled=completedOffset+data.items.length>=data.total;
  $('completedList').replaceChildren();
  if(!data.items.length){
   const empty=document.createElement('p');empty.className='scraped-empty muted';
   empty.textContent=completedQuery?'No scraped artists match “'+completedQuery+'”.':'No artists have been scraped yet. Collected artists will appear here automatically.';
   $('completedList').append(empty);return;
  }
  for(const artist of data.items){
   const button=document.createElement('button');button.type='button';button.className='scraped-artist';button.title='Open '+artist.name+' gallery';
   const portrait=document.createElement('span');portrait.className='scraped-portrait';
   const initials=document.createElement('span');initials.className='scraped-initials';initials.textContent=artist.name.trim().slice(0,2).toUpperCase()||'?';portrait.append(initials);
   if(artist.cover_url){
    const img=document.createElement('img');img.src=artist.cover_url;img.alt='';img.loading='lazy';img.decoding='async';
    img.addEventListener('error',()=>img.remove(),{once:true});portrait.append(img);
   }
   const name=document.createElement('strong');name.className='scraped-name';name.textContent=artist.name;
   const count=document.createElement('small');count.className='muted';count.textContent=artist.image_count===1?'1 saved image':artist.image_count+' saved images';
   button.append(portrait,name,count);
   button.onclick=async()=>{navigate('artists');await selectArtist(artist.id);};
   $('completedList').append(button);
  }
 }catch(e){if(requestId===completedFetchSequence){$('completedTotal').textContent='Unable to load scraped artists: '+e.message;$('completedList').replaceChildren();}}
}
let completedTimer=null;
$('completedQuery').addEventListener('input',()=>{clearTimeout(completedTimer);completedTimer=setTimeout(()=>{completedOffset=0;completedQuery=$('completedQuery').value.trim();loadCompleted();},240);});
$('completedPrev').onclick=()=>{completedOffset=Math.max(0,completedOffset-50);loadCompleted();};
$('completedNext').onclick=()=>{completedOffset+=50;loadCompleted();};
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
async function selectArtist(id){try{currentArtist=await api('/api/v1/artists/'+encodeURIComponent(id));$('artistEditor').classList.remove('hidden');$('editTitle').textContent=currentArtist.name;$('editSub').textContent=currentArtist.wasp_songs+' WASP songs · '+currentArtist.identity_status+' match';$('sourceName').value=currentArtist.source_name;$('sourceUrl').value=currentArtist.identity_status==='pinned'?currentArtist.source_url:'';$('bio').value=currentArtist.bio;$('bioSource').value=currentArtist.bio_source;$('identityMessage').textContent='';await Promise.all([loadGallery(),loadArtistInfo()]);$('artistEditor').scrollIntoView({behavior:'smooth',block:'start'});}catch(e){alert(e.message);}}
async function loadGallery(){const response=await api('/api/v1/artists/'+encodeURIComponent(currentArtist.id)+'/gallery');photos=response.items;$('galleryPreview').replaceChildren();if(!photos.length){$('galleryPreview').textContent='No saved photos for this identity yet. Collection may be queued, blocked or still running.';return;}for(let i=0;i<photos.length;i++){const img=document.createElement('img');img.src=photos[i].url;img.loading='lazy';img.alt='Artist gallery image '+(i+1);const btn=document.createElement('button');btn.className='thumb';btn.append(img);btn.onclick=()=>viewPhoto(i);$('galleryPreview').append(btn);}}
// Persisted information (not a live Last.fm scrape on every page view).
function infoElement(tag, text, className=''){
 const e=document.createElement(tag);if(className)e.className=className;if(text!==undefined)e.textContent=String(text);return e;
}
function infoSource(section){
 const a=infoElement('a','Last.fm source','info-source');
 try{const u=new URL(section.source_url);if(u.protocol==='https:'&&['www.last.fm','last.fm'].includes(u.hostname)){a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return a;}}catch{}
 return infoElement('span','Last.fm source','muted small');
}
function infoSection(title, section, node){
 const panel=infoElement('section',undefined,'info-bank-section');
 const head=infoElement('div',undefined,'row between wrap');head.append(infoElement('h4',title));
 if(section){const provenance=infoElement('div',undefined,'info-provenance');provenance.append(infoSource(section),infoElement('span','Saved '+readableTime(section.fetched_at),'small muted'));head.append(provenance);}
 panel.append(head,node);return panel;
}
async function loadArtistInfo(){
 if(!currentArtist)return;
 const artistId=currentArtist.id;
 const root=$('infoBankContent');root.replaceChildren(infoElement('p','Loading saved artist information…','small muted'));
 try{
  const r=await api('/api/v1/artists/'+encodeURIComponent(artistId)+'/information?enqueue=true');
  if(!currentArtist||currentArtist.id!==artistId)return;
  root.replaceChildren();
  $('infoBankStatus').textContent=r.complete?'All sections saved':(4-r.missing.length)+'/4 saved';
  $('infoBankMessage').textContent=r.configured?(r.queued?'Missing sections queued for collection. Previously stored records remain available.':r.running?'Collection is running. Stored sections will appear automatically.':'Cache stays until deleted manually. Refresh is administrator-controlled.'):'Set LASTFM_API_KEY in Portainer to start collecting artist information. Images continue to work without it.';
  const section=r.sections||{};
  const bio=section.biography;
  const bioNode=infoElement('div');
  const manual=String(r.manual_biography||'').trim();
  if(manual)bioNode.append(infoElement('p',manual,'info-bio'),infoElement('p','Administrator-written biography (takes priority in WASP)','small muted'));
  else if(bio){bioNode.append(infoElement('p',bio.data.content||bio.data.summary||'Biography currently empty.','info-bio'));}
  else bioNode.append(infoElement('p','No biography saved yet.','small muted'));
  if(bio){
   const stats=infoElement('div',undefined,'info-stats');
   stats.append(infoElement('span',`${Number(bio.data.listeners||0).toLocaleString()} Last.fm listeners`), infoElement('span',`${Number(bio.data.playcount||0).toLocaleString()} Last.fm scrobbles`));
   if(bio.data.mbid)stats.append(infoElement('span','MBID: '+bio.data.mbid));
   bioNode.append(stats);
  }
  root.append(infoSection('Biography & identity',bio,bioNode));
  const tracks=section.popular_tracks;
  const tracksNode=infoElement('div');
  if(tracks&&tracks.data.length){const list=infoElement('ol',undefined,'info-track-list');
   for(const track of tracks.data.slice(0,20)){const li=infoElement('li');li.append(infoElement('span',track.name),infoElement('small',Number(track.playcount||0).toLocaleString()+' Last.fm plays','muted'));list.append(li);}tracksNode.append(list);
   tracksNode.append(infoElement('p','WASP will match these against playable HIVE songs and keep HIVE play counts visible.','small muted'));
  }else tracksNode.append(infoElement('p',tracks?'No top tracks returned.':'No top-track rankings saved yet.','small muted'));
  root.append(infoSection('Popular tracks — Last.fm order',tracks,tracksNode));
  const tags=section.tags;
  const tagsNode=infoElement('div',undefined,'info-chips');
  if(tags&&tags.data.length){for(const tag of tags.data.slice(0,30))tagsNode.append(infoElement('span',tag.name,'info-chip'));}
  else tagsNode.append(infoElement('p',tags?'No tags returned.':'No tags saved yet.','small muted'));
  root.append(infoSection('Artist tags',tags,tagsNode));
  const similar=section.similar_artists;
  const similarNode=infoElement('div',undefined,'info-chips');
  if(similar&&similar.data.length){for(const item of similar.data.slice(0,24))similarNode.append(infoElement('span',item.name,'info-chip'));}
  else similarNode.append(infoElement('p',similar?'No similar artists returned.':'No similar artists saved yet.','small muted'));
  root.append(infoSection('Similar artists',similar,similarNode));
 }catch(e){$('infoBankStatus').textContent='Unavailable';root.replaceChildren(infoElement('p',e.message,'error'));}
}
$('refreshArtistInfo').onclick=async()=>{if(!currentArtist)return;const id=currentArtist.id;try{await api('/api/admin/artists/'+encodeURIComponent(id)+'/information/refresh',{method:'POST'});$('infoBankMessage').textContent='Manual-priority information refresh queued. Saved records remain available during collection.';queueOffset=0;await loadQueue();}catch(e){$('infoBankMessage').textContent=e.message;}};
$('deleteArtistInfo').onclick=async()=>{if(!currentArtist)return;const artist=currentArtist;
 if(!confirm('Delete the saved biography, popular tracks, tags and similar-artist information for '+artist.name+'? Existing photos and your manual biography will NOT be deleted.'))return;
 try{const res=await api('/api/admin/artists/'+encodeURIComponent(artist.id)+'/information',{method:'DELETE'});await loadArtistInfo();$('infoBankMessage').textContent='Deleted '+res.deleted_sections+' saved sections. Gallery images remain unchanged.';}
 catch(e){$('infoBankMessage').textContent=e.message;}
};
$('saveIdentity').onclick=async()=>{if(!currentArtist)return;try{const response=await api('/api/admin/artists/'+currentArtist.id+'/identity',{method:'PUT',body:JSON.stringify({source_name:$('sourceName').value,source_url:$('sourceUrl').value,bio:$('bio').value,bio_source:$('bioSource').value})});$('identityMessage').textContent='Saved. Manual priority collection queued.';await selectArtist(currentArtist.id);}catch(e){$('identityMessage').textContent=e.message;}};
$('collectArtist').onclick=async()=>{if(!currentArtist)return;try{await api('/api/admin/artists/'+currentArtist.id+'/collect',{method:'POST'});$('identityMessage').textContent='Manual priority added. Images and missing artist information will be collected; newer manual requests go ahead of it.';queueOffset=0;await loadQueue();}catch(e){$('identityMessage').textContent=e.message;}};
function viewPhoto(i){if(!photos.length)return;photoIndex=(i+photos.length)%photos.length;$('viewer').classList.remove('hidden');$('viewerImg').src=photos[photoIndex].url;$('viewerCount').textContent=`${photoIndex+1} / ${photos.length}`;$('viewerSource').href=photos[photoIndex].source_url;}
$('closeViewer').onclick=()=>$('viewer').classList.add('hidden');$('previousPhoto').onclick=()=>viewPhoto(photoIndex-1);$('nextPhoto').onclick=()=>viewPhoto(photoIndex+1);$('viewer').addEventListener('click',e=>{if(e.target===$('viewer'))$('viewer').classList.add('hidden');});document.addEventListener('keydown',e=>{if($('viewer').classList.contains('hidden'))return;if(e.key==='Escape')$('viewer').classList.add('hidden');if(e.key==='ArrowLeft')viewPhoto(photoIndex-1);if(e.key==='ArrowRight')viewPhoto(photoIndex+1);});
async function loadConnection(){try{const data=await api('/api/admin/connection');$('apiKey').value=data.api_key;}catch(e){$('apiKey').value=e.message;}}
$('showKey').onclick=()=>$('apiKey').type=$('apiKey').type==='password'?'text':'password';$('copyKey').onclick=()=>navigator.clipboard.writeText($('apiKey').value).catch(()=>{ $('apiKey').select();document.execCommand('copy');});
if(token)showApp();else showLogin();setInterval(()=>{if(token&&!document.hidden)refresh();},15000);
