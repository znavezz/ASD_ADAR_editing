# Decision 0031: share the guide builder across editing classes

**Date:** 2026-12-29 · **Status:** proposed for #22, Merge the two copies of guide building

Decision 0007 kept two implementations while transcript selection differed. Decision
0013 resolved that difference. A subsequent bug in the shared-guide association
needed corrections in both paths (decision 0010). Keeping both copies would continue
to require paired changes and tests for accidental drift.

Use one implementation for window extraction, bystander positions, guide records,
transcript selection, alignment counts and the nested guide insert. Keep the
class-specific annotation rules, error reporting and missing-version handling at
the call sites. Preserve the existing process and thread executors and their file
prefixes. The cost is a shared dependency between the two stages.

The study pipeline always derives the target index from the extracted window. The
two private helpers differed for an invalid index and an unexpectedly short read.
Retain the validation used in phase 3 for the shared builder. A read-only check
found all 70,573 stored links within bounds. End-of-sequence windows remain valid.

The acceptance check is a clean rebuild of the branch, the pinned counts and files,
and a content comparison of the database tables. The publication tag stays the
reference. The pull request records the outcome once measured.

Run strict mypy on the shared module and the four directly affected test modules
in the offline gate. Keep its hashed Python 3.12 wheels separate so that type
checking cannot change the published analysis environment. The checker reads
the analysis interpreter's packages. Bio.Seq lacks annotations on the complement
methods, so the sequence tests check their results directly. Existing modules
outside this baseline remain follow-up work.

Defer #29 (Let a phase-3-only change be verified by a phase 3 re-run). Proving
that an existing database was built with identical earlier stages is outside
this refactor. Pay for the complete rebuild and retain the existing gate.
