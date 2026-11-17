"""Bounded expert results for immutable publications; authorization stays per request."""
import gzip
import json

from fastapi.encoders import jsonable_encoder

from app.core.result_cache import ResultCache
from app.services.expert import VERSION, analyze, correlate, paired_points
from app.services.temporal import DashboardQuery

ENGINE_VERSION = 'expert-engine-1'


class ExpertAnalysisService:
    def __init__(self, dashboard, publications):
        self.dashboard, self.publications = dashboard, publications
        self.core = ResultCache(max_entries=16, max_bytes=24_000_000)
        self.correlations = ResultCache(max_entries=16, max_bytes=4_000_000)
        self.payloads = ResultCache(max_entries=32, max_bytes=32_000_000)
        self.compressed = ResultCache(max_entries=32, max_bytes=8_000_000)

    def payload(self, query, scope, view='full', *, compress=False):
        if view not in ('full', 'series', 'correlation'):
            raise ValueError('Unknown analysis view')
        # Resolve even on a cache hit: an unavailable/withdrawn publication must
        # not be hidden by a retained analytical result (registry TTL is 5s).
        context = self.publications.resolve(query.timeline_id)
        publication = context['publication_id']
        key = (scope, publication, tuple(sorted(context['snapshots'].items())),
               VERSION, ENGINE_VERSION, query.model_dump_json())

        def load_core():
            selected = DashboardQuery('monthly', query.start.isoformat(), query.end.isoformat(),
                source=query.source, timeline_id=publication,
                province_codes=tuple(query.locations), metrics=tuple(query.metrics))
            data = self.dashboard.get_dashboard(selected)
            if not data.metadata or data.metadata.published_timeline_id != publication:
                raise ValueError('Published timeline changed; reload the catalog')
            return analyze(data, query, include_correlations=False)

        def serialize():
            # All consumers below treat these cached structures as read-only.
            core = self.core.get(key, load_core, copy_result=False)
            result = dict(core)
            if view != 'series':
                summaries = self.correlations.get(key,
                    lambda: correlate(core['series'], query, include_pairs=False), copy_result=False)
                if view == 'full':
                    indexed = {(s['location'], s['metric']): s for s in core['series']}
                    result['correlations'] = [dict(pair, pairs=paired_points(
                        indexed[(pair['location'], pair['x'])], indexed[(pair['location'], pair['y'])]))
                        for pair in summaries]
                else:
                    result['correlations'] = summaries
            if view != 'full':
                result['view'] = view
            # Only non-native metadata values need conversion; no recursive
            # jsonable_encoder pass over every monthly point on every request.
            return json.dumps(result, ensure_ascii=False, separators=(',', ':'),
                              allow_nan=False, default=jsonable_encoder).encode()

        def body():
            return self.payloads.get((key, view), serialize, copy_result=False)

        if compress:
            # The middleware would otherwise recompress long responses on
            # every cache hit. Reuse the immutable wire representation too.
            return self.compressed.get((key, view),
                lambda: gzip.compress(body(), compresslevel=6, mtime=0), copy_result=False)
        return body()
