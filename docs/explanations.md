# Optional source-grounded explanations

Phase 9 can be built and tested without an API key. The application starts with
explanations disabled and search fully available. A provider interface separates
retrieval, context building, answer validation, and model transport. Test providers
are injected only by tests; the running product never substitutes invented answers.

## Start without a model

Leave `NCE_LLM_PROVIDER=disabled` (the default). No LLM connection, model download,
or credential is needed. The UI explains the disabled state. `GET /api/explanations`
reports `enabled: false`; `POST /api/ask` returns an actionable 503. Imports, all
three search modes, and indexed source previews continue working.

## Enable a local model later

The implemented transport targets an independently managed Ollama service at
`127.0.0.1:11434`. It uses the official [chat API](https://docs.ollama.com/api/chat)
with nonstreamed [structured output](https://docs.ollama.com/capabilities/structured-outputs).
The app sends no API key. Installation/model selection and downloads are separate,
explicit operator actions; this phase performed none of them.

Once that service is running with a suitable **already installed local model**,
set these variables in the backend terminal before starting/restarting Uvicorn:

```sh
export NCE_LLM_PROVIDER=ollama
export NCE_LLM_MODEL='your-installed-local-model'
export NCE_LLM_ALLOW_SOURCE=1
export NCE_LLM_TIMEOUT_SECONDS=30
```

Use the exact installed model name in place of the placeholder. On Windows test
hosts, PowerShell uses `$env:NCE_LLM_PROVIDER='ollama'` and equivalent assignments;
native Windows capture is now supported through the 10A increment, without WSL.
Configuration files are not loaded automatically; README describes sourcing `.env`.

Enabling requires the provider, a nonblank model name, and `ALLOW_SOURCE=1` together.
Unknown providers and out-of-range timeout values fail configuration validation.
Missing model/permission leaves generation disabled. Names containing `cloud` are
disabled; this is a guard, not a guarantee about a service's behavior or aliases.
The app's HTTP destination is fixed loopback, but the separately managed service
could forward requests. Configure it and its model for local-only processing if
source must stay on the machine. Source permission explicitly covers sending the
question and retrieved snippet/path metadata to that service. No arbitrary URL,
proxy-environment routing, redirects, cloud adapter, automatic model pull, or tools
are implemented. Turning the provider back to `disabled` and restarting stops app
requests to it.

Select an indexed repository, enter a question in the search field, and select a
retrieval mode. **Explain** retrieves evidence independently of whether **Search**
was pressed, using that question/mode and the displayed completed snapshot version.
Click a numbered source citation to view its captured file and highlighted lines.
Stale citations fail visibly and require refreshing/repeating retrieval. The panel
shows provider failures separately from search. Configuration status does not prove
that a service is available or a particular model is compatible.

## Evidence and validation boundaries

The request captures one completed snapshot before retrieval and retains it through
generation. It never reopens the imported worktree. Retrieved hits are checked against
that snapshot's original chunks and captured source. A concurrent reindex cannot
mix source versions within an answer; source navigation later may reject an old
version that has since been replaced.

The context builder includes whole snippets with chunk IDs, paths, symbols, and
inclusive ranges under a 24,000-byte UTF-8 JSON budget. Nonfitting snippets are
skipped, not clipped under misleading old ranges. The prompt treats repository
code/comments as untrusted data and asks for abstention when evidence is insufficient.
It cannot guarantee resistance to all prompt injection or model errors.

Structured output allows at most 8 claims, each with 1–3 citation references and an
exact nonblank source quote. Schema validation rejects unknown fields. References
must name evidence actually sent to the model, stay within its original inclusive
range, and quote text found in those captured lines. Server-owned metadata determines
the returned path/symbol/revision and citation numbering. Invalid answers are rejected
entirely with 502. Empty evidence/valid abstention returns `insufficient_evidence`.
The UI renders answers as escaped text, without executing HTML or model-generated tools.

**A valid quotation does not prove that a claim follows from it.** Explanation
groundedness, usefulness, abstention quality, and prompt-injection robustness require
real model runs and human review. That evaluation remains pending; no answer-quality
or live-model compatibility claim is made from deterministic test providers.

## Resource and operational limits

- Up to 8 retrieval results; top 5 by default. Evidence selection can underfill.
- Context budget is bytes, not tokens. The adapter requests an 8192-token context
  and at most 1000 generated tokens; tokenizer/model behavior can truncate input or
  reject the request. Explicitly reported output-length truncation is rejected.
- Outgoing JSON is capped at 128,000 bytes; service response at 65,536 bytes and
  generated answer JSON at 32,768 bytes. Actual model memory/CPU limits are managed
  by the operator, not this application.
- Timeout is an integer 1–120 seconds (default 30) for connection establishment and
  a separate generation exchange deadline after connection, including a socket
  shutdown timer. Total can approach twice the setting. Closing the app connection
  does not guarantee the service stops its inference immediately.
- One active generation per application process; additional generations return 503
  rather than queue. Retrieval happens before that gate. Search stays independently
  available. No conversation history, answer persistence, tool calling, streaming,
  hosted provider, or model download management is included.

See the [API contract](api-contract.md#optional-explanations-phase-9) for wire fields.
A future provider implements `AnswerProvider.generate(system, evidence, schema)` and
normalizes transport failures to `ProviderUnavailable`; it must also add explicit
configuration/privacy behavior and contract tests. Validation belongs to the answer
service and must not be bypassed by a provider.

## Verification and remaining acceptance

The [Phase 9 report](phases/phase-09-explanations.md) records exact checks. Tests
use original fixture source, injected embedders, scripted providers, and a simulated
HTTP connection. They exercise successful citation navigation contracts, all search
modes, disabled behavior, bad citations, bounded context, transport errors, abstention,
and concurrent reindexing. They do not contact an LLM.

Later, with an explicitly configured model: check availability and structured-output
compatibility, generate source-linked explanations, exercise failure/abstention
cases, and record model/version/settings and human judgments. Keep this separate
from the still-provisional retrieval benchmark. Human review and manual browser
acceptance remain deferred until final system integration as requested by the user.
The user explicitly scheduled the live explanation-provider API/model check for
**Phase 11**; ordinary API/injected-provider tests continue during development.
