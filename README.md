# JRM Copilot Context

Public technical context for the JRM project.

This repository provides Copilot and other web-accessible tools with a curated
technical overview without exposing the private application source repository.
The private repository is authoritative; this public context is not a
substitute for it or for live verification.

## Status and scope

The public documents include a reconciliation against private documentation
available on 7 December 2026. They also retain older material identified as
historical; older operating instructions and deployment snapshots must not be
treated as current. This reconciliation is not an exhaustive copy of the
private documentation.

Private records describe a temporary Production-only website workflow.
Test 1 and Test 2 were retired, and Research-to-JRM ingestion was disabled;
neither should be reinstated or redirected without separate approval. Current
deployment and service health require live verification. Production changes
require explicit authorization.

JRM supports motorcycle service bookings and workshop and administrative
workflows, with a separate Research/Agent system for evidence-assisted
catalogue work. Local models may assist development, but model output is
untrusted and does not establish system state. Automatic synchronization from
private JRM documentation is not implemented or enabled; the Pages site is
built only from committed Markdown already in this public repository.

## Start here

The [GitHub Pages documentation site](https://jrm-project.github.io/jrm-copilot-context/)
provides a rendered bootstrap and the approved technical documents:

- [Copilot bootstrap](https://jrm-project.github.io/jrm-copilot-context/)
- [Copilot operating context](https://jrm-project.github.io/jrm-copilot-context/COPILOT_CONTEXT/)
- [JRM As-Built](https://jrm-project.github.io/jrm-copilot-context/JRM_AS_BUILT/)
- [Functional Design](https://jrm-project.github.io/jrm-copilot-context/JRM_FUNCTIONAL_DESIGN/)
- [Administrator Guide](https://jrm-project.github.io/jrm-copilot-context/JRM_ADMIN_GUIDE/)
- [JSON publication manifest](https://jrm-project.github.io/jrm-copilot-context/manifest.json)

Assistants without private-repository access can use the public bootstrap for
curated background; it explains the limits on source and live-state claims.

The Markdown sources remain available in this repository and through GitHub's
raw-content service. The manifest includes the exact public commit and
commit-pinned raw Markdown URLs and SHA-256 hashes of each committed Markdown
document. Its top-level private `source_revision` is `null` because the
curated set has no single private source revision that the public build can
independently verify; section-level provenance may appear in document text.

## Important

The documentation records verified JRM architecture, infrastructure, deployment tooling, application structure, research/AI services, release state and operating procedures.

Documentation is context, not proof of current runtime state.

Before proposing or performing a consequential JRM change:

- verify the current live state;
- do not guess paths, schemas, filenames, versions, hashes, ports, configuration or deployment behaviour;
- prefer read-only inspection before changes;
- proceed one verified step at a time;
- stop if live state conflicts with the documented as-built environment.

## Security boundary

This repository is intentionally public.

It may contain non-secret technical information including internal IP addresses, hostnames, paths, ports, release identifiers, Git commit hashes and architecture details.

It must never contain secret values including passwords, API keys, tokens, private SSH keys, session secrets or credentials.

## Source repository

The JRM application source repository is private:

`jrm-project/jrm`

Do not assume access to the private repository merely because this public context repository is accessible.

## Publication and maintenance

The website is built from the allowlisted Markdown in this public repository
with MkDocs and deployed to GitHub Pages by
[`.github/workflows/pages.yml`](.github/workflows/pages.yml) on changes to
`main`. The workflow checks the publication file allow-list, scans source and
generated output for potential credentials, requires non-empty documents and
key sections, runs focused tests, builds strictly, and checks rendered local
HTML links before deployment. After deployment, an unauthenticated smoke check
verifies the homepage, document routes, manifest commit, required rendered
sections, commit-pinned Markdown hashes, internal links and crawler
restrictions. A failed build or scan does not reach the Pages deployment step,
leaving the last successful site unchanged.
The post-deployment check runs after the Pages update; if that check fails, it
marks the workflow failed but does not automatically roll back the deployment.

The workflow has no private-repository access and does not synchronize
documentation. Private-to-public synchronization remains a separately
reviewed manual process. Additions under `docs/` fail closed until the
publication allow-list and review are deliberately updated. No external
JavaScript libraries are loaded by the site.

To validate locally, install `requirements-docs.txt`, then run:

```text
python -m pip install -r requirements-docs.txt
python -m unittest discover -s tests -p 'test_publish_docs.py' -v
python tools/publish_docs.py check
mkdocs build --strict
python tools/publish_docs.py check --site-dir site
python tools/publish_docs.py manifest --site-dir site
```

After a Pages deployment, independently verify its published revision with:

```text
python tools/publish_docs.py verify-published --expected-commit <published-public-commit>
```

The manifest is generated during each build. It records a UTC publication
timestamp, the checked-out public commit, document paths and public URLs, and
commit-pinned raw Markdown URLs and SHA-256 hashes of the exact committed
Markdown blobs. It does not infer a private source revision from dates or
prose. The remote verification command uses ordinary unauthenticated HTTPS
requests; an Actions success records that this post-deploy check also passed.
