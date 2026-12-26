# Contributing

1. Open an issue describing the business need with fictional examples only.
2. Keep adapters isolated from the canonical invoice schema.
3. Add tests for successful and malformed inputs and run
   `python -m unittest discover -s tests -v`.
4. Preserve exact decimal values, currency separation and human review gates.
5. Document the supported source format, known gaps and privacy implications.
6. Open a pull request with reproduction steps and expected results.

This is a new project. Maintainer responsibilities include reviewing issues and
pull requests, testing releases, updating compatibility documentation and
responding to security reports. Do not claim adoption or production readiness
without evidence.
