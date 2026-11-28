# Retrieve local evidence and validate proposals independently

Use a separate SQLite FTS5 database so importing documents never requires a settings migration. Rank passages within one explicitly selected document. This keeps storage and evidence inspection small enough for a laptop and makes retrieval deterministic in tests. Trade-offs include lexical matching and fixed-size passage boundaries. Models may cite a passage incorrectly.

After the initial chat decision, add a second path for native function-call records. Prose still goes only to the transcript. The provider validates at most one proposal, then releases it after a successful terminal record. One-shot enablement, independent argument validation and a desktop-owned approval guard execution. Document sessions disable proposals. A model can neither signal approval nor turn a tool result into another iteration. No general agent runtime is required for these two operations.
