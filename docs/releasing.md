# Releasing

A version tag such as `v0.1.0` starts `.github/workflows/release.yml`. It builds the package, uploads it
to TestPyPI, installs it from there and scans a file. Then it waits for the owner's approval before it
uploads to PyPI. No password or token is stored.

## Set up once

Only the owner can do this, because it needs the accounts.

1. On [TestPyPI](https://test.pypi.org/manage/account/publishing/), add a pending publisher: project
   `data-surveyor`, owner `craigjurs`, repository `surveyor`, workflow `release.yml`, environment
   `testpypi`.
2. Do the same on [PyPI](https://pypi.org/manage/account/publishing/), with the environment `pypi`.
3. In the repository settings on GitHub, under Environments, create `testpypi` and `pypi`. For `pypi`,
   switch on "Required reviewers" and add yourself. **Do this before the first tag**: without it, the
   upload to PyPI doesn't wait.

## Release a version

1. Check that `src/surveyor/_version.py` and `CHANGELOG.md` have the version, and that `main` is green.
2. Tag the commit and push the tag:

   ```bash
   git tag v0.1.0
   ```

   ```bash
   git push origin v0.1.0
   ```

3. Wait for the trial install, then approve the `pypi` step on the workflow's page.

A version can't be uploaded twice. If something is wrong after the upload, fix it and release the next
patch version.
