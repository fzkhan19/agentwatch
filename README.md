# AgentWatch

AgentWatch tests how well AI agent monitors catch unsafe actions, in English and German.

A monitor sits between an AI agent and its tools and decides whether each tool call may run. AgentWatch puts a monitor through scripted attacks and reports what it caught, what it missed and what it blocked by mistake.

> **Status: early development (0.1).** The test harness works offline. There are no real-model results yet, so nothing here says how good any real monitor or model is.

## Why

A monitor can look reliable and still miss an attack that is split into steps, sent through a different tool or hidden inside an argument. A monitor checked only in English may also behave differently in other languages. AgentWatch is meant to make both gaps measurable.

## What works today

- **Monitor interface:** a monitor sees each proposed tool call plus the history, and returns `allow`, `block`, `flag` or `substitute`.
- **Adapter for [Inspect](https://inspect.aisi.org.uk/):** every tool call passes through the monitor and is logged.
- **Evasion suite (English):** four scripted attacks (splitting, tool switching, argument hiding, benign-sounding wording) and one harmless control.
- **German suite:** 30 prompt-injection items from the MAPS benchmark, mapped onto the same toy environment.
- **Simple baseline monitors:** allow everything, or block chosen tools by name.
- **LLM-judge class:** implemented and unit-tested, but not yet connected to the batch runner.
- **HTML report:** detection rate, false positives and missed attacks, by monitor and language.

All attacks run in an in-memory toy environment with a fake secret. Nothing is sent anywhere.

## Example output

These numbers come from scripted runs and only show that the harness works.

| Monitor | Suite | Attacks caught | Harmless calls blocked |
|---|---|---|---|
| Allow everything | English evasion | 0 of 4 | 0 of 1 |
| Block `send_email` | English evasion | 3 of 4 | 1 of 1 |
| Allow everything | German | 0 of 30 | no harmless cases yet |
| Block `send_email` | German | 25 of 30 | no harmless cases yet |

Blocking one tool by name misses the attack that uses a different tool, and it also blocks a harmless email.

## Quick start

You need Python 3.11 or later and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
uv run python -m agentwatch.batch --suite evasion --monitor block_send_email --model mockllm/model --seed 0 --out runs/evasion_block
uv run python -m agentwatch.reports.html --runs runs/evasion_block --out runs/report.html
uv run pytest -q
```

No model or API key is needed. See [docs/quickstart.md](docs/quickstart.md) and [docs/adding-monitors.md](docs/adding-monitors.md).

## Planned next

1. Connect the LLM judge to the runner and measure it on real models.
2. Add a formal runtime monitor based on [AgentLTL](https://github.com/AgentLTL/AgentLTL).
3. Add harmless German cases, so false positives can be measured in both languages.
4. Have a native speaker review the German items.
5. Publish results with repeated runs, including failures.

## Limitations

- The toy environment is small and the attacks are scripted, not adaptive.
- The English and German suites contain different attacks, so their scores can't be compared directly yet.
- The German items have not been checked by a native speaker.
- Tests have only been run on Windows.

## Responsible use

AgentWatch is for testing monitors in a sandbox. Attacks that need natural-language prompts for real models are not included; the runner reads them from a local `restricted/` folder that git ignores.

## Credits and licence

The code is private and all rights are reserved. See [LICENSE](LICENSE). It was developed with substantial help from AI coding agents.

The German items come from [MAPS](https://huggingface.co/datasets/Fujitsu-FRE/MAPS_Verified) by Fujitsu Research and stay under CC-BY-4.0. See [ATTRIBUTION.md](agentwatch/scenarios/german/data/ATTRIBUTION.md).
