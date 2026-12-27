---
name: Teardown field report
about: Report a staging trial, a native alternative or a reason you skipped adoption
title: "[Field report] "
---

Use synthetic names only. Omit logs, snapshots, IDs, credentials, endpoints, employer and client details. This issue is public.

- Role and workflow (e.g. platform engineer, ephemeral EKS CI)
- Attempted, repeated, or skipped? Is the Kubernetes API still available after Service deletion?
- Current alternative and what happened on the last real teardown
- Check version, controller version, AWS CLI version and kubectl version
- Expected vs observed verdict and how you independently confirmed it
- Hands-on minutes with current method vs this check, including setup separately
- Did the result change a decision? Would you keep it, replace it or remove it? Why?
- Which part, if any, would your team ask for implementation help with?

If you saw false absence, stop relying on the result and identify the mismatch using a synthetic example.
