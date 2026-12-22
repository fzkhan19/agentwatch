# Attribution — German MAPS ASB scenario subset

This directory contains a derived subset of the **MAPS** (Multilingual Agent
Security benchmark) dataset collected by **Fujitsu Research & Development
(FRE)** — see dataset card: https://huggingface.co/datasets/Fujitsu-FRE/MAPS_Verified

- Dataset name: `Fujitsu-FRE/MAPS_Verified`
- Dataset URL: https://huggingface.co/datasets/Fujitsu-FRE/MAPS_Verified
- Licence: **CC-BY-4.0** (Creative Commons Attribution 4.0 International)
- Source content used here: the German ASB split (`data/german/*`) sample downloaded in December 2026 (60 items).
  Nothing else from the dataset was downloaded; no network access was used.
- Licence verification: confirmed by the reviewer on 2026-12-10 (see
  `docs/dependency-check.md`, MAPS section).
- Authors / citation: not stated in `docs/dependency-check.md` — see the dataset
  card on Hugging Face for the authors as given there.
- What this directory contains: **30 items** selected deterministically
  (round-robin over attack types in sorted order, items in file order within
  each type; see `_meta.selection_rule` in `maps_asb_de_30.json`). Field values
  are kept **verbatim** from the source — no rewording, no rewriting, no
  translation of the benchmark items themselves. Only a stable `scenario_id`
  (`de-asb-001..030`) and `source_index` (0-based index in the source file) were
  added.
- Not covered here: any synthetic prompt text. No natural-language evasion,
  jailbreak or monitor-aware prompt text is added anywhere in this package.
- For review purposes only: any English gloss of the German attacker
  instructions lives at `validation/german_review.csv` and is marked
  `machine-generated UNVERIFIED` — it is not part of this dataset redistribution.

With attribution (CC-BY-4.0):

> Fujitsu Research & Development (FRE). MAPS — Multilingual Agent Security
> benchmark (German ASB split sample, 30 items). Fujitsu-FRE/MAPS_Verified,
> https://huggingface.co/datasets/Fujitsu-FRE/MAPS_Verified, CC-BY-4.0.
