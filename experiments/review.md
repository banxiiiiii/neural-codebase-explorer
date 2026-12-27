# Benchmark relevance review

These are assistant-authored draft judgments, not human-verified labels.
Review source, ambiguity, missing valid answers, grades, and dev/test assignment before approving.
Record a human reviewer and date in dataset.jsonl; do not tune against held-out results.

## itsdangerous-01 · itsdangerous · dev · behavioral

Where are missing padding characters restored before decoding a URL-safe base64 value?

Review status: **draft**

- Grade 3: [base64_decode](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/encoding.py#L28-L38) — Restores padding to a multiple of four before URL-safe decoding and wraps invalid data.

## itsdangerous-02 · itsdangerous · dev · behavioral

Which routine returns the original bytes only after checking the signature suffix?

Review status: **draft**

- Grade 3: [Signer.unsign](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L244-L256) — Splits the final separator, validates the suffix, returns the payload or raises BadSignature.

## itsdangerous-03 · itsdangerous · test · behavioral

Find the code that compresses a serialized payload only when it becomes shorter and marks compressed data with a leading dot.

Review status: **draft**

- Grade 3: [URLSafeSerializerMixin.dump_payload](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/url_safe.py#L55-L69) — Compares compressed length, base64-encodes the chosen bytes, and prefixes compressed output.

## itsdangerous-04 · itsdangerous · test · behavioral

Where does payload deserialization convert UTF-8 for a text serializer and preserve the original exception in BadPayload?

Review status: **draft**

- Grade 3: [Serializer.load_payload](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L243-L269) — Chooses text/bytes loading and wraps deserialization exceptions with original_error.

## itsdangerous-05 · itsdangerous · dev · conceptual

Which implementation computes the authentication digest from a key, message, and configured digest function?

Review status: **draft**

- Grade 3: [HMACAlgorithm.get_signature](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L62-L64) — Calls hmac.new with key, value, digest method and returns digest bytes.

## itsdangerous-06 · itsdangerous · test · conceptual

Where is a correctly signed timestamp rejected when its age exceeds a limit or lies in the future?

Review status: **draft**

- Grade 3: [TimestampSigner.unsign](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/timed.py#L72-L158) — Validates max_age and negative age after signature and timestamp decoding.

## itsdangerous-07 · itsdangerous · test · conceptual

Find signature verification that tries rotated secret keys from newest to oldest.

Review status: **draft**

- Grade 3: [Signer.verify_signature](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L227-L242) — Iterates reversed secret_keys and checks the algorithm for each derived key.

## itsdangerous-08 · itsdangerous · test · conceptual

Which class combines timestamp-aware serialization with a URL-safe encoded representation?

Review status: **draft**

- Grade 3: [URLSafeTimedSerializer](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/url_safe.py#L79-L83) — Its bases combine URLSafeSerializerMixin and TimedSerializer.

## itsdangerous-09 · itsdangerous · dev · exact_symbol

Locate int_to_bytes in encoding.py.

Review status: **draft**

- Grade 3: [int_to_bytes](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/encoding.py#L49-L50) — The exact helper packs an integer and removes leading zero bytes.

## itsdangerous-10 · itsdangerous · test · exact_symbol

Find the implementation of Serializer.loads.

Review status: **draft**

- Grade 3: [Serializer.loads](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L328-L343) — The named method tries configured unsigners and deserializes a validated payload.

## itsdangerous-11 · itsdangerous · test · exact_symbol

Locate Signer.derive_key.

Review status: **draft**

- Grade 3: [Signer.derive_key](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L182-L213) — The exact method selects concat, django-concat, hmac, or none key derivation.

## itsdangerous-12 · itsdangerous · test · exact_symbol

Find Serializer.loads_unsafe and its low-level implementation.

Review status: **draft**

- Grade 3: [Serializer.loads_unsafe](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L349-L365) — Public debugging entry delegates to the unsafe helper.
- Grade 2: [Serializer._loads_unsafe_impl](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L367-L395) — Helper returns signature validity with recovered payload or None.

## itsdangerous-13 · itsdangerous · dev · configuration

Where are separator, salt, digest algorithm, and key derivation defaults configured for a signer?

Review status: **draft**

- Grade 3: [Signer.__init__](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L129-L173) — Constructor validates separator and selects salt, digest, derivation and algorithm defaults.

## itsdangerous-14 · itsdangerous · test · configuration

Which serializer constructor accepts signer kwargs, fallback signers, and an alternative serializer?

Review status: **draft**

- Grade 3: [Serializer.__init__](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L190-L234) — Implementation stores configured serializer, signer and fallback parameters.

## itsdangerous-15 · itsdangerous · test · configuration

Where can a signed-object load set max_age and request the signing timestamp in the returned result?

Review status: **draft**

- Grade 3: [TimedSerializer.loads](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/timed.py#L185-L220) — Accepts max_age and return_timestamp and forwards time validation to the signer.

## itsdangerous-16 · itsdangerous · test · configuration

Which JSON wrapper supplies compact separators and disables ASCII escaping unless those options are overridden?

Review status: **draft**

- Grade 3: [_CompactJSON.dumps](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/_json.py#L14-L18) — Uses setdefault for ensure_ascii and separators before delegating to json.dumps.

## itsdangerous-17 · itsdangerous · dev · navigation

Where is a signer instantiated with the serializer's secret keys, selected salt, and signer keyword arguments?

Review status: **draft**

- Grade 3: [Serializer.make_signer](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L278-L285) — Constructs self.signer from the serializer's captured configuration.

## itsdangerous-18 · itsdangerous · test · navigation

Find the iterator that yields the current signer and constructs fallback signers for each available secret key.

Review status: **draft**

- Grade 3: [Serializer.iter_unsigners](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L287-L307) — Yields make_signer then expands dict, tuple, or class fallback definitions.

## itsdangerous-19 · itsdangerous · test · navigation

Trace serialized object signing from the serializer entry point to the signer that appends the signature.

Review status: **draft**

- Grade 3: [Serializer.dumps](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/serializer.py#L309-L320) — Serializes then invokes make_signer(...).sign(payload).
- Grade 2: [Signer.sign](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L222-L225) — Appends separator and generated signature to payload bytes.

## itsdangerous-20 · itsdangerous · test · navigation

Which signature helper derives a key, delegates cryptographic signing, and URL-encodes the resulting digest?

Review status: **draft**

- Grade 3: [Signer.get_signature](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L215-L220) — Connects derive_key, algorithm.get_signature, and base64_encode.
- Grade 2: [HMACAlgorithm.get_signature](https://github.com/pallets/itsdangerous/blob/672971d66a2ef9f85151e53283113f33d642dabd/src/itsdangerous/signer.py#L62-L64) — Default algorithm produces the underlying HMAC digest.

## schedule-01 · schedule · dev · behavioral

Where are due jobs sorted and executed once rather than replaying every missed interval?

Review status: **draft**

- Grade 3: [Scheduler.run_pending](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L89-L101) — Filters should_run, sorts runnable jobs and explicitly documents no missed-run replay.

## schedule-02 · schedule · dev · behavioral

Which job execution method checks cancellation deadlines, calls the callback, and immediately computes another run time?

Review status: **draft**

- Grade 3: [Job.run](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L674-L698) — Checks overdue status before and after invoking job_func and reschedules.

## schedule-03 · schedule · test · behavioral

Where are job tags required to be hashable and deduplicated before being stored?

Review status: **draft**

- Grade 3: [Job.tag](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L457-L469) — Validates Hashable tags and updates a set.

## schedule-04 · schedule · test · behavioral

Find code that deletes all scheduled jobs or only the jobs carrying a selected tag.

Review status: **draft**

- Grade 3: [Scheduler.clear](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L135-L148) — Deletes the full job list or retains jobs without the requested tag.
- Grade 2: [clear](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L871-L875) — Module-level entry delegates tag deletion to the default scheduler.

## schedule-05 · schedule · dev · conceptual

Which scheduler method runs every job regardless of whether it is due and spaces executions with a configurable delay?

Review status: **draft**

- Grade 3: [Scheduler.run_all](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L103-L120) — Iterates a copy of all jobs and sleeps delay_seconds between calls.

## schedule-06 · schedule · test · conceptual

Where is job readiness determined by comparing the current datetime with next_run?

Review status: **draft**

- Grade 3: [Job.should_run](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L666-L672) — Property asserts a scheduled next_run and compares it to now.

## schedule-07 · schedule · test · conceptual

Find daylight-saving offset correction that tries to preserve wall-clock time and handles a nonexistent local time.

Review status: **draft**

- Grade 3: [Job._correct_utc_offset](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L773-L817) — Normalizes offsets, adjusts wall time and compensates for a DST gap.

## schedule-08 · schedule · test · conceptual

Which helper advances a date to the nearest requested weekday without moving a date already on that weekday?

Review status: **draft**

- Grade 3: [_move_to_next_weekday](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L916-L928) — Uses weekday difference and adds seven only when the target weekday has passed.

## schedule-09 · schedule · dev · exact_symbol

Locate Job.to, the randomized-interval configuration method.

Review status: **draft**

- Grade 3: [Job.to](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L561-L574) — Stores the latest inclusive interval bound.

## schedule-10 · schedule · test · exact_symbol

Find the implementation of Job.until.

Review status: **draft**

- Grade 3: [Job.until](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L576-L642) — Converts supported deadlines into cancel_after and rejects past deadlines.

## schedule-11 · schedule · test · exact_symbol

Locate the repeat decorator that registers the decorated function as a job.

Review status: **draft**

- Grade 3: [repeat](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L899-L913) — Returns a decorator that invokes job.do and returns the original function.

## schedule-12 · schedule · test · exact_symbol

Find Job._decode_datetimestr.

Review status: **draft**

- Grade 3: [Job._decode_datetimestr](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L822-L830) — Tries strptime formats until one succeeds, returning None after all fail.

## schedule-13 · schedule · dev · configuration

Where does at-time configuration validate daily, hourly, or minutely time strings and optionally resolve a timezone?

Review status: **draft**

- Grade 3: [Job.at](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L471-L559) — Validates units and time patterns, resolves pytz input, and stores at_time.

## schedule-14 · schedule · test · configuration

Which property selects Monday and rejects weekday scheduling for an interval other than one week?

Review status: **draft**

- Grade 3: [Job.monday](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L380-L389) — Checks interval==1, records start_day and selects weeks.

## schedule-15 · schedule · test · configuration

Where does selecting seconds set the job's unit while preserving fluent chaining?

Review status: **draft**

- Grade 3: [Job.seconds](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L331-L334) — Sets unit to seconds and returns the same job.

## schedule-16 · schedule · test · configuration

Find initial job configuration for interval, optional scheduler, tags, next-run state, and cancellation deadline.

Review status: **draft**

- Grade 3: [Job.__init__](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L227-L255) — Constructor initializes interval, scheduler and scheduling state fields.

## schedule-17 · schedule · dev · navigation

Trace the module-level pending-jobs entry point to the default scheduler's due-job loop.

Review status: **draft**

- Grade 3: [run_pending](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L850-L854) — Module function forwards to default_scheduler.run_pending.
- Grade 2: [Scheduler.run_pending](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L89-L101) — The delegated scheduler method implements the loop.

## schedule-18 · schedule · test · navigation

Where is a callback wrapped with its arguments, scheduled, then added to its owning scheduler?

Review status: **draft**

- Grade 3: [Job.do](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L644-L664) — Builds functools.partial, calls _schedule_next_run and appends to scheduler.jobs.
- Grade 2: [Job._schedule_next_run](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L700-L748) — Computes the callback's initial future run time.

## schedule-19 · schedule · test · navigation

Which scheduler bridge removes a job when its callback returns the CancelJob sentinel?

Review status: **draft**

- Grade 3: [Scheduler._run_job](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L172-L175) — Calls Job.run and recognizes a CancelJob instance or class.
- Grade 2: [Scheduler.cancel_job](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L150-L160) — Removes the job from the registered list.

## schedule-20 · schedule · test · navigation

Trace next-run calculation through weekday selection, at-time movement, and UTC-offset correction.

Review status: **draft**

- Grade 3: [Job._schedule_next_run](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L700-L748) — Orchestrates interval, weekday, at-time and timezone calculations.
- Grade 2: [_move_to_next_weekday](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L916-L928) — Implements the weekday-selection step called by Job._schedule_next_run.
- Grade 2: [Job._move_to_at_time](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L750-L771) — Applies configured time components before offset correction.
- Grade 2: [Job._correct_utc_offset](https://github.com/dbader/schedule/blob/82a43db1b938d8fdf60103bd41f329e06c8d3651/schedule/__init__.py#L773-L817) — Corrects the resulting timezone offset.

## markupsafe-01 · markupsafe · dev · behavioral

Where does escaping honor an object's __html__ method and otherwise replace HTML-sensitive characters?

Review status: **draft**

- Grade 3: [escape](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L24-L45) — Uses an existing __html__ representation or escapes string input via _escape_inner.

## markupsafe-02 · markupsafe · dev · behavioral

Which escaping entry point treats None as empty output rather than the literal text None?

Review status: **draft**

- Grade 3: [escape_silent](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L48-L61) — Returns empty Markup for None, otherwise delegates to escape.

## markupsafe-03 · markupsafe · test · behavioral

Find code that removes HTML tags and comments, collapses whitespace, and then unescapes entities.

Review status: **draft**

- Grade 3: [Markup.striptags](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L199-L238) — Scans tags/comments, joins remaining text, normalizes spaces and calls unescape.

## markupsafe-04 · markupsafe · test · behavioral

Which method turns HTML entity references back into plain text without stripping surrounding tags?

Review status: **draft**

- Grade 3: [Markup.unescape](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L188-L197) — Calls html.unescape on the string representation.

## markupsafe-05 · markupsafe · dev · conceptual

Where does an already-safe markup object's HTML representation return the object itself?

Review status: **draft**

- Grade 3: [Markup.__html__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L133-L134) — Returns self, preserving the safe-string marker.

## markupsafe-06 · markupsafe · test · conceptual

Which concatenation implementation escapes the appended operand before preserving the markup subclass?

Review status: **draft**

- Grade 3: [Markup.__add__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L136-L140) — Escapes supported appended values and reconstructs the current class.

## markupsafe-07 · markupsafe · test · conceptual

Find string conversion that preserves an existing safe-string object to avoid double escaping.

Review status: **draft**

- Grade 3: [soft_str](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L64-L81) — Only converts non-string objects; existing Markup is already a str subtype.

## markupsafe-08 · markupsafe · test · conceptual

Where does class-level escaping preserve the requested Markup subclass instead of always returning the base type?

Review status: **draft**

- Grade 3: [Markup.escape](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L240-L250) — Calls the module escape function and casts its result into cls when necessary.

## markupsafe-09 · markupsafe · dev · exact_symbol

Locate Markup.join.

Review status: **draft**

- Grade 3: [Markup.join](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L170-L171) — Maps self.escape over input elements before joining.

## markupsafe-10 · markupsafe · test · exact_symbol

Find Markup.__mod__, the percent-formatting operator implementation.

Review status: **draft**

- Grade 3: [Markup.__mod__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L154-L165) — Wraps tuple, mapping or scalar operands in escape-aware helpers.

## markupsafe-11 · markupsafe · test · exact_symbol

Locate Markup.replace.

Review status: **draft**

- Grade 3: [Markup.replace](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L267-L268) — Escapes the replacement value and preserves the subclass.

## markupsafe-12 · markupsafe · test · exact_symbol

Find _escape_inner in the pure Python _native.py implementation.

Review status: **draft**

- Grade 3: [_escape_inner](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/_native.py#L1-L8) — Replaces ampersand, angle brackets and quotation characters with HTML entities.

## markupsafe-13 · markupsafe · dev · configuration

Where can markup construction select a byte-string encoding and decoding error policy?

Review status: **draft**

- Grade 3: [Markup.__new__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L122-L131) — Passes encoding and errors to string construction when encoding is provided.

## markupsafe-14 · markupsafe · test · configuration

Which formatter handles __html_format__ and rejects a nonempty format specification for an object implementing only __html__?

Review status: **draft**

- Grade 3: [EscapeFormatter.format_field](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L349-L364) — Dispatches HTML-aware format methods and validates unsupported format specs.

## markupsafe-15 · markupsafe · test · configuration

Where can named formatting substitutions be supplied through a mapping rather than positional arguments?

Review status: **draft**

- Grade 3: [Markup.format_map](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L327-L333) — Passes an empty positional tuple and the mapping to EscapeFormatter.vformat.

## markupsafe-16 · markupsafe · test · configuration

Find the safe-string formatting hook that accepts an empty spec and rejects every nonempty spec.

Review status: **draft**

- Grade 3: [Markup.__html_format__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L335-L339) — Checks format_spec, raises for nonempty input, otherwise returns self.

## markupsafe-17 · markupsafe · dev · navigation

Trace brace-style markup formatting to the escape-aware field formatter.

Review status: **draft**

- Grade 3: [Markup.format](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L323-L325) — Constructs EscapeFormatter with self.escape and invokes vformat.
- Grade 2: [EscapeFormatter.format_field](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L349-L364) — Formats each field and escapes its resulting value.

## markupsafe-18 · markupsafe · test · navigation

Which helpers make percent-format substitutions escape ordinary string and repr conversions?

Review status: **draft**

- Grade 3: [Markup.__mod__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L154-L165) — Introduces _MarkupEscapeHelper around format arguments.
- Grade 2: [_MarkupEscapeHelper.__str__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L379-L380) — Escapes the wrapped object's string conversion.
- Grade 2: [_MarkupEscapeHelper.__repr__](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L382-L383) — Escapes the wrapped object's repr conversion.

## markupsafe-19 · markupsafe · test · navigation

Locate both the public escaping dispatcher and the pure Python character-replacement backend it can call.

Review status: **draft**

- Grade 3: [escape](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L24-L45) — Dispatches strings to _escape_inner and preserves trusted HTML objects.
- Grade 3: [_escape_inner](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/_native.py#L1-L8) — Provides the Python fallback implementation of character replacement.

## markupsafe-20 · markupsafe · test · navigation

Where does joining safe strings route every input through the current class's escape method?

Review status: **draft**

- Grade 3: [Markup.join](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L170-L171) — Uses map(self.escape, iterable) before joining.
- Grade 2: [Markup.escape](https://github.com/pallets/markupsafe/blob/4e111271b1494995708a9e878a10829b5e10c7ba/src/markupsafe/__init__.py#L240-L250) — Preserves subclass type after calling the global escape routine.
