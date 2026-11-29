/* PICTORA_MASTER_PAIR_V8: catalogue-backed pose + identity selectors.
   Browser sends IDs and expected hashes only; the local server resolves bytes. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const make = (tag, attrs={}, text='') => {
    const el=document.createElement(tag);
    for (const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
    if (text) el.textContent=text;
    return el;
  };
  function boot() {
    const render=$('studioRender');
    if (!render || $('pictoraPoseIdentityV8')) return false;
    const panel=make('section',{id:'pictoraPoseIdentityV8',style:'border:1px solid #75617a;border-radius:10px;padding:14px;margin:14px 0;background:#211d27;color:#eee'});
    panel.append(make('h3',{},'Verified Pose + Identity · V8'));
    panel.append(make('p',{style:'font-size:12px;opacity:.85'},'Choose a registered pose photograph with its paired DWPose map, then choose an identity master. The server resolves and hashes all three assets at render time.'));
    const status=make('p',{'aria-live':'polite',style:'font-size:12px'},'Loading verified catalogues…');
    const grid=make('div',{style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px'});
    const poseCol=make('div',{}), identityCol=make('div',{});
    poseCol.append(make('h4',{},'1 · Pose library'));
    identityCol.append(make('h4',{},'2 · Identity master'));
    const poseGrid=make('div',{style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(115px,1fr));gap:8px;max-height:300px;overflow:auto'});
    const identityGrid=make('div',{style:'display:grid;grid-template-columns:repeat(auto-fit,minmax(115px,1fr));gap:8px;max-height:300px;overflow:auto'});
    poseCol.append(poseGrid); identityCol.append(identityGrid); grid.append(poseCol,identityCol);
    const actions=make('div',{style:'display:flex;gap:8px;flex-wrap:wrap;margin-top:10px'});
    const clear=make('button',{type:'button'},'Clear V8 selection');
    const summary=make('p',{style:'font-size:12px'},'No V8 conditioning pair selected.');
    actions.append(clear); panel.append(status,grid,actions,summary);
    render.parentNode.insertBefore(panel,render);
    let pickedPose=null, pickedIdentity=null;
    function sync() {
      const ready=Boolean(pickedPose&&pickedIdentity);
      window.__pictoraMasterPairV8=ready?{
        pose:{id:pickedPose.id,source_sha256:pickedPose.source_sha256,skeleton_sha256:pickedPose.skeleton_sha256},
        identity:{id:pickedIdentity.id,sha256:pickedIdentity.sha256}
      }:null;
      summary.textContent=ready ? `Ready: ${pickedPose.label} + ${pickedIdentity.label||pickedIdentity.relative_path}. Server-side hash verification required.`
        : `Pose: ${pickedPose?.label||'none'} · Identity: ${pickedIdentity?.label||pickedIdentity?.relative_path||'none'} · both required.`;
    }
    function card(parent,url,title,detail,choose,disabled=false) {
      const b=make('button',{type:'button',disabled:String(disabled),style:'background:#302934;color:#fff;border:1px solid #62566c;border-radius:7px;padding:6px;text-align:left;cursor:pointer;min-width:0;opacity:'+(disabled?'.48':'1')});
      b.append(make('img',{src:url,alt:title,loading:'lazy',style:'width:100%;height:145px;object-fit:contain;background:#111'}),
        make('div',{style:'font-size:12px;margin-top:4px'},title),make('small',{style:'font-size:10px;opacity:.75'},detail));
      b.addEventListener('click',()=>{if(disabled)return;choose();parent.querySelectorAll('button').forEach(x=>x.style.borderColor='#62566c');b.style.borderColor='#ef8ac7';sync();});
      parent.append(b);
    }
    Promise.all([
      fetch('/api/studio/pose-library',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Pose catalogue HTTP '+r.status);return r.json()}),
      fetch('/api/studio/master-library',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('Master catalogue HTTP '+r.status);return r.json()})
    ]).then(([pd,md])=>{
      if(pd.schema!=='dio.pictora.pose_catalogue.v1'||!Array.isArray(pd.poses))throw Error('Invalid pose catalogue schema');
      if(md.schema!=='dio.pictora.master_library.v1'||!Array.isArray(md.assets))throw Error('Invalid master catalogue schema');
      for(const pose of pd.poses) card(poseGrid,pose.thumbnail_url,pose.label,
        `${pose.variant} · hands=${pose.hand_detection} · ${pose.approval}`,()=>{pickedPose=pose;});
      const candidates=md.assets.filter(m=>m.nominated===true);
      for(const master of candidates) {
        const eligible=master.approval==='approved' && master.reference_control_enabled===true;
        card(identityGrid,'/api/studio/master-library/thumb/'+master.id,
          master.label||master.relative_path.split('/').pop(),
          `${master.approval||'unreviewed'} · ${eligible?'approved for reference control':'approval required'}`,
          ()=>{pickedIdentity=master;},!eligible);
      }
      status.textContent=`Catalogues verified · ${pd.poses.length} poses · ${candidates.length} nominated identity candidates. Only explicitly approved reference-control masters can be selected.`;
      sync();
    }).catch(err=>{status.textContent='V8 catalogue unavailable: '+err.message;});
    clear.addEventListener('click',()=>{pickedPose=null;pickedIdentity=null;window.__pictoraMasterPairV8=null;
      poseGrid.querySelectorAll('button').forEach(x=>x.style.borderColor='#62566c');
      identityGrid.querySelectorAll('button').forEach(x=>x.style.borderColor='#62566c');sync();});
    $('studioMode')?.addEventListener('change',sync); $('studioCheckpoint')?.addEventListener('change',sync);
    return true;
  }
  function start(){if(boot())return;const observer=new MutationObserver(()=>{if(boot())observer.disconnect()});observer.observe(document.body,{childList:true,subtree:true});}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
