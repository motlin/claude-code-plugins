---
name: cloud-cost
applies: has-paid-services
shard: whole-repo
invokes: "a hosting cost audit over {paths}"
evidence: "Each change names the billed service, the metered unit it reduces (requests, CPU time, bandwidth, storage, reads, writes or instance hours), and why the change reduces it, with a before and after count or estimate. The build and tests pass after it, and behavior users can see is unchanged."
---

Find what makes this project cost money and change the code and config to spend less, without changing what users see. Start by working out which services bill the project and which metered unit dominates, from its deploy config, its client code and the provider's pricing page. When the provider's CLI is already logged in, you may read usage with read-only commands, such as `wrangler` analytics or `firebase database:profile`, but never deploy, change a deployed setting or log in.

Common savings by provider:

- **Cloudflare:** Workers that run on requests a cache could answer, missing `Cache-Control` headers or Cache API use, CPU time spent on work that could be done once at build time, KV, D1 or Durable Object reads repeated within one request, Durable Objects kept awake by timers or open WebSockets, R2 class A operations where class B would do, and cron triggers more frequent than the data changes. The `workers-profiling` and `cf-cli` skills help when they are available.
- **Render:** instance types and counts in `render.yaml` larger than the service needs, autoscaling minimums above one, preview environments that never expire, cron jobs that run more often than needed, background workers that poll instead of waiting on a queue, and services that could be static sites.
- **Firebase Realtime Database:** billing is mostly download bandwidth and storage. Look for listeners on large or root paths, `on('value')` where `child_added` or `limitToLast` would do, reads that download a whole list to count or filter it client side, missing `.indexOn` rules that force unindexed queries, listeners never detached, data that is denormalized so a small read pulls a large subtree, and stale data that is never pruned.

Commit each saving on its own, naming the service and the unit it reduces. A change to deploy config takes effect only when the user deploys the branch, so keep config edits limited to the ones the evidence supports.

Never change the billing plan, delete stored user data, lower a limit that protects against abuse, or weaken security rules to save money. Return each of those, and any saving that changes what users see, such as a shorter retention window or a slower refresh, as a finding with the service, the unit, the estimated saving and the trade-off, so the user decides. With nothing to save, commit nothing.
