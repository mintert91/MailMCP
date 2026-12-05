# Development workflow

Create a feature branch and open a pull request against `main`.
Use Conventional Commits for the squash-merge title: `fix: ...` for patch
releases, `feat: ...` for minor releases, and `feat!: ...` or a
`BREAKING CHANGE:` footer for breaking changes. Before 1.0, breaking
changes are minor bumps. Documentation and CI changes alone do not trigger releases.

CI runs tests, syntax compilation, Hassfest, HACS validation and a
vulnerability audit of the pinned Home Assistant environment and an integration runtime dependency license check. Do not merge
a failing PR. HACS topic validation is temporarily skipped until repository topics are configured; remove the ignore setting then. On a successful main CI run, Release Please creates or updates
a release PR with the version and changelog. Merge that PR after CI passes;
the next successful main CI run publishes a GitHub release. Marketplace
uses the release tag and version from the integration manifest.

For automated release PR creation, enable Settings → Actions → General →
Allow GitHub Actions to create and approve pull requests. For CI to run
automatically on the generated release PR, configure a repository secret
`RELEASE_PLEASE_TOKEN` with a repository-scoped token allowing Contents,
Issues and Pull requests read/write. Without it, the built-in token may
create the PR but does not trigger its CI; use the CI workflow's manual
dispatch on the release branch or push a reviewed change to that branch.
Never expose a token in the repository.

Recommended branch rules: require a pull request and successful CI jobs
(test, hassfest, hacs, security, license-compliance) before merging; use squash merges.

The license-compliance check must be added to required status checks for main in GitHub branch settings to enforce merge blocking. Do not bypass failed checks.
