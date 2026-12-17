# SEMARC standard library

Run `semarc modules` for the runtime effect of each bundled module and
`semarc profiles` for profile selections. Use `AUTH JWT` or `AUTH SESSION` to
select an account strategy. The resource planner applies optional roles, account
recovery, verification, OAuth and Redis rate limiting to that strategy.

The compiler resolves dependencies, requirements and conflicts for all registered
modules. Payment, SMS, local storage and audit entries currently provide metadata.
Adding a module definition alone does not implement a new runtime feature.

See the [module schema](../../docs/STDLIB_MODULE_SYSTEM.md) and
[language reference](../../docs/SEMANTIC_LANGUAGE_SPEC.md).
