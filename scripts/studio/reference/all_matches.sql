WITH matches AS (
           SELECT app,array_agg(key ORDER BY (kind='lead'),key) AS keys
           FROM atlas_unit WHERE edition=%(edition)s AND app IS NOT NULL
             AND (%(topic)s::text IS NULL OR %(topic)s=ANY(topics))
             AND (%(phase)s::text IS NULL OR phase=%(phase)s)
             AND (%(op)s::text IS NULL OR op=%(op)s) GROUP BY app
         )
         SELECT g.app,g.anchors,g.leads,m.keys FROM atlas_game g LEFT JOIN matches m USING(app)
           WHERE g.edition=%(edition)s AND (%(app)s::bigint IS NULL OR g.app=%(app)s)
           AND (%(tag)s::int IS NULL OR %(tag)s=ANY(g.tags))
           AND (strpos(lower(g.title),lower(%(term)s))>0 OR strpos(lower(g.alias),lower(%(term)s))>0)
           AND (NOT %(narrow)s OR m.keys IS NOT NULL)
           AND CASE %(depth)s WHEN 'focus' THEN g.anchors>0 WHEN 'screened' THEN g.leads>0
                  WHEN 'catalog_only' THEN g.leads+g.anchors=0 ELSE true END
         ORDER BY (lower(g.title)=lower(%(term)s) OR coalesce(lower(g.alias)=lower(%(term)s),false)) DESC,
                (g.anchors>0) DESC,(g.leads>0) DESC,lower(g.title) COLLATE "C",g.app
