// CI pipeline of Atmos for the on-premise platform (Jenkins on the jenkins server).
// Job CICDelivery (multibranch, defined in atmos-jenkins): checks every pull request and packages every
// change of develop into versioned images in Nexus. Security and quality checks run before the images are built.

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
          // Image version: MAJOR.MINOR from the VERSION file, PATCH = number of commits,
          // then the short commit. Counted by Git, so it keeps growing after a rebuild of Jenkins.
          // First line of the form MAJOR.MINOR; comment lines are skipped. No such line: the build fails.
          def majorMinor = sh(script: "grep -m1 -E '^[0-9]+\\.[0-9]+\$' VERSION", returnStdout: true).trim()
          def commits = sh(script: 'git rev-list --count HEAD', returnStdout: true).trim()
          def commit = sh(script: 'git rev-parse --short=7 HEAD', returnStdout: true).trim()
          env.IMAGE_TAG = "${majorMinor}.${commits}-${commit}"
          currentBuild.displayName = "#${env.BUILD_NUMBER} ${env.IMAGE_TAG}"
          if (env.BUILD_BRANCH != 'develop') {
            // A pull request: all checks run, but no image is published (see the stage below).
            currentBuild.displayName += " (${env.BUILD_BRANCH}, not published)"
          }
        }
      }
    }

    // Secrets: every commit of the history is checked for leaked keys, tokens and passwords.
    // --redact keeps the values out of the log and the report; any finding stops the build.
    stage('Secrets') {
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
      steps {
        runTool(env.NODE_IMAGE, 'cd frontend && npm ci --no-audit --no-fund')
        runTool(env.NODE_IMAGE, 'cd frontend && npm run lint')
      }
    }

    // Dependencies: known vulnerabilities in the libraries. Python: the packages really installed in
    // backend/.venv, because requirements.txt has no versions; npm: package-lock.json. Critical or high
    // findings that have a fix stop the build; both reports are written before it stops.
    stage('Dependencies') {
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
  }

  post {
    // Also after a failed build: local images must not fill the disk of the server.
    always {
      sh 'docker rmi "$REGISTRY/atmos-backend:$IMAGE_TAG" "$REGISTRY/atmos-frontend:$IMAGE_TAG" || true'
    }
  }
}
