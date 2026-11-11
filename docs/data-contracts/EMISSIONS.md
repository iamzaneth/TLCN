# Emissions contract

Climate TRACE rows preserve dataset, gas, period, hierarchy level, source,
quantity, native unit, signed removals, partial period status and raw provenance.
Exact duplicate source rows are deduplicated. Queries choose exactly one of
totals, sectors, subsectors or source-level records. Combining hierarchy levels
would double-count. Unverified units and unallocated geography remain explicit.
AQI and emission units are never mixed. Source corrections require exact scope
replacement before disappearance can remove a canonical record; the remaining
source-adapter limits are documented in validation status.
