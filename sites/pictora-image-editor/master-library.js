/* Pictora Master Library v1. A review/prompt-preset UI, NOT an image conditioning path. */
(() => {
  'use strict';
  // PICTORA_INDEPENDENT_TEXT_V1
  const poseRecipes = {"none": {"label": "No pose wording", "positive": "", "negative": ""}, "standing_front": {"id": "standing_front", "label": "Standing · full body", "positive": "Front-facing neutral standing pose, both feet planted and apart, legs uncrossed, arms relaxed slightly away from the sides, head and both feet in frame", "negative": "", "control": "text_only", "sources": ["standing_full_frontal_arms_down_realistic_pure.json", "standing_full_frontal_centered_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "standing_offset": {"id": "standing_offset", "label": "Standing · staggered feet", "positive": "Front-facing standing pose, one foot slightly ahead of the other without crossing, arms relaxed at the sides, full-body framing", "negative": "", "control": "text_only", "sources": ["standing_front_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "standing_side": {"id": "standing_side", "label": "Standing · side profile", "positive": "Strict side profile, head and torso in profile, balanced stance, both feet in frame", "negative": "", "control": "text_only", "sources": ["standing_side_profile_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "standing_side_three_quarter": {"id": "standing_side_three_quarter", "label": "Standing · side three-quarter", "positive": "Side three-quarter camera, torso angled away from full front, natural weight shift, one arm relaxed, full-body framing", "negative": "", "control": "text_only", "sources": ["standing_side_three_quarter_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "standing_front_three_quarter": {"id": "standing_front_three_quarter", "label": "Standing · front three-quarter", "positive": "Front three-quarter camera, torso slightly turned, gaze toward camera, one foot slightly forward, arms relaxed, full-body framing", "negative": "", "control": "text_only", "sources": ["standing_three_quarter_looking_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "standing_rear": {"id": "standing_rear", "label": "Standing · straight rear", "positive": "Camera directly behind, shoulders and hips square to the rear, natural balanced stance, both feet in frame", "negative": "", "control": "text_only", "sources": ["standing_rear_full_anime_pure_nude_anatomy.json", "standing_rear_full_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "standing_rear_three_quarter": {"id": "standing_rear_three_quarter", "label": "Standing · rear three-quarter", "positive": "Camera behind and slightly to one side, head aligned with torso, weight balanced, both legs and feet visible", "negative": "", "control": "text_only", "sources": ["standing_rear_three_quarter_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "rear_three_quarter": {"id": "rear_three_quarter", "label": "Standing · rear look-back", "positive": "Camera behind and to one side, head turned naturally over one shoulder toward camera, one arm relaxed, full-body framing", "negative": "", "control": "text_only", "sources": ["rear_over_shoulder_anime_pure_nude_anatomy.json", "standing_rear_over_shoulder_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "portrait_rear_three_quarter": {"id": "portrait_rear_three_quarter", "label": "Portrait · rear look-back", "positive": "Tight head-and-upper-body portrait from rear three-quarter view, head turns over one shoulder toward camera", "negative": "", "control": "text_only", "sources": ["portrait_rear_three_quarter_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "walk_forward": {"id": "walk_forward", "label": "Walking · forward stride", "positive": "Full-body walking pose, one foot stepping forward without crossing, natural opposing arm swing, both feet in frame", "negative": "", "control": "text_only", "sources": ["walking_anime_pure_nude_anatomy.json", "dwpose_audit/pose_walking_toward.jpg"], "basis": "archived_prompt_geometry"}, "kneel_upright_open_00003_v1": {"id": "kneel_upright_open_00003_v1", "label": "Kneeling · upright open 00003", "positive": "Centered front-facing kneel, torso upright, both knees grounded and clearly separated, both feet tucked behind and visible, arms relaxed along the outer thighs, both knees and head in frame", "negative": "", "control": "validated_depth_api_only", "sources": ["lilith_open_kneel_00003_canon065_00001_.png", "kneel_upright_open_00003_v1.zip"], "basis": "validated_render"}, "kneel_front_depth_v1": {"id": "kneel_front_depth_v1", "label": "Kneeling · hands on thighs", "positive": "Centered front-facing wide kneel, both hands resting on top of the thighs, both knees fully in frame, lower legs folded behind", "negative": "", "control": "validated_depth_api_only", "sources": ["lilith_kneel_canon065_ab_00001_.png"], "basis": "validated_render"}, "kneel_one_knee": {"id": "kneel_one_knee", "label": "Kneeling · one knee down", "positive": "Side-front camera, one knee grounded and opposite foot planted, torso upright, one hand supported on the raised thigh, both feet in frame", "negative": "", "control": "text_only", "sources": ["kneeling_floor_realistic_pure.json", "kneeling_floor_side_front_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "kneel_folded_side": {"id": "kneel_folded_side", "label": "Kneeling · side folded", "positive": "Side three-quarter view, both knees grounded, lower legs folded behind, hips lowered toward heels, torso upright, feet in frame", "negative": "", "control": "text_only", "sources": ["kneeling_side_folded_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "kneel_hands_behind_head": {"id": "kneel_hands_behind_head", "label": "Kneeling · hands behind head", "positive": "Kneeling with both hands behind the head and elbows angled outward, torso upright", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_kneeling_hands_behind_head.jpg"], "basis": "reference_label_draft"}, "low_crouch": {"id": "low_crouch", "label": "Squat · wide stance", "positive": "Full-body front view, low balanced squat, both knees bent and apart, both feet flat and fully in frame, arms relaxed", "negative": "", "control": "text_only", "sources": ["wide_stance_squat_anime_pure.json", "wide_stance_squat_realistic_pure.json", "wide_stance_squat_realistic_pure_fullbody.json"], "basis": "archived_prompt_geometry"}, "seated": {"id": "seated", "label": "Seated · edge of seat", "positive": "Seated upright at the edge of a seat, hips supported, knees together, hands on knees, full-body framing", "negative": "", "control": "text_only", "sources": ["sitting_on_bed_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "seated_crossed": {"id": "seated_crossed", "label": "Seated · crossed legs", "positive": "Seated upright, one thigh crossing over the other, hands resting together on the upper knee, hips supported by seat, feet in frame", "negative": "", "control": "text_only", "sources": ["seated_crossed_leg_anime_pure_nude_anatomy.json", "dwpose_audit/pose_seated_chair_crossed.jpg"], "basis": "archived_prompt_geometry"}, "seated_side": {"id": "seated_side", "label": "Seated · side view", "positive": "Side view of a seated figure, hips supported, knees naturally bent", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_seated_side.jpg"], "basis": "reference_label_draft"}, "seated_floor": {"id": "seated_floor", "label": "Seated · floor cross-legged", "positive": "Seated on the floor, legs crossed in front, torso upright", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_seated_floor_crossed.jpg"], "basis": "reference_label_draft"}, "overhead_supine": {"id": "overhead_supine", "label": "Reclining · overhead supine", "positive": "Camera directly overhead, lying on the back, head at top of frame and feet at bottom, knees bent and apart, arms alongside the body, whole figure in frame", "negative": "", "control": "text_only", "sources": ["lying_on_back_anime_pure_nude_anatomy.json", "lying_on_back_anime_pure_nude_spread.json", "lying_on_back_anime_pure_nude_spread_v2.json"], "basis": "archived_prompt_geometry"}, "side_recline": {"id": "side_recline", "label": "Reclining · side supported", "positive": "Lying fully on one side, one leg naturally folded over the other, head supported by one hand, whole figure visible", "negative": "", "control": "text_only", "sources": ["lying_on_side_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "side_recline_front": {"id": "side_recline_front", "label": "Reclining · front three-quarter", "positive": "Lying on one side with body supported, camera from front three-quarter, head supported on one hand, one leg folded over the other, full-body framing", "negative": "", "control": "text_only", "sources": ["lying_side_front_three_quarter_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "side_recline_rear": {"id": "side_recline_rear", "label": "Reclining · rear three-quarter", "positive": "Lying on one side partly turned toward the floor, rear three-quarter camera, legs extend away, head turns toward camera over shoulder", "negative": "", "control": "text_only", "sources": ["lying_side_rear_three_quarter_anime_pure_nude_anatomy.json", "dwpose_audit/pose_rear_reclining.jpg"], "basis": "archived_prompt_geometry"}, "side_curl": {"id": "side_curl", "label": "Reclining · curled side", "positive": "Lying on one side, both knees bent and drawn forward, legs layered naturally, head supported near one arm, side-rear three-quarter framing", "negative": "", "control": "text_only", "sources": ["lying_side_curled_anime_pure_nude_anatomy.json"], "basis": "archived_prompt_geometry"}, "prone_lookback": {"id": "prone_lookback", "label": "Reclining · elbow-supported look-back", "positive": "Reclining with upper body supported on elbows, lower legs extended, head turned toward the camera over one shoulder", "negative": "", "control": "text_only", "sources": ["lying_on_bed_realistic_pure.json", "lying_on_bed_looking_back_realistic_pure.json"], "basis": "archived_prompt_geometry"}, "recline_hands_behind_head": {"id": "recline_hands_behind_head", "label": "Reclining · hands behind head", "positive": "Reclined with both hands behind the head, elbows angled outward, torso supported", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_reclining_hands_behind_head.jpg"], "basis": "reference_label_draft"}, "hands_on_hips": {"id": "hands_on_hips", "label": "Standing · hands on hips", "positive": "Standing with hands on hips and elbows angled outward, full-body framing", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_hands_on_hips.jpg"], "basis": "reference_label_draft"}, "standing_hand_to_chest": {"id": "standing_hand_to_chest", "label": "Standing · hand near upper chest", "positive": "Standing upright with one hand raised near the upper chest and the other arm relaxed", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_standing_hand_to_chest.jpg"], "basis": "reference_label_draft"}, "standing_arms_raised": {"id": "standing_arms_raised", "label": "Standing · hands raised to hair", "positive": "Standing upright with arms raised and hands near the hair", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_standing_hair_up.jpg"], "basis": "reference_label_draft"}, "standing_side_arms_raised": {"id": "standing_side_arms_raised", "label": "Standing · profile hands raised", "positive": "Side view, standing upright with arms raised and hands near the hair", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_standing_side_hair_up.jpg"], "basis": "reference_label_draft"}, "portrait_hand_near_face": {"id": "portrait_hand_near_face", "label": "Portrait · hand near face", "positive": "Head-and-shoulders portrait with one hand raised near the face", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_portrait_hand_near_face.jpg"], "basis": "reference_label_draft"}, "mirror_look": {"id": "mirror_look", "label": "Portrait · mirror look", "positive": "Figure oriented toward a mirror, gaze directed toward the reflection, framing includes the mirror", "negative": "", "control": "text_only", "sources": ["dwpose_audit/pose_mirror_look.jpg"], "basis": "reference_label_draft"}, "floor_hand_knee_support": {"id": "floor_hand_knee_support", "label": "Floor · hands and knees", "positive": "Hands and knees support the body on the floor, head turns to look back, full-body framing", "negative": "", "control": "text_only", "sources": ["on_all_fours_rear_realistic_pure.json"], "basis": "archived_prompt_geometry"}};
  const styleRecipes = {
    keep: {label:'No style wording', checkpoint:null, positive:'', negative:'', defaults:{}},
    realism: {label:'Realism wording', checkpoint:'nudeFashionV1Krea2_v10_full_bf16.safetensors', positive:'polished photorealistic dark fantasy character rendering, soft controlled studio lighting, natural skin tones, detailed dark hair and wing membranes, rich shadow gradients', negative:'anime, cartoon, rough sketch, chibi, hand-painted cel shading', defaults:{studioWidth:'832',studioHeight:'1248',studioSteps:'10',studioCfg:'1.0',studioSampler:'euler',studioScheduler:'simple',studioDenoise:'1'}},
    anime: {label:'Anime wording', checkpoint:'meinamix_meinaV11.safetensors', positive:'high quality 2D dark fantasy anime illustration applied consistently to the ENTIRE FULL-BODY SCENE, smooth luminous peach skin, polished clean line art, graceful anime shading, delicate anime facial features without a portrait crop, glossy flowing hair, crisp wings and coherent limb shading, maintain the pose and camera composition exactly as described', negative:'photograph, live action, skin pores, 3D render, CGI, messy linework, rough sketch, chibi', defaults:{studioWidth:'832',studioHeight:'1248',studioSteps:'34',studioCfg:'6.0',studioSampler:'dpmpp_2m',studioScheduler:'karras',studioDenoise:'1'}}
  };
  const $ = id => document.getElementById(id);
  function create(tag, attrs={}, text) {
    const el = document.createElement(tag);
    for (const [k,v] of Object.entries(attrs)) { if (k === 'className') el.className=v; else el.setAttribute(k,v); }
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function mount() {
    const render = $('studioRender');
    if (!render || $('pictoraMasterLibrary')) return;
    const panel = create('section',{id:'pictoraMasterLibrary',style:'border:1px solid #534a58;border-radius:12px;padding:16px;margin:16px 0;background:#201c26;color:#eee'});
    panel.append(create('h3',{},'🦇 Master Library · Independent prompt layers'));
    panel.append(create('p',{},'Pose, character and style wording are separate. These controls do not attach images, change the checkpoint or activate pose conditioning.'));
    const controls = create('div',{style:'display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end'});
    const character = create('select',{id:'masterCharacterPreset',style:'max-width:310px;padding:8px'});
    character.append(create('option',{value:'none'},'No character identity preset'));
    character.append(create('option',{value:'loading'},'Loading character canons…'));
    character.value='loading'; character.disabled=true;
    let characterRecipes={};
    const pose = create('select',{id:'masterPosePreset',style:'max-width:260px;padding:8px'});
    for (const [key,v] of Object.entries(poseRecipes)) pose.append(create('option',{value:key},v.label));
    const style = create('select',{id:'masterStylePreset',style:'max-width:260px;padding:8px'});
    for (const [key,v] of Object.entries(styleRecipes)) style.append(create('option',{value:key},v.label));
    const filter = create('select',{id:'masterAssetFilter',style:'padding:8px'});
    for (const [key,v] of [['nominated','Curated nominations'],['all','All indexed assets'],['Nude','Nude'],['black_bat_lingerie','Black bat lingerie'],['crimson_corset','Crimson corset'],['virgin_killer','Virgin killer']]) filter.append(create('option',{value:key},v));
    // PICTORA_EXACT_POSES_FILTER
    filter.append(create('option',{value:'lilith_realistic_exact_poses'},'Lilith · Exact Poses Gallery'));
    const search = create('input',{id:'masterAssetSearch',type:'search',placeholder:'Search filenames / pose...',style:'padding:8px;max-width:240px'});
    const apply = create('button',{type:'button',id:'masterApplyPreset',style:'padding:10px;cursor:pointer'},'Apply pose wording');
    for (const [label,field] of [['Character canon',character],['Pose recipe',pose],['Rendering style',style],['Library view',filter]]) { const wrap=create('label',{style:'display:grid;gap:5px'});wrap.append(create('span',{},label),field);controls.append(wrap); }
    controls.append(search,apply);panel.append(controls);
    const state=create('p',{id:'masterLibraryState',style:'font-size:12px;opacity:.85'},'Loading master inventory…');panel.append(state);
    const gallery=create('div',{id:'masterLibraryGallery',style:'display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px;max-height:440px;overflow:auto;margin-top:12px'});panel.append(gallery);
    render.parentNode.insertBefore(panel,render);
    let assets=[];
    let exactPoseMembers=new Set(); // PICTORA_EXACT_POSES_MEMBERS
    fetch('/api/studio/character-canons').then(r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json()}).then(data=>{
      if(data.schema!=='dio.pictora.character_canon_catalog.v1'||!Array.isArray(data.recipes)) throw Error('Invalid canon catalog');
      characterRecipes=Object.fromEntries(data.recipes.map(c=>[c.id,c]));
      character.replaceChildren(create('option',{value:'none'},'No character identity preset'));
      for(const c of data.recipes) character.append(create('option',{value:c.id},c.label+' · unapproved'));
      character.value='none';
      character.disabled=false;
    }).catch(err=>{character.value='loading';character.disabled=true;state.textContent='Character canon unavailable: '+err.message;});
    
    function redraw() {
      gallery.replaceChildren();
      const f=filter.value,q=search.value.toLowerCase().trim();
      const matches=assets.filter(a=>(f==='all'||(f==='nominated'&&a.nominated)||a.collection===f||(f==='lilith_realistic_exact_poses'&&exactPoseMembers.has(a.id))) && (`${a.label||''} ${a.relative_path||''} ${a.collection||''}`).toLowerCase().includes(q));
      for (const a of matches.slice(0,120)) {
        const card=create('button',{type:'button',style:'background:#302934;color:#fff;border:1px solid #62566c;border-radius:6px;padding:5px;cursor:pointer;text-align:left'});
        const img=create('img',{src:'/api/studio/master-library/thumb/'+a.id,alt:a.label||a.relative_path,loading:'lazy',style:'width:100%;height:145px;object-fit:contain;background:#111'});
        card.append(img,create('div',{style:'font-size:12px'},(a.label||a.relative_path.split('/').pop())));
        card.append(create('small',{},a.id+' · '+(a.nominated?'nominated':'unreviewed')));
        card.onclick=()=>{if (a.pose_preset && poseRecipes[a.pose_preset]) {pose.value=a.pose_preset;poseDetails();} state.textContent=`Selected ${a.relative_path} · SHA256 ${a.sha256}. Choose a Master Image Control action below to use its pixels.`; gallery.querySelectorAll('button').forEach(b=>b.style.borderColor='#62566c');card.style.borderColor='#ef8ac7';};
        gallery.append(card);
      }
      state.textContent=`${matches.length} matching assets, showing ${Math.min(matches.length,120)}. Candidates are NOT automatically approved canonical masters.`;
    }
    filter.onchange=redraw;search.oninput=redraw;

  const layers = {
    pose: ['Pose wording', pose],
    canon: ['Character wording', character],
    style: ['Style wording', style]
  };
  const legacyBegin='[PICTORA_MASTER_LIBRARY_PRESET_BEGIN]';
  const legacyEnd='[PICTORA_MASTER_LIBRARY_PRESET_END]';
  function withoutLayer(text, role) {
    const key='PICTORA_'+role.toUpperCase()+'_TEXT';
    return text.replace(new RegExp('(?:^|\\n)\\['+key+'_BEGIN\\][\\s\\S]*?\\['+key+'_END\\]','g'),'').trim();
  }
  function withLayer(text, role, value) {
    const rest=withoutLayer(text,role);
    const key='PICTORA_'+role.toUpperCase()+'_TEXT';
    return [value?'['+key+'_BEGIN]\n'+value+'\n['+key+'_END]':'',rest].filter(Boolean).join('\n');
  }
  window.__pictoraCompilePromptTextV1 = text => {
    const chunks=[];
    let rest=String(text||'');
    for(const role of ['pose','canon','style']){
      const key='PICTORA_'+role.toUpperCase()+'_TEXT';
      const marker=new RegExp('(?:^|\\n)\\['+key+'_BEGIN\\]\\n([\\s\\S]*?)\\n\\['+key+'_END\\]','g');
      const hits=[...rest.matchAll(marker)];
      if(hits.length) chunks.push(hits[hits.length-1][1].trim());
      rest=withoutLayer(rest,role);
    }
    return [...chunks,rest].filter(Boolean).join(', ');
  };
  const details=create('p',{id:'pictoraPoseTextProvenance',style:'font-size:12px'});
  panel.insertBefore(details,gallery);
  function poseDetails() {
    const p=poseRecipes[pose.value];
    details.textContent=p?.positive?('Pose wording · '+(p.control==='validated_depth_api_only'?'validated depth graph is a separate ComfyUI preset':p.basis==='reference_label_draft'?'draft from reference label; visually review before use':'extracted from archived prompt; not a control map')+' · '+p.sources.join(', ')):'No pose wording selected.';
  }
  pose.addEventListener('change',poseDetails);
  poseDetails();
  function update(role, clear=false) {
    const positive=$('studioPrompt'),negative=$('studioNegative');
    if(!positive||!negative)return;
    if([positive,negative].some(el=>el.value.includes(legacyBegin)||el.value.includes(legacyEnd))){
      state.textContent='Old combined block detected. Use Remove old combined preset once, then apply pose, character and style separately.';return;
    }
    const chosen=layers[role][1].value;
    const preset=clear||chosen==='none'?null:({pose:poseRecipes,canon:characterRecipes,style:styleRecipes})[role][chosen];
    if(!clear&&chosen!=='none'&&!preset){state.textContent='Preset not available.';return;}
    const a=withLayer(positive.value,role,preset?.positive||'');
    const b=withLayer(negative.value,role,preset?.negative||'');
    if(a.length>4000||b.length>2000){state.textContent='Prompt limit exceeded. Nothing changed.';return;}
    positive.value=a;negative.value=b;
    for(const el of [positive,negative])el.dispatchEvent(new Event('input',{bubbles:true}));
    if(role==='canon')window.__pictoraCharacterCanonReceipt=preset?{id:preset.id,sha256:preset.sha256,positive:preset.positive,negative:preset.negative,approval:preset.approval}:null;
    state.textContent=layers[role][0]+(preset?' applied as text only.':' cleared.')+' Mode, checkpoint and image references unchanged.';
  }
  apply.onclick=()=>update('pose');
  for(const [role,[label]] of Object.entries(layers)){
    if(role!=='pose'){
      const add=create('button',{type:'button'},'Apply '+label.toLowerCase());
      add.onclick=()=>update(role);controls.append(add);
    }
    const clear=create('button',{type:'button'},'Clear '+label.toLowerCase());
    clear.onclick=()=>update(role,true);controls.append(clear);
  }
  const migrate=create('button',{type:'button'},'Remove old combined preset');
  migrate.onclick=()=>{
    const fields=[$('studioPrompt'),$('studioNegative')];
    if(fields.some(el=>!el))return;
    const re=/\[PICTORA_MASTER_LIBRARY_PRESET_BEGIN\][\s\S]*?\[PICTORA_MASTER_LIBRARY_PRESET_END\]/g;
    const values=fields.map(el=>el.value.replace(re,'').trim());
    if(values.some(v=>v.includes(legacyBegin)||v.includes(legacyEnd))){state.textContent='Unpaired old marker. Remove the incomplete block manually.';return;}
    if(!fields.some(el=>el.value.includes(legacyBegin))){state.textContent='No old combined preset found.';return;}
    fields.forEach((el,i)=>{el.value=values[i];el.dispatchEvent(new Event('input',{bubbles:true}));});
    window.__pictoraCharacterCanonReceipt=null;
    state.textContent='Removed the old combined block. Custom wording was preserved.';
  };
  controls.append(migrate);

    fetch('/api/studio/master-library').then(r=>{if(!r.ok)throw Error('HTTP '+r.status);return r.json()}).then(data=>{assets=data.assets||[];exactPoseMembers=new Set(data.exact_pose_gallery_members||[]);redraw()}).catch(e=>state.textContent='Master library unavailable: '+e.message);
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',mount); else mount();
})();
