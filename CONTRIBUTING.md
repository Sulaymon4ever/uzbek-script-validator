# Contributing

The project welcomes small, independently testable improvements to script review.
Please keep the default workflow offline and dependency-free.

1. Open an issue describing a missing rule, false positive, or limitation.
2. Create a branch and add an anonymized or synthetic example.
3. Add a failing regression test, then change the implementation.
4. Run `python -m unittest discover -s tests -v`.
5. Submit a pull request explaining the evidence, assumptions, and limitations.

Do not upload client data, credentials, private scripts, or copyrighted content
without permission. Language or marketing claims should be presented as
heuristics unless supported by a reproducible evaluation.

Contributions to this repository are licensed under its MIT license.
