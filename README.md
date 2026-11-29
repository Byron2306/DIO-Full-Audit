# DIO

<p align="center">
  <img src="DIO.png" alt="BEAST mascot" width="520" style="max-width: 92%; height: auto;">
</p>

## Deterministic Intelligence Orchestration

Local customer product execution: [source-driven product runbook](docs/customer_products/RUNBOOK.md),
[current qualification and quality assessment](docs/audits/2026-10-27-sellable-product-pathways.md).
The current qualification snapshot covers all **68 catalog offers** and all **68 customer-packet contracts**. It records evidence-backed routes for all offers while retaining held review boundaries.

## Customer Product Catalog — Current Evidence

The catalog is a collection of 68 named customer products. Each product has a declared customer-packet contract, a source-driven execution route, and an evidence record. The latest generated machine-readable qualification snapshot is `acceptance_runs/68-product-sellability-20261027/68_PRODUCT_QUALIFICATION.json` in the local workspace; the versioned [qualification assessment](docs/audits/2026-10-27-sellable-product-pathways.md) summarizes the current state. Operator instructions and per-product packet contracts are in the [customer product runbook](docs/customer_products/RUNBOOK.md).

### What the current snapshot establishes

- All **68/68 catalog offers** have a customer-packet contract and a verified full-pipeline route in the qualification snapshot.
- The current dispositions are **56 held executions** and **12 bounded paid-pilot candidates requiring human review**. The 12 offers represent nine distinct capabilities because some Studio offers share an underlying service.
- The catalog has **0/68 independent professional sign-offs**. The route evidence demonstrates bounded execution and artifact integrity; it does not establish customer acceptance, willingness to pay, market validation, or professional approval.
- The most recent qualification build records **5,800 evidence artifacts, zero missing evidence files, and zero declared hash mismatches**. It includes the latest V13 Evidex workshop reconciliation and the Sophia supplied-reference binding review. Those checks establish file presence and declared-byte integrity, not the factual truth of customer statements or the substantive correctness of every generated conclusion.

Treat a held execution as a reviewable draft. Products remain subject to their domain-specific owner, customer, educator, accessibility, legal, or other specialist review. A successful route or renderer receipt does not authorize publication, advice, scoring, accreditation, external action, or classroom use.

### HOMS randomized exam candidates

The current [HOMS Grades 1–12 candidate bundle](deliverables/homs_best_randomized_exam_candidates_20261105_v4/README.md) contains the regenerated exam and marking-memo PDFs, editable DOCX files, educator item-review sheets, package receipts, and an offline index. Its [candidate ZIP](deliverables/homs_best_randomized_exam_candidates_20261105_v4/HOMS_RANDOMIZED_EXAM_CANDIDATES_GRADES_01_12.zip) is bound to randomized seed `20261101` and the source-fix customer-route receipt. Grade 12 Question 1.1 previously referred to ingredient information missing from its case. The source now gives a fictional recipe (mango and added sugar) and a conflicting draft label, asks learners to apply the Consumer Protection Act trade-description rule, and requires verification before reaching a legal conclusion. Its eight one-mark memo criteria are tied to those printed facts. Grade 2's memo accepts grammatically valid singular determiners; Grade 7 Question 1.5 explicitly requests the case facts its rubric scores. These are source-owned corrections and artifact selection, not independent academic ranking. Rebuild the customer routes with `.venv/bin/python scripts/run_homs_exam_customer_grade_batch.py --out acceptance_runs/68-product-sellability-20261027/HOMS_EXAM_CUSTOMER_GRADE_BATCH_20261105_G12_SOURCEFIX_V2`, then package using `.venv/bin/python scripts/build_homs_current_candidate_bundle_v4.py`.

All twelve pairs are drafts. The current [content audit](acceptance_runs/68-product-sellability-20261027/HOMS_RANDOM_GRADE_EXAM_SET_CONTENT_AUDIT_20261102.json) verified each randomized grade/subject assignment, exam and memo bytes, mark totals, embedded data tables, and printable PDFs against their receipts. The [question-level CAPS alignment](deliverables/homs_random_grade_exam_set_20261101/CAPS_QUESTION_ALIGNMENT_ALL_GRADES_20261101.json) binds 60 question mappings to byte-verified official sources; the [educator excerpt review](deliverables/homs_random_grade_exam_set_20261101/caps_source_excerpt_reviews_20261105_v30/index.html) places 68 cited source-page excerpts beside those items. The HOMS Moderate batch passed its mechanical pre-moderation in all 12 grades (`acceptance_runs/68-product-sellability-20261027/HOMS_MODERATE_CUSTOMER_GRADE_BATCH_20261105_G12_SOURCEFIX_V1/HOMS_MODERATE_CUSTOMER_GRADE_BATCH_RECEIPT.json`), while its independent moderation decision remains `NOT_ISSUED`. The current HOMS Curriculum randomized spine run covers all 12 assigned grades, preserves 60 candidate mappings and holds one deliberately mismatched topic per grade for owner review (`acceptance_runs/68-product-sellability-20261027/HOMS_CURRICULUM_RANDOMIZED_SPINE_CUSTOMER_GRADE_BATCH_20261105_G12_SOURCEFIX_V1/index.html`). Grade 12 is explicitly a 50-mark focused assessment on selected topics, not a full Grade 12 CAPS examination. Educator item decisions remain blank, term fit is not inferred, and classroom release is not authorized. The [customer product runbook](docs/customer_products/RUNBOOK.md) explains the assessment route and review gates.

### Evidex EvidenceOps workshop reconciliation

The controlled [workshop reconciliation package](acceptance_runs/68-product-sellability-20261027/EVIDEX_WORKSHOP_RECONCILIATION_DEMO_20261105_V13/) exercises the discrepancy in the Evidex EvidenceOps example: a claim of 14 workshops, attendance sheets reporting 12, and an email summary mentioning two additional workshops. The review keeps the email-only count as an unverified secondary lead. It records `-2` as raw number subtraction, leaves the scope-comparable difference unset when dates and population are absent, and labels `12 + 2 = 14` a numerical bridge only. It asks for the original email and dated event-level records needed to establish period, population, overlap, and distinctness. An embedded instruction in one source record is quarantined from analysis.

The [customer DOCX](acceptance_runs/68-product-sellability-20261027/EVIDEX_WORKSHOP_RECONCILIATION_DEMO_20261105_V13/customer_delivery/customer-f45a26622dc6667cd871ce12-en.docx), [HTML review](acceptance_runs/68-product-sellability-20261027/EVIDEX_WORKSHOP_RECONCILIATION_DEMO_20261105_V13/customer_delivery/customer-f45a26622dc6667cd871ce12-en.html), and [locally generated SVG diagram](acceptance_runs/68-product-sellability-20261027/EVIDEX_WORKSHOP_RECONCILIATION_DEMO_20261105_V13/local_svg_visuals/reconciliation-01.svg) are bound into the package receipt. The V13 execution record reports six hash-verified source files, five hash-verified customer artifacts, and ten of ten explicit acceptance checks passing. Format Core reports semantic completeness for both DOCX and HTML. This is still a synthetic controlled example: no workshop delivery, email authenticity, source truth, independent support adjudication, customer acceptance, or release is established. Rebuild it with `.venv/bin/python scripts/run_evidex_workshop_reconciliation_demo.py`.

### Sophia Research supplied-reference binding

The current [reference-binding review](acceptance_runs/68-product-sellability-20261027/SOPHIA_REFERENCE_BINDING_REVIEW_20261105_V1/REFERENCE_BINDING_VALIDATION.md) closes a packet-ingestion gap: Sophia’s native route now receives a separately supplied `SOURCES/references.txt` only after its bytes match the customer packet manifest, then rechecks the same SHA-256 at review time. The controlled synthetic run sees both supplied references and correctly marks them as listed but uncited, so the audit is `needs_revision` rather than `no_reference_material`. The customer packet remains held for human review. The local reasoned-review endpoint was unavailable during this run; reference binding and deterministic citation checks passed, while academic reasoning and source truth remain unverified.

### FundingFinder current submission-channel evidence

The current [Services SETA DG-03 customer route](acceptance_runs/68-product-sellability-20261027/FUNDINGFINDER_SERVICESETA_CUSTOMER_ROUTE_20261105_V12/) captures the official window page and three supporting official documents through pinned HTTPS retrieval, and binds the source hashes into its customer package. It separates the extended **15 November 2026** stated deadline from the current application-channel state: the official [3 November notice](https://serviceseta.org.za/update-on-the-2026-27-funding-windows/) says the application systems are unavailable and applications cannot currently be submitted. The route records that status as `unavailable`, source-bound to `DG03-UPDATE`, and gives a monitoring/preparation action; portal availability is no longer misrepresented as an applicant document requirement.

The route uses a synthetic applicant, leaves all six eligibility checks unresolved, and does not certify eligibility, guarantee an award, or submit an application. Its result is current source-backed screening evidence, not an eligibility opinion or customer acceptance. The reproducible route is `.venv/bin/python scripts/run_fundingfinder_services_seta_candidate_v12.py`.

### Document Studio Edit · source-bound corrections and review

The current synthetic [Document Studio Edit V9 run](acceptance_runs/68-product-sellability-20261027/DOCUMENT_STUDIO_EDIT_CUSTOMER_EXECUTION_20261105_V9/) exercises grammar correction, requested heading consistency, terminology preservation and redline review. When the local model left two explicit heading changes unchanged, the pipeline now applies those exact customer-provided revisions only when paragraph identity, original text and source SHA-256 match. The receipt preserves the provider draft separately from those revisions. A deterministic check confirms the three requested heading outputs and protected source terms; the [technical-editor workspace](acceptance_runs/68-product-sellability-20261027/DOCUMENT_STUDIO_EDIT_CUSTOMER_EXECUTION_20261105_V9/DOCUMENT_STUDIO_EDIT_TECHNICAL_REVIEW.html) and [review pack](acceptance_runs/68-product-sellability-20261027/DOCUMENT_STUDIO_EDIT_CUSTOMER_EXECUTION_20261105_V9/document_studio/CUSTOMER-DSE-20261105-V9/CUSTOMER-DSE-20261105-V9_DOCUMENT_STUDIO_REVIEW_PACK.zip) keep all eight editorial decisions pending. Provider edits with missing or contradictory classifications are explicitly flagged for a technical editor. The source material is synthetic; credentials and editorial quality have not been independently reviewed, the client has not approved the copy, and release remains unauthorized. Rebuild the route and review workspace with `.venv/bin/python scripts/run_document_studio_edit_customer_v9.py` and `.venv/bin/python scripts/build_document_studio_edit_review_workspace_v9.py`.

### Recent campaign accessibility improvement

Campaign Lab now includes SRT and WebVTT sidecars for its landscape explainer and vertical short. The caption cues use exact text and audio durations from the local Pocket TTS receipts, and the local review workspace loads the English WebVTT tracks. Timing follows the renderer's scene order and 0.30-second per-scene audio padding; it is not phoneme-level alignment. Human review of synchronization, text, and reading speed is still required before publication. The portable [caption sidecar package](deliverables/campaign_lab_caption_sidecars_20261104/README.md) contains the tracks and provenance receipt. The local review workspace is generated by `scripts/build_campaign_lab_customer_review.py`.

### Campaign Lab multi-brief and revision proof

The current [multi-brief evidence package](acceptance_runs/68-product-sellability-20261027/CAMPAIGN_LAB_MULTI_BRIEF_PROOF_20261105_V2/CAMPAIGN_LAB_MULTI_BRIEF_EVIDENCE.json) links three distinct source-bound briefs: Moya Community Clinic, Koru Repair Cooperative, and Tandem Primary Reading Circle. Each route renders two video formats, keeps ten source fields bound to the supplied brief, and records media hashes. Their locally created PNG/SVG artwork contains no baked-in campaign copy, allowing the renderer to place its headlines without duplicating source-image text. The briefs and claims are synthetic; they establish no real customer outcomes or image rights.

The [operator revision receipt](acceptance_runs/68-product-sellability-20261027/CAMPAIGN_LAB_OPERATOR_REVISION_20261105_V3/CAMPAIGN_LAB_OPERATOR_REVISION_EVIDENCE.json) records a controlled accent-color change from `#C87935` to `#E6A34B` against the repair cooperative campaign. The baseline receipt is hash-bound, all ten source-bound fields and the source text remain unchanged, and no factual rewrite is permitted by this revision. The revision has not been accepted by a customer. All outputs remain held for human review; publication and advertising spend remain disabled. The proof generator is `scripts/run_campaign_lab_multi_brief_proof_v1.py`; the source-bound revision route is `scripts/run_campaign_lab_operator_revision_demo.py`.

### Remaining qualification work

The qualification ledger keeps these open rather than treating successful execution as sign-off:

- obtain independent expert and customer acceptance of pilot examples, and establish willingness to pay;
- secure proficient Afrikaans review;
- resolve HOMS Assess point-level reasoning and marking quality through educator adjudication;
- compare Evidex claim reconciliation against consented real customer cases, original records, and expert adjudications; the synthetic workshop package tests extraction and arithmetic only;
- establish current native-extension product identity and commercial validation;
- obtain actual source records, accepted mappings, and professional interpretation for PromotionProof and CPDProof;
- address the historical full-repository test failures recorded in the audit report.

Rebuild the machine-readable snapshot after changing product evidence:

```bash
.venv/bin/python scripts/build_customer_product_qualification.py
```

This produces a qualification view of current declared evidence. It does not convert a held draft into a released product.


**A proof-carrying operating architecture for building, governing and expanding trustworthy intelligent products.**

DIO is not a chatbot, a workflow script, a model wrapper, or a bundle of unrelated applications.

DIO is an orchestration architecture that turns intelligence into governed, reproducible work:

```text
source-bound inputs
        ↓
typed profiles and product manifests
        ↓
deterministic composition and capability resolution
        ↓
human-gated execution
        ↓
proof-carrying outputs
        ↓
commercial truth without claim inflation
```

Its central question is not merely:

> Can an intelligent system produce an answer?

It is:

> Can a system show what it used, which capabilities it invoked, what remained uncertain, who retained authority, what was produced, whether the result was altered, and exactly which claims the evidence permits?

DIO coordinates reusable intelligence capabilities into product families while preserving provenance, human judgment, bounded authority and inconvenient truth.

---

## What DIO Is

DIO separates six things that conventional automation frequently collapses:

| Layer | Purpose |
|---|---|
| **Organism** | Shared reasoning, evidence, governance, memory and execution capabilities |
| **META runtime** | Reusable product-level primitives such as Evidence, Assurance, Authority and Room |
| **Work patterns** | Governed patterns for evidence, obligations, proof, review and delivery |
| **Profiles** | Versioned domain, framework, authority, connector, output and commercial configuration |
| **Products** | Compiled compositions of capabilities, patterns and profiles |
| **Incarnations** | Concrete products that prove the shared factory works in different domains |

This distinction is the foundation of the product factory.

DIO does not build every product as a new silo. It compiles products from shared governed machinery, then forces each incarnation to prove that it has not forked the core, widened its own authority or borrowed maturity from a sibling.

---

## The Constitutional Laws

DIO is built around explicit refusals as much as capabilities.

- Planning authority is not execution authority.
- Execution authority is not disclosure authority.
- Provider existence is not generic capability.
- A model response is not evidence.
- Evidence sufficiency is not legal or professional judgment.
- Proof integrity is not proof of fulfilment.
- Payment is not automatically attributed revenue.
- Payment is not fulfilment.
- Delivery is not customer value.
- One successful customer is not repeatability.
- Repeatability is not economic proof.
- A controlled test is not market validation.
- Absence of evidence is `UNKNOWN`, not zero and not failure.
- Currencies are never silently combined into a fictional total.
- No product may create authority merely because execution succeeded.
- No autonomous path may promote learning directly into consequential execution.

These boundaries are executable acceptance conditions, not decorative ethics prose.

---

## The Product Factory

The canonical factory path is:

```text
Portfolio Constitution
        ↓
Profile Schemas
        ↓
Product Compiler
        ↓
Work Pattern Contracts
        ↓
Obligation Engine
        ↓
Proof Products
        ↓
Reference Incarnation Gauntlet
        ↓
META Runtime
        ↓
GoldenEye Control Deck
        ↓
Commercial Truth
        ↓
Paid Reference Products
        ↓
Profile-driven Expansion
        ↓
AI & Digital Trust
        ↓
Regulated Markets
        ↓
Self-expanding Product Factory
        ↓
Product Incarnation Studio
```

A product manifest declares what a product needs. The compiler resolves its capabilities and profiles, identifies missing or ambiguous providers, and emits deterministic composition fingerprints. A valid composition may become executable only through a bounded product executor, and even then execution remains human-initiated.

The result is not “AI that can do anything.” It is a factory that can state precisely what a product can do, why it may do it, which evidence supports it, and where it must stop.

---

## Current Build State

The original fifteen-phase portfolio programme is complete; the expansion programme now reaches **Phase 16**.

| Phase | Capability | State | Acceptance receipt |
|---:|---|---|---|
| 0 | Portfolio Constitution | Complete | Constitutional vocabulary and boundaries frozen |
| 1 | Profile Foundation | Complete | Source-, version- and hash-bound profiles |
| 2 | Product Compiler v1 | Complete | Deterministic governed composition |
| 3 | Work Pattern Contracts | Complete | Planning separated from execution |
| 4 | Obligation Engine | Complete | Shared conservative obligation core |
| 5 | ContractProof | Complete | `DIO_CONTRACTPROOF_GOLDEN_READY` |
| 6 | Obligation Product Family | Complete | `DIO_OBLIGATION_FAMILY_READY` |
| 7 | Reference Incarnation Gauntlet | Complete | `DIO_REFERENCE_INCARNATION_GAUNTLET_READY` |
| 8 | META Runtime Consolidation | Complete | `DIO_META_RUNTIME_CONSOLIDATED_READY` |
| 9 | GoldenEye Control Deck Portfolio OS | Complete | `DIO_CONTROL_DECK_PORTFOLIO_OS_READY` |
| 10 | Commercial Truth Layer | Complete | `DIO_COMMERCIAL_TRUTH_LAYER_READY` |
| 11 | Paid Reference Products | Complete | `DIO_PAID_REFERENCE_PRODUCTS_READY` |
| 12 | Profile-driven Expansion | Complete | `DIO_PROFILE_DRIVEN_EXPANSION_READY` |
| 13 | AI & Digital Trust | Complete | `DIO_AI_DIGITAL_TRUST_READY` |
| 14 | Regulated Markets | Complete | `DIO_REGULATED_MARKETS_READY` |
| 15 | Self-expanding Product Factory | Complete | `DIO_SELF_EXPANDING_PRODUCT_FACTORY_READY` |
| 16 | Product Incarnation Studio | Complete | `DIO_PRODUCT_INCARNATION_STUDIO_READY` |

“Complete” means the phase-specific acceptance and inherited regression gates pass. It does not silently mean external validation, legal approval, market success or autonomous authority.

---

## The Self-expanding Factory

Phase 15 closes the original programme by turning product expansion itself into a governed, proof-carrying operation.

A closed declarative specification can now generate:

- four product-specific source-bound profiles;
- bindings to the existing connector and commercial profiles;
- an ordinary canonical product manifest;
- exact-scope capability and executor registrations;
- a generated validation contract;
- a GoldenEye registration projection;
- deterministic JSON, HTML, DOCX and PDF outputs;
- proof manifests and execution receipts.

The reference specification generates **DIO IncidentReadinessProof** inside an isolated materialised repository. The ordinary Product Compiler compiles it; no special compiler bypass exists. The final gauntlet verifies deterministic materialisation and execution, source/hash custody, registry integrity, artifact integrity, input immutability, tamper detection, path confinement, unearned-capability refusal, maturity ceilings and external-release refusal.

Self-expanding does not mean self-authorising. Every generated product begins at `internal_proof`, retains `NEEDS_YOU`, and refuses external effects and release.

---

## Product Incarnation Studio

Phase 16 turns a generated internal product into a complete marketfront package. The reference run binds Evidex, HOMS, Sophia, Document Studio, NicheFoundry, Market Command, Vesper, Outlook Mail Core, Presence Core and Commercial Truth through explicit capability providers.

It generates a responsive static site, local-only attachment intake, positioning and campaign strategy, advertising copy and video storyboard, professional DOCX/PDF/HTML sales assets, claim review, customer education, fulfilment and mail drafts, presence deployment preparation, measurement contracts and a hash-bound proof manifest.

Corpus binding is not reported as live adapter execution. Publication, sending, media spend, payment and external delivery remain `REFUSE`.

---

## Reference Product Family

The first factory family is built on a shared Obligation Core:

| Product | Domain focus | Shared foundation | Current boundary |
|---|---|---|---|
| **ContractProof** | Contract obligations and evidence | Evidence + Obligation + Proof | Internal proof; human fulfilment and disclosure gates remain |
| **TenderProof** | Tender requirements and submission evidence | Same canonical Obligation Core | No procurement award or compliance claim |
| **GrantProof** | Grant requirements and evidence readiness | Same canonical Obligation Core | No funding decision or eligibility authority |
| **PermitProof** | Permit requirements and supporting evidence | Same canonical Obligation Core | No regulator decision or legal clearance |

The Phase 7 gauntlet proves that all four incarnations reuse the same Obligation Core bytes while preserving product-specific proof scope.

ContractProof produces a deterministic Evidence Pack containing:

- JSON;
- DOCX;
- PDF;
- accessible HTML;
- a proof manifest binding every child artifact by SHA-256.

The pack preserves seven semantic sections, including missing, contested, deadline and human-review registers. Tampering with a child artifact or proof-manifest identity is detected.

---

## GoldenEye — Portfolio OS

GoldenEye is DIO’s portfolio-level operating surface.

It projects the canonical product registry, suites, work-pattern readiness, META primitives, compilation state, execution gates, proof maturity and commercial truth into a read-only control view.

GoldenEye does not become a shadow authority layer. It observes canonical state; it does not manufacture maturity, approve release, charge customers or execute products.

Run the local portfolio view:

```bash
python scripts/serve_goldeneye_portfolio.py
```

### Operator dashboards and product artifacts

Run the Business Production Workbench and Market workbench in separate
terminals. If the default ports are already in use, choose free loopback ports
and configure each dashboard's cross-link to match:

```bash
.venv/bin/python scripts/serve_business_workbench.py --host 127.0.0.1 --port 8767 --market-port 8771
.venv/bin/python scripts/serve_market_command_ms10.py --host 127.0.0.1 --port 8771 --business-port 8767
```

Open `http://127.0.0.1:8767/` for Business and `http://127.0.0.1:8771/` for
Market. Both bind to localhost; the Business artifact browser is read-only.
Use the [Professional Evidence Portfolio Gauntlet](./docs/PROFESSIONAL_EVIDENCE_PORTFOLIO_GAUNTLET.md)
to verify customer-shaped artifact production for selected products or the
full 53-incarnation portfolio. A failed provider/runtime prerequisite remains
a failure in its receipt; it is not converted into a successful artifact.
Evidex and VAMP use the bundled Evidex runtime when present. Set
`DIO_EVIDEX_ROOT` or `DIO_BEAST_ROOT` to override the corresponding runtime
location.
Narrated campaigns need `edge-tts`; the resolver checks the NicheFoundry voice
runtime and active Python environment. Install it with
`.venv/bin/python -m pip install edge-tts` or set `EDGE_TTS_BIN` to the executable.
Campaign rendering also needs `ffmpeg` and `ffprobe`; the resolver checks
`PATH`, `~/.local/bin`, and `~/bin`. Install them with your OS package manager
or install a user-local build with `.venv/bin/python -m pip install
ffmpeg-downloader` followed by `.venv/bin/ffdl install`.
Profiles that require local Piper narration need the Piper runtime and an
`.onnx` voice model plus its `.onnx.json` config. Install a local English voice
with `.venv/bin/python -m pip install piper-tts` and
`.venv/bin/python -m piper.download_voices --download-dir ~/.local/share/piper en_US-lessac-medium`.
The resolver checks the active Python environment for Piper and
`~/.local/share/piper` for voice models.

Vesper's approved public voice uses Pocket TTS's built-in `vera` voice
(`hf://kyutai/tts-voices/vctk/p229_023_enhanced.wav`). It runs locally on CPU;
no GPU driver or kernel change is required. Keep Pocket TTS isolated from the
product environment and install its CPU PyTorch build with:

```bash
python3 -m venv "$HOME/.local/share/dio-pocket-tts/venv"
"$HOME/.local/share/dio-pocket-tts/venv/bin/python" -m pip install \
  --extra-index-url https://download.pytorch.org/whl/cpu pocket-tts
systemd-run --user --unit=dio-pocket-tts --property=Restart=on-failure --collect \
  -- "$HOME/.local/share/dio-pocket-tts/venv/bin/pocket-tts" serve \
  --host 127.0.0.1 --port 8000 --default-voice vera
```

The Vesper renderer sends `voice_url=vera` to `http://127.0.0.1:8000/tts`.
Verify local rendering with:

```bash
curl --data-urlencode 'text=Vesper is ready.' \
  --data-urlencode 'voice_url=vera' \
  http://127.0.0.1:8000/tts --output /tmp/vera-smoke.wav
```

Academic-research campaign projections use this same approved Vera profile.
Their narration is rendered through the local service, recorded in a
`POCKET_TTS_NARRATION_RECEIPT.json`, and does not authorize publication or spend.

### Vesper case continuity and quarantined uploads

Public product conversations use a shared case-state path across the 68-product
commercial catalog. Customer-stated quantities, requested output formats,
requirements, exclusions, deadline statements and data classifications are
stored as provenance-bound observations with status
`CUSTOMER_STATED_UNVERIFIED`; those observations are not treated as verified
facts, pricing authorization or permission to execute work. Follow-up messages
and uploads reuse the case's existing Presence intake reference where possible.
Duplicate intake records are marked as superseded and retained for audit.

An uploaded file is scanned by the local Seraph ClamAV container when the
scanner is available. The scan is bound to the uploaded byte hash and its
signature version; scanner failure leaves the file held. A clean result does
not clear quarantine. Parsing and execution remain disabled.
The system creates or reuses a `public_attachment_review` operator task linked
to the case and attachment IDs, and records `ATTACHMENT_QUARANTINED` until an
authorized review changes that state. A public chat cannot approve the sample
or claim its contents were inspected. Vesper's reply is composed from canonical
case state, reports details already supplied, and distinguishes quarantine from
review approval. Missing scope fields and quotation details remain explicit;
no price, quote validity, delivery schedule, payment or fulfilment authority is
invented by the response.

The customer case, intake and operator queue are separate records. Intake
continuity does not mean a file passed security review, that a human opened it,
or that a quote was issued. The web chat and public API run as user services:

Once an operator-issued quotation is presented, the customer can accept that
exact quote in the bound chat. Acceptance records the final order intake. When
the BUSINESS invoice authority is set to `issue` and a billing name is already
available (or the customer submits it in chat), Vesper issues the invoice from
the accepted quote and returns a case-bound invoice link in that same chat.
This does not send email, collect payment, or start fulfilment. Invoice links
use conversation-scoped return tokens, and replaying the same accepted-order
step retries an interrupted invoice return without duplicating the invoice.
The web-chat service also runs a 20-second recovery loop for exact accepted
quotes whose invoice issuance or chat return was interrupted. It applies the
same acceptance, invoice-authority, approved payment-term, and billing-name
checks as the live customer action. A recovery never sends email or creates
payment or production authority. Quote pricing and terms remain operator
decisions; governed price bands are references, not autonomous quotations.
If no operator-issued quote, exact customer acceptance, billing name, or invoice
authority exists, issuance remains held and the customer-facing status says why.

```bash
systemctl --user status dio-vesper-web-repair.service dio-vesper-public-api.service
curl http://127.0.0.1:8772/api/vesper/health
```

Focused behavior coverage is in
`tests/test_vesper_universal_case_scope.py`; it exercises the complete 68-item
commercial catalog and an isolated quarantined-upload case without inspecting
the uploaded test bytes.

The shared local LLM is Granite 3.2 2B through Ollama. Install it with
`ollama pull granite3.2:2b`; the runtime reads `OLLAMA_MODEL` and `OLLAMA_URL`
from the process environment or `~/.config/dio/sovereign.env`. Product-specific
HOMS, Sophia, Vesper, and Document Studio routes use that same model setting.
Bounded Evidex generation remains explicitly LLM-disabled where its
deterministic contract requires it.

---

## Commercial Truth

Phase 10 gives DIO a formal commercial evidence ladder:

```text
offer published
    ≠ qualified demand
    ≠ verified payment
    ≠ attributed revenue
    ≠ fulfilment
    ≠ accepted delivery
    ≠ confirmed customer value
    ≠ repeatability
    ≠ economic proof
```

Commercial observations are projected into `UNKNOWN`, `OBSERVED`, `SUPPORTED`, `CONTESTED` or `REFUSED` states.

The layer discovers provider payment events, orders, transactions and typed commercial evidence. It preserves genuine observations without laundering them into stronger claims. Controlled and sandbox evidence remain visible but cannot become market validation.

Economic proof requires multiple independent external customers, complete payment/fulfilment/delivery/value evidence, recorded costs and labour, positive same-currency contribution, and human commercial review.

---

## First Paid Reference Journey

Phase 11 adds `contractproof_reference_review`, the first complete controlled reference-product path:

```text
website viewed
    ↓
offer information acknowledged
    ↓
mailer submitted
    ↓
USD 1.00 controlled test payment verified
    ↓
bounded ContractProof fulfilment
    ↓
proof integrity verified
    ↓
RESOLVED_CONTROLLED_TEST
```

The local reference storefront refuses card and banking fields. It generates a controlled payment receipt rather than moving money, then asks Phase 10 to classify the event. Phase 10 verifies it while refusing revenue attribution and market-validation claims.

Run it locally:

```bash
python scripts/serve_paid_reference_phase11.py \
  --output /tmp/dio-phase11-browser
```

Open `http://127.0.0.1:8111`.

---

## The Wider DIO Portfolio

The repository also contains operational substrates, governed products and specialist systems that predate or feed the new product factory:

- **Evidex** — evidence-pack and transaction-loop products;
- **HOMS** — marking, assessment, exam and learning studios;
- **Sophia** — evidence-grounded academic review with preserved authorship;
- **VAMP** — institutional evidence mapping and performance snapshots;
- **Document Studio / DIO Lingua** — semantic document transformation, multilingual review and format projection;
- **NicheFoundry** — governed market and media production infrastructure;
- **Hivenance** — bounded market-intelligence and competing-hypothesis machinery;
- **Outlook Triage and DIO Mail Core** — governed intake, routing, drafts and human-approved sending;
- **Lilith Presence** — separated public and operator-facing presence surfaces;
- **BEAST, Arda, Seraph and related organs** — evidence, governance, challenge, runtime and attestation capabilities.

These are not all equally mature, nor are they all yet compiled through the new factory. The roadmap progressively incorporates and profiles them without pretending that repository presence equals product readiness.

---

## Quick Verification

Run the current phase chain from the repository root:

```bash
python scripts/validate_product_constitution.py
python scripts/validate_product_compiler.py
python scripts/validate_work_pattern_runtime.py
python scripts/validate_obligation_engine.py
python scripts/validate_contractproof_phase5.py
python scripts/validate_obligation_family_phase6.py
python scripts/run_reference_incarnation_gauntlet.py --output /tmp/dio-phase7
python scripts/run_meta_runtime_phase8.py --output /tmp/dio-phase8
python scripts/run_control_deck_phase9.py --output /tmp/dio-phase9
python scripts/run_commercial_truth_phase10.py --output /tmp/dio-phase10
python scripts/run_paid_reference_phase11.py --output /tmp/dio-phase11
python scripts/run_profile_expansion_phase12.py --output /tmp/dio-phase12
python scripts/run_ai_digital_trust_phase13.py --output /tmp/dio-phase13
python scripts/run_regulated_markets_phase14.py --output /tmp/dio-phase14
python scripts/run_self_expanding_product_factory_phase15.py --output /tmp/dio-phase15
python scripts/run_product_incarnation_studio_phase16.py --output /tmp/dio-phase16
```

Focused tests:

```bash
python -m pytest -q \
  tests/test_product_compiler_phase2.py \
  tests/test_work_pattern_runtime_phase3.py \
  tests/test_obligation_engine_phase4.py \
  tests/test_contractproof_phase5.py \
  tests/test_obligation_family_phase6.py \
  tests/test_reference_incarnation_gauntlet_phase7.py \
  tests/test_meta_runtime_phase8.py \
  tests/test_control_deck_phase9.py \
  tests/test_commercial_truth_phase10.py \
  tests/test_paid_reference_phase11.py \
  tests/test_profile_expansion_phase12.py \
  tests/test_ai_digital_trust_phase13.py \
  tests/test_regulated_markets_phase14.py \
  tests/test_self_expanding_product_factory_phase15.py \
  tests/test_product_incarnation_studio_phase16.py
```

---

## Repository Map

```text
config/products/     Product manifests, profiles and golden fixtures
products/            Compiler, runtimes, product adapters and gauntlets
obligation/          Shared Obligation Core
evidence/            Shared evidence sufficiency and gap functions
schemas/             Closed contracts for products, profiles and receipts
dashboard/           GoldenEye and reference-product interfaces
commerce/            Commercial orchestration substrate
adapters/             Bounded bridges to specialist systems
scripts/              Validation, execution and operator entrypoints
state/                Generated operational state and proof projections
telemetry/            Append-only events and measurements
docs/                 Architecture, phase proofs, audits and operating guidance
```

---

## Security and Authority Boundaries

- Never commit API keys, OAuth tokens, payment credentials or private customer evidence.
- Public intake does not accept payment-card or banking credentials.
- Browser return pages are never payment proof; only verified provider events may change payment state.
- Consequential sending, disclosure, publication, spending and delivery remain human-gated.
- Generated proof is not legal advice, professional certification, regulatory approval or a waiver.
- Test receipts must remain visibly controlled and excluded from commercial validation.
- Product maturity belongs to the product that earned it; it is never inherited from another incarnation.

---

## The Thesis

Most AI systems optimize for plausible output.

DIO optimizes for **governed consequence**.

It treats provenance, uncertainty, authority, reproducibility, commercial truth and human judgment as part of the intelligence itself—not paperwork added after generation.

The ambition is a self-expanding product factory capable of discovering and composing new product candidates from reusable governed intelligence without sacrificing the boundaries that make its results trustworthy.

That is **Deterministic Intelligence Orchestration**.


## Phase 16.1 — Media Incarnation

Phase 16.1 crosses the boundary from planned media to produced media. It natively invokes the repository's NicheFoundry campaign functions, renders advertisements, a five-slide carousel and a YouTube thumbnail, synthesizes offline spoken narration, emits timed captions, and composes a real 1080p H.264/AAC video. Sophia reviews the produced script and Evidex binds every resulting byte.

Media creation does not create publication or spend authority. External publication, external sending and media spend remain `REFUSE`; the human gate remains `NEEDS_YOU`.

```bash
python -m pytest -q tests/test_media_incarnation_phase16_1.py

python scripts/run_media_incarnation_phase16_1.py \
  --output /tmp/dio-phase16-1-media-incarnation
```

Expected acceptance token:

```text
DIO_MEDIA_INCARNATION_READY
```
### Vesper quote-to-invoice automation

Vesper customer orders now retain one canonical case through the full commercial path: customer-stated scope and attachments, bounded sample review, operator-priced quotation, customer acceptance of that exact quote, billing details, issued invoice, and invoice return in the same bound web chat. The BUSINESS `invoice_authority` policy must be set to `issue`; the invoice is created only after an exact quote acceptance and a billing name are present. The returned invoice is linked to its case, quote, and final order. Email sending, payment collection, and production release are separate actions and are not triggered by this invoice automation.

Sample review and malware scanning are separate evidence. A completed quotation-complexity review can record the DOCX structure and visual formatting needed to bound a quote while leaving the file in quarantine. A ClamAV `NO_DETECTION` result applies only to the scanned file hash and signature set; it does not establish safety, provenance, or production clearance. The operator dashboard displays the recorded sample review, duplicate upload receipts, governed price band, and the remaining quote gate. A completed sample review must not be shown as pending. The customer still sees the sample as quarantined until a separately authorized processing decision is made.
