# ADR-005: Monitoring outside the platform, on the admin machine

## Context

Monitoring must show the servers, the cluster, the tools and the host PC, and alert when any of them fails. The worker node had no free RAM, and monitoring inside the cluster cannot report that the cluster itself is down.

## Decision

Prometheus, Alertmanager and Grafana run as containers of Docker Desktop on the Mac, deployed by Ansible (`roles/monitoring/`). Alerts go to Telegram.

- Servers, Docker, Traefik, Jenkins, Nexus and the host PC are scraped directly; `ufw` and Traefik allow the metrics only from the Mac.
- The cluster is scraped through its API server (`https://192.168.0.51:6443`) with the read-only ServiceAccount `external-prometheus`; pod addresses are not reachable from the Mac. Only kube-state-metrics runs in the cluster.
- Grafana answers on `https://grafana.atmos.lan` (`127.0.0.1`, certificate of the platform CA).

## Alternatives

- **Prometheus and Grafana in the cluster (previous design):** about 1.1 GB of memory on `k8s-w1`, and blind when the cluster fails.
- **Separate monitoring server:** clean, but no RAM left on the host.

## Consequences

- **Positive:** about 1.1 GB of memory requests freed on `k8s-w1`, used by prod.
- **Positive:** a failure of the cluster or of a server is seen from outside.
- **Trade-off:** no monitoring and no alerts while the Mac or Docker Desktop is off. Docker Desktop is stopped before the servers, so a planned stop sends no alerts.
- **Trade-off:** the read-only token of the cluster is copied by hand into Ansible Vault and must be updated if its Secret is recreated.
