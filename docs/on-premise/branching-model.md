# Branching Model — Atmos On-Premise

## Application (`atmos-dev`)

| Branch | Purpose | Deployed to | Merged into |
|---|---|---|---|
| `develop` | Integration; default branch | dev, every change | `main` (release pull request) |
| `main` | Released code | prod, every release | — |
| `feature/*`, `fix/*` | One change each, from `develop` | — | `develop` |

1. Create `feature/<name>` or `fix/<name>` from `develop`. Jenkins lists the branch; a build runs only by hand (Build Now).
2. Open a pull request to `develop`. Jenkins checks the merge result and sets `pr-merge`; merge when it is green.
3. Jenkins publishes the images, Flux deploys dev, `Dev-Verify` checks it and opens (or updates) the release pull request `develop → main`.
4. Approving and merging the release pull request releases to prod ([ADR-004](ADR/004-release-flow.md)).

Rules:
- Commit messages describe the purpose of the change.
- `main` is never merged back into `develop`: after a release it differs only by the empty merge commit.
- History is never rewritten and tags are never moved; a fix is a new commit or a `git revert`.

**Protection (GitHub rulesets):**

| Target | Rules |
|---|---|
| `main` | pull request only, one approval, merge commit only; required statuses `pr-merge`, `atmos/dev-verify`; no deletion, no force push; no bypass |
| tags `v*` | created only by `atmos-bot13` (release); no update, deletion or force push |

## Platform (`atmos-ansible`, `atmos-jenkins`, `atmos-k8s`)

| Branch | Purpose |
|---|---|
| `main` | Current state of the platform |
| `feature/*`, `fix/*` | One change each, merged into `main` by a pull request |

`main` of each repository is protected: pull request only, no deletion, no force push. In `atmos-k8s`, Flux commits the image tags (`Deploy <tag>`) directly to `main` as `atmos-bot13`, the only bypass. `atmos-jenkins` is deployed by a release tag (`v0.x.y`) set in `atmos-ansible`.
