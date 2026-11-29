(() => {
  'use strict';
  function createPanel() {
    if (document.getElementById('dio-media-recovery')) return;
    const panel = document.createElement('section');
    panel.id = 'dio-media-recovery';
    panel.style.cssText = 'margin:24px auto;padding:18px;max-width:920px;background:#141820;color:#f0ede5;border:1px solid #817044;border-radius:12px;font:15px/1.5 system-ui,sans-serif';
    const h = document.createElement('h2'); h.textContent = 'Recover existing marketing media'; panel.append(h);
    const p = document.createElement('p'); p.textContent = 'Use an existing MKT run ID. Check already-rendered media, reconcile verified outputs, or retry only when no media artifacts exist. Original creative and failure receipts are preserved.'; panel.append(p);
    const field = document.createElement('input');
    field.id = 'dio-media-recovery-id'; field.placeholder = 'MKT-YYYYMMDDTHHMMSSZ-XXXXXX';
    field.setAttribute('aria-label','Marketing run ID');
    field.style.cssText = 'width:min(100%,450px);padding:10px;background:#fff;color:#111;border-radius:5px;margin-right:8px';
    panel.append(field);
    const controls = document.createElement('div'); controls.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin-top:12px';
    const output = document.createElement('pre'); output.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;background:#0c1017;border-radius:6px;max-height:440px;overflow:auto';
    let busy = false;
    async function call(method, action) {
      if (busy) return;
      const id = field.value.trim();
      if (!/^MKT-\d{8}T\d{6}Z-[A-Z0-9]{6,16}$/.test(id)) { output.textContent='Enter a valid existing MKT run ID.'; return; }
      busy = true; for (const b of controls.querySelectorAll('button')) b.disabled = true;
      output.textContent = 'Reading production evidence...';
      try {
        const path='/api/business/production/marketing-media-recovery';
        const url=method==='GET' ? `${path}?run_id=${encodeURIComponent(id)}` : path;
        const response=await fetch(url, {
          method, credentials:'same-origin', headers: {'Content-Type':'application/json'},
          ...(method==='POST' ? {body: JSON.stringify({confirmed:true,run_id:id,action})} : {})
        });
        const data=await response.json();
        if (!response.ok) throw Error(data.message || data.error || 'Request failed');
        output.textContent=JSON.stringify(data,null,2);
      } catch (err) {output.textContent='RECOVERY ACTION FAILED: '+String(err.message || err);}
      finally {busy=false; for (const b of controls.querySelectorAll('button')) b.disabled=false;}
    }
    function button(label, method, action) {
      const btn=document.createElement('button');btn.type='button';btn.textContent=label;
      btn.style.cssText='cursor:pointer;padding:10px 14px;border:1px solid #a88b45;border-radius:6px;background:#252e3a;color:white';
      btn.addEventListener('click',()=>call(method,action));controls.append(btn);
    }
    button('Check media status','GET');
    button('Reconcile completed media','POST','reconcile');
    button('Retry failed media','POST','retry');
    panel.append(controls,output);
    (document.querySelector('main') || document.body).append(panel);
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',createPanel);
  else createPanel();
})();
