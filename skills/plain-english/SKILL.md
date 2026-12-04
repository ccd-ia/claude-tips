---
name: plain-english
description: Strips marketing-deck register out of English prose and checks that claims match their evidence. Removes corrective antithesis ("it's not X, it's Y"), colon reveals, fragment-for-punch, forced rules of three, rhetorical-question headings, and the leverage/unlock/empower/seamless/robust vocabulary; flags unsourced numbers, hidden agents, and confidence the evidence doesn't support. Use this SKILL whenever writing, editing, or reviewing English documents, memos, reports, papers, proposals, emails, slides, README files, or commit messages — both when drafting from scratch and when revising a draft, and even if the user does not mention style, tone, or jargon.
---

# Plain English

English prose for memos, reports, papers, and proposals, with the consulting-deck register removed.

Unlike a translation problem, nothing here is foreign to English. Clefts, dashes, fragments, and triads are all legitimate English. The failure is register: devices that belong to persuasion writing migrate into documents whose job is to inform, where they add rhythm at the cost of precision. The deeper cost is epistemic — marketing register makes vague claims sound settled, so a style pass that ignores the evidence behind the sentences fixes the wrong half of the problem.

Work in two passes: **register** (sections 1–3) and **evidence** (section 4). The second matters more. A plain sentence making an unsupported claim is worse than an ornate sentence making a true one.

## When to apply

- English memos, reports, papers, proposals, institutional email, documentation, slide text, commit messages, README files.
- Both drafting and revising. Apply while writing, not only as cleanup.
- Do not apply to: text the user has declared as marketing copy or a landing page; direct quotations; dialogue in fiction; the user's own voice in a personal note where they have asked for warmth over concision.

### Relation to the other language skills

| Text | Skill | Governing constraint |
|---|---|---|
| Maintenance manuals, procedures, safety instructions | `ste100` | ASD-STE100 controlled vocabulary and its 53 rules |
| Memos, reports, papers, proposals, email, docs | `plain-english` (this one) | Register plus the evidence pass |
| Any Spanish text | `spanish` — mode `natural` (the reader evaluates) or `claro` (the reader executes) | `spanish/references/precedencia.md` |

`ste100` wins wherever it applies: its approved-word list is a hard constraint,
and this skill's vocabulary advice is a preference. Do not run both on the same
passage — STE already forbids most of what section 2 targets, and layering this
skill on top will push the text back out of the approved vocabulary.

The evidence pass (section 4) is the exception: it is orthogonal to register and
applies to STE documents too.

## Review procedure

Two passes, like `ste100` and the Spanish pair: the mechanical one first, then
judgment. **Do not hunt the lists by eye.** Finding every instance of these
rules across a long document by reading takes several passes and still leaks
cases; the script finds them all at once and leaves your attention for what
actually needs it.

### Phase 1 — Audit

```bash
python3 scripts/check-english.py FILE
python3 scripts/check-english.py --json FILE
pbpaste | python3 scripts/check-english.py -
```

Standard library only. Skips code blocks, fences, LaTeX preamble and HTML tags;
understands org, markdown and LaTeX headings. Exit `1` on any ERROR, `2` if the
file is out of scope.

Covers: corrective antithesis, colon reveals, throat-clearing openers,
"This means…" connectives, enablement verbs, filler adjectives, deck nouns,
empty phrases, hollow intensifiers, nominalization chains, hedge stacking,
percentages with no denominator, and agentless passives. In headings, and in the
document title too (`#+title`, `#+subtitle`, front-matter `title`), after
stripping numbering such as "2." or "2.1": question headings with or without the
question mark ("Why this matters"; "How to …" stays), colon reveals (WARN on the
document title, where "Title: subtitle" is a convention), gerund openings, Title
Case, and lists of three or more items (WARN). Org task headings (TODO,
WORKING…) are tasks, not titles, and are checked as prose.

### Phase 2 — Read for what the regex cannot see

The script deliberately does not guess at these; you judge them by reading:

- Whether a fragment earns its punch, or is the fifth in a row.
- Whether a rule of three is padded to reach three.
- Whether a section ends on an epigram instead of information.
- Whether a one-sentence paragraph is the one that deserved it.
- **Whether each claim's confidence matches its evidence** — section 4. This is
  the pass that matters and no linter performs it.

A `title-case` or `hidden-agent` WARN is a question, not a verdict: a proper
noun looks like Title Case, and "the repository is managed with Ansible" has a
genuinely irrelevant agent. Read the whole text first, to fix audience and
purpose. A board memo and a research note tolerate different things.

### Phase 3 — Rewrite

Most corrections are structural, not word swaps. Swapping "leverage" for "use"
in a sentence that still hides its agent has fixed nothing.

Check that nothing was lost: cutting jargon should not cut information, hedges
that were doing real work, or the author's voice.

### Phase 4 — Re-audit until it converges

**Run the script again on the rewritten text.** Recasting introduces new
problems: joining two fragments can produce a hedge stack, and replacing a
passive can introduce an abstract subject. The first pass is never the last.
Iterate until no ERROR remains, capping at about five rounds.

This is what turns "several passes until it looks right" into a loop with a
stopping criterion. Without it, "done" is a feeling.

### Phase 5 — Deliver

Deliver the revised text, and say **how many findings remain and why**. A WARN
may survive on purpose — a proper noun, an agent that genuinely does not
matter — but it may not vanish unmentioned. If the user asked to see changes,
list the structural rewrites and the evidence flags separately; do not itemize
every word substitution.

**Known limit:** a document that *names* banned vocabulary — a style guide, a
glossary, this file — trips its own rules. Labelled runs of comma-separated
terms are skipped for that reason, but quoted prose is not detectable. Treat
findings inside quotations as noise; the skill never applied to quotations.

## 1. Structure

| Tic | Fix |
|---|---|
| "It's not X, it's Y" / "X isn't just Y, it's Z" | State Y. Keep the antithesis only when a reader would actually have assumed X. |
| Colon reveal: "The result: a 30% drop" | Write the sentence: "Shrinkage fell 30%." |
| Em-dash aside for emphasis | Comma, parenthesis, or a separate sentence. Reserve the dash for genuine interruption. |
| Fragments for punch. Like this. | Join into clauses. A fragment is worth one appearance in a document, not five. |
| Rule of three with padded members | Use the number of items there are. Two is a fine number. |
| Rhetorical question as heading | Noun phrase naming the content: "Why this matters" → "Operational impact". |
| "This means…" / "This matters because…" as connective | Subordinate to the prior sentence or cut. |
| "Here's the thing" / "The reality is" / "Let's be clear" openers | Delete; start with the claim. |
| One-sentence paragraph as drumbeat | Reserve for the one point that deserves it. |
| Ending a section on an epigram | Last line should carry information, not close a rhythm. |

## 2. Vocabulary

Cut or replace:

- **Enablement verbs**: leverage, unlock, empower, enable, drive, accelerate, streamline, facilitate, harness, catalyze. Name the action instead. "This enables teams to cut costs" → "Teams cut costs by X."
- **Filler adjectives**: robust, scalable, seamless, holistic, comprehensive, best-in-class, actionable, key, critical, powerful, cutting-edge, world-class. If the adjective does not exclude an alternative, delete it.
- **Deck nouns**: journey, space, ecosystem, landscape, north star, table stakes, low-hanging fruit, learnings, asks, spend (as noun), ideation, alignment.
- **Empty phrases**: moves the needle, delivers value, at scale, double-click on that, circle back, from a X perspective, in terms of, when it comes to.
- **Hollow intensifiers**: incredibly, truly, deeply, fundamentally, genuinely, remarkably, uniquely. Almost always deletable without loss.
- **Nominalizations**: "the implementation of an improvement to the process" → "improving the process". Prefer verbs over -tion nouns.
- **Hedge stacking**: "may potentially help to somewhat reduce" → pick one hedge, or state the uncertainty numerically.

Word choice is the shallowest layer. Swapping "leverage" for "use" in a sentence that still hides its agent has fixed nothing.

## 3. Formatting

- Headings name content, not arguments. Sentence case unless a house style says otherwise.
- Bullets carry parallel items of unforced length. Prose is the default; bullets are for genuine lists. A bulleted argument is usually a paragraph that lost its connectives.
- Bold marks terms, not whole sentences for drama.
- Tables for anything with two dimensions; do not narrate a comparison across four paragraphs.
- No emoji in institutional register unless the user's house style uses them.

## 4. Evidence

The pass that matters. For each substantive claim:

- **Agent**: who did this, who decided, who is responsible? Passive voice and abstract subjects ("the decision was made", "the model shows") hide it. Name the actor unless the actor is genuinely irrelevant or deliberately withheld.
- **Denominator**: "30% improvement" over what baseline, measured how, on what sample, over what period? A percentage with no denominator is decoration.
- **Provenance**: is the number measured, modeled, estimated, or quoted from someone else? Say which. "Estimated" and "observed" are different words for a reason.
- **Confidence**: does the sentence's certainty match the evidence? Downgrade "shows" to "suggests" where the design only supports association. Also upgrade — false modesty about a well-supported finding is the same error in the other direction.
- **Falsifiability**: could the claim be wrong, and would the reader know how to check? Claims that cannot fail are not informative.
- **Counterevidence**: does the text mention what did not work, or only what did?

When a claim cannot be supported, the fix is not softer wording. Either supply the support, state the uncertainty plainly, or cut the claim.

## Example

**Before**
> Unlocking Operational Excellence
>
> It's not just a pilot — it's a blueprint. Our robust, scalable approach leverages real-time data to empower teams across the organization. The result: a 30% improvement.
>
> This means significant value at scale. Fundamentally, the learnings here move the needle on our north star metric.

**After**
> Warehouse pilot results
>
> Over twelve weeks at the Querétaro site, shrinkage fell from 4.1% to 2.9% of inventory value, a 30% relative reduction. The change followed the introduction of daily cycle counts; we did not run a control site, so we cannot separate the counting from the concurrent staffing change.
>
> If the effect holds at the other four sites, annual savings would be roughly $1.2M. We recommend a controlled rollout at two sites before committing to the network.

The rewrite is longer. Plain English is not shorter English — it is English that has stopped hiding what it does not know.

## Delivery

Return the revised text clean unless the user asks for markup. When they do, separate structural rewrites from evidence flags: the first are style decisions they may reverse, the second are questions only they can answer.

For contested cases and the limits of these rules, see `references/edge-cases.md`.
