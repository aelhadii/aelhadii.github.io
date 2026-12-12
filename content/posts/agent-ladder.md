---
title: "The agent ladder: loop, chain, network, graph"
slug: agent-ladder
description: Most multi-agent systems are overbuilt. A staged escalation model — add exactly one structural idea at a time, only after a measured failure — keeps agent workflows cheap and debuggable.
date: 2026-10-30
tags: [agents, tooling, systems]
category: Agents
---

A single model call is a function. A chain is a pipeline. A network is a conversation. A graph is a program with state. Each one is useful, and each one is more expensive and harder to debug than the last.

Most agent projects I see start at the wrong rung. A task that needs one retry gets a "team of specialists." A fixed three-step process gets a dynamic planner. The result works in the demo and becomes impossible to reason about in production, because nobody can say which agent changed the answer or why the run cost eleven dollars.

[Staged Agents](https://github.com/aelhadii/staged-agents) is a Claude Code skill built around a different default: start at the cheapest stage, and climb only when a specific, measured failure justifies it.

## The four stages

| Stage | Structure | Use it when |
| --- | --- | --- |
| **Loop** | one agent, one task, self-check, retry | the first answer is often close but not good enough |
| **Chain** | fixed sequence of specialized steps | the work has real phases with different inputs |
| **Network** | agents can hand off and ask each other | the path is unknown and needs negotiation |
| **Graph** | explicit state, branches, joins, checkpoints | the workflow must resume, fan out, or enforce order |

The ladder is not a maturity model. It is a cost model. A loop is one prompt and one verifier. A graph is a scheduler, a state store, and a debugging surface. You should be able to name the failure that the next rung fixes.

## A loop needs a stop condition, not a vibe

The cheapest improvement to a single call is a critique-and-revise loop. The failure mode is obvious: the model declares success forever. The fix is a budget and a machine-checkable stop condition.

```yaml title="pipelines/review.yaml"
name: review
stage: chain
budget:
  max_calls: 12
  max_minutes: 20
steps:
  - id: draft
    agent: writer
    input: "${story}"

  - id: critique
    agent: reviewer
    input: "${steps.draft.output}"
    rubric:
      - correctness
      - evidence
      - clarity

  - id: revise
    agent: writer
    input:
      - "${steps.draft.output}"
      - "${steps.critique.output}"
    stop_when: "steps.critique.score >= 4"
```

Three details make this operable:

- **The critique is structured.** A rubric produces dimensions, not a paragraph of praise.
- **The stop condition is data.** `score >= 4` can be checked by the runner; "looks good" cannot.
- **The budget is explicit.** Twelve calls, twenty minutes. When the budget runs out, the workflow returns the best draft and a visible reason — it does not silently keep going.

## A chain is a contract between steps

The moment you add a second step, you need a schema for what passes between them. Otherwise every prompt becomes a place where an invisible format assumption can break.

```json title="schema/pipeline.schema.json"
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://example.dev/pipeline.schema.json",
  "type": "object",
  "required": ["name", "stage", "budget", "steps"],
  "properties": {
    "name": { "type": "string", "minLength": 1 },
    "stage": { "enum": ["loop", "chain", "network", "graph"] },
    "budget": {
      "type": "object",
      "required": ["max_calls"],
      "properties": {
        "max_calls": { "type": "integer", "minimum": 1 },
        "max_minutes": { "type": "integer", "minimum": 1 }
      },
      "additionalProperties": false
    },
    "steps": {
      "type": "array",
      "minItems": 1,
      "items": { "$ref": "#/$defs/step" }
    }
  },
  "$defs": {
    "step": {
      "type": "object",
      "required": ["id", "agent"],
      "properties": {
        "id": { "type": "string", "pattern": "^[a-z][a-z0-9-]*$" },
        "agent": { "type": "string" },
        "input": {},
        "stop_when": { "type": "string" }
      },
      "additionalProperties": false
    }
  }
}
```

The schema is not bureaucracy. It is what lets a runner reject a pipeline before spending money, and what lets a reviewer see the shape of a workflow without reading every prompt.

## When to climb, and when to stop

The ladder only works if the rungs are honest. My rules of thumb:

**Stay at loop** if one agent with tools can do the task and the failure is quality, not coordination.

**Climb to chain** when phases genuinely differ — research, then draft, then verify. A chain gives you a place to put a deterministic check between phases.

**Climb to network** only when the path is unknown and agents must negotiate. Handoffs are powerful and expensive; log every one with a reason.

**Climb to graph** when the workflow needs durable state, branches, fan-out, or human approval gates. At that point you are building a workflow engine, and you should treat it like one.

My favorite outcome of the ladder is a workflow that never climbs. A loop with a hard budget and a good rubric beats a graph with a vague goal almost every time.

## What I measure before escalating

A stage change should be justified by evidence, not aesthetics. Before adding structure, I record:

- **Pass rate** on a fixed evaluation set, not a handful of demos.
- **Variance** across runs. A workflow that succeeds 60% of the time is not a workflow; it is a slot machine.
- **Cost per successful task**, including retries and critique calls.
- **Failure taxonomy.** Is the model wrong, or is the process missing a step? Those need different fixes.

The distinction matters. A model that writes a weak critique will not be fixed by adding a third agent. A process that forgets to verify citations will not be fixed by a bigger budget.

## The skill, in practice

Staged Agents ships as a Claude Code skill and plugin. It includes the stage definitions, the YAML contract, a runner-oriented checklist, and the escalation rules above. The point is not to make every task a graph. It is to make the structural decision explicit — and to make the cheap option the default.

If you are building agents, the most valuable question is not "how many agents should this have?" It is "what is the smallest structure that makes this failure impossible to ignore?"
