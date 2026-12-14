# Spec Delta

## MODIFIED Requirements

### Requirement: Merge to main deploys to production
Every push to the `main` branch SHALL run the test suites of the backend, the frontend and the training pipeline and, only if they pass, SHALL deploy that commit's backend and frontend to production without any manual step. A failing test SHALL stop the deployment and leave production on the previous version.

#### Scenario: Successful merge
- **GIVEN** the setup steps in the deployment guide have been completed once
- **WHEN** a pull request is merged into `main` and all tests pass
- **THEN** production serves the backend and the frontend built from that merge commit

#### Scenario: Failing tests block the deployment
- **WHEN** a commit is pushed to `main` and a backend, frontend or training pipeline test fails
- **THEN** nothing is deployed and production keeps serving the previous version

### Requirement: Pull requests are verified without deploying
Every pull request targeting `main` SHALL run the backend tests, the frontend lint, tests and build, the training pipeline tests, and the backend container image build, and SHALL NOT deploy anything or require access to Azure.

#### Scenario: Pull request checks
- **WHEN** a pull request targeting `main` is opened or updated
- **THEN** the checks run and report their result on the pull request, and production does not change

#### Scenario: Training test fails on a pull request
- **WHEN** a pull request breaks a training pipeline test
- **THEN** the pull request checks fail and production does not change
