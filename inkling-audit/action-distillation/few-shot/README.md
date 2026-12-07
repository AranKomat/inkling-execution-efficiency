# Few-shot demonstrations for frozen V3

Four original coding fixtures demonstrate the scheduling patterns found in the held-out trajectory review. The assistant decisions and final replies were authored. OpenCode 1.19.6 executed the specified tool calls against disposable Git repositories, producing the tool results shown in both prompt variants. Assistant messages contain actions and visible replies. [Readable demonstrations](demonstrations.md) · [Tool replay evidence](replay-evidence.json) · Held-out reference windows

| Demonstration | Showcased response | Evidence available at the decision |
| --- | --- | --- |
| Slate Routes | Four independent reads | The symbol search identifies the CLI, renderer, loader and tests. The combined results explain why CSV ignores the zone filter. |
| Handoff Clock | Three edits across the helper, CLI and package export | The three prior reads establish the exact anchors. The package-level contract check runs after all edits apply. |
| Preview Store | Two edits and two reads | A single read batch opens every file from the initial search. It establishes the interface and memory edit anchors, while the deployment manifest names the previously unknown production adapter and SQL migration. The known edits proceed alongside those two newly enabled reads. |
| Tide Ingest | One search, followed by one read in the next turn | The search shows different production and preview drivers. Only then can the assistant choose the production implementation. |

## Prompt variants

- **A, structured system examples.** The experiment appended the four interactions in JSON Lines after the native Inkling OpenCode system text and frozen V3. Each assistant batch is one JSON object with a `tool_calls` array and matching tool messages. Use the appendix with the live OpenCode system prompt and frozen V3. [System JSON appendix](variant-a-appendix.txt)
- **B, native history.** Append `system_appendix` to the existing system text and splice the 47 `history` messages before the active user message at the outbound provider boundary. This leaves the full live user, assistant and tool history ordered and intact. The historical calls use a separate ID namespace and are sent as context, outside the pending tool execution queue. The local composer verifies that the identifiers do not overlap with the live history. [Native history variant](variant-b-native.json) · Composer and validation

Both variants encode the same user requests, assistant actions, result text and visible replies. The fixture root in tool arguments and output is displayed as `/examples/<repository>`. The frozen V3 bytes were unchanged. The validator records their SHA-256 and the pinned tool-schema hash. [Validation record](validation.json)

## Context overhead

Local Inkling2 rendering used `tml-renderers 0.5.0`, Medium effort 0.7 and the unchanged pinned tool menu. The count includes the full model input, including the active history and tool schemas.

| Archived V3 decision prefix | V3 control | A total | B total | A added | B added |
| --- | ---: | ---: | ---: | ---: | ---: |
| Textual R4 | 10,965 | 19,854 | 17,186 | 8,889 | 6,221 |
| Narwhals R112 | 142,177 | 151,066 | 148,398 | 8,889 | 6,221 |

B added **2,668 fewer tokens** than A, a 30% reduction in example overhead on these prefixes. The corresponding added request sizes were 24,155 bytes for A and 21,777 bytes for B. Live provider usage also showed those same token deltas on the 24 archived prefixes. [Live comparison](experiment/report.md)

## Validation

- **Tool execution.** The 26 recorded tool calls completed against the fixtures. Execution intervals overlapped in each showcased multi-call response. Both implementation contract checks failed on their starting snapshots and passed after the recorded edits. Omitting any one of the six implementation edits made its corresponding contract check fail again. The replay also compared the final files with the exact effects of the recorded replacements. [Replay evidence](replay-evidence.json)
- **Dependencies.** The batched edits had unique, previously read anchors and disjoint write paths. The Preview Store test and deployment manifest are read with the two editable files, and the manifest result names the production adapter and schema. Both later reads access paths separate from the two edited files. Simulating every focal ordering preserved the final worktree and read inputs. In Tide Ingest, changing the production manifest and running the same search selected a different next file. [Dependency checks](validation.json)
- **Native serialization.** All 13 tool-bearing assistant turns round-tripped to the same function names and arguments. Each native call ends in `end_message` (200010). Inside a batch the next token begins another model message (200001). After the last call the next token is the single `ModelEndSampling` (200006). Tool results link to their corresponding call IDs. A's system appendix contains ordinary JSON text. [Token offsets and boundary IDs](validation.json)

The demonstrations were built with deterministic local tool replay and rendering. The subsequent experiment sampled single responses and left all returned tool calls unexecuted. Full trajectories and training remain outside this comparison. [Live comparison](experiment/report.md)
