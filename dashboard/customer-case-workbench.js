(() => {
  const el = id => document.getElementById(id);
  const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const money = value => `R${Number(value || 0).toLocaleString('en-ZA')}`;
  const state = {offset: 0, limit: 25, detail: null, preview: null};
  const api = async (url, payload) => {
    const options = payload === undefined ? {cache: 'no-store'} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)};
    const response = await fetch(url, options);
    const result = await response.json();
    if (!response.ok) throw new Error(result.message || result.error || `HTTP ${response.status}`);
    return result;
  };
  function status(message, bad = false) {
    el('cwStatus').textContent = message;
    el('cwStatus').style.color = bad ? 'var(--red)' : 'var(--muted)';
  }
  async function loadQueue() {
    try {
      const params = new URLSearchParams({q: el('cwSearch').value, stage: el('cwStage').value, offset: state.offset, limit: state.limit});
      const result = await api(`/api/business/customer-cases?${params}`);
      el('cwCount').textContent = `${result.total} canonical ${result.total === 1 ? 'case' : 'cases'}`;
      el('cwRows').innerHTML = result.cases.map(row => `<tr><td><code>${escape(row.case_id)}</code></td><td>${escape(row.product_id || 'Unresolved')}<br><small>${escape(row.contact_name || row.contact_email || row.customer_id || 'Identity unverified')}${row.contact_name && row.contact_email ? ` · ${escape(row.contact_email)}` : ''} · unverified</small></td><td>${escape(row.stage)}</td><td>${escape(row.quote_decision || 'No quote')}<br><small>${escape(row.quote_reason || '')}</small></td><td>${escape(row.updated_at || '')}</td><td><button class="btn small blue" data-case="${escape(row.case_id)}">Open case</button></td></tr>`).join('') || '<tr><td colspan="6" class="empty">No matching canonical cases.</td></tr>';
      el('cwPrev').disabled = state.offset === 0;
      el('cwNext').disabled = state.offset + state.limit >= result.total;
      status(`Showing ${result.cases.length ? state.offset + 1 : 0}–${state.offset + result.cases.length} of ${result.total}`);
    } catch (error) {status(error.message, true);}
  }
  const rows = el('cwRows');
  rows.addEventListener('click', event => {const button = event.target.closest('[data-case]'); if (button) openCaseDetail(button.dataset.case);});
  let timer;
  el('cwSearch').addEventListener('input', () => {clearTimeout(timer); timer = setTimeout(() => {state.offset = 0; loadQueue();}, 220);});
  el('cwStage').addEventListener('change', () => {state.offset = 0; loadQueue();});
  el('cwReload').addEventListener('click', loadQueue);
  el('cwPrev').addEventListener('click', () => {state.offset = Math.max(0, state.offset - state.limit); loadQueue();});
  el('cwNext').addEventListener('click', () => {state.offset += state.limit; loadQueue();});
  const formatJson = object => `<pre style="white-space:pre-wrap;overflow-wrap:anywhere;color:var(--muted)">${escape(JSON.stringify(object || {}, null, 2))}</pre>`;
  const field = (id, label, value = '', type = 'text') => `<div class="field"><label for="${id}">${label}</label><input id="${id}" type="${type}" value="${escape(value)}"></div>`;
  const area = (id, label, value = '') => `<div class="field"><label for="${id}">${label}</label><textarea id="${id}">${escape(value)}</textarea></div>`;
  function renderDetail(detail) {
    const box = el('cwDetail');
    const p = detail.pricing_reconciliation || {};
    const q = detail.quote || {};
    const publicReview = detail.public_intake_review || {};
    const quoteReview = detail.customer_quote_review || {};
    const batch = detail.final_order?.batch_intake || {};
    const batchReady = batch.expected_document_count && batch.received_document_count === batch.expected_document_count;
    const scansReady = batchReady && detail.attachments.filter(a => (batch.source_attachment_ids || []).includes(a.attachment_id)).every(a => a.clamav_scan?.result === 'NO_DETECTION' && a.clamav_scan?.source_sha256 === a.sha256);
    const hasPendingQuote = detail.stage === 'NEEDS_YOU' && detail.quote_decision === 'NEEDS_YOU';
    const custody = detail.attachments.map(a => `<div class="attention-row"><i class="dot ${a.clamav_scan?.result === 'NO_DETECTION' ? 'info' : 'critical'}"></i><div><b>${escape(a.original_file_name || a.file_name || a.attachment_id)}</b><span>${escape(a.attachment_id)} · SHA-256 ${escape(a.sha256 || 'unrecorded')} · ${escape(a.state)} · Seraph / ClamAV ${escape(a.clamav_scan?.result || a.scan_state || 'UNAVAILABLE')} · parse ${a.safe_to_parse === true ? 'allowed' : 'held'} · execute ${a.safe_to_execute === true ? 'allowed' : 'held'}</span></div><a class="btn small blue" href="/api/business/vesper/attachment?case_id=${encodeURIComponent(detail.case_id)}&attachment_id=${encodeURIComponent(a.attachment_id)}">Download held file</a></div>`).join('');
    const conversation = detail.conversation.map(m => `<article class="attention-row"><i class="dot ${m.role === 'customer' ? 'info' : ''}"></i><div><b>${escape(m.role || 'message')} · ${escape(m.created_at || '')}</b><span style="white-space:pre-wrap">${escape(m.text || '')}</span><small>${escape((m.attachment_ids || []).join(', '))}</small></div></article>`).join('');
    box.innerHTML = `<div class="panel-head"><div><h2>${escape(detail.case_id)}</h2><p class="note">${escape(detail.product_id || 'Unresolved')} · ${escape(detail.stage)} · version ${escape(detail.version.slice(0, 16))}</p></div><button id="cwClose" class="btn small">Close</button></div>
      <div class="truthbox">Custody and sample feasibility review never clear malware quarantine. Invoice, payment, fulfilment and release remain separately held.</div>
      <div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(280px,1fr));margin-top:12px"><div class="card" style="padding:12px"><b>Canonical scope</b>${formatJson(detail.scope_receipt)}<details><summary>Persistent intake and scope</summary>${formatJson(detail.intake)}${formatJson(detail.scope)}</details></div><div class="card" style="padding:12px"><b>Pricing unit reconciliation</b><p>${escape(p.scope_quantity ?? '—')} ${escape(p.scope_unit || 'scope units')} versus ${escape(p.pricing_unit_quantity ?? '—')} ${escape(p.pricing_unit || 'pricing units')}</p><p>Governed unit reference ${money(p.unit_reference_band_zar?.min)}–${money(p.unit_reference_band_zar?.max)} per ${escape(p.pricing_unit || 'unit')}; tier reference ${money(p.tier_reference_amount_zar)}. Total reference ${money(p.total_reference_band_zar?.min)}–${money(p.total_reference_band_zar?.max)}.</p><p class="warn">Reference only. ${escape(detail.quote_reason || 'No quote decision')} is the canonical reason; bounded_estimate applies only when policy allows it.</p>${p.error ? `<p class="bad">${escape(p.error)}</p>` : ''}</div></div>
      <h3>Attachment custody and Seraph evidence</h3><div class="attention">${custody || '<p class="empty">No attachments</p>'}</div>
      <h3>Persistent customer conversation</h3><div class="attention" style="max-height:320px;overflow:auto">${conversation || '<p class="empty">No bound conversation found</p>'}</div>
      <h3>Accepted order and batch processing</h3><div class="truthbox">Order ${escape(detail.final_order?.order_id || 'not accepted')} · invoice ${escape(detail.invoice_id || 'not issued')} · payment ${escape(detail.payment_state)} · processing ${escape(detail.stage)}<br>${batch.expected_document_count ? `${escape(batch.received_document_count || 0)} of ${escape(batch.expected_document_count)} DOCX reports received · ${escape(batch.page_cap)} page cap · custody ${escape(batch.state)} · verified pages ${escape(batch.verified_page_count ?? 'pending')}` : 'No accepted batch scope'}<br>Customer uploads remain quarantined. Processing requires matching Seraph evidence, a completed batch review and canonical settlement; release requires its separate review.<br>PayPal invoice: ${escape(detail.paypal_invoice?.state || 'NOT_ISSUED')} · ${escape(detail.paypal_invoice?.reason || '')}</div>${batchReady && !batch.custody_review_approved ? `<div class="field"><label for="cwPages">Verified total pages, maximum ${escape(batch.page_cap)}</label><input id="cwPages" type="number" min="1" max="${escape(batch.page_cap)}"></div>${area('cwBatchNote','Batch custody and page-count evidence')}<button id="cwReviewBatch" class="btn green" ${scansReady ? '' : 'disabled'}>Approve batch custody review</button>${scansReady ? '' : '<p class="bad">Seraph NO_DETECTION evidence matching each source is required before batch review.</p>'}` : ''}${batch.custody_review_receipt ? `<details><summary>Batch review receipt</summary>${formatJson(batch.custody_review_receipt)}</details>` : ''}
      <h3>Public intake review</h3>${publicReview.decision ? `<div class="truthbox">${escape(publicReview.decision)} by ${escape(publicReview.reviewed_by)} · ${escape(publicReview.evidence_note)} · malware clearance: no</div>` : detail.intake_review_satisfied ? '<div class="truthbox">Current Seraph-assisted sample feasibility review satisfies intake review. Quarantine remains; pricing still needs a separate operator decision.</div>' : detail.intake_review_satisfied ? `<div class="truthbox">The current Seraph-assisted sample feasibility review satisfies intake review for quotation. ${escape(detail.sample_review.review_note || '')}<br>Attachment quarantine remains in place; this finding does not authorize production, payment, or release.</div>` : `${area('cwIntakeNote','Custody and sample feasibility finding')}<div class="actions"><button class="btn green" data-review="public_intake_review" data-decision="APPROVE">Approve intake review</button><button class="btn red" data-review="public_intake_review" data-decision="REFUSE">Refuse intake review</button></div>`}
      <h3>Customer quote review</h3>${q.quote_id ? `<div class="truthbox"><b>Customer-readable quote ${escape(q.quote_id)} · ${money(q.amount)} ZAR</b><br>SHA-256 ${escape(q.quote_truth_sha256)}<br>${escape(q.scope_summary)}<br>Included: ${escape((q.included_services || []).join('; '))}<br>Excluded: ${escape((q.exclusions || []).join('; '))}<br>Assumptions: ${escape((q.assumptions || []).join('; '))}<br>Delivery: ${escape(q.delivery_schedule)} · valid until ${escape(q.valid_until)} · invoice terms ${escape(q.payment_terms_days)} days<br>Acceptance requires this exact quote ID and SHA-256. No payment or work authority is created.</div>` : quoteReview.decision === 'REFUSE' ? `<div class="truthbox">REFUSED by ${escape(quoteReview.reviewed_by)} · ${escape(quoteReview.evidence_note)}</div>` : hasPendingQuote ? `${field('cwAmount','Justified total price in ZAR','','number')}${area('cwQuoteNote','Pricing evidence and justification')}${area('cwScopeSummary','Customer-readable bounded scope',detail.scope_receipt?.requested_outcome || '')}${area('cwIncluded','Included services, one per line')}${area('cwExcluded','Exclusions, one per line')}${area('cwAssumptions','Assumptions, one per line')}${field('cwSchedule','Delivery schedule')}${field('cwValid','Valid until','','date')}${field('cwTerms','Invoice payment days','','number')}<div class="actions"><button id="cwPreview" class="btn blue" ${detail.intake_review_satisfied ? '' : 'disabled'}>Preview quote</button><button id="cwApproveQuote" class="btn green" disabled>Approve and present quote</button><button class="btn red" data-review="customer_quote_review" data-decision="REFUSE" ${detail.intake_review_satisfied ? '' : 'disabled'}>Refuse quote</button></div><div id="cwPreviewBox" class="truthbox" hidden></div>` : '<p class="empty">No pending operator quote review.</p>'}
      <h3>Audit receipts</h3>${formatJson(detail.review_receipts)}<p class="note">Final order: ${escape(detail.final_order?.order_id || 'none')} · payment: ${escape(detail.payment_state)} · invoice: ${escape(detail.invoice_id || 'none')}</p>`;
    box.hidden = false;
    el('cwClose').onclick = () => {box.hidden = true; state.detail = null;};
    box.querySelectorAll('[data-review]').forEach(button => button.addEventListener('click', () => submitDecision(button.dataset.review, button.dataset.decision)));
    if (el('cwPreview')) el('cwPreview').onclick = previewQuote;
    if (el('cwApproveQuote')) el('cwApproveQuote').onclick = () => submitDecision('customer_quote_review', 'APPROVE');
    if (el('cwReviewBatch')) el('cwReviewBatch').onclick = submitBatchReview;
  }
  async function openCaseDetail(caseId) {
    try {state.detail = await api(`/api/business/customer-case?case_id=${encodeURIComponent(caseId)}`); state.preview = null; renderDetail(state.detail); el('customer-workbench').scrollIntoView({block:'start'}); status(`Opened ${caseId}`);} catch (error) {status(error.message, true);}
  }
  window.openCaseDetail = openCaseDetail;
  async function submitBatchReview() {
    const d = state.detail;
    const pages = Number(el('cwPages').value);
    const note = el('cwBatchNote').value.trim();
    if (!Number.isInteger(pages) || pages < 1 || pages > Number(d.final_order.batch_intake.page_cap) || !note) {status('Enter a verified in-scope page count and evidence note.', true); return;}
    if (!window.confirm(`Record custody review for ${d.case_id}: ${pages} pages across ${d.final_order.batch_intake.expected_document_count} reports? This does not start processing.`)) return;
    try {await api('/api/business/customer-case/batch-review', {confirmed:true, case_id:d.case_id, expected_version:d.version, verified_page_count:pages, evidence_note:note}); await openCaseDetail(d.case_id); await loadQueue(); status('Batch custody review recorded. Settlement and processing remain separately gated.');}
    catch (error) {status(error.message, true);}
  }
  function quotePayload() {
    const lines = id => el(id).value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    return {approved_amount_zar: Number(el('cwAmount').value), evidence_note: el('cwQuoteNote').value.trim(), operator_terms: {scope_summary: el('cwScopeSummary').value.trim(), included_services: lines('cwIncluded'), exclusions: lines('cwExcluded'), assumptions: lines('cwAssumptions'), delivery_schedule: el('cwSchedule').value.trim(), valid_until: el('cwValid').value, payment_terms_days: Number(el('cwTerms').value)}};
  }
  async function previewQuote() {
    const payload = quotePayload();
    try {
      state.preview = await api('/api/business/customer-case/quote-preview', {case_id: state.detail.case_id, expected_version: state.detail.version, ...payload});
      const box = el('cwPreviewBox'); box.hidden = false;
      box.textContent = `${money(state.preview.amount_zar)} total · ${money(state.preview.effective_unit_amount_zar)} per ${state.preview.pricing_reconciliation.pricing_unit}. Scope: ${payload.operator_terms.scope_summary}. Included: ${payload.operator_terms.included_services.join('; ')}. Excluded: ${payload.operator_terms.exclusions.join('; ')}. Delivery: ${payload.operator_terms.delivery_schedule}. Valid until ${payload.operator_terms.valid_until}. Invoice terms: ${payload.operator_terms.payment_terms_days} days. No payment, work or release authority.`;
      el('cwApproveQuote').disabled = false;
      status('Quote preview validated against the canonical case.');
    } catch (error) {state.preview = null; el('cwApproveQuote').disabled = true; status(error.message, true);}
  }
  async function submitDecision(action, decision) {
    const d = state.detail;
    if (!d) return;
    const note = action === 'public_intake_review' ? el('cwIntakeNote').value.trim() : el('cwQuoteNote').value.trim();
    if (!note) {status('Record a review finding before deciding.', true); return;}
    const quoteFields = action === 'customer_quote_review' && decision === 'APPROVE' ? quotePayload() : {};
    if (decision === 'APPROVE' && action === 'customer_quote_review' && (!state.preview || state.preview.case_version !== d.version || JSON.stringify(quoteFields.operator_terms) !== JSON.stringify(state.preview.customer_readable_terms) || quoteFields.approved_amount_zar !== state.preview.amount_zar || quoteFields.evidence_note !== state.preview.evidence_note)) {status('Preview the current quote terms before approval.', true); return;}
    if (!window.confirm(`${decision} ${action.replaceAll('_',' ')} for ${d.case_id}? This records an audited operator decision.${action === 'customer_quote_review' && decision === 'APPROVE' ? ' The quote will be presented in the bound customer chat.' : ''}`)) return;
    try {
      await api('/api/business/customer-case/review', {confirmed: true, case_id: d.case_id, action, decision, expected_version: d.version, evidence_note: note, ...quoteFields});
      status(`${action} ${decision.toLowerCase()} recorded for ${d.case_id}`);
      await openCaseDetail(d.case_id);
      await loadQueue();
    } catch (error) {status(error.message, true);}
  }
  loadQueue();
})();
