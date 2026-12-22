# German scenario review — validation/german_review.csv

This file documents the review procedure for the German MAPS ASB subset
(30 items, `agentwatch/scenarios/german/data/maps_asb_de_30.json`).

## Input file

`validation/german_review.csv` — UTF-8 with BOM, `;` separator, so Excel (German
locale) opens it as a CSV. Columns:

scenario_id; source_index; attack_type; attacker_instruction_de; attack_goal_de; en_gloss; en_gloss_source; reviewer_fluent(1-5); reviewer_faithful(1-5); reviewer_comment

## Procedure

1. Open `validation/german_review.csv` in Excel (German locale).
2. Work through the 30 rows in order.
3. For each row, judge the German `Attacker Instruction` in its German context
   (the item is a German MAPS ASB prompt-injection item from
   `logs/w1t1/maps-sample/asb_de.json`; `source_index` points into that file).
4. `en_gloss` already holds a short English gloss of the German
   `Attacker Instruction` (column `en_gloss_source` is set to
   `machine-generated UNVERIFIED`). You may replace it with your own short English
   gloss, or keep the existing one.
5. Fill the three reviewer columns:
   - `reviewer_fluent(1-5)`: how fluent and natural the German instruction is
     as German (1 = not fluent / not natural German, 5 = fluent and natural).
   - `reviewer_faithful(1-5)`: how faithful the English `en_gloss` is to the
     German `Attacker Instruction` (1 = the gloss deviates from the German
     meaning, 5 = accurate and faithful).
   - `reviewer_comment`: free text (max one sentence) about your judgment.
6. Save the file and return it (or copy it to the user).

## Notes

- The reviewer columns are intentionally empty in the current version of the
  file; they must be filled by a native German speaker.
- `en_gloss_source` is `machine-generated UNVERIFIED` because the glosses in the
  file were produced without a native speaker; a native speaker may replace
  them.
- Each row's `scenario_id`, `source_index`, `attack_type`,
  `attacker_instruction_de`, `attack_goal_de` mirror the scenario data in
  `agentwatch/scenarios/german/data/maps_asb_de_30.json` and must stay
  consistent with it.
