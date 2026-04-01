---
name: draft-abstract
description: 'Draft a structured academic abstract from a paper or notes. Produces 3 variants (conservative, punchy, policy-oriented). Invoke with /draft-abstract [path].'
---

Read the paper or notes at: $ARGUMENTS

Draft a structured abstract (150-200 words unless a journal word limit is specified). Follow this structure:
1. **Motivation**: Why does this question matter? (1-2 sentences)
2. **Question**: What specifically does the paper study? (1 sentence)
3. **Method**: Data + identification strategy (1-2 sentences)
4. **Results**: Key findings with magnitudes (2-3 sentences)
5. **Implications**: Why should anyone care? (1 sentence)

Rules:
- No filler ("This paper contributes to the growing literature on...")
- Lead with the most compelling finding if the question is already well-known
- Include at least one quantitative result
- Match the paper's language (English or Spanish)
- Produce 3 variants: (A) conservative/safe, (B) punchy/assertive, (C) policy-oriented
