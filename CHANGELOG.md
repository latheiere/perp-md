# Changelog

Notable changes to `perp-md` are recorded here. Releases follow
[Semantic Versioning](https://semver.org/).

## 0.6.0 - 2026-12-28

- Distinguish explicit market-data instrument rejection from malformed responses.
- Exclude delayed ticker quantities from current derivative open interest.
- Read next funding and bounded settlement history over the public market API.

## 0.5.4 - 2026-10-28

- Refresh optional-provider market catalogs periodically and on unresolved
  native identities with a per-venue minimum refresh interval, so long-lived
  acquisition clients can resolve newly listed instruments.
- Bound catalog retention by bytes and venue count; expire idle clients
  without another request and defer client closure until active acquisition
  finishes. Limit concurrent catalog loads without materializing serialized
  copies for memory accounting.

## 0.5.3 - 2026-10-04

- Expire successful HTTP responses after completion even when their request
  keys are never reused, preventing timestamped history windows from retaining
  payloads for the lifetime of a client.
- Keep identical pending requests shared beyond the response TTL and release
  expiry timers when responses are invalidated or the transport closes.

## 0.5.2 - 2026-09-21

- Accept sub-millisecond source timestamps in nanosecond funding feeds without
  floating-point rounding across millisecond boundaries.
- Pace current and historical funding requests for a provider with in-body
  throttling responses; preserve its rejection code and invalidate rejected
  cached responses before bounded consumer retries.
- Normalize shared HTTP request failures for every waiting consumer, preserving
  retries after connection failures and protecting newer cached requests.

## 0.5.1 - 2026-09-02

- Preserve a provider-reported base open-position field alongside its
  reporting notional when both values share one validated current snapshot.
- Declare the direct base-quantity capability so consumers can distinguish
  complete dual-measure acquisition from notional-only coverage.

## 0.5.0 - 2026-09-01

- Add native catalog-aligned open-interest and funding acquisition for a
  derivative venue whose linear and inverse products publish different native
  OI dimensions.
- Preserve linear reporting notional and derive canonical base quantity at the
  paired mark, while converting inverse base quantity to reporting notional at
  its paired mark.
- Replace optional-runtime routing for that venue with validated native current
  OI, current funding, and bounded settled funding history.
- Split native open-interest adapters into per-venue modules behind the stable
  `perp_md.adapters.native` import boundary.

## 0.4.1 - 2026-08-31

- Exclude open-interest acquisition when a provider exposes matching numeric
  amounts through conflicting unit descriptions, while retaining independently
  proven funding capabilities.

## 0.4.0 - 2026-08-31

- Normalize standardized-runtime open-interest amounts according to proven
  provider-native units, avoiding contract-size scaling for base quantities.
- Replace optional-runtime funding acquisition with native current and settled
  history routes where provider semantics prove both products.
- Keep status-snapshot funding native and current-only rather than presenting
  snapshots as settlement history.
- Declare bounded page-number retrieval separately from cursor traversal in
  acquisition plans.

## 0.3.2 - 2026-08-28

- Serialize native funding-history page requests with a 200-millisecond
  post-completion interval for a route-local request budget, without changing
  current funding acquisition or successful pagination results.

## 0.3.1 - 2026-08-28

- Follow documented identifier-cursor direction when traversing older settled
  funding pages.
- Accept documented successful funding-history envelopes and classify explicit
  empty slices as valid absence rather than malformed responses.
- Confirm bounded history exhaustion when an endpoint can return fewer rows
  than its requested maximum before the requested range is complete.
- Preserve valid optional-provider current funding when historical interval
  enrichment cannot prove an unambiguous window.

## 0.3.0 - 2026-08-28

- Add documented native open-interest and funding acquisition for ranked
  derivative venues whose optional runtime paths cannot preserve current
  availability or source semantics.
- Extend exact product-family coverage to proven perpetual and dated futures
  while keeping funding inapplicable to dated contracts.
- Distinguish provider source timestamps from local retrieval timestamps in
  open-interest observations.
- Preserve partial history results when bounded native pagination or exact
  supporting-price joins cannot prove every requested bucket.

## 0.2.6 - 2026-08-26

- Preserve funding duration evidence when source settlement boundaries carry
  bounded millisecond jitter around nominal whole-second instants, while
  retaining exact source timestamps and rejecting wider or ambiguous windows.

## 0.2.5 - 2026-08-24

- Preserve exact settlement spacing as observed funding-window evidence when
  historical rows omit a separately reported duration.
- Resolve a current funding cycle from provider settlement boundaries when a
  current snapshot omits direct interval metadata.

## 0.2.4 - 2026-08-24

- Report a documented hourly funding frequency as an explicit duration when a
  continuous-accrual perpetual protocol standardizes rates and realizes
  balances on that frequency.

## 0.2.3 - 2026-08-24

- Preserve current funding intervals when native endpoints or optional-provider
  raw payloads expose unambiguous duration evidence.
- Acquire indicative funding snapshots separately from settled history when a
  provider exposes distinct current and historical endpoints.
- Use the provider's recommended global REST API domain for public requests.

## 0.2.2 - 2026-08-20

- Observe cached transport task completion after shielded callers are cancelled,
  preventing later asynchronous failures from escaping event-loop supervision.
- Close partially initialized optional-provider adapters when market discovery
  is interrupted.

## 0.2.1 - 2026-08-10

- Reworked the package landing page into a compact installation, usage,
  boundary, documentation, and support guide. Public APIs and runtime behavior
  are unchanged.

## 0.2.0 - 2026-08-10

- Added CDM-native instrument references, structured capability assessment,
  operation planning, typed funding acquisition, lossless funding wire
  encoding, and deterministic declared-coverage manifests.
