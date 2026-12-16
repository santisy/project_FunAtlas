# Rate recovery with a smaller increment

Two HTTP 429 responses occurred in the fixed window of the
[first comparison](pace-plan.md). The additional workers stopped as
planned. Leave the fixed window intact. Rejection and cooldown time
can outweigh the benefit of more concurrent requests.

After 12:28 UTC on 16 December, measure one lower setting on the remaining
extension range with offsets [114304,146203). Use 24 workers, a 44 ms
contribution and the proportional byte delay. Keep the original 50
workers, service, tariff, decision policy, common ledger, reservation,
credential refresh and cooldown. Include the first 429 and the entire
recovery period. No replacement attempt on an uncertain transport.
Do not restart the extra slice after a 429 in this comparison.

Use final statuses by reservation time across all jobs. Compare
12:30:00–12:55:00 UTC against the existing 11:50:45–11:55:45 reference.
Retain all 1,500 seconds even on early termination. As before, require
at least 10% more successful results per wall second and no more than
USD 0.25 in new failed reservations. The data are observational with
changing text lengths, job mix and shared capacity. The scheduling
experiment never changes the candidate or evidence requirements.
