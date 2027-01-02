const API="/api/v1", $=id=>document.getElementById(id);
let projects=[],allMedia=[],languageCatalog=[],selectedProject=null,selectedMedia=null,transcripts=[],translations=[],currentTranscript=null,currentTranslation=null,toastTimer,hasBootstrapped=false,editingDialogue=false,pendingOffsetPreview=null;
async function loadLanguageCatalog(){try{const result=await api("/languages");languageCatalog=result.languages||[];const select=$("target-language"),previous=select.value;select.replaceChildren();for(const language of languageCatalog){const option=document.createElement("option");option.value=language.code;option.textContent=language.native_name===language.name?language.name:language.native_name+" — "+language.name;select.append(option)}if(languageCatalog.some(language=>language.code===previous))select.value=previous;else if(languageCatalog.some(language=>language.code==="fr"))select.value="fr"}catch(error){console.warn("Language catalog unavailable; using the built-in language choices.",error)}}
async function api(path,options={}){const r=await fetch(API+path,options),type=r.headers.get("content-type")||"",data=type.includes("json")?await r.json():await r.text();if(!r.ok){const d=data&&typeof data==="object"?data.detail:data;throw new Error(typeof d==="string"?d:JSON.stringify(d)||"Request failed ("+r.status+")")}return data}
function providerStatusLabel(status){return ({ready:"Ready",configured:"Configured",needs_credentials:"Credentials needed",dependency_missing:"Install dependency",voices_missing:"Add voice models",no_language_pairs:"No language routes",not_selected:"Not selected",optional:"Optional"})[status]||status.replaceAll("_"," ")}
function renderProviderCard(container,provider,icon){
 const card=safe(container,"article","provider-card provider-status-card");
 safe(card,"span","provider-icon",icon);
 const body=safe(card,"div","provider-card-body");
 const heading=safe(body,"div","provider-card-heading");
 safe(heading,"h3","",provider.name);
 safe(heading,"span","provider-status-badge status-"+provider.status,providerStatusLabel(provider.status));
 if(provider.selected)safe(body,"div","provider-selected","CURRENTLY SELECTED");
 if(provider.model)safe(body,"p","provider-model","Model · "+provider.model);
 safe(body,"p","provider-detail",provider.detail||"");
 if(provider.voices?.length){const section=safe(body,"div","provider-capability");safe(section,"b","","Available voices · "+provider.voices.length);const chips=safe(section,"div","provider-chips");provider.voices.forEach(v=>safe(chips,"span","provider-chip",v))}
 if(provider.language_pairs?.length){const section=safe(body,"div","provider-capability");safe(section,"b","","Installed language routes · "+provider.language_pairs.length);const chips=safe(section,"div","provider-chips");provider.language_pairs.slice(0,24).forEach(pair=>safe(chips,"span","provider-chip",pair.source_language+" → "+pair.target_language));if(provider.language_pairs.length>24)safe(section,"small","provider-more","+"+(provider.language_pairs.length-24)+" more routes")}
 if(provider.language_support==="provider_dependent")safe(body,"small","provider-footnote","Language support is determined by the configured provider.");
}
async function loadProviderReadiness(){
 const container=$("provider-readiness");if(!container)return;
 container.replaceChildren();safe(container,"div","loading-state","Checking provider configuration…");
 try{
  const data=await api("/providers/readiness");container.replaceChildren();
  [["Speech recognition",data.providers.speech,"Aa"],["Translation",data.providers.translation,"文"],["Voice synthesis",data.providers.text_to_speech,"◖"]].forEach(([title,group,icon])=>{
   const section=safe(container,"section","provider-group");safe(section,"h2","provider-group-title",title);
   const cards=safe(section,"div","provider-options");group.options.forEach(provider=>renderProviderCard(cards,provider,icon));
  });
  const adaptation=data.providers.adaptation,section=safe(container,"section","provider-group");safe(section,"h2","provider-group-title","Dialogue adaptation");
  const card=safe(section,"article","provider-card provider-status-card");safe(card,"span","provider-icon","✦");
  const body=safe(card,"div","provider-card-body");const heading=safe(body,"div","provider-card-heading");
  safe(heading,"h3","",adaptation.name);safe(heading,"span","provider-status-badge status-optional","Optional");
  safe(body,"p","provider-model","Model · "+adaptation.model);safe(body,"p","provider-detail",adaptation.detail);
  safe(body,"small","provider-footnote","Endpoint · "+adaptation.endpoint);
  safe(container,"p","provider-footer","Status reflects local dependencies and saved configuration. Hosted connectivity is confirmed only when a real operation runs.");
 }catch(error){container.replaceChildren();safe(container,"div","empty-state","Could not load provider readiness: "+error.message)}
}
function toast(message,error=false){const el=$("toast");el.textContent=message;el.className="toast show"+(error?" error":"");clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.className="toast",4200)}
function status(message){$("studio-status").textContent=message}
function fmtDate(v){if(!v)return"Recently updated";const d=new Date(v);return isNaN(d)? "Recently updated":d.toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"})}
function fmtTime(s){s=Math.max(0,Number(s)||0);const h=Math.floor(s/3600),m=Math.floor(s%3600/60),sec=(s%60).toFixed(1).padStart(4,"0");return String(h).padStart(2,"0")+":"+String(m).padStart(2,"0")+":"+sec}
function fmtDuration(s){s=Number(s)||0;return Math.floor(s/60)+"m "+Math.floor(s%60)+"s"}
function safe(el,tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;el.append(n);return n}
function showView(name){document.querySelectorAll(".view").forEach(v=>{const active=v.id==="view-"+name;v.classList.toggle("active",active);v.setAttribute("aria-hidden",String(!active))});document.querySelectorAll(".nav-link[data-view]").forEach(b=>{const active=b.dataset.view===name;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current")});$("page-crumb").textContent=name==="studio"?"Studio":name==="home"?"Home":name[0].toUpperCase()+name.slice(1);if(name==="projects")renderAllProjects();if(name==="media")renderMediaLibrary();if(name==="subtitles")syncSelector("subtitle");if(name==="voices"){syncSelector("voice");refreshVoiceView()}if(name==="settings")syncSelector("settings");if(name==="providers")loadProviderReadiness()}
document.addEventListener("click",e=>{const b=e.target.closest("[data-view]");if(b){e.preventDefault();showView(b.dataset.view)}});
function card(project){const b=document.createElement("button");b.className="project-card";b.type="button";const top=safe(b,"div","project-card-top"),ic=safe(top,"span","project-icon","▣");safe(top,"span","project-status",(project.status||"active").toUpperCase());safe(b,"h3","",project.name);safe(b,"small","",fmtDate(project.updated_at));b.addEventListener("click",()=>openProject(project.project_id));return b}
function renderProjects(){const list=$("project-list");list.replaceChildren();if(!projects.length){safe(list,"div","empty-state","No projects yet. Create your first localization project.");return}projects.slice(0,3).forEach(p=>list.append(card(p)))}
function renderAllProjects(){const list=$("all-projects");list.replaceChildren();if(!projects.length){safe(list,"div","empty-state","No projects yet. Create a project to begin.");return}projects.forEach(p=>list.append(card(p)))}
function mediaCard(asset){const b=document.createElement("button");b.type="button";b.className="media-card";safe(b,"div","media-card-art","▶");const body=safe(b,"div","media-card-body");safe(body,"b","",asset.filename);safe(body,"small","",fmtDuration(asset.duration_seconds)+" · "+(asset.format||"VIDEO")+" · "+(Number(asset.size_bytes||0)/1048576).toFixed(1)+" MB");b.addEventListener("click",()=>openProject(asset.project_id,asset.media_id));return b}
function renderMediaLibrary(){const list=$("media-library-list"),q=($("media-search").value||"").toLowerCase();list.replaceChildren();const assets=allMedia.filter(a=>a.filename.toLowerCase().includes(q));$("media-count").textContent=assets.length+" ASSETS";if(!assets.length){safe(list,"div","empty-state","No matching media assets.");return}assets.forEach(a=>list.append(mediaCard(a)))}
function renderRecentMedia(){const list=$("recent-media");list.replaceChildren();if(!allMedia.length){safe(list,"div","empty-state","Imported media will appear here.");return}allMedia.slice(0,3).forEach(a=>{const row=document.createElement("button");row.type="button";row.className="recent-item";row.setAttribute("aria-label","Open "+a.filename);safe(row,"span","media-thumb","▶");const d=safe(row,"div");safe(d,"b","",a.filename);safe(d,"small","",fmtDuration(a.duration_seconds)+" · "+(a.format||"VIDEO"));row.addEventListener("click",()=>openProject(a.project_id,a.media_id));list.append(row)})}
async function loadAll(){try{projects=await api("/projects?limit=100");const mediaResults=await Promise.allSettled(projects.map(p=>api("/projects/"+encodeURIComponent(p.project_id)+"/media?limit=100")));allMedia=mediaResults.flatMap((result,index)=>{if(result.status==="fulfilled")return result.value;console.warn("Media list unavailable for project",projects[index].project_id,result.reason);return[]});allMedia.sort((a,b)=>Date.parse(b.created_at||0)-Date.parse(a.created_at||0));renderProjects();renderAllProjects();renderRecentMedia();renderMediaLibrary();fillProjectSelects();if(!hasBootstrapped){hasBootstrapped=true;const lastProject=localStorage.getItem("dubx:lastProject");if(lastProject&&projects.some(p=>p.project_id===lastProject))await openProject(lastProject);else{localStorage.removeItem("dubx:lastProject");showView("home");}}}catch(e){toast("Could not load workspace: "+e.message,true)}}
function fillProjectSelects(){["import-project","subtitle-project","voice-project","settings-project"].forEach(id=>{const s=$(id);if(!s)return;const old=s.value;s.replaceChildren(new Option("Select project",""));projects.filter(p=>p.status==="active").forEach(p=>s.add(new Option(p.name,p.project_id)));if(projects.some(p=>p.project_id===old))s.value=old});}
function mediaFor(projectId){return allMedia.filter(m=>m.project_id===projectId)}
function fillMediaSelect(kind){const project=$(kind+"-project").value,s=$(kind+"-media");s.replaceChildren(new Option("Select media",""));mediaFor(project).forEach(m=>s.add(new Option(m.filename,m.media_id)));if(selectedMedia&&mediaFor(project).some(m=>m.media_id===selectedMedia.media_id))s.value=selectedMedia.media_id}
function syncSelector(kind){const p=$(kind+"-project");if(selectedProject)p.value=selectedProject.project_id;fillMediaSelect(kind);const m=$(kind+"-media");if(selectedMedia&&m.querySelector('option[value="'+CSS.escape(selectedMedia.media_id)+'"]'))m.value=selectedMedia.media_id}
async function openProject(projectId,mediaId=null){selectedProject=projects.find(p=>p.project_id===projectId);if(!selectedProject)return;editingDialogue=false;localStorage.setItem("dubx:lastProject",projectId);const assets=mediaFor(projectId);selectedMedia=assets.find(m=>m.media_id===mediaId)||assets[0]||null;$("studio-project-name").textContent=selectedProject.name;const mediaSelect=$("studio-media-select");mediaSelect.replaceChildren();assets.forEach(m=>mediaSelect.add(new Option(m.filename,m.media_id)));mediaSelect.value=selectedMedia?.media_id||"";mediaSelect.disabled=!assets.length;showView("studio");await loadWorkspace()}
function clearEditor(){const player=$("source-video"),placeholder=$("preview-placeholder");if(selectedMedia){const source=API+"/media/"+selectedMedia.media_id+"/source";if(player.getAttribute("src")!==source){player.src=source;player.load()}player.hidden=false;placeholder.hidden=true;}else{player.pause();player.removeAttribute("src");player.load();player.hidden=true;placeholder.hidden=false;}$("preview-current-time").textContent="00:00:00.0";["dialogue-list","video-track","audio-track","dialogue-track","subtitle-track"].forEach(id=>$(id).replaceChildren());$("dialogue-list").append(Object.assign(document.createElement("div"),{className:"empty-state",textContent:"Select a media asset to load dialogue."}));$("preview-filename").textContent=selectedMedia?.filename||"No source media selected";$("inspector-filename").textContent=selectedMedia?.filename||"—";$("inspector-duration").textContent=selectedMedia?fmtDuration(selectedMedia.duration_seconds):"—";$("inspector-format").textContent=selectedMedia?.format||"—";$("preview-duration").textContent=selectedMedia?fmtTime(selectedMedia.duration_seconds):"00:00:00.000";$("timeline-duration").textContent=selectedMedia?fmtDuration(selectedMedia.duration_seconds):"00:00";$("source-language").textContent=(selectedProject?.source_language||"SOURCE").toUpperCase();$("step-subtitles").textContent="2";$("step-translation").textContent="3";$("step-voice").textContent="4"}
async function loadWorkspace(){
 clearEditor();if(!selectedMedia){status("Import a source video to begin this project.");return}
 status("Loading project assets…");const mid=selectedMedia.media_id;
 const results=await Promise.allSettled([
  api("/media/"+mid+"/subtitles"),api("/media/"+mid+"/transcripts"),
  api("/media/"+mid+"/translations"),api("/media/"+mid+"/voices")
 ]);
 const value=index=>results[index].status==="fulfilled"?results[index].value:[];
 const [sub,trs,trans,voices]=[0,1,2,3].map(value);
 transcripts=trs;translations=trans;fillRevisionSelectors();
 if(transcripts.length){const latest=transcripts[transcripts.length-1].transcript_id;$("editor-transcript").value=latest;$("transcript-select").value=latest}
 if(translations.length)$("editor-translation").value=translations[translations.length-1].translation_id;
 await renderDialogue();$("step-subtitles").textContent=sub.length||trs.length?"✓":"2";
 $("step-translation").textContent=trans.length?"✓":"3";$("step-voice").textContent=voices.length?"✓":"4";
 const failed=results.filter(item=>item.status==="rejected").length;
 status(failed?"Workspace loaded with "+failed+" unavailable data source(s).":"Workspace loaded.");
}
function fillRevisionSelectors(){["editor-transcript","transcript-select"].forEach(id=>{const s=$(id),old=s.value;s.replaceChildren(new Option(id==="transcript-select"?"Select transcript revision":"Transcript revision",""));transcripts.forEach(t=>s.add(new Option((t.source_kind==="subtitle"?"SUBTITLE · ":"TRANSCRIPT · ")+fmtDate(t.created_at)+" · "+t.segment_count+" lines",t.transcript_id)));if(transcripts.some(t=>t.transcript_id===old))s.value=old});const s=$("editor-translation"),old=s.value;s.replaceChildren(new Option("Translation revision",""));translations.forEach(t=>s.add(new Option((t.source_language||"")+" → "+(t.target_language||"")+" · "+fmtDate(t.created_at),t.translation_id)));if(translations.some(t=>t.translation_id===old))s.value=old}
async function renderDialogue(){
 const list=$("dialogue-list");list.replaceChildren();
 const tid=$("transcript-select").value||$("editor-transcript").value;
 if(!selectedMedia||!tid){currentTranscript=null;currentTranslation=null;setDialogueActions();safe(list,"div","empty-state","Select a transcript revision to view dialogue segments.");return}
 try{
  currentTranscript=await api("/media/"+selectedMedia.media_id+"/transcripts/"+tid);
  const trId=$("editor-translation").value;
  currentTranslation=trId?await api("/media/"+selectedMedia.media_id+"/translations/"+trId):null;
  if(currentTranslation&&currentTranslation.source_transcript_id!==currentTranscript.transcript_id){
   currentTranslation=null;$("editor-translation").value="";
   toast("Choose a translation created from this transcript revision.",true);
  }
  const translated=new Map((currentTranslation?.segments||[]).map(s=>[s.source_segment_index,s.translated_text]));
  currentTranscript.segments.forEach((seg,i)=>{
   const row=safe(list,"article","dialogue-row");row.dataset.segmentIndex=String(i);if(!editingDialogue){row.classList.add("dialogue-row-seekable");row.tabIndex=0;row.setAttribute("role","button");const seek=()=>{const player=$("source-video");if(!player.src)return;player.currentTime=Number(seg.start)||0;player.play().catch(()=>{})};row.addEventListener("click",seek);row.addEventListener("keydown",event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();seek()}})}
   safe(row,"span","dialogue-time",fmtTime(seg.start));
   const body=safe(row,"div","dialogue-row-body");
   if(editingDialogue){
    const timing=safe(body,"div","dialogue-edit-timing");
    const startLabel=safe(timing,"label","","START");const startInput=safe(startLabel,"input","segment-start");startInput.type="number";startInput.min="0";startInput.step="0.01";startInput.value=seg.start;
    const endLabel=safe(timing,"label","","END");const endInput=safe(endLabel,"input","segment-end");endInput.type="number";endInput.min="0";endInput.step="0.01";endInput.value=seg.end;
    const speaker=safe(body,"label","dialogue-edit-label","SPEAKER");const speakerInput=safe(speaker,"input","segment-speaker");speakerInput.value=seg.speaker_id||"";speakerInput.maxLength=120;
    const textLabel=safe(body,"label","dialogue-edit-label","SOURCE DIALOGUE");const textInput=safe(textLabel,"textarea","segment-text");textInput.value=seg.text;textInput.rows=2;
   }else{safe(body,"b","",""+(seg.speaker_id||"UNASSIGNED SPEAKER"));safe(body,"p","",seg.text)}
   if(currentTranslation?.segments?.[i]){
    if(editingDialogue){const label=safe(body,"label","dialogue-edit-label","TRANSLATION");const field=safe(label,"textarea","translation-text-edit");field.value=translated.get(i)||"";field.rows=2}
    else if(translated.has(i))safe(body,"p","translation-text",translated.get(i));
   }
  });
  renderTimeline([], [currentTranscript], currentTranslation?[currentTranslation]:[],[]);
  setDialogueActions();status(currentTranscript.segments.length+" dialogue segments loaded.");
 }catch(e){editingDialogue=false;setDialogueActions();safe(list,"div","empty-state","Could not load transcript: "+e.message)}
}
function setDialogueActions(){
 const edit=$("edit-dialogue"),saveTranscript=$("save-transcript-revision"),saveTranslation=$("save-translation-revision"),cancel=$("cancel-dialogue-edit");
 if(!edit)return;
 edit.hidden=editingDialogue||!currentTranscript;
 saveTranscript.hidden=!editingDialogue||!currentTranscript;
 saveTranslation.hidden=!editingDialogue||!currentTranslation;
 cancel.hidden=!editingDialogue;
}
function readTranscriptEditor(){
 return [...$("dialogue-list").querySelectorAll(".dialogue-row")].map(row=>({
  start:Number(row.querySelector(".segment-start").value),
  end:Number(row.querySelector(".segment-end").value),
  text:row.querySelector(".segment-text").value,
  speaker_id:row.querySelector(".segment-speaker").value.trim()||null
 }));
}
async function saveTranscriptRevision(){
 if(!selectedMedia||!currentTranscript)return;
 const button=$("save-transcript-revision");button.disabled=true;
 try{
  const result=await api("/media/"+selectedMedia.media_id+"/transcripts/"+currentTranscript.transcript_id+"/revisions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({segments:readTranscriptEditor()})});
  transcripts=await api("/media/"+selectedMedia.media_id+"/transcripts");
  fillRevisionSelectors();$("editor-transcript").value=result.transcript_id;$("transcript-select").value=result.transcript_id;
  editingDialogue=false;await renderDialogue();toast("Transcript revision saved.");
 }catch(e){toast(e.message,true)}finally{button.disabled=false}
}
async function saveTranslationRevision(){
 if(!selectedMedia||!currentTranslation)return;
 const button=$("save-translation-revision");button.disabled=true;
 try{
  const rows=[...$("dialogue-list").querySelectorAll(".dialogue-row")];
  const segments=currentTranslation.segments.map((segment,index)=>({...segment,translated_text:rows[index]?.querySelector(".translation-text-edit")?.value??segment.translated_text}));
  const result=await api("/media/"+selectedMedia.media_id+"/translations/"+currentTranslation.translation_id+"/revisions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({segments})});
  translations=await api("/media/"+selectedMedia.media_id+"/translations");
  fillRevisionSelectors();$("editor-translation").value=result.translation_id;
  editingDialogue=false;await renderDialogue();toast("Translation revision saved.");
 }catch(e){toast(e.message,true)}finally{button.disabled=false}
}

function renderTimeline(subtitles,trs,trans,voices){const duration=Math.max(1,Number(selectedMedia?.duration_seconds)||1);const fill=(id,segments,kind)=>{const host=$(id);host.replaceChildren();segments.slice(0,150).forEach(s=>{const start=Number(s.start)||0,end=Number(s.end)||start+.3,block=document.createElement("span");block.className="track-block";block.style.left=Math.max(0,start/duration*100)+"%";block.style.width=Math.max(.5,(end-start)/duration*100)+"%";host.append(block)})};fill("video-track",selectedMedia&&selectedMedia.streams?.some(s=>s.codec_type==="video")?[{start:0,end:duration}]:[],"video");fill("audio-track",selectedMedia&&selectedMedia.streams?.some(s=>s.codec_type==="audio")?[{start:0,end:duration}]:[],"audio");const transcript=trs[0];fill("dialogue-track",transcript?.segments||[]);fill("subtitle-track",transcript?.segments||[])}
async function loadSubtitleTracks(){const mid=$("subtitle-media").value;if(!mid)return;selectedMedia=allMedia.find(m=>m.media_id===mid)||selectedMedia;const list=$("subtitle-list");list.replaceChildren();try{const [subs,embedded,trs]=await Promise.all([api("/media/"+mid+"/subtitles"),api("/media/"+mid+"/subtitles/embedded"),api("/media/"+mid+"/transcripts")]);for(const item of subs){const row=safe(list,"div","data-row"),d=safe(row,"div","data-row-main");safe(d,"b","",item.filename||item.subtitle_id);safe(d,"small","",(item.language||"Language not set")+" · "+item.format.toUpperCase()+" · "+item.cue_count+" cues");const b=safe(row,"button","btn btn-secondary","Create transcript");b.addEventListener("click",()=>createTranscript(mid,item.subtitle_id))}for(const item of embedded.streams||[]){const row=safe(list,"div","data-row"),d=safe(row,"div","data-row-main");safe(d,"b","",item.title||"Embedded subtitle stream "+item.stream_index);safe(d,"small","",(item.language||"Unknown language")+" · "+item.codec+" · "+(item.extractable?"Extractable":"Not extractable"));if(item.extractable){const b=safe(row,"button","btn btn-secondary","Extract");b.addEventListener("click",async()=>{try{await api("/media/"+mid+"/subtitles/embedded/"+item.stream_index+"/extract",{method:"POST"});toast("Subtitle stream extracted.");await loadSubtitleTracks()}catch(e){toast(e.message,true)}})}}if(!subs.length&&!(embedded.streams||[]).length)safe(list,"div","empty-state","No subtitle tracks found for this media.");transcripts=trs;fillRevisionSelectors();$("transcript-summary").textContent=trs.length?trs.map(t=>t.segment_count+" segments · "+fmtDate(t.created_at)).join("  |  "):"No transcript revisions yet.";}catch(e){safe(list,"div","empty-state","Could not load subtitle tracks: "+e.message)}}
async function createTranscript(mid,sid){try{const result=await api("/media/"+mid+"/subtitles/"+sid+"/transcript",{method:"POST"});toast("Transcript created from subtitle track.");await loadWorkspace();transcripts=await api("/media/"+mid+"/transcripts");fillRevisionSelectors();$("transcript-select").value=result.transcript_id||"";$("editor-transcript").value=result.transcript_id||"";await renderDialogue();}catch(e){toast(e.message,true)}}
async function refreshVoiceView(){
 const list=$("local-voices"),rev=$("voice-revisions"),mid=$("voice-media").value,previousVoice=$("voice-default-model").value;
 list.replaceChildren();rev.replaceChildren();
 $("voice-translation").replaceChildren(new Option("Select translation",""));
 $("voice-default-model").replaceChildren(new Option("Select available voice",""));
 $("mix-voice-revision").replaceChildren(new Option("Select generated voice revision",""));
 $("export-list").replaceChildren();$("export-current").replaceChildren();
 $("mix-preview").removeAttribute("src");$("mix-summary").textContent="Create a mix to preview the dubbed soundtrack.";
 if(!mid){safe(list,"div","empty-state","Select a media asset to load installed voices.");safe(rev,"div","empty-state","Generated voice revisions will appear here.");return}
 let local=[],translationsList=[],revisions=[];
 try{local=await api("/media/voice-models");}catch(e){safe(list,"div","empty-state","Could not load installed voices: "+e.message)}
 if(local.length){local.forEach(v=>{const row=safe(list,"div","data-row"),body=safe(row,"div","data-row-main");safe(body,"b","",v.name||v.voice_id);safe(body,"small","","Available voice · configured provider");$("voice-default-model").add(new Option(v.name||v.voice_id,v.voice_id))});$("voice-default-model").value=local.some(v=>v.voice_id===previousVoice)?previousVoice:local[0].voice_id;}
 else safe(list,"div","empty-state","No local Piper voices are installed. Add a voice model to the configured voice directory.");
 try{translationsList=await api("/media/"+mid+"/translations");}catch(e){toast("Could not load translations: "+e.message,true)}
 translations=translationsList;
 translationsList.forEach(t=>$("voice-translation").add(new Option((t.source_language||"")+" → "+(t.target_language||"")+" · "+fmtDate(t.created_at),t.translation_id)));
 if(translationsList.length)$("voice-translation").value=translationsList[translationsList.length-1].translation_id;
 try{revisions=await api("/media/"+mid+"/voices");}catch(e){safe(rev,"div","empty-state",e.message)}
 for(const v of revisions){
  $("mix-voice-revision").add(new Option((v.target_language||"Voice")+" · "+fmtDate(v.created_at),v.voice_revision_id));
  const card=safe(rev,"details","voice-revision-card"),summary=safe(card,"summary","voice-revision-summary");
  safe(summary,"b","",(v.target_language||"Dubbed voice")+" · "+String(v.segment_count||0)+" segments");
  safe(summary,"small","",fmtDate(v.created_at)+" · Open takes");
  try{
   const [detail,timing]=await Promise.all([api("/media/"+mid+"/voices/"+v.voice_revision_id),api("/media/"+mid+"/voices/"+v.voice_revision_id+"/timing")]);
   const list=safe(card,"div","voice-segment-list");
   (detail.segments||[]).forEach((segment,index)=>{
    const item=safe(list,"article","voice-segment-card"),info=safe(item,"div","voice-segment-info");
    safe(info,"b","",(segment.speaker_id||"Unassigned speaker")+" · "+(segment.voice_id||"Voice"));
    safe(info,"p","",segment.translated_text||segment.source_text||"");
    const fit=timing.segments?.[index]?.fit||"unavailable";
    safe(info,"small","",fmtTime(segment.start)+" – "+fmtTime(segment.end)+" · "+Number(segment.duration_seconds||0).toFixed(2)+"s · "+fit.replaceAll("_"," "));
    const audio=safe(item,"audio","voice-preview");audio.controls=true;audio.preload="none";audio.src=API+"/media/"+mid+"/voices/"+v.voice_revision_id+"/segments/"+index+"/audio";audio.setAttribute("aria-label","Preview dialogue segment "+(index+1));
    const actions=safe(item,"div","voice-segment-actions");
    const regenerate=safe(actions,"button","btn btn-secondary","Regenerate take");
    regenerate.addEventListener("click",async()=>{regenerate.disabled=true;try{await api("/media/"+mid+"/voices/"+v.voice_revision_id+"/segments/"+index+"/regenerate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({voice_id:$("voice-default-model").value||null})});toast("New voice take generated.");await refreshVoiceView()}catch(e){toast(e.message,true)}finally{regenerate.disabled=false}});
    const fitButton=safe(actions,"button","btn btn-secondary","Fit timing");fitButton.disabled=fit==="fits"||fit==="unavailable";
    fitButton.addEventListener("click",async()=>{fitButton.disabled=true;try{await api("/media/"+mid+"/voices/"+v.voice_revision_id+"/segments/"+index+"/fit",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({tolerance_ratio:0.1,max_tempo_factor:1.25})});toast("Timing-adjusted voice revision created.");await refreshVoiceView()}catch(e){toast(e.message,true);fitButton.disabled=false}});
   });
  }catch(e){safe(card,"p","panel-hint","Could not load voice takes: "+e.message)}
 }
 if(!revisions.length)safe(rev,"div","empty-state","Generate dialogue from a translation revision to create voice takes.");
 const lastMix=localStorage.getItem("dubx:lastMix:"+mid);
 if(lastMix){try{const mix=await api("/media/"+mid+"/mixes/"+lastMix);$("mix-preview").src=API+"/media/"+mid+"/mixes/"+lastMix+"/audio";$("mix-summary").textContent="Latest mix · "+fmtDuration(mix.duration_seconds)+" · "+mix.dialogue_segment_count+" dialogue segments";}catch(e){localStorage.removeItem("dubx:lastMix:"+mid)}}
 try{
  const exports=await api("/media/"+mid+"/exports");
  if(!exports.length)safe($("export-list"),"div","empty-state","Completed video exports will appear here.");
  exports.slice().reverse().forEach(item=>{const row=safe($("export-list"),"div","data-row"),body=safe(row,"div","data-row-main");safe(body,"b","","Dubbed video");safe(body,"small","",fmtDate(item.created_at)+" · "+fmtDuration(item.duration_seconds)+" · "+item.width+"×"+item.height);const link=safe(row,"a","btn btn-secondary","Download MP4");link.href=API+"/media/"+mid+"/exports/"+item.render_id+"/video";link.download="dubx-"+item.render_id+".mp4"});
 }catch(e){safe($("export-list"),"div","empty-state","Could not load export history: "+e.message)}
 await loadJobsView();
}

async function loadSettings(){const mid=$("settings-media").value;if(!mid)return;try{const s=await api("/media/"+mid+"/settings/dubbing");$("lip-sync-toggle").checked=!!s.lip_sync_enabled}catch(e){toast(e.message,true)}}
async function loadSubtitlesAndTranscripts(){await loadSubtitleTracks()}
function openProjectModal(){$("project-form").reset();$("project-dialog").showModal();$("project-name").focus()}
$("new-project-open").addEventListener("click",openProjectModal);$("projects-create").addEventListener("click",openProjectModal);
$("project-form").addEventListener("submit",async e=>{e.preventDefault();const b=$("create-project-button");b.disabled=true;try{const p=await api("/projects",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:$("project-name").value,description:$("project-description").value||null})});$("project-dialog").close();await $("source-video").addEventListener("timeupdate",()=>{$("preview-current-time").textContent=fmtTime($("source-video").currentTime)});
$("source-video").addEventListener("loadedmetadata",()=>{$("preview-duration").textContent=fmtTime($("source-video").duration)});
loadLanguageCatalog().then(loadAll);toast("Project created.");openProject(p.project_id)}catch(err){toast(err.message,true)}finally{b.disabled=false}});
function openImport(){if(selectedProject)$("import-project").value=selectedProject.project_id;$("import-dialog").showModal()}
["media-import-open","studio-import"].forEach(id=>$(id).addEventListener("click",openImport));
$("media-file").addEventListener("change",e=>$("file-label").textContent=e.target.files[0]?.name||"Choose a video file");
$("import-form").addEventListener("submit",async e=>{e.preventDefault();const file=$("media-file").files[0],pid=$("import-project").value;if(!file||!pid){toast("Choose a project and a video file.",true);return}const b=$("import-button");b.disabled=true;try{const fd=new FormData();fd.append("file",file);const result=await api("/media/import?project_id="+encodeURIComponent(pid),{method:"POST",body:fd});$("import-dialog").close();$("import-form").reset();$("file-label").textContent="Choose a video file";await loadAll();toast("Imported "+result.filename);openProject(pid,result.media_id)}catch(err){toast(err.message,true)}finally{b.disabled=false}});
$("back-dashboard").addEventListener("click",()=>{localStorage.removeItem("dubx:lastProject");selectedProject=null;selectedMedia=null;showView("projects")});$("studio-media-select").addEventListener("change",async e=>{editingDialogue=false;selectedMedia=allMedia.find(m=>m.media_id===e.target.value)||null;await loadWorkspace()});
$("refresh-button").addEventListener("click",loadAll);
$("providers-refresh").addEventListener("click",loadProviderReadiness);
$("media-search").addEventListener("input",renderMediaLibrary);
$("subtitle-project").addEventListener("change",()=>fillMediaSelect("subtitle"));$("voice-project").addEventListener("change",()=>{fillMediaSelect("voice");refreshVoiceView()});$("settings-project").addEventListener("change",()=>fillMediaSelect("settings"));
$("subtitle-refresh").addEventListener("click",loadSubtitlesAndTranscripts);

async function selectedTranscriptId(){return $("transcript-select").value||$("editor-transcript").value}
$("diarize-transcript").addEventListener("click",async()=>{
 const mid=$("subtitle-media").value||selectedMedia?.media_id,tid=await selectedTranscriptId(),button=$("diarize-transcript");
 if(!mid||!tid){toast("Select a transcript revision first.",true);return}
 button.disabled=true;button.textContent="Detecting speakers…";
 try{const result=await api("/media/"+mid+"/transcripts/"+tid+"/diarize",{method:"POST"});transcripts=await api("/media/"+mid+"/transcripts");fillRevisionSelectors();$("transcript-select").value=result.transcript_id;$("editor-transcript").value=result.transcript_id;selectedMedia=allMedia.find(m=>m.media_id===mid)||selectedMedia;await renderDialogue();$("transcript-summary").textContent="Speaker assignments saved as a new transcript revision.";toast("Speaker assignment completed.")}
 catch(e){toast(e.message,true)}finally{button.disabled=false;button.textContent="Detect speakers"}
});
$("analyze-alignment").addEventListener("click",async()=>{
 const mid=$("subtitle-media").value||selectedMedia?.media_id,tid=await selectedTranscriptId(),host=$("alignment-report"),button=$("analyze-alignment");
 if(!mid||!tid){toast("Select a subtitle-derived transcript revision first.",true);return}
 button.disabled=true;button.textContent="Checking timing…";host.replaceChildren();
 try{const report=await api("/media/"+mid+"/transcripts/"+tid+"/alignment",{method:"POST"});safe(host,"h3","","Timing review · "+report.summary.review_count+" items to review");safe(host,"p","panel-hint",report.summary.cue_count+" cues checked · "+report.summary.info_count+" informational findings · Audio activity only; speech is not verified.");(report.findings||[]).filter(f=>f.severity==="review").slice(0,12).forEach(f=>safe(host,"p","alignment-finding",fmtTime(f.start)+" · "+f.message));toast("Subtitle timing analysis completed.")}
 catch(e){safe(host,"p","alignment-finding",e.message);toast(e.message,true)}finally{button.disabled=false;button.textContent="Check subtitle timing"}
});
$("preview-offset").addEventListener("click",async()=>{
 const mid=$("subtitle-media").value||selectedMedia?.media_id,tid=await selectedTranscriptId(),offset=Number($("transcript-offset").value),host=$("alignment-report");
 if(!mid||!tid||!Number.isFinite(offset)){toast("Select a transcript and enter a valid timing offset.",true);return}
 try{const preview=await api("/media/"+mid+"/transcripts/"+tid+"/alignment/offset-preview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({offset_seconds:offset})});pendingOffsetPreview={mediaId:mid,transcriptId:tid,offset};$("apply-offset").disabled=false;host.replaceChildren();safe(host,"h3","","Offset preview · "+preview.segment_count+" dialogue cues");safe(host,"p","panel-hint","Proposed shift: "+(offset>=0?"+":"")+offset.toFixed(2)+" seconds. Existing revisions remain unchanged until you apply it.");preview.segments.slice(0,3).forEach(item=>safe(host,"p","alignment-finding",fmtTime(item.original_start)+" → "+fmtTime(item.proposed_start)+" · "+item.text));toast("Timing offset preview ready.")}
 catch(e){pendingOffsetPreview=null;$("apply-offset").disabled=true;safe(host,"p","alignment-finding",e.message);toast(e.message,true)}
});
$("apply-offset").addEventListener("click",async()=>{
 const pending=pendingOffsetPreview,button=$("apply-offset");
 if(!pending||pending.mediaId!==($("subtitle-media").value||selectedMedia?.media_id)||pending.transcriptId!==await selectedTranscriptId()||pending.offset!==Number($("transcript-offset").value)){toast("Preview the current timing shift again before applying it.",true);return}
 button.disabled=true;
 try{const result=await api("/media/"+pending.mediaId+"/transcripts/"+pending.transcriptId+"/alignment/offset",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({offset_seconds:pending.offset})});pendingOffsetPreview=null;transcripts=await api("/media/"+pending.mediaId+"/transcripts");fillRevisionSelectors();$("transcript-select").value=result.transcript_id;$("editor-transcript").value=result.transcript_id;await renderDialogue();$("transcript-summary").textContent="Timing correction saved as a new immutable transcript revision.";toast("Timing correction applied.")}
 catch(e){toast(e.message,true);button.disabled=false}
});

$("subtitle-media").addEventListener("change",loadSubtitlesAndTranscripts);
$("subtitle-file").addEventListener("change",async e=>{const file=e.target.files[0],mid=$("subtitle-media").value;if(!file||!mid){toast("Select a media asset first.",true);e.target.value="";return}try{const fd=new FormData();fd.append("file",file);await api("/media/"+mid+"/subtitles/import",{method:"POST",body:fd});toast("Subtitle imported.");e.target.value="";await loadSubtitleTracks();await loadWorkspace()}catch(err){toast(err.message,true)}});
$("extract-audio").addEventListener("click",async()=>{const mid=$("subtitle-media").value||selectedMedia?.media_id;if(!mid){toast("Select media first.",true);return}try{await api("/media/"+mid+"/audio",{method:"POST"});toast("Audio extracted.");}catch(e){toast(e.message,true)}});
$("transcribe-audio").addEventListener("click",async()=>{const mid=$("subtitle-media").value||selectedMedia?.media_id;if(!mid){toast("Select media first.",true);return}try{await api("/media/"+mid+"/transcript",{method:"POST"});toast("Transcription completed.");await loadSubtitleTracks();await loadWorkspace()}catch(e){toast(e.message,true)}});
$("open-transcript").addEventListener("click",async()=>{const id=$("transcript-select").value;if(!id||!selectedMedia){toast("Select a transcript revision.",true);return}showView("studio");$("editor-transcript").value=id;$("transcript-select").value=id;await renderDialogue()});
$("transcript-select").addEventListener("change",()=>{$("editor-transcript").value=$("transcript-select").value;pendingOffsetPreview=null;$("apply-offset").disabled=true;renderDialogue()});
$("editor-transcript").addEventListener("change",()=>{$("transcript-select").value=$("editor-transcript").value;pendingOffsetPreview=null;$("apply-offset").disabled=true;renderDialogue()});$("editor-translation").addEventListener("change",renderDialogue);$("edit-dialogue").addEventListener("click",()=>{if(!currentTranscript)return;editingDialogue=true;renderDialogue()});$("cancel-dialogue-edit").addEventListener("click",()=>{editingDialogue=false;renderDialogue()});$("save-transcript-revision").addEventListener("click",saveTranscriptRevision);$("save-translation-revision").addEventListener("click",saveTranslationRevision);
$("translate-button").addEventListener("click",async()=>{const tid=$("editor-transcript").value;if(!selectedMedia||!tid){toast("Select a transcript revision first.",true);return}const target=$("target-language").value;try{await api("/media/"+selectedMedia.media_id+"/transcripts/"+tid+"/translations",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({target_language:target})});toast("Translation created.");translations=await api("/media/"+selectedMedia.media_id+"/translations");fillRevisionSelectors();await renderDialogue()}catch(e){toast(e.message,true)}});

$("voice-refresh").addEventListener("click",refreshVoiceView);$("voice-media").addEventListener("change",refreshVoiceView);
async function watchJob(mediaId,jobId){
 let job;
 do{job=await api("/media/"+mediaId+"/jobs/"+jobId);renderJob(job);if(job.status==="queued"||job.status==="running")await new Promise(resolve=>setTimeout(resolve,1200));}while(job.status==="queued"||job.status==="running");
 await refreshVoiceView();return job;
}
async function submitAndWatchJob(mediaId,path,payload){const job=await api("/media/"+mediaId+"/jobs/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});await loadJobsView();return watchJob(mediaId,job.job_id)}
function renderJob(job){
 const host=$("processing-jobs");let row=host.querySelector('[data-job-id="'+CSS.escape(job.job_id)+'"]');if(!row){row=safe(host,"article","processing-job");row.dataset.jobId=job.job_id;}
 row.replaceChildren();const top=safe(row,"div","processing-job-top");safe(top,"b","",job.stage.replaceAll("_"," "));safe(top,"span","job-status status-"+job.status,job.status);
 safe(row,"p","processing-job-message",job.error_message||job.message||"");const progress=safe(row,"progress","job-progress");progress.max=100;
 const terminal=["succeeded","failed","cancelled"].includes(job.status),kind=job.metadata?.kind;
 const hasMeasuredProgress=terminal||(kind==="voice"&&job.progress>1);
 if(hasMeasuredProgress)progress.value=job.progress;else progress.removeAttribute("value");
 const label=hasMeasuredProgress?job.progress+"% · "+fmtDate(job.updated_at):(job.message||"Working…")+" · "+fmtDate(job.updated_at);
 safe(row,"small","job-progress-label",label);
 const actions=safe(row,"div","processing-job-actions");
 if(job.status==="queued"||job.status==="running"){const cancel=safe(actions,"button","text-button","Cancel");cancel.addEventListener("click",async()=>{cancel.disabled=true;try{await api("/media/"+job.media_id+"/jobs/"+job.job_id+"/cancel",{method:"POST"});await loadJobsView()}catch(e){toast(e.message,true)}})}
 if(job.status==="failed"||job.status==="cancelled"){const retry=safe(actions,"button","text-button","Retry");retry.addEventListener("click",async()=>{retry.disabled=true;try{const next=await api("/media/"+job.media_id+"/jobs/"+job.job_id+"/retry",{method:"POST"});watchJob(job.media_id,next.job_id)}catch(e){toast(e.message,true)}})}
}
async function loadJobsView(){const mid=$("voice-media").value,host=$("processing-jobs");host.replaceChildren();if(!mid){safe(host,"div","empty-state","Select a media asset to view processing activity.");return}try{const jobs=await api("/media/"+mid+"/jobs");if(!jobs.length)safe(host,"div","empty-state","No processing jobs yet.");jobs.forEach(renderJob)}catch(e){safe(host,"div","empty-state","Could not load processing activity: "+e.message)}}
$("generate-voices").addEventListener("click",async()=>{const mid=$("voice-media").value,tid=$("voice-translation").value,voice=$("voice-default-model").value,button=$("generate-voices");if(!mid||!tid||!voice){toast("Select media, a translation revision and an installed voice.",true);return}button.disabled=true;button.textContent="Queueing…";try{const job=await submitAndWatchJob(mid,"voice-generation/"+tid,{default_voice_id:voice});if(job.status==="succeeded"){toast("Voice generation completed.");await refreshVoiceView();$("mix-voice-revision").value=job.metadata.result.voice_revision_id}else toast(job.error_message||"Voice generation did not complete.",true)}catch(e){toast(e.message,true)}finally{button.disabled=false;button.textContent="Generate dubbed dialogue"}});
$("create-audio-mix").addEventListener("click",async()=>{const mid=$("voice-media").value,revision=$("mix-voice-revision").value,button=$("create-audio-mix");if(!mid||!revision){toast("Select a generated voice revision first.",true);return}button.disabled=true;button.textContent="Queueing mix…";try{const job=await submitAndWatchJob(mid,"mix/"+revision,{background_mode:$("mix-background-mode").value,dialogue_gain_db:Number($("mix-dialogue-gain").value),background_gain_db:Number($("mix-background-gain").value),ducking_strength:$("mix-ducking").value,target_loudness_lufs:Number($("mix-loudness").value),true_peak_db:Number($("mix-peak").value)});if(job.status==="succeeded"){const mixId=job.metadata.result.mix_id;localStorage.setItem("dubx:lastMix:"+mid,mixId);$("mix-preview").src=API+"/media/"+mid+"/mixes/"+mixId+"/audio";$("mix-preview").load();$("mix-summary").textContent="Mix ready · "+fmtDuration(job.metadata.result.duration_seconds);toast("Soundtrack mix created.")}else toast(job.error_message||"Mix did not complete.",true)}catch(e){toast(e.message,true)}finally{button.disabled=false;button.textContent="Create soundtrack mix"}});
$("render-export").addEventListener("click",async()=>{const mid=$("voice-media").value,mixId=mid&&localStorage.getItem("dubx:lastMix:"+mid),button=$("render-export");if(!mid||!mixId){toast("Create a soundtrack mix before rendering.",true);return}button.disabled=true;button.textContent="Queueing render…";try{const job=await submitAndWatchJob(mid,"render/"+mixId,{mix_id:mixId,video_crf:Number($("export-crf").value),preset:$("export-preset").value,audio_bitrate:$("export-bitrate").value});if(job.status==="succeeded"){const result=job.metadata.result,host=$("export-current");host.replaceChildren();safe(host,"p","panel-hint","Export completed · "+fmtDuration(result.duration_seconds));const link=safe(host,"a","btn btn-primary","Download dubbed video");link.href=API+"/media/"+mid+"/exports/"+result.render_id+"/video";link.download="dubx-"+result.render_id+".mp4";await refreshVoiceView();toast("Dubbed video rendered.")}else toast(job.error_message||"Video render did not complete.",true)}catch(e){toast(e.message,true)}finally{button.disabled=false;button.textContent="Render dubbed video"}});
$("jobs-refresh").addEventListener("click",loadJobsView);

$("settings-media").addEventListener("change",loadSettings);
$("save-settings").addEventListener("click",async()=>{const mid=$("settings-media").value;if(!mid){toast("Select media first.",true);return}try{await api("/media/"+mid+"/settings/dubbing",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({lip_sync_enabled:$("lip-sync-toggle").checked})});toast("Settings saved.")}catch(e){toast(e.message,true)}});
document.querySelectorAll(".studio-tab").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".studio-tab").forEach(x=>x.classList.toggle("active",x===b));const tab=b.dataset.studioTab;if(tab==="subtitles"){showView("subtitles");syncSelector("subtitle")}else if(tab==="voices"){showView("voices");syncSelector("voice")}else if(tab==="edit"){showView("studio")}else if(tab==="exports"){showView("voices");syncSelector("voice")}}));
loadAll();