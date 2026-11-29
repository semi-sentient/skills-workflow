# Skills Workflow

A shared library of agent workflow skills. The language below is the orchestration vocabulary the skills (chiefly `run-plan`) use internally — canonical terms first, aliases to avoid after.

## Language

**File-backed research**:
Research whose findings are destined for a `research-<topic>.md` file that later agent briefs point at. The researching agent writes the file itself and returns only a digest plus the path.
_Avoid_: persistent research, heavy research, general-purpose research (that names the worker, not the tier)

**Inline lookup**:
Research whose complete answer fits the ≤8-line digest and has exactly one consumer. Returned inline; no file is ever created.
_Avoid_: narrow lookup, single-fact lookup, Explore research

**Destination rule**:
The tier-selection rule for research: pick by where the findings land (a file that briefs reference → file-backed; a digest with one consumer → inline lookup), decided when the topic is composed — never by predicting output size.
_Avoid_: screenful threshold, size threshold

**Write scope**:
A file-backed research agent's single write authorization: exactly one resolved findings-file path, never repository source. A prompt directive verified by the orchestrator with `git status --porcelain` after the agent returns.
_Avoid_: write permission, sandbox

**Triage pass**:
The `tend-steering-docs` pass that runs before the branch choice and moves not-a-rule sections verbatim out of the steering docs, reviewed by the human one section at a time.
_Avoid_: third branch, log cleanup

**Not-a-rule**:
Steering-doc content that gives a future agent nothing to do or avoid: history, status, or a description of the project. A copy of a sibling steering file is not in this class; it is a duplicate, and condensing handles it.
_Avoid_: bloat, noise (condensing's cut candidates are rules judged one at a time)

**Live-constraint entry**:
A log entry that also tells a future agent to do or not do something that still applies. It is a rule with a story around it. The rule stays in the steering doc with its why, which is what went wrong and what it cost; the story is the rest: when it happened, who was there, how it was traced and repaired.
_Avoid_: incident entry, provenance entry

**Steering-docs log**:
The one file outside the steering docs that receives what leaves them, verbatim and in its original order: the content a triage pass moves out, and the rules a restructure finds superseded.
_Avoid_: archive, history doc, changelog, archive home

**Provenance**:
The "why" attached to a rule: an incident, a trade-off or an overridden default that explains it. An entry with no rule in it has no provenance.
_Avoid_: history, past-incident reference (a record of an incident with no rule is not-a-rule)

## Example dialogue

> **Dev:** Phase 2 needs the routing layer mapped — is that an inline lookup?
> **Expert:** Who reads the answer? If the phase brief will point at a research file, it's file-backed by definition — the destination rule doesn't care how small you hope the findings are.
> **Dev:** And "which package manager does this repo use?"
> **Expert:** One fact, one consumer, no file — inline lookup. If the answer somehow comes back as three screens, you misjudged the tier, not the agent.
