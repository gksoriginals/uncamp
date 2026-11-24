<!-- trace-rule:start v=2.0 -->
Trace: SessionEnd stops processes this session started. Record each long-running process you start with `tracectl note-workload --session-id ID --file -` and `{"pid": PID}`; when the user asks to keep one running, start it with `tracectl keep --session-id ID -- <command>` instead. Keep preferences live in Trace, not here.
<!-- trace-rule:end -->
