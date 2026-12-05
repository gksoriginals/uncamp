# Deferred task-end cleanup implementation

User-approved outcome: record exact identities during work; defer routine lifecycle reasoning and cleanup until before the final answer. Reconcile task history with the inventory, use current task context and relevant Markdown guidance, act and verify. No hooks, monitor, resource classifiers or new memory schema.

Affected contracts: pending decisions already work. Permit unresolved evidence without a fabricated decision; handled results still require a decision. Closure still rejects pending/unresolved resources. Keep, process identity, exact-path approval and Trash safeguards remain acceptance contracts. Existing session tests cover these invariants; add behavioral cases for delayed decisions and task-context revisions rather than call-order snapshots.

Verification: npm test; npm run test:acceptance; npm run check:sync; checker unit tests; live isolated Claude cases with inspected tool order and machine state. Website copy follows the existing cleanup-first Taste guidance and retains its layout. Generated surfaces come from npm run sync. Push once, inspect CI, then publish the matching stable release and verify npm provenance/version before declaring install-ready.
