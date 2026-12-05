# ADR-004: Release flow - dev → prod with a manual approval

## Context

Every change of `develop` is deployed automatically. Users need a stable environment that changes only when a tested version is approved, without a second cluster and without building the code twice.

## Decision

**Two environments in one cluster:** namespaces `dev` (`dev.atmos.lan`) and `prod` (`atmos.lan`), each with its own HelmRelease, MongoDB password and ResourceQuota.

**Build once, deploy many:**

1. Every image of `develop` goes to dev. After the checks, `Dev-Verify` marks the commit with the status `atmos/dev-verify` and opens the release pull request `develop → main`.
2. `main` accepts only that pull request: required statuses `pr-merge` and `atmos/dev-verify`, one approval, merge commit only. The approval is the release decision.
3. On `main`, Jenkins takes the merged `develop` commit (second parent), copies the manifest of its images to the tag `<MAJOR.MINOR>.<commits>` and creates the Git tag `v<version>`. Nothing is rebuilt: prod gets the same digest that passed dev.
4. Flux deploys the newest release tag to prod; `Prod-Verify` runs the smoke tests.

**Protection (GitHub rulesets):** `main` of `atmos-dev` changes only through a pull request; tags `v*` can be created only by `atmos-bot13`; no deletion or force push of `main` and of release tags.

**Upgrades:** both HelmReleases use `reconcileStrategy: ChartVersion`, so an environment is upgraded only by its own values or a new chart version, not by every commit of `atmos-k8s`.

## Alternatives

- **Rebuild on `main`:** a new image that was never tested in dev.
- **Second cluster for prod:** stronger isolation, but the host has no RAM for it.
- **Automatic promotion after a green dev:** no human decision before users see a change.
- **Promotion by editing the prod tag by hand:** no required checks and no record of who approved it.

## Consequences

- **Positive:** prod runs only images verified in dev; a release is one approved merge.
- **Positive:** every release has a Git tag, a release tag in Nexus and a `Deploy` commit in `atmos-k8s`.
- **Trade-off:** dev and prod share the nodes: a problem of the cluster affects both.
- **Trade-off:** the merge commit of a release stays only in `main`; `main` is never merged back into `develop`.
- **Trade-off:** a change of the chart templates needs a new version in `charts/atmos/Chart.yaml` to reach dev and prod.
