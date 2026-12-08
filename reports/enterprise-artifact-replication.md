# Enterprise artifact reliability and replication

## Diagnosis

The original OpenCode comparison at `0ee989f` saved six artifacts per arm, with
four clean stock exits and zero clean Work-humanizer exits. All 12 failed
primary runs had a terminal provider response. Nine stopped after a
tool-call response for which there was no matching OpenCode tool
acknowledgement, and three saved the artifact and received the final
provider reply but did not exit. Five of the nine tool-call stalls already
had a saved artifact. The four other drafts were recovered from unexecuted
patches and remain outside delivery counts.

| Last verified boundary | Prior runs |
|---|---|
| Clean terminal reply and artifact | 01 stock, 02 stock, 04 stock, 06 stock |
| Final reply and artifact saved, process did not exit | 01 skill, 02 skill, 03 skill |
| Tool-call reply with no matching acknowledgement, artifact already present | 03 stock, 04 skill, 05 stock, 07 skill, 08 skill |
| Tool-call reply with no matching acknowledgement or artifact | 05 skill, 06 skill, 07 stock, 08 stock |

The absence of an acknowledgement cannot isolate a parser failure from
dispatch or event-loop progress. No failed primary run was attributable to
an upstream inference error, and no last call had a recorded tool execution
error. An audit of the eight interrupted local runs and 23 archived
interrupted cloud runs also ended at provider tool-call responses with no
matching acknowledgement. Those attempts are outside the primary counts.

### Replay and live smoke tests

- Native Responses SSE replay of the original stock landing page delivered
  the artifact and exited cleanly in about two seconds.
- Buffered Chat Completions SSE replay of the stalled task-05 skill run
  executed the pending patch and wrote a byte-identical PRD to the captured
  draft in about five seconds. The archive ended before a final model reply,
  so the process exited with the intentional replay-exhaustion error.
- Replay of the stalled skill guide's unmodified provider-native Chat
  Completions stream also executed its patch and wrote the guide. Its
  response archive likewise ended before a final assistant reply.
- In live tests with one OpenCode process, the unmodified provider stream
  stalled in both arms. Stock saved its guide, and the skill arm did not.
  Local replay and live single-process tests rule out malformed captured
  patch data and concurrency as necessary causes for these reproduced
  symptoms. They do not identify the exact source-code defect.
- The matched single-process buffered smoke also stalled in both arms.
  Neither saved an artifact. Its last responses contained a todo update
  (skill) and three glob calls (stock).
- The separate synchronous file-only runner delivered both smoke guides and
  both runs exited cleanly. It uses the same OpenCode prompt and tool schemas
  with an independent tool loop and synchronous JSON responses.

The evidence identifies a live OpenCode progression and termination
problem downstream of successful provider replies. The buffered gateway is
not required for the stall, and its encoding can drive the same edit
successfully during replay. No specific OpenCode, SDK, or Bun defect was
proved.

## Replication

All eight source packs and grading rubrics remain frozen.
The replication used GPT-6.2 Sol Medium on the same pinned OpenAI route,
the original 8,192-token cap, and the original Work-humanizer files and
adapter. It used fresh workspaces, randomized dispatch order (seed 811203),
and up to six independent synchronous runs on DigitalOcean. Calls within a
tool batch execute sequentially. Tool-result formatting and patch handling
are independently implemented, and there are no OpenCode background calls.
This is a distinct harness condition. The saved source contents, provider
routes, original system instructions, treatment appendix and tool schemas
were checked across all 177 requests.

Both arms saved **8/8 artifacts** and recorded **8/8 clean terminations**.
All 16 artifacts were scored without patch recovery or retries. The blind
review preserves the original left/right assignments in a new file, leaving
the previous review and ratings intact.

| Metric | Stock | Work-humanizer |
|---|---:|---:|
| Decider mean | 50.3 | 59.9 |
| Artifact words | 4,054 | 3,186 |
| Median wall time | 36.5 s | 31.6 s |
| Median time in provider calls | 36.3 s | 29.5 s |
| Model requests | 85 | 92 |
| Tool calls | 108 | 112 |
| Input tokens | 336,024 | 947,114 |
| Cached input tokens | 285,037 | 845,717 |
| Reasoning tokens | 926 | 1,385 |
| Other generated tokens | 13,453 | 12,874 |
| Generation spend | $0.299 | $0.479 |
| Fidelity spend | $0.100 | $0.096 |

The skill raised Decider in six of eight pairs, with a mean paired
increase of 9.6 points. The biggest gain was the inference report (+25.2).
The PRD declined 14.8 points and the strategy memo declined 1.4. The
treatment reduced total words by 21%. Median runtime was lower in this
batch despite more requests and higher spend. A single draw per task and
provider timing variance limit any latency claim.

The fidelity judge was also GPT-6.2 Sol. It flagged two artifacts per arm
for missing CTA or setup links on the fixed landing-page template.
The skill PRD elevated an unresolved self-approval policy to a required
pilot rule, while stock narrowed the expiry rule and treated an informal
market signal too confidently. Both Relayline artifacts changed the title
outside the copy slots. The finance calculations and schema-based guide
checks passed in both arms. These are draft-level judgments and should be
read with the blind preferences, which are pending.

No mechanical feedback, model training, or Pangram submissions occurred.

Replication generation and fidelity scoring cost **$0.975**. The six live
smoke trials cost **$0.187**, bringing additional reported API spend to
**$1.162**. Local replay incurred zero model spend. The temporary
DigitalOcean worker was deleted after the raw evidence was retrieved.
