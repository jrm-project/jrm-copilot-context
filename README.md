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
untrusted and does not establish system state. Automatic public-context
publication is not implemented or enabled.

## Start here

For any JRM session, read these documents first:

1. [Copilot operating context](docs/COPILOT_CONTEXT.md)
2. [JRM Functional Design](docs/JRM_FUNCTIONAL_DESIGN.md)
3. [JRM as-built technical documentation](docs/JRM_AS_BUILT.md)
4. [JRM Administration Guide](docs/JRM_ADMIN_GUIDE.md)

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
