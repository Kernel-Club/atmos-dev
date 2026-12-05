# Atmos: On-Premise Architecture

## 1. Overview

The Atmos application (React, FastAPI, MongoDB, Redis) runs in Kubernetes on four virtual machines on one personal PC. No cloud services are used; GitHub stores the code and the platform configuration.

- **Vagrant** creates the virtual machines; **Ansible** configures everything inside them.
- **Jenkins** checks and builds the application and stores the images in **Nexus**.
- **Flux** deploys the new images to the **k3s** cluster from Git.
- **Traefik** is the entry point: the ingress controller of the cluster and the HTTPS reverse proxy for Jenkins and Nexus.
- **Prometheus** and **Grafana** show the health of the application, the cluster, the servers, the tools on them and the host PC; **Alertmanager** sends the alerts to Telegram.

All work is done on the admin machine, a Mac. The host PC only runs the virtual machines. The application code is the same as in the cloud version (`atmos-dev`); only the platform around it is different.

```mermaid
flowchart LR
    admin["Mac (admin)<br/>Git, Ansible, kubectl, flux, browser"]
    pc["Host PC: Windows 11<br/>VirtualBox, Vagrant<br/>runs the four VMs"]
    github["GitHub<br/>atmos-dev, atmos-ansible,<br/>atmos-jenkins, atmos-k8s"]
    subgraph nt["VM nexus-traefik"]
        traefik["Traefik<br/>HTTPS entry point"]
        nexus["Nexus<br/>Docker registry"]
    end
    subgraph jv["VM jenkins"]
        jenkins["Jenkins + Docker Engine"]
    end
    subgraph k3s["k3s cluster: VMs k8s-cp, k8s-w1"]
        pods["Traefik ingress, Flux,<br/>frontend, backend, MongoDB, Redis,<br/>Prometheus, Alertmanager, Grafana"]
    end

    admin -- "SSH: Vagrant" --> pc
    admin -- "browser, kubectl" --> pods
    admin -- "browser" --> traefik
    traefik --> nexus
    traefik --> jenkins
    jenkins -- "poll develop" --> github
    jenkins -- "push images" --> traefik
    pods -- "Flux: commit tags" --> github
    pods -- "scan tags, pull images" --> traefik
```

SSH from the Mac to every VM (Ansible) is not drawn.

## 2. Admin machine, host and servers

**Admin machine (Mac):** the repositories, VS Code, Git, Ansible, `kubectl`, the Flux CLI and the browser. Ansible configures the servers over SSH and writes the `*.atmos.lan` names to `/etc/hosts` of the Mac.

**Host PC:** Windows 11 Pro, Intel i3-12100F (4 cores / 8 threads), 16 GB RAM, 500 GB SSD. It runs VirtualBox, Vagrant and the Windows OpenSSH server, and keeps a clone of `atmos-ansible` for the `Vagrantfile` (only `git pull`, no changes). The Mac runs the Vagrant commands on the PC over SSH. WSL2 and Hyper-V are not used and Memory Integrity (Core isolation) is turned off, so VirtualBox runs natively without the Windows hypervisor. The only manual step is installing VirtualBox, Vagrant, OpenSSH and windows_exporter (metrics of the PC, port open only to the cluster nodes) on the PC and Ansible on the Mac.

**Servers:** Ubuntu Server 24.04 LTS from a pinned Vagrant box (`bento/ubuntu-24.04`). Vagrant creates them, replaces the SSH host keys of the box with unique keys and adds the SSH key of the Mac; Ansible configures them; each server then gets a `clean` snapshot.

| Server | Role | Runs |
|---|---|---|
| `nexus-traefik` | Image registry and HTTPS entry point | Docker Engine; containers: Nexus, Traefik; node-exporter |
| `jenkins` | CI server | Docker Engine; container: Jenkins; node-exporter |
| `k8s-cp` | Kubernetes control plane | k3s server, node-exporter |
| `k8s-w1` | Kubernetes worker | k3s agent, node-exporter |

CI and the registry run outside the cluster, on two separate servers. The cluster depends only on `nexus-traefik`; a build cannot take RAM from Nexus; `jenkins` can be stopped or rebuilt while the application keeps running.

On `nexus-traefik` and `jenkins`, Ansible runs the containers directly; no orchestrator is needed for one or two long-running containers per server. Containers have a memory limit, the restart policy `unless-stopped` and, for Jenkins and Nexus, a data volume. k3s and node-exporter are systemd services, so everything starts by itself. Jenkins builds the images through the Docker socket of its own server, one build at a time. `nexus-traefik` and `jenkins` have a 1 GB swap file; the cluster nodes have no swap (kubelet).

**Start and stop** (on the host PC, over SSH from the Mac):
- `vagrant up` starts the servers in the order `nexus-traefik`, `jenkins`, `k8s-cp`, `k8s-w1` and creates the missing ones.
- `vagrant halt` stops them safely, one call per server in the reverse order (`k8s-w1`, `k8s-cp`, `jenkins`, `nexus-traefik`): with several names in one call, Vagrant stops them in the `Vagrantfile` order. Stop them before Windows updates or a host restart.
- All four servers run all the time; the application keeps running if `jenkins` is stopped.

**Rebuild:**
- **Whole platform:** restore the `clean` snapshots or run `vagrant destroy` and `vagrant up`, then `site.yml`. Jenkins comes back with its jobs and `develop-ci` starts the first build by itself (Nexus is empty, the application cannot start without images). Secrets of the cluster are not in Git, so then by hand:
  1. Create the Kubernetes Secrets (README of `atmos-k8s`; the platform ones from Ansible Vault).
  2. Bootstrap Flux with a new short-lived token, switch it to the token of the bot account `atmos-bot13` and revoke the bootstrap token; Flux installs the application and monitoring from `atmos-k8s`.
- **Only `jenkins`:** run `site.yml`. The jobs come back by themselves; image versions are counted from Git, so they keep growing.
- **Only `nexus-traefik`:** running pods continue, but Nexus is empty. Run `site.yml` and start one Jenkins build. The Nexus users come from Ansible Vault, so the credentials in Jenkins and the cluster stay valid.
- **Only `k8s-w1`:** run `kubectl delete node k8s-w1` first, otherwise k3s rejects the new node (old node password).
- **`k8s-cp`:** a new control plane is a new cluster: rebuild both nodes, repeat steps 3 and 4.
- MongoDB data and Nexus images have no backup and are lost on a rebuild.

## 3. Resource budget

Host RAM: 15.8 GB; about 11 GB are available for the servers. VirtualBox reserves the full RAM of each running server. The four servers are allocated 11.5 GB, plus about 0.6 GB of VirtualBox overhead; the remaining ~1 GB is served from the Windows page file (SSD).

| Server | vCPU | RAM | Disk | Swap |
|---|---:|---:|---:|---|
| `nexus-traefik` | 2 | 3 GB | 64 GB | 1 GB |
| `jenkins` | 2 | 2.5 GB | 64 GB | 1 GB |
| `k8s-cp` | 2 | 2.5 GB | 64 GB | — |
| `k8s-w1` | 2 | 3.5 GB | 64 GB | — |
| **Total** | **8 of 8** | **11.5 GB** | **256 GB (dynamic)** | |

Every server needs 2 vCPUs: with one vCPU the box kernel hangs early in boot. The servers are idle most of the time, so 8 vCPUs on 8 host threads are acceptable. The disks come from the box: 64 GB each, dynamically allocated, so they use only what is written. Inside, the installer of the box gave the root volume (`/`, LVM) only 31 GB; the other 31 GB stay free in the volume group `ubuntu-vg` and can be added to `/` when needed (checked on `jenkins`; all servers use the same box). They are on drive D: (about 110 GB free); the planned use at full load is about 140 GB, so free disk space is watched.

| Server | Component | RAM (limit) | Disk |
|---|---|---:|---:|
| `nexus-traefik` | Ubuntu, node-exporter | 0.4 GB | 10 GB |
| | Docker Engine | 0.2 GB | 5 GB |
| | Nexus (JVM heap 1 GB) | 2 GB | 30 GB |
| | Traefik | 0.1 GB | — |
| | **Total / free** | **2.7 / 0.3 GB** | **45 / 19 GB** |
| `jenkins` | Ubuntu, node-exporter | 0.4 GB | 10 GB |
| | Docker Engine | 0.2 GB | 20 GB (images, build cache) |
| | Jenkins (JVM heap 768 MB) | 1 GB | 5 GB |
| | Image build and check tools (one at a time) | measured peak: 99 % of RAM and the full swap (2026-11-28) | — |
| | **Total / free** | **2.4 / 0.1 GB** | **35 / 29 GB** |

| Node | RAM | OS + k3s | Pods (memory limit) | Free |
|---|---:|---:|---|---:|
| `k8s-cp` | 2.5 GB | 0.4 + 0.9 GB | CoreDNS, metrics-server, local-path 0.3; Traefik 0.2; Flux 0.7 | ~0 |
| `k8s-w1` | 3.5 GB | 0.4 + 0.3 GB | frontend 0.1, backend 0.3, MongoDB 0.6, Redis 0.1, Prometheus 0.6 (+ config reload 0.02), Alertmanager 0.06, Grafana 0.5, kube-state-metrics 0.1 | ~0.45 GB |

Every pod has a memory request and limit and a CPU request (no CPU limits), because the scheduler places pods by their requests. MongoDB and Prometheus are pinned to `k8s-w1` (`nodeSelector`), because local-path keeps their data on one node. Node disks: OS 10 GB, images 10–20 GB, volumes on `k8s-w1` 10 GB (MongoDB 5, Prometheus 5), the rest is free.

**Review after one week in Grafana:** the check tools already use all RAM and swap of `jenkins` (see [risks.md](risks.md)); if Jenkins is killed by OOM, limit the memory of the tool containers or move RAM from a server with a measured surplus; if `k8s-w1` always has more than 1 GB free, give it to another server; if the Nexus blob store grows, remove old tags by hand (Nexus Community has no "keep the last N versions" cleanup).

## 4. Network

- Home network `192.168.0.0/24`. Each server has a bridged adapter with a fixed address set by Vagrant (.51–.54), outside the router DHCP pool (.100–.249), and a NAT adapter for Vagrant's own SSH (`vagrant halt`).
- The Mac and the host PC have DHCP reservations. `ufw` allows SSH and the Kubernetes API only from the Mac; SSH is also allowed on the NAT adapter for Vagrant. SSH uses keys only.
- No DNS server. Ansible writes the names to `/etc/hosts` of the Mac (all `*.atmos.lan` names) and of every server (`nexus.atmos.lan`), and to the k3s `coredns-custom` ConfigMap (`nexus.atmos.lan` for Flux, because pods do not read `/etc/hosts` of the node).
- Ansible creates a private CA and a certificate for `*.atmos.lan` on the Mac (name in the SAN field, which Docker, containerd and Flux require); the CA key never leaves the Mac. The CA is trusted on the Mac, in Docker on `jenkins`, on the cluster nodes (`registries.yaml`) and in Flux.
- The router forwards no ports; nothing is reachable from the internet.

| Name | Address | Served by | Protocol |
|---|---|---|---|
| `atmos.lan`, `grafana.atmos.lan` | 192.168.0.52 | Traefik in the cluster | HTTP |
| `jenkins.atmos.lan` | 192.168.0.53 | Traefik on `nexus-traefik` → Jenkins `192.168.0.54:8080` | HTTPS |
| `nexus.atmos.lan`, `nexus.atmos.lan:5000` | 192.168.0.53 | Traefik on `nexus-traefik` → Nexus web interface, Docker registry | HTTPS |

| Server | Address | Open ports (`ufw`) |
|---|---|---|
| `nexus-traefik` | 192.168.0.53 | 22 (Mac), 80/443 (home network), 5000 (`jenkins`, cluster nodes), 9100, 9323 and 9110 (cluster nodes: metrics of the server, Docker and Traefik) |
| `jenkins` | 192.168.0.54 | 22 (Mac), 8080 (`nexus-traefik` only), 9100 and 9323 (cluster nodes: metrics of the server and Docker) |
| `k8s-cp` | 192.168.0.51 | 22 (Mac), 6443 (Mac, `k8s-w1`), 10250 and 8472/udp (cluster nodes), 80/443 (home network), 9100 (cluster nodes) |
| `k8s-w1` | 192.168.0.52 | 22 (Mac), 10250 and 8472/udp (cluster nodes), 80/443 (home network), 9100 (cluster nodes) |

- On the cluster nodes, `ufw` also allows the pod network `10.42.0.0/16` and the service network `10.43.0.0/16`; otherwise pods cannot reach the API server or node-exporter on their own node.
- Ports that Docker publishes in the normal way bypass `ufw`. So Traefik and Jenkins run in the host network, where `ufw` applies, and Nexus is published only on `127.0.0.1` of `nexus-traefik`.
- Traefik reaches Jenkins over plain HTTP inside the home network (.53 → .54:8080).
- ServiceLB publishes the cluster Traefik on ports 80/443 of both nodes; the names point to `k8s-w1`. NetworkPolicy allows MongoDB and Redis to accept traffic only from the backend.
- The `Vagrantfile` and the Ansible inventory must use the same addresses.

```mermaid
flowchart LR
    mac["Mac (admin)<br/>/etc/hosts: *.atmos.lan"]
    pc["Host PC<br/>VirtualBox, Vagrant, OpenSSH"]
    nt["nexus-traefik .53<br/>Traefik :443, :5000<br/>Nexus on 127.0.0.1"]
    jv["jenkins .54<br/>Jenkins :8080"]
    cp["k8s-cp .51<br/>k3s API :6443"]
    w1["k8s-w1 .52<br/>Traefik :80/:443"]

    mac -- "SSH: vagrant" --> pc
    mac -- "HTTPS jenkins, nexus" --> nt
    mac -- "kubectl :6443" --> cp
    mac -- "HTTP atmos, grafana" --> w1
    nt -- "HTTP :8080" --> jv
    jv -- "push :5000" --> nt
    cp -- "pull :5000" --> nt
    w1 -- "pull :5000" --> nt
```

SSH from the Mac to every server (port 22) is not drawn.

## 5. Tools

| Area | Tool | Where |
|---|---|---|
| Server creation | Vagrant (`Vagrantfile`, pinned box version) | host PC, started from the Mac over SSH |
| Server configuration | Ansible, versions pinned in `group_vars/` | Mac → servers |
| Kubernetes | k3s (pinned version), `local-path` storage | `k8s-cp`, `k8s-w1` |
| Ingress | Traefik bundled with k3s, limits in a `HelmChartConfig` | cluster |
| Containers outside the cluster | Docker Engine, containers run by Ansible | `nexus-traefik`, `jenkins` |
| Reverse proxy | Traefik container, host network, file configuration | `nexus-traefik` |
| CI, image build | Jenkins container built from `atmos-jenkins` (pinned plugins, configuration as code, one executor), Docker Engine | `jenkins` |
| Checks before publishing | Gitleaks (secrets), Trivy (dependencies, configuration, images), SonarQube Cloud (code, quality gate); tool images pinned by digest | `jenkins`, SonarQube Cloud |
| Checks after a deploy | Smoke tests (Python), Playwright (browser), ZAP baseline (passive security scan) | `jenkins` |
| Image registry | Nexus Repository (Community), Docker hosted repository, weekly tasks for unused data; old tags removed by hand | `nexus-traefik` |
| Packaging, GitOps | Helm chart `charts/atmos/`, Flux with image automation | `atmos-k8s`, cluster |
| Firewall | `ufw` on every server; NetworkPolicy in the cluster | servers, cluster |
| Monitoring | Prometheus (retention 3 days), kube-state-metrics, Grafana; node-exporter on all four servers, windows_exporter on the host PC, metrics of Docker, Traefik, Jenkins and Nexus | cluster, servers, host PC |
| Alerts | Alertmanager (one replica) → Telegram bot `@atmos_alerts_bot` | cluster |
| Logs | `kubectl logs` only, no log storage, to keep RAM free | cluster |

| Secret | Stored in |
|---|---|
| Nexus and Jenkins admin passwords, Nexus users, registry credentials, the Nexus push password used by Jenkins | Ansible Vault in `atmos-ansible`; the vault password is in the macOS Keychain of the Mac. Jenkins reads its secrets as read-only files at start |
| Private CA key | Only on the Mac (`~/.atmos/pki`), with a backup outside the Mac |
| OpenWeather key, MongoDB password, Flux registry credentials | Kubernetes Secrets created by hand |
| Grafana admin password, Nexus metrics password, Telegram bot token | Ansible Vault in `atmos-ansible`, copied by hand into Kubernetes Secrets |
| Git token of the bot account `atmos-bot13` for Flux (fine-grained: `atmos-k8s` only, Contents read and write, expires) | Ansible Vault in `atmos-ansible`, copied by hand into a Kubernetes Secret |
| GitHub token for the Flux bootstrap | used once, then revoked |
| SonarQube Cloud token, token of the webhook that starts `develop-cd-checks` | Ansible Vault in `atmos-ansible`; the webhook address with its token is copied by hand into a Kubernetes Secret for Flux |

Nexus has separate users: Jenkins can push; the cluster and Flux can only pull; Prometheus can only read the metrics. The metrics of Jenkins and Nexus are read through Traefik over HTTPS; the Jenkins path `/prometheus` answers without login, so Traefik allows it only from the cluster nodes. The webhook path `/generic-webhook-trigger` (Flux starts the checks after a deploy) is also allowed only from the cluster nodes, and Jenkins checks its token. The main choices are explained in [ADR-001 Platform](ADR/001-platform-k3s.md), [ADR-002 CI/CD](ADR/002-cicd.md) and [ADR-003 Ingress](ADR/003-ingress-traefik.md).

**Alerts** (rules in `clusters/atmos/monitoring/prometheus.yaml` of `atmos-k8s`): a target does not answer, less than 15 % free disk (servers and host PC), memory above 90 % for 10 minutes (servers; the host PC is full by design), a node not Ready, a pod restarting in a loop, the platform certificate expiring in less than 30 days, a failed Jenkins build. Alertmanager sends one message per problem and server, a reminder every 4 hours while it lasts and a message when it is resolved.

## 6. Delivery flow

| Step | Where | What happens |
|---|---|---|
| 1 | GitHub | A Pull Request is merged into `develop` of `atmos-dev` |
| 2 | Jenkins (`jenkins`) | SCM polling of the job `develop-ci` finds the new commit (GitHub webhooks cannot reach the home network) |
| 3 | Jenkins (`jenkins`) | The `Jenkinsfile` from `atmos-dev` checks secrets, runs lint and tests, checks dependencies and configuration, runs the code analysis, builds the images and scans them; a failed check stops the build before Nexus |
| 4 | Nexus (`nexus-traefik`) | Jenkins pushes the images with the tag `<MAJOR.MINOR>.<commit count>-<short commit>`, for example `1.0.87-04d80be`; a published tag is never pushed again |
| 5 | Flux (cluster) | Flux scans Nexus and selects the highest version (semver image policy on `MAJOR.MINOR.PATCH`) |
| 6 | GitHub | Flux commits the new tag to `main` of `atmos-k8s` |
| 7 | Cluster | Flux upgrades the Helm release; the nodes pull the new images; Helm waits until the new pods are ready |
| 8 | Flux → Jenkins | After a successful upgrade, Flux calls the webhook of Jenkins (alert `atmos-deployed` in `atmos-k8s`) |
| 9 | Jenkins (`jenkins`) | The job `develop-cd-checks` (`Jenkinsfile.verify`) checks the running version: smoke tests, Playwright, ZAP baseline; a failure alerts in Telegram |
| 10 | Browser | `http://atmos.lan`: Traefik routes `/api` to the backend and `/` to the frontend, with security headers |

- Jenkins does CI, Flux does CD. Jenkins has no kubeconfig and no access to `atmos-k8s`; every deployed version is a commit there.
- Jenkins jobs (`atmos-jenkins`): `develop-ci` (every change of `develop`, publishes images), `test-ci-branches` (manual check of a test branch, no images published), `develop-cd-checks` (after every deploy).
- Accepted findings are recorded with a reason: `.trivyignore.yaml` in `atmos-dev` and `atmos-k8s` (with a review date) and `e2e/zap-rules.conf`.
- The tags are in `spec.values` of the HelmRelease, not in `charts/atmos/values.yaml`: the deployed version of every image is in one file next to the other Flux objects.
- **Rollback:** `flux suspend image update`, revert the tag commit, resume after the fix.
- **Status:** `flux get helmreleases` and `flux get images all`.
- The GitHub Actions workflow in `atmos-dev` belongs to the cloud version and starts only by hand.

## 7. Repositories

| Repository | Responsibility | Main content |
|---|---|---|
| `atmos-dev` | Application, shared with the cloud version; CI pipelines; on-premise docs | application code, Dockerfiles, `Jenkinsfile`, `docs/on-premise/` |
| `atmos-ansible` | Creates and configures the servers, installs k3s | `Vagrantfile`, `inventory/`, `group_vars/`, `roles/`, `site.yml` |
| `atmos-jenkins` | Jenkins platform: image, plugins, configuration as code (JCasC) | `Dockerfile`, `plugins.txt`, `casc/` |
| `atmos-k8s` | Everything that runs inside the cluster | `charts/atmos/`; `clusters/atmos/` with Flux, the HelmReleases of the application and monitoring and the image automation |

| Ansible role | Servers |
|---|---|
| `common` (packages, `ufw`, node-exporter, hosts entries, swap outside the cluster) | all four |
| `docker` (Docker Engine) | `nexus-traefik`, `jenkins` |
| `nexus`, `traefik` (containers) | `nexus-traefik` |
| `jenkins` (container) | `jenkins` |
| `k3s` (install, `HelmChartConfig`, `registries.yaml`) | `k8s-cp`, `k8s-w1` |

Rule: a change to a server goes to `atmos-ansible`, a change to Jenkins itself to `atmos-jenkins`, a change to the build to the `Jenkinsfile` in `atmos-dev`, a change to what runs in the cluster to `atmos-k8s`. k3s itself is installed by Ansible; `atmos-k8s` holds only the workloads.

Ansible deploys a pinned release tag of `atmos-jenkins`: it builds the image on `jenkins` and passes the secrets from Ansible Vault; Jenkins applies its configuration at every start, so changes in the web interface do not last. The jobs read `Jenkinsfile` and `Jenkinsfile.verify` from `atmos-dev` over HTTPS; the repository is public, so no GitHub credential is needed. See also [branching-model.md](branching-model.md) and [risks.md](risks.md).
