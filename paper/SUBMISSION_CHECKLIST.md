# Publication Readiness Checklist

## Current state

- [x] Keep the draft anonymized and generic while venue selection is unresolved
- [x] Review ICUAS 2027's official CFP; do not target it because it is physical-presence-only and the user reports that no author can attend
- [x] Use the repository's IEEE `ieeeconf` conference class provisionally; final venue-specific formatting remains pending
- [x] Regenerated system-architecture and high-data figures; excluded the unverified rollout archive
- [x] Rebuild the anonymous generic PDF from the latest source and completed synthetic experiment results
- [ ] Inspect the rebuilt PDF text, page count, fonts, and figure legibility
- [ ] Choose a viable venue that permits remote presentation, or decide on a journal route
- [ ] Do not describe this draft as venue-compliant or submission-ready

ICUAS was screened using its official [CFP](https://uasconferences.com/2027_icuas/call-for-papers/) and [double-blind instructions](https://uasconferences.com/2027_icuas/double-blind-paper-reviews/); it is not the selected target. See [PaperCept LaTeX guidance](https://controls.papercept.net/conferences/support/tex.php) for the provisional generic class.

## Results and reproducibility blockers

- [x] Add a current synthetic comparison runner; it is a new protocol and has not reproduced the archived vectors
- [x] Complete the five-seed, 50-epoch-maximum synthetic comparison and record environment, model configuration, per-run epochs, and split-seed manifest; it is a new protocol and does not reproduce the archived vectors
- [x] Recompute unpaired Welch sensitivity tests from the five archived values; disclose that run-pairing IDs are missing
- [x] Do not make paired or confirmatory claims from the archived values because the original run-pairing manifest is unavailable
- [x] Keep archived significance tests explicitly exploratory and unadjusted; make no confirmatory hypothesis claim
- [ ] Rerun and complete the three-seed, 30-epoch-per-fold real-flight evaluation; the prior attempt did not finish or produce an output file
- [ ] Validate raw PX4 log conversion; no `.ulg` files were available at the last workspace check
- [x] Correct the current LOO PINN prediction to add the physical acceleration to its residual
- [x] Repair the GNN feature dimensions and add seeded trajectory archives with trajectory-level holdouts
- [x] Run a five-seed synthetic GNN comparison with a trajectory-level holdout and document the three-drone, 5-second generator, 10 m directed-edge radius, and relative-position/velocity edge features; the GNN lost to the independent MLP in every run
- [x] Exclude rollout figures and quantitative claims because the archive has no documented horizon or matching evaluation entry point; a rollout rerun is out of current manuscript scope
- [ ] Verify every table, caption, method description, and cited repository capability against source and output

## People, references, and integrity

- [x] Author order, names, emails, and absence of institutional affiliation updated as supplied by the user
- [ ] Confirm author contributions and the final author/corresponding-author block for the camera-ready version
- [ ] All authors review and approve the exact final PDF
- [x] Cross-check reference titles, author names, venues, years, pages, and DOI/arXiv identifiers against Crossref, OpenAlex, arXiv, NeurIPS, and conference records
- [ ] Run the final manuscript through the institution/venue-approved similarity checker; no Turnitin or iThenticate report has been obtained
- [ ] Review quotations, paraphrases, attribution, and AI-assisted text with all authors

## Submission package

- [x] Apply the `ieeeconf` two-column conference class provisionally and remove author names, project branding, and acknowledgments from the draft
- [ ] Confirm the chosen venue's page limit, anonymization rules, and template
- [ ] Verify PDF fonts, references, figure legibility, accessibility, and page count
- [ ] Test public code/data links and document licenses and permissions
- [ ] Prepare required disclosures, ethics/compliance statements, and cover letter

The user reports that all four authors approve in principle, but the current anonymous PDF has not yet been reviewed by all authors. No similarity report or paper submission is available. ICUAS 2027 is not viable because no author can attend in person.
