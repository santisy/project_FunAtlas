-- Retain the precise channel on forum posts. Historical rows and heads remain intact.
ALTER TABLE atlas_source DROP CONSTRAINT atlas_source_channel_check;
ALTER TABLE atlas_source ADD CONSTRAINT atlas_source_channel_check
    CHECK (channel IN ('listing','announcement','review','catalog','discussion'));
CREATE INDEX atlas_source_channel ON atlas_source(edition, channel, ref);
