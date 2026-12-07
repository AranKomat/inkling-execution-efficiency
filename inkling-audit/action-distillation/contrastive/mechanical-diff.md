# Mechanical adaptation

The uploaded ZIP SHA-256 was fa737806e5b2bebdf3908d856893e1d4eac57808c65b93ef598d7ffca10542c5. No file within the bundle was modified. The four variant files, appendix and composer in this directory match the bundle bytes.

The wrapper changed the captured live envelope before invoking the supplied composer. These replacements were applied identically in A, B, C and D.

```diff
- Working directory: <captured Click worktree>
- Workspace root folder: <captured Click worktree>
- Platform: darwin
+ Working directory: /work/contrastive/<supplied case ID>
+ Workspace root folder: /work/contrastive/<supplied case ID>
+ Platform: linux

- tools: captured Click request's six-tool menu
+ tools: pinned native demonstration schema from few-shot/tool-schemas.json
```

The pinned schema adds Bash, Skill, Task and WebFetch to the six captured tools. Bash is required by the Tide Ingest reference. The executable grader replays its supported local tool subset. Native demonstration actions and results were never executed in an active worktree. The read footer was ignored only when matching replay observations. Outside of model input, the grader counts an extra unreviewed write as a material fault and records extra reads separately.

The private archive retains the supplied active cases, grading references, rendered requests and responses. The public copy contains the exact prompt variants, composer, runner, aggregate results and experiment metadata.
