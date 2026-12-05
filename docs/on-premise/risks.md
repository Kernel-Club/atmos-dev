# Atmos On-Premise — Risks

Application risks (OpenWeather, MongoDB, Redis unavailable) are the same as in the cloud version: see [cloud risks](../cloud/risks.md).

## Platform

| Risk | Impact | Mitigation |
|---|---|---|
| Host PC fails or restarts without warning | Everything stops; an unsafe stop can damage the cluster | Configuration in Git, `clean` snapshots, rebuild with `vagrant up` and `site.yml`; servers stopped before Windows updates |
| Not enough RAM on the host | Swap, OOM kills, slow Windows | Memory limits on every container and pod, ResourceQuota per namespace, swap on `nexus-traefik` and `jenkins`, no log storage |
| `nexus-traefik` down | No new images, no HTTPS to Jenkins and Nexus; running pods continue | Starts first; memory limits; rebuild from snapshot and Ansible |
| `k8s-cp` down (one control plane) | Running pods continue; no deploys, no rescheduling | Rebuild from snapshot and Ansible |
| dev and prod share one cluster | A problem of the nodes affects both | ResourceQuota per namespace; separate Secrets and NetworkPolicy |
| Disk of drive D: or of a server full | Pushes and builds fail, data can be damaged | Disk alerts; Nexus weekly cleanup tasks, old tags removed by hand; Jenkins removes images after a build |
| MongoDB data lost (local-path, no backup) | Weather history lost | `mongodump` before risky changes; data is not critical |
| A VM hangs at boot (VirtualBox vCPU stall) | Server unavailable | `vagrant halt -f` and `vagrant up` (README of `atmos-ansible`) |
| Address of the Mac or the host PC changes | SSH, `kubectl` and metrics blocked by `ufw` | DHCP reservations; fixed server addresses outside the DHCP pool |
| Nexus Community cannot send its daily telemetry | Read-only after 30 days: no pushes | Outgoing internet allowed on `nexus-traefik` |

## CI/CD

| Risk | Impact | Mitigation |
|---|---|---|
| Build peak on `jenkins` (all RAM and swap used) | Jenkins or a tool killed (OOM); Nexus and the application are not affected | One executor; memory limit on Jenkins; next step: a memory limit per tool container |
| Shared scanner caches (`tool-caches/`) | Two builds at once could damage a cache | One executor; a damaged cache is deleted and downloaded again |
| A tool image replaced by malware | Secrets or images changed during a build | Tool images pinned by digest; tool containers see only their workspace, never `/run/secrets` |
| Outside services slow or down (SonarQube Cloud, GitHub, Trivy database, OpenWeather) | A check fails without a code problem | Trivy database cached; the log shows the reason; build started again |
| SonarQube sensor cache stalls on a slow download | Analysis hangs | Turned off in the SonarQube Cloud project (*Sensor cache for project*): a setting outside Git, checked after a rebuild of the project |
| Python dependencies without versions | Two builds of one commit can differ | Installed packages and images scanned in every build |
| Accepted findings hide a new problem | A real weakness is not reported | Each rule has a reason; Trivy rules expire on a review date |
| History of `develop` rewritten | Lower versions; Flux keeps the old image | `develop` changes only through pull requests |
| Release approved by the same person who wrote the change | No second review | The approval follows a green `Dev-Verify`; the release is recorded (Git tag, `Deploy` commit) and rolled back with Git |

## Access and secrets

| Risk | Impact | Mitigation |
|---|---|---|
| Jenkins compromised | Root on `jenkins` (Docker socket); the push user can publish any tag, also a release tag that Flux deploys to prod | No kubeconfig; reachable only through Traefik; every deploy is a `Deploy` commit in `atmos-k8s` and is rolled back with Git |
| Bot token for `atmos-dev` leaked (Jenkins: contents, statuses, pull requests) | Pushes to branches without protection, fake statuses, tags `v*` | Fine-grained, `atmos-dev` only; `main` needs a pull request and an approval; only in the vault and Jenkins; revoke in `atmos-bot13`, update the vault, `site.yml --tags jenkins` |
| Bot token for `atmos-k8s` leaked (Flux) | Changes of the cluster through Git | Fine-grained, `atmos-k8s` only; only in the vault and the Secret `flux-git-bot`; revoke and replace |
| A bot token expires | No statuses and releases (Jenkins) or no deploys (Flux) | Expiry date next to the token in the vault; renewed before it |
| Webhook token leaked | Someone in the cluster network can start a check (no changes) | Path allowed only from the cluster nodes; one token per job; rotate in the vault, Jenkins and the Secret |
| CA key lost or leaked | Lost: a new CA on every client. Leaked: trusted certificates for `*.atmos.lan` | Key only on the Mac, never in Git, backup outside the Mac |
| Certificate of `*.atmos.lan` expires | HTTPS of Jenkins, Nexus, registry and Grafana fails | Expiry alert 30 days before; renewed with `site.yml --tags pki,traefik` |
| Vault password or a secret committed | Credentials leak | Vault password only in the Keychain; `.gitignore`; Gitleaks in every build of `atmos-dev` |
| Wrong password of a Nexus user in the cluster or the monitoring | Nexus locks the user (HTTP 429) | Change Nexus first, then the Secret or the vault; passwords generated without a line break |

## Operations

| Risk | Impact | Mitigation |
|---|---|---|
| Mac or Docker Desktop off | No monitoring and no alerts | Start the servers first, then Docker Desktop; stop Docker Desktop first |
| Alerts do not reach Telegram | Problems unnoticed | Test alert after changes (README of `atmos-ansible`) |
| Rollback undone by the image automation | The broken image comes back | Suspend the automation before the revert |
| A chart change does not reach dev or prod | The cluster runs the old templates | `ChartVersion`: raise the version in `charts/atmos/Chart.yaml` with every template change |
| No central logs | Logs of deleted pods lost | `kubectl logs --previous`; metrics in Grafana |
| Community Grafana dashboards older than the tools | Some panels empty | Alerts do not depend on dashboards |
