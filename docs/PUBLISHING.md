# Open-source release runbook

QCH 0.1.1 uses Apache-2.0. The proposed distribution name is `qch-sdk` and the import is `qch`. Publishing requires the maintainers' account access and review of code ownership, attribution and rights for all included artifacts. No external MQT Bench dataset is included.

## 1. GitHub repository

Create an **empty** repository named QCH under the intended owner or organization. Use a private repository temporarily if collaborators need to review permissions or an unpublished manuscript first. Before making it public, review the entire source tree and confirm the right to publish under Apache-2.0. Do not initialize with an extra README, license or gitignore because the supplied tree already includes these.

From the extracted QCH directory, using GitHub CLI installed on your own machine:

```bash
gh auth login --web --git-protocol https
gh auth status
git init -b main
git add .
git status --short
git diff --cached --stat
git commit -m "Initial open-source release of QCH 0.1.1"
gh repo create JiahengLu-CS/QCH --private --source=. --remote=origin --push
```

The intended repository owner is JiahengLu-CS. Before pushing, confirm that the authenticated account is JiahengLu-CS or has the necessary write permission. If the repository already exists, do not create or overwrite it; inspect it first and use a separate branch or appropriate remote. The repository's default visibility above is private deliberately, pending checks. Edit the project URLs in pyproject.toml and citation metadata to reflect the actual verified repository before publishing. Do not commit credentials, private datasets or research outputs; review staged paths.

Run the included SDK tests workflow under Actions. Verify both operating systems and Python versions, including optional Qiskit tests. If the repository is ready and you have the right to publish, change visibility in Settings to public (GitHub may prompt for confirmation). Do not use a public link until visibility is confirmed.

## 2. Documentation

The repository includes MkDocs pages and a manual GitHub Pages workflow. To preview locally:

```bash
python -m pip install mkdocs
mkdocs serve
```

Run `mkdocs build --strict` to validate and build the site. On GitHub, set Settings > Pages > Source to GitHub Actions, then run the Documentation workflow on main. The deployment job will report the actual URL. Documentation is also available as Markdown directly in the repository.

## 3. PyPI/TestPyPI: trusted publishing (no stored API tokens)

Register and secure separate accounts at https://test.pypi.org/ and https://pypi.org/. Complete verification and two-factor setup using those sites. Never share credentials, recovery codes or tokens in chat.

Verify that the desired project name is still available and not reserved; a missing JSON project record does not guarantee registration. For a new project, configure a pending Trusted Publisher under account-level Publishing on both indexes.

| Field | TestPyPI | PyPI |
|---|---|---|
| Project name | qch-sdk | qch-sdk |
| Owner | JiahengLu-CS | JiahengLu-CS |
| Repository | QCH | QCH |
| Workflow filename | publish.yml | publish.yml |
| Environment | testpypi | pypi |

Official guide: https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/

Configure GitHub repository environments named `testpypi` and `pypi` with deployment restricted to main and required reviewer approvals where supported. Only trusted maintainers should have write access. The workflow has no automatic trigger on pushes or tags. It must be manually dispatched on main with the exact version and target. Verification/build/test and publication are separate jobs; only the publisher job receives OIDC token permission.

First select Actions > Publish QCH package > Run workflow > main, target testpypi, version 0.1.1. After success, test the core install in a new local virtual environment:

```bash
python -m pip install --index-url https://test.pypi.org/simple/ --no-deps qch-sdk==0.1.1
python -m qch --version
python -m qch sample sample.db
python -m qch count sample.db --pattern GHZ_CHAIN --max-gates 3
```

Check the published license, required Python version, rendered README and package files. If source or metadata needs correction after an upload, use a new version rather than overwriting a published filename. After the same source revision passes CI, rights review and TestPyPI installation, run the manual workflow again with target pypi and version 0.1.1. Compare git commit IDs to ensure the validated revision is published. Verify installation from the real index in a fresh environment.

```bash
python -m pip install qch-sdk==0.1.1
python -m qch --version
```

Then create a GitHub Release tagged v0.1.1 for the tested commit, with the matching artifacts obtained from the publish workflow. Do not create a tag or claim publication before checking it. The release notes should state the alpha scope and dependencies. See https://docs.pypi.org/trusted-publishers/using-a-publisher/.

## 4. Local fallback (optional)

When maintaining a local build, run:

```bash
python -m pip install build twine
python -m build
python -m twine check --strict dist/*
```

Inspect the wheel and source distribution before upload; never include private databases or credentials. Prefer Trusted Publishing. If an authorized maintainer elects to upload manually, configure scoped credentials locally via PyPI's own secure mechanisms and use `python -m twine upload --repository testpypi dist/*` first. Do not upload unpublished files until the public release gates are complete. 
