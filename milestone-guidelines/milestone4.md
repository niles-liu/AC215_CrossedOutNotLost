# Milestone 4: Design & Development

- **Due:** Tue 12/1, 10:00 PM ET
- **Points:** 18 of 82
- **Submit:** all deliverables on a `milestone4` branch; full commit hash on Canvas
- **Graded by:** TF presentation ([format](README.md#grading-format))
- **Source:** https://harvard-iacs.github.io/2026-AC215/milestone4/

**Projects-page summary:** Design and develop a user-facing application: an application design document, a frontend connected to the API from MS3, Continuous Integration with GitHub Actions, and an automated test suite with ≥50% coverage. Cloud deployment and scaling are covered in MS5.

By the end of this milestone, your project should be **deployment-ready** — meaning that all components run reliably in your local environment and are packaged (containerized) so they can be deployed in Milestone 5. Deployment-ready means: (1) all services run successfully with a single command, (2) the frontend can interact with the backend locally, and (3) no manual configuration is needed to start the application.

## Objectives

### App Design, Setup, and Code Organization

- Design the application's overall architecture, including the user interface and underlying code structure.
- Emphasize clean code organization for maintainability and efficiency.

### APIs & Frontend

- Build on the API delivered in Milestone 3, extending or refining it as needed for the full application.
- Develop a user-facing frontend connected to your API that allows end-to-end interaction with your model, running in your local environment.
  - **Vision / other teams:** typically an upload-and-results interface (file/image upload, model output, optional confidence or explanation).
- Cover the basics of usability: a clean responsive layout (desktop browser is required; mobile responsiveness is optional), loading indicators for long-running calls, and visible error/empty states when things go wrong or no results exist.
- Include a screenshot or short demo of the frontend interacting with the API end-to-end.

### Continuous Integration (CI)

- Implement CI using GitHub Actions or a similar tool.
- Automate building, linting, and testing on every commit or pull request so new code is automatically validated. (Continuous *deployment* is covered in Milestone 5.)

### Automated Testing

- Write and integrate unit tests and end-to-end tests for APIs and the front end.
- Ensure all tests run automatically in the CI pipeline, with results reported on every commit or pull request.

## Deliverables

### Application Design Document

A detailed document outlining the application's architecture, user interface, and code organization.

- **User Interface Mockups / Wireframes:** Include screenshots of the user interface wireframes or mockups from MS1 / MS2, plus the primary user flow(s) walking through the key screens.
- **Solution Architecture:** High-level overview of system components and their interactions.
- **Technical Architecture:** Specific technologies, frameworks, and design patterns used.
- **Data Flow Diagram:** How data moves through the system end-to-end (ingestion → preprocessing → model/inference → API → frontend).
- **Sequence Diagram:** Runtime interaction for at least one primary user flow (e.g., user submits a query → frontend → API → model → response).
- **API Contract Summary:** Table or short list of endpoints, methods, and request/response shapes. May reference the API docs / OpenAPI spec from MS3.
- **Code Organization:** Follow a code organization pattern that cleanly separates code for frontend, backend, and data science tasks.

### APIs & Frontend Implementation

Working code for APIs and the front-end interface.

- **GitHub repository:** All source code with logical organization and proper documentation.
- **README file:** Description of application components, setup instructions, and usage guidelines.
- **Containerization:** The frontend should be containerized alongside the API and any services from MS2 / MS3.
- **Local Testing:** After bringing the components up, the frontend should be reachable in a browser at a documented local URL (e.g., `http://localhost:3000`), and the API at its documented port (e.g., `http://localhost:9000`).

### Continuous Integration Setup

A functioning CI pipeline that runs on every push or merge.

- **Code build and linting:** Automated build process and code quality checks using linting tools (e.g., ESLint, Flake8) running on GitHub Actions.
- **Automated testing:** Execution of unit, integration, and system tests with test results reported.

### Automated Testing Implementation

Integration of automated tests within the CI pipeline using GitHub Actions.

- **Unit tests:** For individual components and functions.
- **Integration tests:** For integrating multiple components.
- **System tests:** Covering user flows and interactions.
- **Test coverage reports:** Integrated into the CI pipeline; code coverage must be at least 50% (applies to API and backend code; frontend and data science notebooks are encouraged but not strictly required for this threshold).

### Test Documentation

Detailed explanations of the testing strategy and implemented tests.

- **Testing tools used:** (e.g., PyTest).
- **Instructions to run tests manually:** For developers to replicate test results locally.
