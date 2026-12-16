# Require individual approval for new review notes

The depth sample met the original point thresholds. Its 400 positive
cases included 31 without joint support and 54 without full agreement.
The two readers also fully endorsed 37 of 80 withheld proposals. These
results make a batch threshold too weak for new maker-facing evidence.
An unissued build with 2,238 unsampled notes will stay out of distribution.

Keep the original sample, every vote and every cost. Apply this stricter
rule to depth, tail and earlier before releasing any of their notes.
This is a response to the depth results. It does not validate the
original decision to use sampling. It cannot overturn a single refusal.

1. Replay all source, provider and audit bindings. Include every machine
   approval with no existing vote, from successful and failed waves alike.
   Mix in previously unread held proposals, up to one for each eight new
   positives. Take them in ascending SHA-256 order of
   `FunAtlas/strict/v1/{wave}/control/{original_id}`. Controls cannot ship.
2. The original sample used the same IDs in its group-specific draw and
   its packets. A reader with knowledge of the draw could infer a group
   from a hash rank. There is no evidence this happened. For these new
   readings draw a fresh 256-bit random salt per wave. Commit its hash,
   replace IDs after selection using a keyed hash, and deal only those new
   aliases in a separate hash order. Withhold the salt until the paired
   grades are complete. Write no selection labels into the packets.
3. Give two isolated AI contexts only the original review rubric and
   their assigned packets of up to 240 records. Require independent
   support, design usefulness and field judgments with short private
   reasons. The contexts share a host. This is logical blinding, with
   no claim of a separate security boundary or independent model errors.
4. Preserve all controls and negative votes. Exclude a proposal if either
   reader says no to any criterion. No replacement votes, new source
   collection, retraining, or new calls to the extraction providers.
   Report the initial sample and additional population separately. Do
   not generalize the held draw to all reviews, abstentions or skips.
5. Keep the original release replay, source checks and deduplication.
   All eligible IDs must have paired votes before a release can be built.
   A separate label or interaction highlight can never rescue a rejection.
   Attribute existing extraction costs to the original inputs including
   discarded rows. Reuse content-bound receipts without a second charge.
