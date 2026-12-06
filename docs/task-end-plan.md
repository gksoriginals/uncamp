# Deferred task-end cleanup implementation

User-approved outcome: record exact identities during work; defer routine lifecycle reasoning and cleanup until before the final answer. Reconcile task history with the inventory, use current task context and relevant Markdown guidance, act and verify. No hooks, monitor, resource classifiers or new memory schema.

Affected contracts: pending decisions already work. Permit unresolved evidence without a fabricated decision; handled results still require a decision. Closure still rejects pending/unresolved resources. Keep semantics and exact-path approval/fingerprint safeguards remain acceptance contracts. Project lifecycle actions are agent-native and open-ended; project cleanup tools do not stop processes or move files. First-use review discovers project-evidenced dormant resources too, shows proposed actions inline and waits for user choices.

Verification: npm test; npm run test:acceptance; npm run check:sync; checker unit tests; live isolated Claude cases with inspected tool order and machine state. Website copy follows the existing cleanup-first Taste guidance and retains its layout. Generated surfaces come from npm run sync. Push once, inspect CI, then publish the matching stable release and verify npm provenance/version before declaring install-ready.
