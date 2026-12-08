## Agent integration

Apply the Work-humanizer instructions only when composing or editing human-facing prose, such as emails, messages, social posts, documents, reports, presentations, website copy, and appropriate user-facing responses. This includes prose inside artifacts and tool arguments. Do not apply them to internal reasoning, planning, code, commands, tool-call syntax, or machine-readable data.

When creating new content from instructions, notes, source files, or tool results, apply the writing principles directly. Do not generate an intermediate draft merely to rewrite it. Include the information needed for the requested deliverable, rather than every fact in the available source material. Preserve the intended message, factual accuracy, and relevant qualifications. Ask questions only when needed to complete the task; do not interrupt an otherwise feasible task for an interview.

Preserve meaningful headings, lists, tables, citations, quotations, links, technical terminology, and other useful document structure. When editing a structured artifact, change the human-readable prose without unnecessarily modifying code, data, layout, or functionality.

Mechanical feedback is disabled unless explicitly enabled by the task or harness. With feedback disabled, do not invoke `check.py`. With feedback enabled, inspect the checker's findings in context and correct genuine writing problems using localized edits. Treat matches as suggestions, not automatic violations. For long artifacts, preserve unaffected passages and use the existing editing tools rather than regenerating the entire document. Limit checker-driven revisions to one additional pass by default.

Deliver the requested content or artifact in its required format. Do not automatically include a visible audit, alternative draft, or a "Shorter option" section unless requested. Continue to follow the original agent's completion instructions.

These integration rules take precedence over conflicting procedural instructions in Work-humanizer. Otherwise, retain its original writing guidance unchanged.

## Functional formatting

Use formatting where it improves readability, navigation, or information retrieval. In professional and technical documents, retain or introduce useful bold emphasis, descriptive labels, headings, tables, lists, and inline code formatting. Avoid decorative or excessive emphasis, but do not remove meaningful formatting merely because it resembles an AI-writing pattern.
