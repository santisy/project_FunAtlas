-- Article revisions are secondary descriptions of rules with independent attribution.
ALTER TABLE atlas_source DROP CONSTRAINT atlas_source_channel_check;
ALTER TABLE atlas_source ADD CONSTRAINT atlas_source_channel_check
    CHECK (channel IN ('listing','announcement','review','catalog','discussion','wiki'));
ALTER TABLE atlas_unit DROP CONSTRAINT atlas_unit_kind_check;
ALTER TABLE atlas_unit ADD CONSTRAINT atlas_unit_kind_check
    CHECK (kind IN ('change','reaction','report','attribution','lead','study','rule'));
