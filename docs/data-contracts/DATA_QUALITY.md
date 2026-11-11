# Quality, availability and revisions

Candidate policies are centralized in `spark/jobs/lakehouse/policies.json`.
Source availability is distinct from observation quality and eligibility.
Verified absence of finalized Ninjas runs may preserve its prior history and
publish explicit source-scoped availability evidence under the named candidate
policy. WAQI still requires finalized runs. An absent inventory, failed read or
checksum mismatch never qualifies as verified source unavailability.

Accepted differing revisions require explicit supersession edges. Graph
resolution is independent of input order; forks, cycles and conflicting revision
identities fail closed. Exact identical retries may use collection time only to
choose equivalent provenance. Raw conflicts remain archived. Bounded quarantine
and upstream moved-time/tombstone contracts are not fully integrated; those
scopes remain blocked, with the current publication preserved.

Exact keyed Gold replacement handles empty scopes and deletions and validates
that every output belongs to its declared scope. A missing run is not a
withdrawal and cannot erase history or create AQI zero.
