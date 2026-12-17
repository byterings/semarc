# Stdlib Module System

Run `semarc modules` to list bundled modules. The resource planner uses resolved modules
to plan authentication features and Redis rate limits. See the
[language reference](SEMANTIC_LANGUAGE_SPEC.md) for supported effects.

The stdlib module system discovers module metadata, validates `USE` declarations,
resolves module dependencies (v0.6.0) and validates `requires` / `conflicts` constraints
(`ModuleConstraintPass`). It does not generate code or alter target generators.

## Purpose

Core language keywords should remain small. Future capabilities should be
represented as stdlib modules:

```text
USE auth.jwt
USE cache.redis
```

This avoids adding new top-level keywords for payments, reporting,
notifications, search, storage, cache, or auditing.

## Directory Structure

Modules are discovered recursively under `stdlib/` by looking for
`module.yaml` files.

```text
stdlib/
├── auth/
│   └── jwt/
│       └── module.yaml
└── cache/
    └── redis/
        └── module.yaml
```

The loader does not hardcode module names.

## module.yaml Schema

Required fields:

```yaml
name: auth.jwt
version: 1.0
description: JWT authentication module
```

Fields:

- `name`: semantic module name used by `USE`
- `version`: metadata version string
- `description` gives a human-readable summary
- `runtime` optionally describes the effect shown by `semarc modules`. This field is
  informational. It cannot activate a feature.
- `depends`: optional list of module dependencies

Dependency example:

```yaml
name: payment.razorpay
version: 1.0
description: Razorpay payment metadata module
depends:
* notification.email
* audit.standard
```

## Loader Flow

```text
StdlibPass
    |
    v
StdlibLoader
    |
    v
ModuleDefinition[]
    |
    v
ModuleRegistry
```

`StdlibPass` runs before semantic validation so `USE` declarations can be
validated against the module registry.

## USE Resolution

Example source:

```text
PROJECT Shop

TARGET FASTAPI

USE auth.jwt
USE cache.redis
```

Validation checks each `USE` name against `ModuleRegistry`.

If the module exists, compilation continues, recursive dependencies are
resolved, and the resolved modules are added to the architecture report.

If the module does not exist, the `USE` declaration remains valid legacy
metadata. This preserves v0.4.0 compatibility for company-specific package
metadata:

```text
USE company.internal_standard
```

## Diagnostics

Stdlib diagnostics:

- `SEM5001`: reserved for unknown module diagnostics if strict module mode is introduced later
- `SEM5002`: duplicate module name discovered
- `SEM5002`: duplicate known module usage in source
- `SEM5003`: invalid `module.yaml`
- `SEM5004`: stdlib loading failure
- `SEM6001`: circular module dependency
- `SEM6002`: missing module dependency
- `SEM6003`: invalid module dependency definition

## Architecture Report

Generated `output/architecture_report.json` includes resolved modules:

```json
{
  "modules": [
    {
      "name": "auth.jwt",
      "version": "1.0",
      "description": "JWT authentication module",
      "source_path": "semarc/stdlib/auth/jwt/module.yaml",
      "dependencies": []
    }
  ],
  "resolved_through_dependencies": []
}
```

If a source declares:

```text
USE payment.razorpay
```

and `payment.razorpay` depends on `notification.email` and `audit.standard`,
the report contains all three modules and lists the dependency-only modules in
`resolved_through_dependencies`.

## Limits

Module version resolution, remote repositories and loading executable generator plugins
are outside the current implementation. Profiles compose local module selections.
