/* PICTORA_CHARACTER_STUDIO_V1
 * Consolidates the existing character studio controls. Only the admitted kneel
 * uses a machine-verified depth map. Every other imported pose is TEXT ONLY.
 * Does not upload references, override files, or silently change a checkpoint.
 */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const KEY = 'pictora-character-studio-v1';
  const MARK_BEGIN = '[PICTORA_CHARACTER_STUDIO_V1_BEGIN]';
  const MARK_END = '[PICTORA_CHARACTER_STUDIO_V1_END]';
  let catalog = null, ui = null;
  const elem = (tag, cls, content='') => {
    const x = document.createElement(tag);
    if (cls) x.className = cls;
    if (content) x.textContent = content;
    return x;
  };
  const textOnly = s => String(s||'').replace(/[\u0000-\u001f]+/g,' ').trim();
  const scrub = text => String(text||'')
    .replace(/\[PICTORA_CHARACTER_STUDIO_V1_BEGIN\][\s\S]*?\[PICTORA_CHARACTER_STUDIO_V1_END\]/g,'')
    .replace(/\[PICTORA_(?:POSE|CANON|STYLE)_TEXT_BEGIN\][\s\S]*?\[PICTORA_(?:POSE|CANON|STYLE)_TEXT_END\]/g,'')
    .trim();
  function saved() {try{return JSON.parse(localStorage.getItem(KEY)||'null')}catch(_){return null}}
  function state(){
    return Object.fromEntries(Object.entries(ui.controls).map(([key,field])=>[key,field.value]));
  }
  function loadState(s){
    if(!s||typeof s!=='object')return;
    for(const [key,field] of Object.entries(ui.controls)){
      if(typeof s[key]==='string'&&[...field.options].some(x=>x.value===s[key]))field.value=s[key];
    }
    describe();
  }
  function chosen(group,id){
    return (catalog[group]||[]).find(row=>row.id===id)||null;
  }
  function layer(id){return catalog.identity[id]||''}
  function assemble(st){
    const pose=chosen('poses',st.pose), camera=chosen('cameras',st.camera), outfit=chosen('wardrobes',st.wardrobe);
    const expression=chosen('expressions',st.expression),setting=chosen('settings',st.setting),style=chosen('styles',st.style);
    // PICTORA_SINGLE_FRAME_V1
    const singleFrame=st.route==='text'||st.route==='img2img';
    const identity=singleFrame
      ? layer(st.identity).replace(/,\s*identical character design in every image\b/i,'')
      : layer(st.identity);
    const pieces=[
      singleFrame?'One adult character in one continuous image, one scene, one camera viewpoint':'',
      identity,pose?.text,camera?.text,outfit?.text,expression?.text,setting?.text,style?.text
    ].filter(Boolean).map(textOnly);
    const neg=[
      singleFrame?'triptych, split screen, comic panels, contact sheet, tiled layout, repeated frames, duplicate subject':'',
      st.identity==='legacy_backup'?catalog.identity.legacy_negative:'',pose?.negative||'',
      'extra limbs, disconnected hands, cropped head, cropped feet, identity drift, wrong camera orientation'
    ].filter(Boolean).map(textOnly);
    return {positive:pieces.join(', '), negative:neg.join(', ')};
  }
  function connectedFiles(){
    return [...document.querySelectorAll('input[type=file]')].filter(input=>input.files?.length).map(input=>input.id||'file');
  }
  function check(st){
    if(!catalog)return 'Character catalogue has not loaded.';
    const pose=chosen('poses',st.pose);
    if(!pose)return 'Select a pose first.';
    if(!chosen('cameras',st.camera))return 'Select a camera.';
    for(const key of ['wardrobe','expression','setting','style'])if(!chosen(
      {wardrobe:'wardrobes',expression:'expressions',setting:'settings',style:'styles'}[key],st[key]))return `Missing ${key} choice.`;
    if(!layer(st.identity))return 'Select a character identity.';
    if((st.route==='text'||st.route==='img2img') &&
       (window.__pictoraMasterPairV5||window.__pictoraMasterPairV8||$('poseRef')?.files?.length||$('identityRef')?.files?.length))
      return 'Existing pose/FaceID references are active outside this studio plan. Clear them before using the consolidated route.';
    if(st.route==='depth'){
      if(st.pose!==catalog.verified_depth.id)return 'The depth map was verified for Upright Open Kneel only. Pick that pose or use Text only.';
      if(st.camera!=='front_kneel')return 'That depth map locks a front kneeling camera. Choose Front kneel camera or Text only.';
      if(connectedFiles().length)return 'Clear manually attached images before verified-depth rendering.';
      if(window.__pictoraMasterPairV5||window.__pictoraMasterPairV8)return 'Clear the V5/V8 master pair before verified-depth rendering.';
      if($('studioCheckpoint')?.value!==catalog.verified_depth.checkpoint || $('studioMode')?.value!=='generate')
        return 'Set the tested Krea2 checkpoint and Generate mode before depth rendering.';
    } else if(st.route==='img2img'){
      if($('studioMode')?.value!=='image_to_image'||!$('studioSource')?.files?.length)return 'Img2img requires Image to Image mode and a selected source image.';
    } else if(st.route==='text'){
      if($('studioMode')?.value!=='generate')return 'Choose Generate mode for text-only character studio.';
      if($('poseRef')?.files?.length && /krea2/i.test($('studioCheckpoint')?.value||''))return 'Krea Generate ignores uploaded pose references. Clear the upload or choose a verified-depth route.';
    } else return 'Choose a valid render lane.';
    const text=assemble(st);
    if(text.positive.length>3900||text.negative.length>1900)return 'Compiled prompts exceed Pictora limits. Shorten the selection.';
    const userPrompt=$('studioPrompt')?.value||'';
    if(userPrompt.includes('[PICTORA_MASTER_LIBRARY_PRESET_BEGIN]')||($('studioNegative')?.value||'').includes('[PICTORA_MASTER_LIBRARY_PRESET_BEGIN]'))
      return 'An old combined preset is still in the prompt. Remove it before rendering.';
    return '';
  }
  function renderLane(st){
    return st.route==='depth'?'VERIFIED DEPTH · one front-kneel map':
      st.route==='img2img'?'IMG2IMG · pixels from source, pose not guaranteed':'TEXT ONLY · no pose image attached';
  }
  function describe(){
    if(!ui||!catalog)return;
    const st=state(); const problem=check(st); const built=assemble(st);
    ui.badge.textContent=renderLane(st);
    ui.badge.dataset.route=st.route;
    ui.notice.textContent=problem||'Ready for local rendering. Look, wardrobe and expression change independently.';
    ui.notice.dataset.ok=String(!problem);
    ui.preview.textContent='POSITIVE\n'+built.positive+'\n\nNEGATIVE\n'+built.negative;
    ui.render.disabled=Boolean(problem);
    try{localStorage.setItem(KEY,JSON.stringify(st))}catch(_){ }
    window.__pictoraCharacterStudioPending=null;
  }
  function keepText(st, values){
    const before=$('studioPrompt'), avoid=$('studioNegative');
    if(!before||!avoid)return;
    const prefix=MARK_BEGIN+'\n', suffix='\n'+MARK_END;
    before.value=(scrub(before.value)+'\n'+prefix+values.positive+suffix).trim();
    avoid.value=(scrub(avoid.value)+'\n'+prefix+values.negative+suffix).trim();
    for(const el of [before,avoid])el.dispatchEvent(new Event('input',{bubbles:true}));
  }
  function applyToRender(settings){
    const st=window.__pictoraCharacterStudioPending;
    if(!st)return settings;
    const error=check(st);
    if(error)throw Error('Character Studio: '+error);
    const compiled=assemble(st);
    const provenance={schema:'dio.pictora.character_studio_selection.v1',
      choices:{...st},route:st.route,
      claim:st.route==='depth'?'verified_pinned_depth_input':'text_only_or_image_source_not_pose_locked'};
    if(st.route!=='depth'){
      settings.prompt=compiled.positive;
      settings.negative_prompt=compiled.negative;
    }
    settings.character_studio=provenance;
    return settings;
  }
  function beforeClick(){
    if(!ui)return;
    const st=state(), error=check(st);
    if(error){ui.notice.textContent=error;ui.notice.dataset.ok='false';return;}
    if(st.route==='depth'){
      const depth=$('pictoraDepthPose');
      if(!depth){ui.notice.textContent='Existing editable-depth lane is missing. Nothing queued.';return;}
      depth.value=catalog.verified_depth.id;
      depth.dispatchEvent(new Event('change',{bubbles:true}));
    }else{
      const depth=$('pictoraDepthPose');
      if(depth){depth.value='';depth.dispatchEvent(new Event('change',{bubbles:true}));}
    }
    window.__pictoraCharacterStudioPending={...st};
    $('studioRender').click();
    window.__pictoraCharacterStudioPending=null;
  }
  function build(root){
    const header=elem('div','pc-head');
    header.append(elem('h2','', '✦ Lilith · Character Studio'),elem('p','', 'One scene, seven independent controls. Real conditioning is labelled separately from prompt wording.'));
    const badge=elem('span','pc-badge','TEXT ONLY');header.append(badge);root.append(header);
    const grid=elem('div','pc-grid');root.append(grid);
    const controls={};
    const selections=[
      ['identity','Character identity',[['canon_pictora','Lilith · Pictora canon text'],['legacy_backup','Succubus Locked · original text canon']]],
      ['pose','Body pose',catalog.poses.map(p=>[p.id,p.label+' · '+(p.control==='verified_depth'?'DEPTH AVAILABLE':'text only')])],
      ['camera','Camera & framing',catalog.cameras.map(p=>[p.id,p.text.slice(0,115)])],
      ['wardrobe','Wardrobe',catalog.wardrobes.map(p=>[p.id,p.text.slice(0,110)])],
      ['expression','Expression',catalog.expressions.map(p=>[p.id,p.text.slice(0,110)])],
      ['setting','Environment',catalog.settings.map(p=>[p.id,p.text.slice(0,110)])],
      ['style','Art style',catalog.styles.map(p=>[p.id,p.text.slice(0,120)])],
      ['route','Render conditioning', [['text','Text only (no image pose lock)'],['depth','Verified depth · upright kneel 00003'],['img2img','Img2img · actual source pixels']]],
    ];
    for(const [key,label,choices] of selections){
      const wrap=elem('label','pc-field');wrap.append(elem('span','',label));
      const select=elem('select','');select.id='pc-'+key;
      for(const [id,description]of choices)select.add(new Option(description,id));
      if(key==='pose')select.value='kneel_upright_open_00003_v1';
      if(key==='camera')select.value='front_kneel';
      if(key==='route')select.value='depth';
      if(key==='style')select.value='pictora_glossy';
      if(key==='pose' || key==='camera'){
        const finder=elem('input','pc-search');finder.type='search';finder.placeholder='Find '+key+'…';
        finder.setAttribute('aria-label','Search '+key+' options');
        wrap.append(finder);
        finder.addEventListener('input',()=>{
          const selected=select.value;
          const query=finder.value.toLocaleLowerCase().trim();
          select.replaceChildren();
          for(const [id,label] of choices){
            if(id===selected||!query||label.toLocaleLowerCase().includes(query))select.add(new Option(label,id));
          }
          select.value=selected;
        });
      }
      select.addEventListener('change',()=>{
        if(key==='route' && select.value==='depth'){
          controls.pose.value='kneel_upright_open_00003_v1';controls.camera.value='front_kneel';
        }
        describe();
      });
      controls[key]=select;wrap.append(select);grid.append(wrap);
    }
    const actions=elem('div','pc-actions');
    const mk=(title,fn)=>{let b=elem('button','pc-btn',title);b.type='button';b.addEventListener('click',fn);actions.append(b);return b;};
    const notice=elem('p','pc-notice');notice.setAttribute('role','status');
    const preview=elem('pre','pc-preview');
    const detail=elem('details','pc-details');detail.append(elem('summary','', 'Inspect exact compiled text'),preview);
    const render=mk('Render selected setup',beforeClick);
    mk('Set Krea2 + Generate',()=>{
      const select=$('studioCheckpoint'),name=catalog.verified_depth.checkpoint;
      if(![...select.options].some(opt=>opt.value===name&&!opt.disabled)){notice.textContent='Tested Krea2 checkpoint unavailable.';return;}
      select.value=name;select.dispatchEvent(new Event('change',{bubbles:true}));
      $('studioMode').value='generate';$('studioMode').dispatchEvent(new Event('change',{bubbles:true}));describe();
    });
    mk('Apply text to prompt',()=>{const st=state();if(st.route==='depth'){notice.textContent='Depth rendering uses backend-verified layers. No manual prompt paste needed.';return;}
      if(check(st)){notice.textContent=check(st);return;}keepText(st,assemble(st));notice.textContent='Text applied to editor. This does not attach a pose map.';});
    const savedChoices=elem('select','pc-saved');savedChoices.setAttribute('aria-label','Saved character setups');
    const refreshSaved=()=>{
      const selected=savedChoices.value;
      savedChoices.replaceChildren(new Option('Choose a saved scene',''));
      try {for(let i=0;i<localStorage.length;i++){
        const key=localStorage.key(i);if(key?.startsWith('pictora-character-setup-'))savedChoices.add(new Option(key.slice('pictora-character-setup-'.length),key));
      }}catch(_){ }
      if([...savedChoices.options].some(x=>x.value===selected))savedChoices.value=selected;
    };
    mk('Save setup',()=>{
      const name=prompt('Save setup as:', 'Lilith scene');if(!name)return;
      const data={schema:'dio.pictora.character_studio_setup.v1',name:name.slice(0,80),choices:state()};
      try{localStorage.setItem('pictora-character-setup-'+name,JSON.stringify(data));refreshSaved();notice.textContent='Saved scene setup in this browser. Use Export to make it portable.'}catch(_){notice.textContent='Browser storage failed. Use Export.'}
    });
    refreshSaved();actions.append(savedChoices);
    mk('Load saved',()=>{
      try{const item=JSON.parse(localStorage.getItem(savedChoices.value)||'null');
        if(item?.schema!=='dio.pictora.character_studio_setup.v1')throw Error('Choose a saved scene');
        loadState(item.choices);notice.textContent='Saved scene loaded. Review controls before rendering.';
      }catch(error){notice.textContent=error.message;}
    });
    mk('Export setup',()=>{
      const data={schema:'dio.pictora.character_studio_setup.v1',choices:state(),exported_at:new Date().toISOString()};
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const a=document.createElement('a');a.href=url;a.download='lilith-character-setup.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
    });
    const file=elem('input','');file.type='file';file.accept='application/json,.json';file.hidden=true;
    file.addEventListener('change',async()=>{try{const parsed=JSON.parse(await file.files[0].text());
      if(parsed.schema!=='dio.pictora.character_studio_setup.v1')throw Error('Unexpected setup schema');
      loadState(parsed.choices);notice.textContent='Setup loaded. Review conditioning before rendering.';
    }catch(e){notice.textContent='Import refused: '+e.message}file.value='';});root.append(file);
    mk('Import setup',()=>file.click());
    root.append(actions,notice,detail);
    ui={controls,render,notice,badge,preview};
    const previous=saved();if(previous)loadState(previous);else describe();
    ['studioMode','studioCheckpoint','studioSource'].forEach(id=>$(id)?.addEventListener('change',describe));
    return ui;
  }
  async function init(){
    const target=$('studioHead');if(!target)return;
    const root=elem('section','pictora-cockpit');root.id='pictoraCharacterStudioV1';
    target.insertAdjacentElement('afterend',root);
    root.textContent='Loading Character Studio…';
    try{
      const res=await fetch('/character-studio-catalog.json',{cache:'no-store'});
      if(!res.ok)throw Error('HTTP '+res.status);
      catalog=await res.json();
      if(catalog.schema!=='dio.pictora.character_studio.catalog.v1')throw Error('Unrecognized character catalogue');
      // Exact front-kneel camera exists only for the validated depth map.
      catalog.cameras.unshift({id:'front_kneel',text:'Front kneeling camera locked to the validated 00003 depth map'});
      root.replaceChildren();build(root);
      window.__pictoraCharacterStudioBeforeRenderV1=applyToRender;
      window.__pictoraCharacterStudioDepthV1=()=>{
        const st=window.__pictoraCharacterStudioPending;
        return st&&st.route==='depth'?{...st}:null;
      };
    }catch(e){root.textContent='Character Studio unavailable: '+e.message+' · old Pictora controls remain usable.';}
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
