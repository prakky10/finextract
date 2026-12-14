# Architecture and migration boundaries

The initial implementation is extracted from an existing financial research engine into a dependency-free package. Migration is deliberately incremental.

Current pipeline: SEC Company Facts client or downloaded document -> typed facts -> exact-period and filing-date selection -> provenance or conflict. The client uses operator-supplied contact identity, fixed endpoints and a local cache. The bulk dataset adapter binds references to unique primary contexts; the primary instance XML adapter can now supply supported contexts. Explicitly scoped arithmetic checks are available for caller-supplied identities. The source-independent candidate model also provides corroboration when callers supply primary filing candidates and secondary representations with compatible identities.

The primary XML parser and limited statement identities are included; full taxonomy, presentation-aware semantic validation and complete financial statement construction are not. All components must keep extraction agreement, accounting checks, and semantic scope separate. A missing number must not become zero; conflicting sources must remain visible. Exact fiscal periods, currency, dimensions, entity and filing identity must survive normalization.

Planned acceptance tests include original vs restated reporting, 52/53-week years, YTD vs quarter flows, duplicate contexts, segment vs consolidated scope, cash and debt definitions, EPS numerator vs common income, and financial-sector-specific statements.

No proprietary report logic, model prompts, provider configuration, generated reports, private data, credentials, or source repository history should be imported. Each later migration requires a dependency, licensing, and sensitive-content review.

The historical internal benchmarks are not reproduced in this initial repository. No published accuracy claim is made until the standalone engine is evaluated on a reproducible dataset.
