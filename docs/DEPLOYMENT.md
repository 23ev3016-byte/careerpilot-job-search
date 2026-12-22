# Deployment decision

Prefer a trusted existing computer on loopback. Hosting is available only while that machine and the server are running. Codex Cloud here is a development workspace with no permanent hosting guarantee. No public service or account was provisioned.

For an existing private Linux host, follow [private deployment](../deploy/PRIVATE_SERVER.md) and [password protection](../deploy/FREE_PRIVATE_HOST.md). Keep the loopback port binding and tunnel. Use a persistent /data volume. Protect the vault key separately. Use a single replica, a non-root UID and read-only image. The optional build argument for managed networks is `docker build --secret id=build_ca,src=/etc/ssl/certs/ca-certificates.crt -t careerpilot .` with an administrator-trusted CA bundle. This mount applies only to build time.

[Free tier references](../deploy/ZERO_COST.md) describe alternatives. Sleeping instances cannot run reliable scheduled jobs. Ephemeral storage cannot retain SQLite safely. Hosts needing a billing account or paid disk are outside this deployment plan. No provider availability, quotas or eligibility were guaranteed.
