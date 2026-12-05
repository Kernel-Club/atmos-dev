# ADR-002: CI/CD - Jenkins + Nexus + Flux (GitOps)

## Context

Atmos needs an on-premise CI/CD that:

- checks every change before it is merged and before an image is published;
- builds and stores versioned images inside the home network;
- deploys without manual steps and records every deployed version in Git;
- gives the CI system no access to the cluster;
- keeps on-premise configuration out of the application repository, which the cloud version shares.

## Decision

- **CI:** Jenkins on the `jenkins` server. The platform (image, plugins, JCasC, jobs) lives in `atmos-jenkins`; the pipelines (`Jenkinsfile`, `Jenkinsfile.verify`) live in `atmos-dev`, next to the code.
- **Registry:** Nexus (Docker hosted repository) on `nexus-traefik`, `nexus.atmos.lan:5000` over HTTPS through Traefik.
- **CD:** Flux with image automation in the cluster (pull model).

| Job | Started by | Does |
|---|---|---|
| `CICDelivery` (multibranch) | scan of GitHub every 2 minutes | pull requests: all checks, status `pr-merge`; `develop`: checks, build, scan, push; `main`: release |
| `Dev-Verify` | webhook of Flux after an upgrade of dev | smoke, Playwright, ZAP; status `atmos/dev-verify`; release pull request |
| `Prod-Verify` | webhook of Flux after an upgrade of prod | smoke |

Jenkins reaches GitHub with a fine-grained token of the bot account `atmos-bot13` (`atmos-dev` only: contents, statuses, pull requests). Flux writes to `atmos-k8s` with a second token of the same account (`atmos-k8s` only). Every pipeline step runs in a temporary container that sees only the workspace of its job.

### Image tags

```text
nexus.atmos.lan:5000/atmos-{backend,frontend}:<MAJOR.MINOR>.<commits>-<short commit>   # every build of develop
nexus.atmos.lan:5000/atmos-{backend,frontend}:<MAJOR.MINOR>.<commits>                  # release of the same image
```

MAJOR.MINOR comes from the `VERSION` file, the commit count from Git, so versions keep growing after a rebuild of Jenkins. Nexus never overwrites a tag. Flux follows the backend tag for both images: Jenkins pushes the frontend first, so one tag means one commit and one deploy. Promotion to prod: [ADR-004](004-release-flow.md).

## Alternatives

- **GitHub Actions with a self-hosted runner:** reuses the cloud workflow, but the build would depend on GitHub Actions instead of a server of the platform.
- **Docker Hub:** images would leave the home network and depend on internet access and rate limits.
- **Harbor:** stronger registry, but needs more RAM than `nexus-traefik` has.
- **Argo CD:** comparable GitOps, but more RAM and no built-in image automation.
- **Jenkins deploys with `helm` (push model):** simpler, but Jenkins would hold cluster credentials and the state would not be in Git.
- **GitHub webhooks:** instant builds, but GitHub cannot reach the home network; polling every 2 minutes is enough.

## Consequences

- **Positive:** a commit reaches dev without manual steps; every deployed version is a commit in `atmos-k8s`.
- **Positive:** a compromised Jenkins cannot change the cluster or read its Secrets.
- **Positive:** the cluster pulls its state; nothing connects from CI into the cluster.
- **Trade-off:** a build starts up to 2 minutes after a change.
- **Trade-off:** the Docker socket gives Jenkins root on the `jenkins` server; Jenkins is reachable only through Traefik.
- **Trade-off:** both bot tokens can write and expire, so they are rotated (vault, then the credential or Secret).
- **Trade-off:** versions depend on the history of `develop`; a force push would lower them, so `develop` changes only through pull requests.
- **Trade-off:** the webhook from Flux is the only path from the cluster into Jenkins: allowed only from the cluster nodes, each job with its own token; it can only start a check.
