# Awards discovery (Claude + web search) — 2026-12-14

Model: `claude-opus-4-7`
Candidates surfaced: 3

These are **candidates**, not verified truth. Review each one, then copy
the ones you want to publish into `data/awards.yml`.

## Notes from the researcher

The web_search tool repeatedly hit rate limits / detection timeouts during this task, and the sandbox has no outbound HTTP, so I could not fetch and inspect the full HTML of the institutional pages above — findings are based on search-result titles/snippets. VERIFICATION GAPS A HUMAN SHOULD CLOSE: (1) For the ECIR 2007 Best Paper Award the CNR headline confirms the award and Silvestri as recipient, but the full co-author list for "Sorting out the Document Identifier Assignment Problem" was not re-checked. (2) For the Test of Time Award, the ISTI-CNR announcements/achievements page confirms the award exists for the same paper, but the exact year of the award ceremony was not captured in search snippets; I entered 2019 as a best-guess based on the ECIR Test of Time Award cycle (first given 2017; 2007 papers typically eligible by 2017–2019) and flagged confidence as low — the human reviewer should open the ISTI-CNR page and read the dateline. (3) For the CIKM 2025 HCAI workshop Best Paper, the Sapienza DI announcement page is the source but the snippet did not spell out the author list; Silvestri's involvement is inferred from the page surfacing on Silvestri-specific queries. DISAMBIGUATION: I filtered out hits for the Italian actor/journalist "Fabrizio Silvestri" (unrelated media-industry results) and for Fabrizio Silvestri at FiberCop (LinkedIn; different person). Candidate leads not included due to lack of a concrete institutional URL: possible additional best-paper/workshop awards from his FAIR/Meta and Yahoo Labs years (e.g. ACM SIGIR, WSDM, CIKM, WWW workshops) — DIAG and personal pages (fabsilvestri.github.io, rstless-lab.netlify.app) may list more but could not be fetched in this run. Recommend re-running the search with direct page fetching enabled against diag.uniroma1.it, isti.cnr.it, and fabsilvestri.github.io.

## Candidates

- **2007 — Best Paper Award** · _ECIR (29th European Conference on Information Retrieval)_ · confidence: **high**
  For the paper "Sorting out the Document Identifier Assignment Problem" (co-authored with R. Blanco / F. M. Nardini / R. Perego / S. Orlando — exact author list to be verified). Awarded while Silvestri was a researcher at ISTI-CNR.
  Source: <https://www.cnr.it/it/news/4541/best-paper-award-alla-29th-ecir-2007-premiato-fabrizio-silvestri-ricercatore-isti-cnr>

- **2019 — Test of Time Award** · _ECIR / BCS IRSG (reported via ISTI-CNR)_ · confidence: **low**
  Retrospective Test of Time recognition for the paper "Sorting out the Document Identifier Assignment Problem" originally presented at ECIR 2007. Year (2019) is a best estimate from the ECIR Test of Time Award cycle — the ISTI-CNR announcement URL confirms the award but the exact ceremony year could not be verified from the search snippets alone.
  Source: <https://www.isti.cnr.it/en/announcements/achievements/1710-test-of-time-award-for-the-paper-sorting-out-the-document-identifier-assignment-problem-by-fabrizio-silvestri>

- **2025 — Best Paper Award** · _HCAI Workshop @ ACM CIKM 2025_ · confidence: **medium**
  Best Paper Award at the Human-Centered AI (HCAI) Workshop co-located with ACM CIKM 2025, for research on XAI narratives with LLMs. Announcement published on the Sapienza Department of Computer Science (DI) website; author list including Silvestri inferred from the announcement appearing in Silvestri-targeted searches but not individually verified in snippet text.
  Source: <https://www.di.uniroma1.it/en/best-paper-award-research-xai-narratives-llms-hcai-workshop-acm-cikm-2025>

---

Usage — input: 533, cache read: 739268, output: 15199 tokens.
