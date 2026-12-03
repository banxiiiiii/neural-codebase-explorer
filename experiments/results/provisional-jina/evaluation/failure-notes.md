# Draft-label failure inspection

These observations describe the saved **PROVISIONAL_DRAFT_LABELS** run. The 60
queries and their targets were frozen before retrieval; no labels or retrieval
parameters were changed after viewing predictions. Human review was deferred by
the user. Treat these as diagnostic cases to review, not final error judgments.

`failure-cases.json` records 98 query/mode rows with Recall@5 below 1 or first
relevant rank below 1, out of 180 rows. This is not a count of 98 distinct queries.

| Query | Observed predictions | Draft judgment and review question |
| --- | --- | --- |
| `itsdangerous-02` | Lexical top three: `BadHeader`, `Signer.validate`, `TimestampSigner.validate`; dense top three: `_ReverseAlgorithm.get_signature`, `_ReverseAlgorithm`, `NoneAlgorithm` | Target `Signer.unsign` was absent from both top tens. The wording emphasizes returning validated bytes; related validators and test signing helpers compete. A reviewer should check whether the question is sufficiently specific and whether other answers are valid. |
| `itsdangerous-05` | Hybrid top three: `Signer`, `HMACAlgorithm`, `SigningAlgorithm`; judged `HMACAlgorithm.get_signature` first appears at rank 10 | The class contains the implementation being requested. The draft only credits its method. Review class-versus-method relevance before treating this as a retrieval failure. |
| `markupsafe-06` | Dense top three: `_TPEscape`, `_MarkupEscapeHelper.__str__`, `test_subclass`; hybrid: `test_subclass`, `ReferenceStr`, `Markup` | Draft target is `Markup.__add__`. Type protocols, safe-string helpers, tests and class context compete. Review whether demonstrations or enclosing classes also deserve relevance. |
| `markupsafe-16` | Dense top three: `test_formatting_empty`, `test_custom_formatting`, `test_format`; hybrid: `test_formatting_empty`, `test_custom_formatting`, `EscapeFormatter` | Draft target is `Markup.__html_format__`. Tests demonstrate the format-spec behavior and may be useful navigation answers. Review label completeness rather than assuming every unjudged test is irrelevant. |

The intended test-split nDCG@10 is 0.7189 for dense and 0.7156 for hybrid even
though hybrid's draft Recall@5/MRR@10 are higher. The measurements do not support
a blanket claim that hybrid improves every metric. Their label status and small,
source-derived corpus also prevent generalization beyond this diagnostic run.
