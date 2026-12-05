# Atmos: On-Premise Architecture

## 1. Overview

Atmos (React, FastAPI, MongoDB, Redis) runs in a k3s cluster on four virtual machines of one host PC, in two environments: **dev** (`dev.atmos.lan`, every change of `develop`) and **prod** (`atmos.lan`, approved releases). No cloud services are used; GitHub stores the code and the configuration.

- **Vagrant** creates the virtual machines; **Ansible** configures everything inside them.
- **Jenkins** checks and builds the application and stores the images in **Nexus**.
- **Flux** deploys the images to the cluster from Git; Jenkins verifies every deploy.
- **Traefik** is the entry point: ingress of the cluster and HTTPS proxy for Jenkins and Nexus.
- **Prometheus, Alertmanager and Grafana** run on the admin machine, outside the platform they watch; alerts go to Telegram.

```mermaid
flowchart LR
    admin["Mac (admin)<br/>Git, Ansible, kubectl, flux<br/>monitoring in Docker Desktop"]
    pc["Host PC: Windows 11<br/>VirtualBox, Vagrant"]
    github["GitHub<br/>atmos-dev, atmos-ansible,<br/>atmos-jenkins, atmos-k8s"]
    subgraph nt["nexus-traefik .53"]
        traefik["Traefik"]
        nexus["Nexus"]
    end
    subgraph jv["jenkins .54"]
        jenkins["Jenkins + Docker Engine"]
    end
    subgraph k3s["k3s: k8s-cp .51, k8s-w1 .52"]
        pods["Flux, Traefik ingress<br/>dev and prod: frontend, backend, MongoDB, Redis"]
    end

    admin -- "SSH: vagrant" --> pc
    admin -- "kubectl, metrics" --> k3s
    admin -- "HTTPS" --> traefik
    traefik --> nexus
    traefik --> jenkins
    jenkins -- "poll, statuses, tags" --> github
    jenkins -- "push images" --> traefik
    pods -- "Flux: Deploy commits" --> github
    pods -- "pull images" --> traefik
    pods -- "webhook after a deploy" --> traefik
```

SSH from the Mac to every server (Ansible) is not drawn.

## 2. Machines

**Admin machine (Mac):** the repositories, Ansible, `kubectl`, `flux`, Helm and Docker Desktop with the monitoring. Ansible configures the servers over SSH and writes the `*.atmos.lan` names to `/etc/hosts` of the Mac.

**Host PC:** Windows 11 Pro, Intel i3-12100F (4 cores / 8 threads), 16 GB RAM, 500 GB SSD. It runs VirtualBox, Vagrant, an OpenSSH server and windows_exporter, and keeps a clone of `atmos-ansible` for the `Vagrantfile` (only `git pull`). Memory Integrity is off, so VirtualBox runs without the Windows hypervisor.

**Servers:** Ubuntu Server 24.04 LTS from a pinned Vagrant box, each with a `clean` snapshot after the base configuration.

| Server | Role | Runs |
|---|---|---|
| `nexus-traefik` | Image registry, HTTPS entry point | Docker: Nexus, Traefik |
| `jenkins` | CI | Docker: Jenkins; build tools in temporary containers |
| `k8s-cp` | Kubernetes control plane | k3s server, Flux |
| `k8s-w1` | Kubernetes worker | k3s agent, the application |

All servers run node-exporter. CI and the registry are outside the cluster: the cluster depends only on `nexus-traefik`, a build cannot take RAM from Nexus, and the application keeps running while `jenkins` is down. Containers run with a memory limit and `unless-stopped`; k3s and node-exporter are systemd services.

**Start and stop:**
- Start: the servers (`vagrant up`, order `nexus-traefik`, `jenkins`, `k8s-cp`, `k8s-w1`), then Docker Desktop on the Mac.
- Stop: Docker Desktop first (no false alerts about stopped servers), then the servers in reverse order, one `vagrant halt` per server. Stop them before Windows updates or a host restart.

**Rebuild:**
- **Whole platform:** restore the `clean` snapshots or `vagrant destroy` + `vagrant up`, then `site.yml`. Create the Kubernetes Secrets from Ansible Vault and bootstrap Flux (README of `atmos-k8s`). Jenkins scans `atmos-dev` and builds `develop` by itself; prod gets its images with the next release.
- **Only `jenkins`:** `site.yml --tags jenkins`. Jobs and credentials come back; image versions are counted from Git, so they keep growing.
- **Only `nexus-traefik`:** running pods continue; run `site.yml`, then build `develop` again. Nexus users come from Ansible Vault, so the credentials of Jenkins and the cluster stay valid.
- **Only `k8s-w1`:** `kubectl delete node k8s-w1` first, otherwise k3s rejects the new node.
- **`k8s-cp`:** a new control plane is a new cluster: rebuild both nodes, Secrets and Flux.
- MongoDB data and Nexus images have no backup.

## 3. Resources

The host has about 11 GB of RAM for the servers. VirtualBox reserves the full RAM of each server; the last ~1 GB comes from the Windows page file (SSD).

| Server | vCPU | RAM | Disk | Swap |
|---|---:|---:|---:|---|
| `nexus-traefik` | 2 | 3 GB | 64 GB | 1 GB |
| `jenkins` | 2 | 2.5 GB | 64 GB | 1 GB |
| `k8s-cp` | 2 | 2.5 GB | 64 GB | — |
| `k8s-w1` | 2 | 3.5 GB | 64 GB | — |
| **Total** | **8 of 8** | **11.5 GB** | **256 GB (dynamic)** | |

- `nexus-traefik`: Nexus 2 GB (heap 1 GB), Traefik 0.1 GB.
- `jenkins`: Jenkins 1 GB (heap 768 MB). One executor, so one tool runs at a time; the build peak uses all RAM and swap. Scanner caches (Trivy, SonarQube, about 2.5 GB) are one shared folder `tool-caches/` in `jenkins_home`.
- `k8s-cp`: system pods, Traefik and Flux (about 1 GB).
- `k8s-w1`: each environment needs 1.1 GB (frontend 0.1, backend 0.3, MongoDB 0.6, Redis 0.1), limited by a ResourceQuota of 1.5 GB per namespace; kube-state-metrics 0.1 GB.

Every pod has a memory request and limit and a CPU request (no CPU limits). MongoDB is pinned to `k8s-w1`, because local-path keeps its data on one node. Disks are dynamic: the VMs use only what is written on drive D: of the host.

## 4. Network

- Home network `192.168.0.0/24`. Each server has a bridged adapter with a fixed address (.51–.54) outside the DHCP pool, and a NAT adapter for Vagrant. The Mac and the host PC have DHCP reservations.
- No DNS server: Ansible writes the names to `/etc/hosts` of the Mac and of the servers (`nexus.atmos.lan`) and to `coredns-custom` of k3s (for Flux).
- A private CA on the Mac signs the certificate of `*.atmos.lan`; the CA key never leaves the Mac. The CA is trusted on the Mac, by Docker on `jenkins`, by the cluster nodes and by Flux.
- The router forwards no ports: nothing is reachable from the internet. Builds start by polling GitHub, because GitHub cannot reach the home network.

| Name | Address | Served by |
|---|---|---|
| `atmos.lan`, `dev.atmos.lan` | 192.168.0.52 | Traefik of the cluster (HTTP): prod, dev |
| `jenkins.atmos.lan`, `nexus.atmos.lan`, `nexus.atmos.lan:5000` | 192.168.0.53 | Traefik on `nexus-traefik` (HTTPS) → Jenkins `.54:8080`, Nexus, registry |
| `grafana.atmos.lan` | 127.0.0.1 | Grafana on the Mac (HTTPS) |

| Server | Open ports (`ufw`) |
|---|---|
| `nexus-traefik` | 22 (Mac), 80/443 (home network), 5000 (`jenkins`, nodes), metrics 9100, 9323, 9110 (Mac) |
| `jenkins` | 22 (Mac), 8080 (`nexus-traefik`), metrics 9100, 9323 (Mac) |
| `k8s-cp` | 22 (Mac), 6443 (Mac, `k8s-w1`), 10250, 8472/udp (nodes), 80/443, 9100 (Mac) |
| `k8s-w1` | 22 (Mac), 10250, 8472/udp (nodes), 80/443, 9100 (Mac) |

- Traefik and Jenkins run in the host network and Nexus listens only on `127.0.0.1`, because ports published by Docker bypass `ufw`.
- Traefik allows the metrics path of Jenkins only from the Mac and the webhook path only from the cluster nodes.
- In the cluster, NetworkPolicy lets MongoDB and Redis accept traffic only from the backend of their namespace.

## 5. Tools and secrets

| Area | Tool |
|---|---|
| Servers | Vagrant (pinned box), Ansible (versions pinned in `group_vars/`) |
| Kubernetes | k3s with Traefik, ServiceLB, local-path; NetworkPolicy, ResourceQuota |
| CI | Jenkins from `atmos-jenkins` (JCasC, Job DSL, pinned plugins, one executor) |
| Checks before Nexus | Gitleaks, Trivy (dependencies, configuration, images), SonarQube Cloud (quality gate); tool images pinned by digest |
| Checks after a deploy | Smoke tests; in dev also Playwright and ZAP baseline |
| Registry | Nexus Community, Docker hosted repository, tags never overwritten |
| GitOps | Flux with image automation, Helm chart `charts/atmos/` |
| Monitoring | Prometheus (15 days, 5 GB), Alertmanager → Telegram, Grafana: on the Mac; node-exporter, windows_exporter, metrics of Docker, Traefik, Jenkins, Nexus; the cluster through its API server |

**Alerts** (`roles/monitoring/files/rules.yml` of `atmos-ansible`): target down, disk under 15 % free, memory over 90 % for 10 minutes, node not Ready, pod restarting in a loop, certificate expiring in 30 days, failed Jenkins build.

**Secrets:** all are in Ansible Vault (`atmos-ansible`), whose password is in the macOS Keychain. Nothing secret is in Git in plain text.

| Secret | Used by |
|---|---|
| Admin passwords, Nexus users, SonarQube token, webhook tokens, GitHub token of `atmos-bot13` for `atmos-dev` | Jenkins, as read-only files from Ansible |
| OpenWeather key, MongoDB passwords (one per environment), Git token of `atmos-bot13` for `atmos-k8s`, Nexus pull user, webhook addresses | Kubernetes Secrets, created by hand from the vault |
| Grafana password, Telegram token, Nexus metrics password, read-only token of the cluster | monitoring on the Mac, files `0600` in `~/.atmos/monitoring` |
| CA key | only on the Mac (`~/.atmos/pki`), backup outside it |

Decisions: [ADR-001 Platform](ADR/001-platform-k3s.md), [ADR-002 CI/CD](ADR/002-cicd.md), [ADR-003 Ingress](ADR/003-ingress-traefik.md), [ADR-004 Release flow](ADR/004-release-flow.md), [ADR-005 Monitoring](ADR/005-monitoring.md).

## 6. Delivery

| Step | What happens |
|---|---|
| 1 | A pull request to `develop` of `atmos-dev`: Jenkins (`CICDelivery`) runs all checks on the merge result and sets the required status `pr-merge` |
| 2 | After the merge, Jenkins checks and builds `develop` and pushes the images `<MAJOR.MINOR>.<commits>-<short commit>` to Nexus |
| 3 | Flux selects the new tag, commits it to `atmos-k8s` (`Deploy <tag>`, bot `atmos-bot13`) and upgrades dev |
| 4 | Flux calls Jenkins: `Dev-Verify` checks dev (smoke, Playwright, ZAP), sets the status `atmos/dev-verify` on the commit and opens the release pull request `develop → main` |
| 5 | The release pull request is approved and merged (required: `pr-merge`, `atmos/dev-verify`, one approval) |
| 6 | Jenkins on `main` releases without a rebuild: the verified images get the tag `<MAJOR.MINOR>.<commits>` (same digest), the commit the Git tag `v<version>` |
| 7 | Flux selects the release tag, commits it and upgrades prod; `Prod-Verify` runs the smoke tests |

- Jenkins does CI, Flux does CD: Jenkins has no kubeconfig and no write access to `atmos-k8s`; every deployed version is a commit there.
- The image that reaches prod is the image that passed dev: built once, deployed twice.
- The full path with the role of each actor: README of [atmos-jenkins](https://github.com/Kernel-Club/atmos-jenkins).
- **Rollback:** suspend the image automation, revert the `Deploy` commit, resume after the fix (README of `atmos-k8s`).

## 7. Repositories

| Repository | Holds |
|---|---|
| `atmos-dev` | Application, `Jenkinsfile`, `Jenkinsfile.verify`, `e2e/`, these docs |
| `atmos-ansible` | `Vagrantfile`, inventory, roles (servers, k3s, monitoring on the Mac), Ansible Vault |
| `atmos-jenkins` | Jenkins image, plugins, JCasC, jobs |
| `atmos-k8s` | Helm chart and everything Flux applies in the cluster |

Rule: a change of a server goes to `atmos-ansible`, of Jenkins itself to `atmos-jenkins`, of the build to `atmos-dev`, of what runs in the cluster to `atmos-k8s`. Branches and protection: [branching-model.md](branching-model.md). Risks: [risks.md](risks.md).
