# JRM Copilot Bootstrap

```yaml
project: JRM Brisbane
public_repository: jrm-project/jrm-copilot-context
private_authoritative_repository: jrm-project/jrm
public_documentation_source: this repository's committed Markdown
documented_status_as_of: 2026-12-07
documented_status:
  - Test 1 and Test 2 are recorded as retired.
  - The documented website workflow is temporary Production-only.
  - Research-to-JRM ingestion is recorded as disabled.
live_runtime_state: not_verified_by_this_document
hosted_copilot_retrieval: not_independently_verified
private_to_public_sync: manual; no autonomous synchronization is enabled
production_changes: require explicit authorization
public_context_scope: curated read-only context; not a private source checkout
```

## Authority and use

The private JRM repository is authoritative for development. This public
repository is the approved source for the material published here. The
documents provide context; they do not prove the current application,
deployment, database, or service state. Historical checkpoints must not be
treated as live observations.

The public pages and raw Markdown were retrieved using unauthenticated HTTP.
Retrieval by hosted Microsoft Copilot has not been independently verified.

Before consequential work, consult the operating context and As-Built, run
the documented `jrm-status` and read-only live checks, and compare the
observations with the documented baseline. Stop if state differs. Do not
restore retired environments or redirect Research ingestion without separate
approval.

## Technical documentation

- [Copilot operating context](COPILOT_CONTEXT.md)
- [JRM As-Built](JRM_AS_BUILT.md)
- [Functional Design](JRM_FUNCTIONAL_DESIGN.md)
- [Administrator Guide](JRM_ADMIN_GUIDE.md)

The same Markdown files remain available from the
[public repository](https://github.com/jrm-project/jrm-copilot-context) and as
[raw Markdown](https://raw.githubusercontent.com/jrm-project/jrm-copilot-context/main/docs/index.md).
The machine-readable `manifest.json` at the site root lists published
documents, URLs, hashes, and the public source commit.

## When private repository access is unavailable

These public pages provide approved, curated technical context without
requiring private repository access. They are not an exhaustive source
checkout and do not establish current runtime state. Do not claim to have
reviewed private application source, made a source change, or verified live
operation from these pages alone. For information not covered here, ask an
authorized maintainer to verify the relevant source or live state and provide
an approved finding.
