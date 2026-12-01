# Supplied baseline

`Assignment-Copilot.zip` is the unmodified user-provided attachment from the
prior “Build Code Copilot Models” conversation. The referenced `/mnt/data` path
was not present on this Mac; the attachment was recovered from the conversation's
local file-preview path.

SHA256: `3066098a87e7869fe289da6d337608c1b6f18011a72220efd2aaa0ed3255afb0`

The archive contains an assignment-retrieval chatbot, not a sports code-completion
implementation. Inspected files include `README.md`, `REPORT.md`, `editor.py`,
`chat-engine.js`, `chat-template.html`, and `tests/test_editor_server.py`.

The root `editor.py` adapts the supplied standard-library HTTP handler, allowlisted
asset routes, browser-opening option, and server lifecycle. The new server tests
extend its in-memory connection technique. The new editor retains the baseline's
local browser, sidebar, warm paper colors, and direct source links, while replacing
assignment chat with editable Python and two model panels. The BM25 engine and
mock assignments are not part of the sports corpus. Old measurements were not
carried forward.

No standalone license was declared in the supplied archive. It remains identified
as user-provided baseline material. Sports repositories have their own recorded
licenses; those notices do not license this archive.
