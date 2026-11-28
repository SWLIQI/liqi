# LIQI AI Video Crew (liqi-crew)

A seven-role AI video-prompt pipeline shipped as a **standalone skill**, separate from `liqi-video-forge`.

The package bundles its runtime base under `base/`: `liqi-video-forge v7.5.3`, including rules, mechanical gates, fixtures and maintenance tests. No separate main-pack installation is required.

## Roles

| Agent | Role | Boundary |
|---|---|---|
| Dingxi | Orchestrator | Dispatches and assembles; never writes specialist output |
| Shuwen | Narrative | Script gates, dialogue, speech rate, foreshadowing |
| Suxing | Assets | 4View, 16-item text lock, scenes, style anchors |
| Goujing | Storyboard | Shots, staging, axis, quotas, combat tiering |
| Fucheng | Delivery | Model-surface wrapping, parameters, batch sheets |
| Shenggui | Audio | Sound design, voice alignment, SRT |
| Guojian | QC | Full gate ledger, four-state verdict, rework mapping |

## Usage

Say “use the liqi expert crew”, “run the full gate stack”, or ask for a single specialist. With subagent support, Dingxi dispatches independent roles; without it, the same seven phases run in sequence.

## Verification

```bash
npm test
npm run test:base
npm run test:full
```

Unchecked and N/A are never counted as pass.
