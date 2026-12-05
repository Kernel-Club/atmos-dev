// CI pipeline of Atmos for the on-premise platform (Jenkins on the jenkins server).
// Job CICDelivery (multibranch, defined in atmos-jenkins): checks every pull request and packages every
// change of develop into versioned images in Nexus. Security and quality checks run before the images are built.
// A merge of the release pull request (develop → main) releases: the images of the merged develop commit,
// already verified in dev (Dev-Verify), get a release tag in Nexus without a rebuild, and the commit a Git tag.

// Tool images (scanners, Python, Node) run with the workspace of this job only: a subpath of the
// volume jenkins_home is mounted at the same path. They never see the secrets of Jenkins
// (/run/secrets) or the rest of jenkins_home, unlike `agent { docker }`, which mounts every volume
// of the Jenkins container (--volumes-from). HOME is a folder in the workspace, so caches are kept.
// The subpath is the workspace relative to jenkins_home: a branch of a multibranch job has a folder like
// workspace/CICDelivery_PR-12, not the job name (CICDelivery/PR-12).
// Caches of the scanners (Trivy database, SonarQube analyzers: about 2.5 GB) are the same for every branch,
// so they are one folder of jenkins_home, tool-caches/, mounted at /cache, not a copy in each workspace
// (not caches/: that folder belongs to Jenkins itself, for example its Git cache of the multibranch job).
// One executor: two builds never write to it at the same time.
def runTool(String image, String command, String envArgs = '') {
  sh """
    docker run --rm -u 1000:1000 \\
      --mount type=volume,src=jenkins_home,dst="\$WORKSPACE",volume-subpath="\${WORKSPACE#/var/jenkins_home/}" \\
      --mount type=volume,src=jenkins_home,dst=/cache,volume-subpath=tool-caches \\
      -w "\$WORKSPACE" -e HOME="\$WORKSPACE/.tool-home" ${envArgs} \\
      --entrypoint sh ${image} -c '${command}'
  """
}

pipeline {
  agent any

  environment {
    REGISTRY = 'nexus.atmos.lan:5000'
    // Branch of the multibranch job: develop, or PR-<number> for a pull request.
    BUILD_BRANCH = "${env.BRANCH_NAME}"

    // Tool images, pinned by digest: a tag can be moved to other content, a digest cannot
    // (the Trivy images were replaced by malware under existing tags in March 2026).
    GITLEAKS_IMAGE = 'zricethezav/gitleaks:v8.30.1@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f'
    PYTHON_IMAGE   = 'python:3.12-slim@sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b'
    NODE_IMAGE     = 'node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a'
    SONAR_IMAGE    = 'sonarsource/sonar-scanner-cli:12.1.0.3225_8.0.1@sha256:a429d20d22c8d97b9a10ea5585f1c56d2a54796f0ae3da06c7a1a49eec78e6c2'
    // Same digest on Docker Hub and GHCR (checked before pinning): a copy replaced in one registry would differ.
    TRIVY_IMAGE    = 'aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb'
    // Checks of `trivy config`, an exact release: without it Trivy downloads the newest checks, so
    // results differ between machines and days. Tags of this repository cannot be overwritten.
    TRIVY_CHECKS   = 'docker.io/aquasec/trivy-checks:2.3.0'
  }

  options {
    skipDefaultCheckout()                           // checkout is an explicit stage below
    disableConcurrentBuilds()                       // one build of this job at a time
    buildDiscarder(logRotator(numToKeepStr: '20'))  // keep the logs of the last 20 builds
    timeout(time: 30, unit: 'MINUTES')
  }

  stages {
    stage('Checkout') {
      steps {
        checkout scm
        sh 'git log --oneline -1'
        sh 'mkdir -p .tool-home'   // HOME of the tool containers (runTool)
        // Shared caches of the scanners (runTool mounts tool-caches/ at /cache); Docker needs the subpath to exist.
        sh 'mkdir -p "$JENKINS_HOME/tool-caches/trivy" "$JENKINS_HOME/tool-caches/sonar"'
        script {
          // The commit the images are built from: HEAD, or on main the merged develop commit (second parent
          // of the merge commit), whose images were built and verified before the release.
          def source = 'HEAD'
          if (env.BUILD_BRANCH == 'main') {
            source = sh(script: 'git rev-parse --verify --quiet "HEAD^2" || true', returnStdout: true).trim()
            if (!source) {
              error('main changes only by merging the release pull request (a merge commit): HEAD has no second parent')
            }
          }
          // Image version: MAJOR.MINOR from the VERSION file, PATCH = number of commits,
          // then the short commit. Counted by Git, so it keeps growing after a rebuild of Jenkins.
          // First line of the form MAJOR.MINOR; comment lines are skipped. No such line: the build fails.
          def majorMinor = sh(script: "git show '${source}:VERSION' | grep -m1 -E '^[0-9]+\\.[0-9]+\$'", returnStdout: true).trim()
          def commits = sh(script: "git rev-list --count '${source}'", returnStdout: true).trim()
          def commit = sh(script: "git rev-parse --short=7 '${source}'", returnStdout: true).trim()
          env.IMAGE_TAG = "${majorMinor}.${commits}-${commit}"
          currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.IMAGE_TAG}"
          if (env.BUILD_BRANCH == 'main') {
            // Release tag: the version without the commit (the Git tag v<version> names the commit).
            env.RELEASE_TAG = "${majorMinor}.${commits}"
            env.RELEASE_COMMIT = sh(script: "git rev-parse '${source}'", returnStdout: true).trim()
            currentBuild.displayName = "#${env.BUILD_NUMBER} release ${env.RELEASE_TAG} (${env.IMAGE_TAG})"
          } else if (env.BUILD_BRANCH != 'develop') {
            // A pull request: all checks run, but no image is published (see the stage below).
            currentBuild.displayName += " (${env.BUILD_BRANCH}, not published)"
          }
        }
      }
    }

    // Secrets: every commit of the history is checked for leaked keys, tokens and passwords.
    // --redact keeps the values out of the log and the report; any finding stops the build.
    stage('Secrets') {
      // Not on main: the release reuses the images checked and built from develop.
      when { expression { env.BUILD_BRANCH != 'main' } }
      steps {
        runTool(env.GITLEAKS_IMAGE, 'gitleaks git . --redact --no-banner --report-format sarif --report-path gitleaks.sarif')
      }
      post {
        always {
          // Findings on the build page (Warnings plugin) and the report kept with the build.
          recordIssues enabledForFailure: true, tools: [sarif(pattern: 'gitleaks.sarif', id: 'gitleaks', name: 'Gitleaks')]
          archiveArtifacts artifacts: 'gitleaks.sarif', allowEmptyArchive: true
        }
      }
    }

    // Lint and tests run in temporary containers (runTool): nothing is installed on the server.
    // A failed command stops the build.
    stage('Backend: lint and tests') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      steps {
        runTool(env.PYTHON_IMAGE, 'cd backend && python -m venv .venv && .venv/bin/pip install --quiet --no-cache-dir -r requirements.txt')
        runTool(env.PYTHON_IMAGE, 'cd backend && .venv/bin/ruff check .')
        // Coverage report for the code analysis below
        runTool(env.PYTHON_IMAGE, 'cd backend && .venv/bin/pytest --cov=app --cov-report=xml:coverage.xml --junitxml=pytest.xml')
      }
      post {
        always {
          junit testResults: 'backend/pytest.xml', allowEmptyResults: true
        }
      }
    }

    stage('Frontend: lint') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      steps {
        runTool(env.NODE_IMAGE, 'cd frontend && npm ci --no-audit --no-fund')
        runTool(env.NODE_IMAGE, 'cd frontend && npm run lint')
      }
    }

    // Dependencies: known vulnerabilities in the libraries. Python: the packages really installed in
    // backend/.venv, because requirements.txt has no versions; npm: package-lock.json. Critical or high
    // findings that have a fix stop the build; both reports are written before it stops.
    stage('Dependencies') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      environment {
        // Vulnerability database (about 140 MB), kept between builds. Its first download or an update
        // can take longer than the default timeout of Trivy (5 minutes) on a slow link: --timeout 15m.
        TRIVY_CACHE_DIR = '/cache/trivy'   // shared by all branches (runTool)
      }
      steps {
        runTool(env.TRIVY_IMAGE,
          'trivy rootfs --timeout 15m --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ' +
          '--format sarif --output trivy-deps-backend.sarif backend/.venv; backend=$?; ' +
          'trivy fs --timeout 15m --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ' +
          '--format sarif --output trivy-deps-frontend.sarif frontend; frontend=$?; ' +
          'exit $((backend + frontend))',
          '-e TRIVY_CACHE_DIR')
      }
      post {
        always {
          recordIssues enabledForFailure: true, tools: [sarif(pattern: 'trivy-deps-*.sarif', id: 'trivy-deps', name: 'Trivy: dependencies')]
          archiveArtifacts artifacts: 'trivy-deps-*.sarif', allowEmptyArchive: true
        }
      }
    }

    // Configuration: insecure settings in the Dockerfiles of atmos-dev and in the Helm chart of
    // atmos-k8s (public repository, cloned without a credential). Findings are reported on the
    // build page; they do not stop the build. Accepted findings, each with a reason and a review
    // date, are in .trivyignore.yaml of each repository.
    stage('Configuration') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      environment {
        TRIVY_CACHE_DIR = '/cache/trivy'   // shared by all branches (runTool)
      }
      steps {
        // The cached checks are removed, so Trivy loads exactly TRIVY_CHECKS (a few MB).
        sh 'rm -rf .atmos-k8s "$JENKINS_HOME/tool-caches/trivy/policy" && git clone --depth 1 --quiet https://github.com/Kernel-Club/atmos-k8s.git .atmos-k8s'
        runTool(env.TRIVY_IMAGE,
          'trivy config --timeout 15m --checks-bundle-repository "$TRIVY_CHECKS" --ignorefile .trivyignore.yaml --format sarif --output trivy-config-dockerfiles.sarif ' +
          '--file-patterns "dockerfile:.*\\.Dockerfile$" ' +
          '--skip-dirs .atmos-k8s,backend,frontend,.scannerwork,.tool-home . && ' +
          'trivy config --timeout 15m --checks-bundle-repository "$TRIVY_CHECKS" --ignorefile .atmos-k8s/.trivyignore.yaml --format sarif --output trivy-config-chart.sarif .atmos-k8s/charts/atmos',
          '-e TRIVY_CACHE_DIR -e TRIVY_CHECKS')
      }
      post {
        always {
          recordIssues enabledForFailure: true, tools: [sarif(pattern: 'trivy-config-*.sarif', id: 'trivy-config', name: 'Trivy: configuration')]
          archiveArtifacts artifacts: 'trivy-config-*.sarif', allowEmptyArchive: true
        }
      }
    }

    // Code analysis: bugs, vulnerabilities and code smells with the test coverage in SonarQube Cloud
    // (settings in sonar-project.properties). The scanner waits for the quality gate; a failed gate
    // stops the build. Each branch is a separate branch in SonarQube Cloud.
    stage('Code analysis') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      environment {
        SONAR_USER_HOME = '/cache/sonar'   // analyzers, shared by all branches (runTool)
      }
      steps {
        withCredentials([string(credentialsId: 'sonar-token', variable: 'SONAR_TOKEN')]) {
          // -e NAME passes the value from the environment of this step: the token is not in the command
          runTool(env.SONAR_IMAGE, 'sonar-scanner -Dsonar.branch.name="$BUILD_BRANCH"',
                  '-e SONAR_TOKEN -e SONAR_USER_HOME -e BUILD_BRANCH')
        }
      }
    }

    // Images are built by the Docker Engine of the server (through its socket).
    stage('Build images') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      steps {
        // --pull: the newest base image of the tag, with its security fixes, not an old copy from the cache.
        sh 'docker build --pull -f backend.Dockerfile --build-arg APP_VERSION="$IMAGE_TAG" -t "$REGISTRY/atmos-backend:$IMAGE_TAG" .'
        sh 'docker build --pull -f frontend.Dockerfile -t "$REGISTRY/atmos-frontend:$IMAGE_TAG" .'
      }
    }

    // Scan images: known vulnerabilities in the built images (OS packages of the base image and the
    // installed libraries), before anything reaches Nexus. Critical or high findings with a fix
    // stop the build. Trivy gets each image as a file: its container has no access to the Docker socket.
    stage('Scan images') {
      when { expression { env.BUILD_BRANCH != 'main' } }
      environment {
        TRIVY_CACHE_DIR = '/cache/trivy'   // shared by all branches (runTool)
      }
      steps {
        sh '''
          docker save -o backend-image.tar "$REGISTRY/atmos-backend:$IMAGE_TAG"
          docker save -o frontend-image.tar "$REGISTRY/atmos-frontend:$IMAGE_TAG"
        '''
        runTool(env.TRIVY_IMAGE,
          'trivy image --timeout 15m --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ' +
          '--format sarif --output trivy-image-backend.sarif --input backend-image.tar; backend=$?; ' +
          'trivy image --timeout 15m --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 ' +
          '--format sarif --output trivy-image-frontend.sarif --input frontend-image.tar; frontend=$?; ' +
          'exit $((backend + frontend))',
          '-e TRIVY_CACHE_DIR')
      }
      post {
        always {
          sh 'rm -f backend-image.tar frontend-image.tar'
          recordIssues enabledForFailure: true, tools: [sarif(pattern: 'trivy-image-*.sarif', id: 'trivy-image', name: 'Trivy: images')]
          archiveArtifacts artifacts: 'trivy-image-*.sarif', allowEmptyArchive: true
        }
      }
    }

    // Delivery: the images are published to Nexus, ready for deployment (by Flux).
    // Only develop publishes: Flux deploys every new tag to dev, so a pull request must never reach Nexus.
    stage('Publish images') {
      when {
        expression { env.BUILD_BRANCH == 'develop' }
      }
      steps {
        script {
          docker.withRegistry("https://${env.REGISTRY}", 'nexus-push') {
            // A published tag is never overwritten (Nexus: redeploy not allowed). The same commit built
            // again (manual build, rebuild of Jenkins) already has its images, so they are not pushed again.
            // Frontend first, backend last: Flux follows the backend tag for both images (one commit, one deploy),
            // so when the backend tag appears, the frontend image of the same tag is already in Nexus.
            sh '''
              for name in atmos-frontend atmos-backend; do
                image="$REGISTRY/$name:$IMAGE_TAG"
                if docker manifest inspect "$image" > /dev/null 2>&1; then
                  echo "$image is already in Nexus: not pushed again"
                else
                  docker push "$image"
                fi
              done
            '''
          }
        }
      }
    }

    // Release (main only, after a merge of the release pull request): the images of the merged develop commit,
    // verified in dev, get the release tag <MAJOR.MINOR.PATCH> in Nexus. No rebuild: the manifest of the image
    // is copied under the new tag, so the release is the same image (same digest) that passed Dev-Verify.
    // Frontend first, backend last, like the publishing: Flux of prod follows the backend tag.
    // A tag already in Nexus (the same release built again) is kept: Nexus never overwrites a tag.
    stage('Release') {
      when { expression { env.BUILD_BRANCH == 'main' } }
      steps {
        withCredentials([usernamePassword(credentialsId: 'nexus-push', usernameVariable: 'NEXUS_USER', passwordVariable: 'NEXUS_PASSWORD')]) {
          sh '''
            set -eu
            ca="/etc/docker/certs.d/$REGISTRY/ca.crt"
            accept="application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json"
            accept="$accept,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.docker.distribution.manifest.v2+json"
            for name in atmos-frontend atmos-backend; do
              url="https://$REGISTRY/v2/$name/manifests"
              if curl -fsS -I -o /dev/null --cacert "$ca" -u "$NEXUS_USER:$NEXUS_PASSWORD" -H "Accept: $accept" "$url/$RELEASE_TAG" 2> /dev/null; then
                echo "$name:$RELEASE_TAG is already in Nexus: kept"
                continue
              fi
              curl -fsS --cacert "$ca" -u "$NEXUS_USER:$NEXUS_PASSWORD" -H "Accept: $accept" \\
                -D manifest.headers -o manifest.json "$url/$IMAGE_TAG"
              type=$(grep -i '^content-type:' manifest.headers | cut -d' ' -f2 | tr -d '\\r')
              curl -fsS --cacert "$ca" -u "$NEXUS_USER:$NEXUS_PASSWORD" -X PUT -H "Content-Type: $type" \\
                --data-binary @manifest.json "$url/$RELEASE_TAG"
              echo "$name:$RELEASE_TAG = $name:$IMAGE_TAG (sha256:$(sha256sum manifest.json | cut -d' ' -f1))"
            done
            rm -f manifest.json manifest.headers
          '''
        }
        // Git tag v<release> on the released commit, created by the bot (only it may create tags v*: ruleset
        // release-tags of atmos-dev). A tag that exists already is kept.
        withCredentials([usernamePassword(credentialsId: 'github-bot', usernameVariable: 'GH_USER', passwordVariable: 'GH_TOKEN')]) {
          sh '''
            set -eu
            api="https://api.github.com/repos/Kernel-Club/atmos-dev/git"
            if curl -fsS -o /dev/null -H "Authorization: Bearer $GH_TOKEN" "$api/ref/tags/v$RELEASE_TAG" 2> /dev/null; then
              echo "Git tag v$RELEASE_TAG exists already: kept"
            else
              printf '{"ref":"refs/tags/v%s","sha":"%s"}' "$RELEASE_TAG" "$RELEASE_COMMIT" > .tag-body.json
              curl -sS --fail-with-body -o /dev/null -X POST -H "Authorization: Bearer $GH_TOKEN" \\
                -H "Accept: application/vnd.github+json" --data @.tag-body.json "$api/refs"
              echo "Git tag v$RELEASE_TAG created on $RELEASE_COMMIT"
            fi
          '''
        }
      }
    }
  }

  post {
    // Also after a failed build: local images must not fill the disk of the server.
    always {
      sh 'docker rmi "$REGISTRY/atmos-backend:$IMAGE_TAG" "$REGISTRY/atmos-frontend:$IMAGE_TAG" || true'
    }
  }
}
