# Releasing SEMARC

A version tag triggers [the release workflow](../.github/workflows/release.yml).
The publishing job requires both the distribution checks and the full CI workflow.

## One-time setup

1. Configure a PyPI trusted publisher for project `semarc`, owner `byterings`,
   repository `semarc`, workflow `release.yml` and environment `pypi`.
   Use a pending publisher before the first upload.
2. Create the GitHub environment `pypi`. Restrict it to version tags and configure
   reviewers as appropriate. The workflow uses OpenID Connect.

## Before opening the release PR

1. Update `SEMARC_VERSION` in `semarc/compiler/version.py` and move the changes under
   a dated version heading in `CHANGELOG.md`. Check the date before merging.
2. Run `python3 scripts/update_goldens.py` when generated files change. Review the diff.
3. In a fresh virtual environment with Python 3.11 or later, run

   ```bash
   python -m pip install build twine openapi-spec-validator==0.9.0
   python scripts/validate_release.py
   python scripts/project_tests.py examples/*.sem tests/fixtures/*.sem
   python scripts/e2e_runtime.py examples/*.sem tests/fixtures/*.sem
   ```

   Docker Compose is required for the last two checks. The generated test runners
   use SQLite. HTTP checks use all three databases. Inspect every skip. The bundled
   ecommerce example requires MySQL through `payment.razorpay`, so it skips PostgreSQL
   and SQLite for each target. OAuth scenarios use a local mock provider.

4. Verify distributions in a new temporary directory. Run the following from the
   repository root in a POSIX shell.

   ```bash
   work=$(mktemp -d)
   python -m build --outdir "$work/dist" .
   python -m twine check --strict "$work"/dist/*
   python -m venv "$work/venv"
   "$work/venv/bin/python" -m pip install "$work"/dist/*.whl
   (
     set -e
     cd "$work"
     export PATH="$work/venv/bin:$PATH"
     semarc version
     semarc doctor --docker
     semarc init demo --starter blog
     semarc check demo.sem
     for target in php fastapi nestjs; do
       semarc build demo.sem --target "$target" --output "demo-$target"
     done
   )
   ```

## After review

Merge the PR, then verify the exact merged commit and its CI status. The CI workflow
also supports a manual full matrix run. Confirm that the intended tag is unused and
that the trusted publisher is configured before pushing the tag.

```bash
git fetch origin --tags
git show origin/master:semarc/compiler/version.py
git tag v0.15.0 origin/master
git push origin v0.15.0
```

Check the release workflow through completion. After publication, install
`semarc==0.15.0` from PyPI into a clean environment, repeat the smoke test and
check that the GitHub release contains the wheel and source archive. If only the
GitHub release step fails, check PyPI before retrying any publication.
