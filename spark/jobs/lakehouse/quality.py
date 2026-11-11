"""Explicit operational availability and source revision contracts."""
import hashlib


def unavailable_source(inventory, source, policy):
    if inventory.get('availability') != 'no_finalized_runs':
        return None
    if (inventory.get('version') != 1 or inventory.get('source') != source or
        inventory.get('runs') != [] or inventory.get('reporting_inventory') != [] or
        inventory.get('selection_verified') is not True or
        inventory.get('source_selection_sha256') != hashlib.sha256(b'[]').hexdigest() or
        not inventory.get('checked_at_utc')):
        raise ValueError('Invalid source-scoped unavailability evidence')
    rule=policy.get('sources',{}).get(source)
    if rule != 'preserve_history_and_report_missing':
        raise ValueError('Required finalized source unavailable: '+source)
    if not policy.get('version'):
        raise ValueError('Availability policy identity required')
    return dict(source=source,status='no_finalized_runs',scope_start=inventory['scope_start'],
                scope_end=inventory['scope_end'],policy_version=policy['version'],
                historical_records='preserved',observations_fabricated=False,
                checked_at_utc=inventory['checked_at_utc'])


def resolve_revision(group):
    """Order-independent explicit supersession graph; no timestamp precedence.

    Timestamps break ties only between semantically identical retries. A graph
    must connect every differing revision to one terminal accepted revision.
    Unknown external predecessors may belong to a previous committed batch.
    """
    from sources import instant
    from datetime import datetime,timezone
    versions={}
    for row in group:
        rid=row['revision_id']
        if rid in versions and signature(versions[rid]) != signature(row):
            raise ValueError('Revision identity has conflicting content')
        versions[rid]=row
    def ancestors(row):
        seen={row['revision_id']};result=set()
        previous=row.get('supersedes_revision_id')
        while previous in versions:
            if previous in seen:
                raise ValueError('Cyclic provider supersession')
            seen.add(previous);result.add(previous)
            previous=versions[previous].get('supersedes_revision_id')
        return result
    ancestry={rid:ancestors(r) for rid,r in versions.items()}
    candidates=[r for rid,r in versions.items() if all(
        signature(old)==signature(r) or old_id in ancestry[rid]
        for old_id,old in versions.items())]
    if not candidates:
        raise ValueError('Ambiguous provider correction must be quarantined')
    # A terminal explicitly superseding an equal-value predecessor still wins.
    terminal=[r for r in candidates if not any(r['revision_id'] in ancestry[c['revision_id']] for c in candidates)]
    chosen=max(terminal,key=lambda r:(instant(r['collected_at_utc']) if r.get('collected_at_utc') is not None else datetime.min.replace(tzinfo=timezone.utc),r['revision_id']))
    return dict(chosen,_supersession_ancestors=sorted(ancestry[chosen['revision_id']] | ({chosen['supersedes_revision_id']} if chosen.get('supersedes_revision_id') else set())))


def quarantine_revision(group):
    """A quality tombstone for one conflicting identity; never a selected value."""
    import json
    from core import identity,encoded
    anchor=min(group,key=lambda r:r['revision_id'])
    revisions=set();evidence={}
    for row in group:
        previous=json.loads(row.get('lineage_json','{}')) if row['quality_status']=='conflict' else {}
        if previous.get('quality_operation')=='quarantine_identity':
            revisions.update(previous['conflict_revisions'])
            for record in previous['conflicting_source_records']:
                evidence[encoded(record)]=record
        else:
            revisions.add(row['revision_id'])
            record={k:row.get(k) for k in ('revision_id','source_file_id','run_id','supersedes_revision_id','value','quality_status')}
            record['provider_signature']=json.loads(row.get('lineage_json','{}')).get('provider_signature')
            evidence[encoded(record)]=record
    revisions=sorted(revisions)
    evidence=[evidence[key] for key in sorted(evidence)]
    original=min(evidence,key=lambda r:r['revision_id'])
    return dict(anchor,source_file_id=original.get('source_file_id'),value=None,native_value=None,quality_status='conflict',
        missing_reason='ambiguous_source_revisions',collected_at_utc=None,
        scheduled_at_utc=None if anchor.get('observed_at_utc') is not None else anchor['scheduled_at_utc'],run_id=None,supersedes_revision_id=None,
        revision_id=identity('quality-quarantine',revisions),
        lineage_json=encoded({'quality_operation':'quarantine_identity',
            'conflict_revisions':revisions,'conflicting_source_records':evidence}))


def signature(row):
    import json
    # Overall AQI can stay unchanged while one IAQI, native concentration, or
    # weather component changes. Persist the complete semantic signature with
    # the overall revision so the same contract applies across batch boundaries.
    lineage=json.loads(row.get('lineage_json','{}'))
    return row['value'],row['quality_status'],lineage.get('provider_signature')


def component_signature(parts):
    from core import identity
    # Identical raw content may be linked from several finalized runs.
    content={(r['metric'],r['value'],r['unit'],r['native_value'],r['native_unit'],r['quality_status']) for r in parts}
    return identity(sorted(content,key=lambda r:r[0]))


def committed_revision(old, row, conflict_policy):
    """Reconcile a persisted logical sample without inventing source precedence."""
    import json
    if old is None:
        return row
    if old['revision_id']==row['revision_id'] and old.get('source_file_id')==row.get('source_file_id'):
        # Re-derivation of the exact same immutable payload under corrected
        # executable validation is not a new provider revision. Prior pinned
        # publications retain the old derived state and executable provenance.
        return row
    if old['quality_status']=='conflict':
        if row['quality_status']=='conflict':
            return quarantine_revision([old,row])
        evidence=set(json.loads(old['lineage_json']).get('conflict_revisions',[]))
        ancestry=set(json.loads(row['lineage_json']).get('supersession_ancestors',[]))
        if not evidence.issubset(ancestry | {row['revision_id']}):
            # New conflicting evidence must accumulate across chunks as it
            # does in one full inventory, even if it does not resolve a fork.
            return quarantine_revision([old,row])
        return row
    if row['quality_status']=='conflict':
        return quarantine_revision([old,row])
    try:
        ancestry=json.loads(row['lineage_json']).get('supersession_ancestors',[])
        incoming=dict(row,supersedes_revision_id=old['revision_id'] if old['revision_id'] in ancestry else row.get('supersedes_revision_id'))
        chosen=resolve_revision([old,incoming])
        chosen.pop('_supersession_ancestors',None)
        chosen.pop('supersedes_revision_id',None)
        if chosen['revision_id']==row['revision_id'] and incoming.get('supersedes_revision_id')==old['revision_id']:
            from core import encoded
            lineage=json.loads(chosen['lineage_json'])
            lineage['supersession_ancestors']=sorted(set(ancestry)|{old['revision_id']}|
                set(json.loads(old['lineage_json']).get('supersession_ancestors',[])))
            chosen['lineage_json']=encoded(lineage)
        return chosen
    except ValueError as exc:
        if conflict_policy!='quarantine_identity' or 'Ambiguous provider correction' not in str(exc):
            raise
        return quarantine_revision([old,row])
