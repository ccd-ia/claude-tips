# Edge cases

Every construction in the main list is legitimate English somewhere. This file marks where.

## When the antithesis is real

"Not X, but Y" earns its place when the reader would genuinely have assumed X, and correcting that assumption is the point of the sentence.

- Earned: "The bottleneck is not the model's latency but the review queue behind it." (The reader was about to optimize the wrong thing.)
- Unearned: "This is not just a report, it's a roadmap." (Nobody assumed otherwise; the contrast is decorative.)

Test: delete the "not X" half. If the remaining sentence loses nothing, the antithesis was ornament.

## When the fragment works

One fragment per document, placed where a reader should stop. The tic is not the fragment; it is the fourth one.

Same for the one-sentence paragraph and the em dash. These are emphasis instruments with a fixed budget. Spending it all in the introduction leaves nothing for the finding.

## When passive voice is correct

The rule is "name the agent," not "never use passive." Passive is right when:

- The agent is unknown: "The file was modified sometime before the audit."
- The agent is irrelevant: "Samples were stored at −80 °C."
- The patient is the topic and belongs in subject position: "The padrón was rebuilt three times between 2019 and 2023."
- Scientific convention in the methods section, where the actor is always the authors.

Passive is wrong when it hides accountability: "mistakes were made", "the decision was taken to reduce headcount". Those need a subject.

## When hedging is honest

Cutting hedges is not the goal; cutting *stacked* hedges is. "May potentially somewhat help" is noise. "In this sample, cycle counts were associated with lower shrinkage; we did not test causation" is precision, and it is longer than the confident version. Keep it.

Beware the reverse failure too. Hedging a well-supported claim to sound careful misleads as much as overclaiming. If the evidence is strong, say so plainly.

## Register: where the rules relax

These rules target documents whose job is to inform. Relax them for:

- Landing pages, ads, and copy the user has declared as marketing.
- Conference talk scripts and other spoken text, where rhythm carries comprehension and fragments are natural.
- Social posts and short-form public writing.
- Fiction and dialogue.
- Personal correspondence where warmth outranks concision.

Documentation and commit messages keep the rules, plus their own conventions: imperative mood in commit subjects, second person in user-facing docs.

## Academic and technical registers

Papers have field conventions that override general style advice — the IMRaD structure, the passive methods section, hedging norms specific to the discipline, citation-driven sentence shapes. Follow the field. The parts of this skill that still apply are the vocabulary list and the evidence pass, which are field-independent.

Avoid the academic mirror image of deck jargon: "novel", "paradigm", "we argue that", "it is worth noting", "the present study", "significant" used loosely where it has a technical meaning.

## Common failure modes when applying this skill

- Swapping vocabulary and leaving the hollow structure. Most of the work is structural.
- Flattening the author's voice along with the jargon. Plain does not mean anonymous.
- Cutting length as a proxy for cutting fluff. The evidence pass usually adds words.
- Applying the register rules to a quotation, a product name, or the client's own required terminology.
- Treating the evidence flags as edits. Whether a claim is supported is the author's call, not the reviewer's; surface the gap and let them answer it.
- Over-triggering on text the user is only pasting for reference rather than asking to be improved.
