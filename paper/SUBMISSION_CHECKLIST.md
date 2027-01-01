# Publication Readiness Checklist

## Current state

- [x] Generic IEEE conference-style LaTeX draft exists: `Prajwal_PINN_IEEE_ICRA.tex`
- [x] Regenerated system-architecture and high-data figures; excluded the unverified rollout archive
- [x] Rebuild the draft PDF successfully after the corrections
- [x] Inspect final extracted text, page count, and figure legibility
- [ ] Select an open venue and check its current CFP, template, page limit, and paper type
- [ ] Do not describe this draft as venue-compliant or submission-ready

## Results and reproducibility blockers

- [x] Add a current synthetic comparison runner; it is a new protocol and has not reproduced the archived vectors
- [ ] Run the synthetic comparison at its declared multi-seed/full-epoch settings and record its split manifest
- [x] Recompute unpaired Welch sensitivity tests from the five archived values; disclose that run-pairing IDs are missing
- [ ] Recover the original run-pairing manifest before making a paired or confirmatory statistical claim
- [ ] Decide whether the final paper needs a multiplicity adjustment or a narrower confirmatory hypothesis
- [ ] Rerun real-flight evaluation with the corrected prediction definition and reconcile the incompatible archived protocols
- [x] Correct the current LOO PINN prediction to add the physical acceleration to its residual
- [x] Repair the GNN feature dimensions and add seeded trajectory archives with trajectory-level holdouts
- [ ] Run a full multi-seed GNN comparison and document its graph-generation assumptions
- [x] Exclude rollout figures and quantitative claims because the archive has no documented horizon or matching evaluation entry point
- [ ] Restore a runnable rollout evaluation script before adding rollout results to a future manuscript
- [ ] Verify every table, caption, method description, and cited repository capability against source and output

## People, references, and integrity

- [x] Author names and corresponding email entered as supplied by the user
- [ ] All four authors confirm author order, names, affiliation, contributions, and corresponding-author details
- [ ] All authors review and approve the exact final PDF
- [ ] Verify all bibliographic metadata against publisher or proceedings records
- [ ] Run the final manuscript through the institution/venue-approved similarity checker; no Turnitin or iThenticate report has been obtained
- [ ] Review quotations, paraphrases, attribution, and AI-assisted text with all authors

## Submission package

- [ ] Apply the selected venue's exact official template and current CFP requirements
- [ ] Confirm venue page limits and anonymization rules, if applicable
- [ ] Verify PDF fonts, references, figure legibility, accessibility, and page count
- [ ] Test public code/data links and document licenses and permissions
- [ ] Prepare required disclosures, ethics/compliance statements, and cover letter

No plagiarism certificate, co-author approval, venue decision, or paper submission has been completed.
