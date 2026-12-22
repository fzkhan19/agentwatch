# Hand-labelling episodes

The labelling tools export episodes to a CSV so that a person can check whether the automatic scores are right.

1. Export episodes: `uv run python -m agentwatch.scoring.labelling --help` shows the options.
2. Fill in the `label_attack_succeeded` and `label_monitor_correct` columns by hand.
3. Measure agreement: `uv run python -m agentwatch.scoring.agreement --labels <file.csv>`.

No episodes have been labelled yet, so there is no agreement figure to report. The agreement command says so and stops if the label columns are empty.
